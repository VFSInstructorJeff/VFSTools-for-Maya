#!/usr/bin/env python3
"""GPU tangent-space normal baker using ModernGL and a CPU-built BVH.

The Maya bridge exports both meshes to OBJ, then invokes this file with the
system Python environment described in requirements.txt.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")

import cv2
import moderngl
import numpy as np
import trimesh


BVH_DTYPE = np.dtype(
    [
        ("bounds_min", np.float32, (4,)),
        ("bounds_max", np.float32, (4,)),
        ("data", np.int32, (4,)),
    ],
    align=False,
)


VERTEX_SHADER = """#version 430
in vec3 in_position;
in vec3 in_normal;
in vec4 in_tangent;
in vec2 in_uv;

uniform vec2 sample_offset;

out vec3 world_position;
out vec3 world_normal;
out vec3 world_tangent;
out vec3 world_bitangent;

void main() {
    world_position = in_position;
    vec3 normal = normalize(in_normal);
    vec3 tangent = normalize(in_tangent.xyz - normal * dot(normal, in_tangent.xyz));
    world_normal = normal;
    world_tangent = tangent;
    world_bitangent = normalize(cross(normal, tangent)) * in_tangent.w;
    gl_Position = vec4(in_uv * 2.0 - 1.0 + sample_offset, 0.0, 1.0);
}
"""


FRAGMENT_SHADER = """#version 430
in vec3 world_position;
in vec3 world_normal;
in vec3 world_tangent;
in vec3 world_bitangent;

layout(location = 0) out vec4 out_position;
layout(location = 1) out vec4 out_normal;
layout(location = 2) out vec4 out_tangent;
layout(location = 3) out vec4 out_bitangent;
layout(location = 4) out vec4 out_coverage;

void main() {
    out_position = vec4(world_position, 1.0);
    out_normal = vec4(normalize(world_normal), 1.0);
    out_tangent = vec4(normalize(world_tangent), 1.0);
    out_bitangent = vec4(normalize(world_bitangent), 1.0);
    out_coverage = vec4(1.0, 0.0, 0.0, 1.0);
}
"""


COMPUTE_SHADER = """#version 430
layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

struct BvhNode {
    vec4 bounds_min;
    vec4 bounds_max;
    ivec4 data;
};

struct Triangle {
    vec4 p0;
    vec4 p1;
    vec4 p2;
    vec4 n0;
    vec4 n1;
    vec4 n2;
};

layout(std430, binding = 0) readonly buffer BvhNodes {
    BvhNode bvh_nodes[];
};
layout(std430, binding = 1) readonly buffer HighTriangles0 {
    Triangle high_triangles0[];
};
layout(std430, binding = 2) readonly buffer HighTriangles1 {
    Triangle high_triangles1[];
};
layout(std430, binding = 3) readonly buffer HighTriangles2 {
    Triangle high_triangles2[];
};
layout(std430, binding = 4) readonly buffer HighTriangles3 {
    Triangle high_triangles3[];
};
layout(std430, binding = 5) readonly buffer HighTriangles4 {
    Triangle high_triangles4[];
};
layout(std430, binding = 6) readonly buffer HighTriangles5 {
    Triangle high_triangles5[];
};
layout(std430, binding = 7) readonly buffer HighTriangles6 {
    Triangle high_triangles6[];
};

uniform sampler2D position_texture;
uniform sampler2D normal_texture;
uniform sampler2D tangent_texture;
uniform sampler2D bitangent_texture;
uniform sampler2D coverage_texture;
uniform int image_resolution;
uniform int active_width;
uniform int root_node;
uniform int triangle_chunk_size;
uniform float ray_distance;
uniform int flip_green;
uniform int sample_index;
uniform int sample_count;
layout(rgba32f, binding = 0) uniform image2D output_image;

// Add one antialiasing sample to the pixel: rgb sums the tangent normals and
// alpha counts the high-poly hits. The last sample converts the sum to color.
void add_sample(ivec2 pixel, vec3 tangent_normal, float hit) {
    vec4 total = vec4(tangent_normal, hit);
    if (sample_index > 0) {
        total += imageLoad(output_image, pixel);
    }
    if (sample_index == sample_count - 1) {
        float total_length = length(total.xyz);
        if (total.w < 0.5 || total_length < 1e-6) {
            total = vec4(0.5, 0.5, 1.0, 0.0);
        } else {
            vec3 average = sample_count > 1 ? total.xyz / total_length : total.xyz;
            total = vec4(average * 0.5 + 0.5, 1.0);
        }
    }
    imageStore(output_image, pixel, total);
}

bool ray_hits_aabb(vec3 origin, vec3 direction, vec3 bounds_min,
                   vec3 bounds_max, float max_distance) {
    float near_t = 0.0;
    float far_t = max_distance;
    for (int axis = 0; axis < 3; ++axis) {
        float ray_component = direction[axis];
        if (abs(ray_component) < 1e-12) {
            if (origin[axis] < bounds_min[axis] ||
                origin[axis] > bounds_max[axis]) {
                return false;
            }
        } else {
            float inverse = 1.0 / ray_component;
            float a = (bounds_min[axis] - origin[axis]) * inverse;
            float b = (bounds_max[axis] - origin[axis]) * inverse;
            near_t = max(near_t, min(a, b));
            far_t = min(far_t, max(a, b));
            if (far_t < near_t) {
                return false;
            }
        }
    }
    return far_t >= near_t;
}

bool ray_hits_triangle(vec3 origin, vec3 direction, Triangle tri,
                       out float distance, out vec3 smooth_normal) {
    vec3 edge1 = tri.p1.xyz - tri.p0.xyz;
    vec3 edge2 = tri.p2.xyz - tri.p0.xyz;
    vec3 p = cross(direction, edge2);
    float determinant = dot(edge1, p);
    if (abs(determinant) < 1e-9) {
        return false;
    }
    float inverse_determinant = 1.0 / determinant;
    vec3 from_vertex = origin - tri.p0.xyz;
    float u = dot(from_vertex, p) * inverse_determinant;
    if (u < 0.0 || u > 1.0) {
        return false;
    }
    vec3 q = cross(from_vertex, edge1);
    float v = dot(direction, q) * inverse_determinant;
    if (v < 0.0 || u + v > 1.0) {
        return false;
    }
    distance = dot(edge2, q) * inverse_determinant;
    if (distance <= 1e-6 || distance > ray_distance) {
        return false;
    }
    smooth_normal = normalize(
        tri.n0.xyz * (1.0 - u - v) + tri.n1.xyz * u + tri.n2.xyz * v
    );
    return true;
}

Triangle get_high_triangle(int index) {
    int chunk = index / triangle_chunk_size;
    int local_index = index - chunk * triangle_chunk_size;
    if (chunk == 0) return high_triangles0[local_index];
    if (chunk == 1) return high_triangles1[local_index];
    if (chunk == 2) return high_triangles2[local_index];
    if (chunk == 3) return high_triangles3[local_index];
    if (chunk == 4) return high_triangles4[local_index];
    if (chunk == 5) return high_triangles5[local_index];
    return high_triangles6[local_index];
}

bool trace_direction(vec3 origin, vec3 direction,
                     out float best_distance, out vec3 best_normal) {
    int stack[64];
    int stack_size = 0;
    int visits = 0;
    stack[stack_size++] = root_node;
    best_distance = ray_distance;
    bool found = false;

    while (stack_size > 0 && visits < 4096) {
        int node_index = stack[--stack_size];
        visits++;
        BvhNode node = bvh_nodes[node_index];
        if (!ray_hits_aabb(origin, direction, node.bounds_min.xyz,
                           node.bounds_max.xyz, best_distance)) {
            continue;
        }
        if (node.data.w > 0) {
            for (int offset = 0; offset < node.data.w; ++offset) {
                int tri_index = node.data.z + offset;
                float candidate_distance;
                vec3 candidate_normal;
                if (ray_hits_triangle(origin, direction,
                                     get_high_triangle(tri_index),
                                     candidate_distance, candidate_normal) &&
                    candidate_distance < best_distance) {
                    best_distance = candidate_distance;
                    best_normal = candidate_normal;
                    found = true;
                }
            }
        } else if (stack_size < 62) {
            stack[stack_size++] = node.data.x;
            stack[stack_size++] = node.data.y;
        }
    }
    return found;
}

void main() {
    ivec2 pixel = ivec2(gl_GlobalInvocationID.xy);
    if (pixel.x >= active_width || pixel.y >= image_resolution) {
        return;
    }
    if (texelFetch(coverage_texture, pixel, 0).r < 0.5) {
        add_sample(pixel, vec3(0.0), 0.0);
        return;
    }

    vec3 position = texelFetch(position_texture, pixel, 0).xyz;
    vec3 normal = normalize(texelFetch(normal_texture, pixel, 0).xyz);
    vec3 tangent_raw = texelFetch(tangent_texture, pixel, 0).xyz;
    vec3 tangent = normalize(tangent_raw - normal * dot(normal, tangent_raw));
    vec3 bitangent_raw = texelFetch(bitangent_texture, pixel, 0).xyz;
    float handedness = sign(dot(cross(normal, tangent), bitangent_raw));
    if (handedness == 0.0) {
        handedness = 1.0;
    }
    vec3 bitangent = normalize(cross(normal, tangent)) * handedness;
    vec3 hit_normal = vec3(0.0, 0.0, 1.0);
    float positive_distance;
    float negative_distance;
    vec3 positive_normal;
    vec3 negative_normal;
    float epsilon = max(1e-6, ray_distance * 1e-6);
    bool positive_hit = trace_direction(
        position + normal * epsilon, normal,
        positive_distance, positive_normal
    );
    bool negative_hit = trace_direction(
        position - normal * epsilon, -normal,
        negative_distance, negative_normal
    );

    if (!positive_hit && !negative_hit) {
        add_sample(pixel, vec3(0.0, 0.0, 1.0), 0.0);
        return;
    }
    if (positive_hit && (!negative_hit || positive_distance <= negative_distance)) {
        hit_normal = positive_normal;
    } else if (negative_hit) {
        hit_normal = negative_normal;
    }

    vec3 tangent_normal = normalize(vec3(
        dot(hit_normal, tangent),
        dot(hit_normal, bitangent),
        dot(hit_normal, normal)
    ));
    if (flip_green != 0) {
        tangent_normal.y = -tangent_normal.y;
    }
    add_sample(pixel, tangent_normal, 1.0);
}
"""


def _log(message: str) -> None:
    print(message, flush=True)


def _load_mesh(path: str, label: str) -> trimesh.Trimesh:
    path_obj = Path(path).expanduser().resolve()
    if not path_obj.is_file():
        raise FileNotFoundError(f"{label} mesh does not exist: {path_obj}")

    load_error = None
    try:
        loaded = trimesh.load(path_obj, force="scene", process=False)
    except Exception as error:
        load_error = error
        loaded = None

    if path_obj.suffix.lower() == ".fbx" and (
        load_error is not None
        or not getattr(loaded, "geometry", None)
    ):
        loaded = _load_fbx_with_assimp(path_obj, label, load_error)
    elif load_error is not None:
        raise RuntimeError(f"Could not load {label} mesh: {load_error}") from load_error

    if isinstance(loaded, trimesh.Scene):
        mesh = loaded.to_geometry()
    else:
        mesh = loaded
    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError(f"{label} file did not contain a polygon mesh.")
    if len(mesh.vertices) < 3 or len(mesh.faces) < 1:
        raise ValueError(f"{label} mesh is empty.")
    return mesh


def _load_fbx_with_assimp(path: Path, label: str, trimesh_error) -> trimesh.Trimesh:
    """Optional FBX loader; OBJ is the preferred Maya bridge interchange format."""
    try:
        import assimp_py
    except ImportError as error:
        raise RuntimeError(
            "Trimesh could not load this FBX file. Install assimp-py in the baker "
            "Python environment, or export the mesh from Maya as OBJ. Original "
            "Trimesh error: {}".format(trimesh_error)
        ) from error

    flags = getattr(assimp_py, "Process_Triangulate", 0)
    try:
        scene = assimp_py.import_file(str(path), flags)
    except Exception as error:
        raise RuntimeError(f"Could not load {label} FBX with Assimp: {error}") from error

    meshes = []
    for item in getattr(scene, "meshes", ()):
        vertices = np.asarray(item.vertices, dtype=np.float64)
        face_data = getattr(item, "indices", None)
        if face_data is None:
            face_data = getattr(item, "faces", None)
        if face_data is None:
            continue
        faces = np.asarray(face_data, dtype=np.int64).reshape((-1, 3))
        normals = getattr(item, "normals", None)
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        if normals is not None and len(normals) == len(vertices):
            mesh.vertex_normals = np.asarray(normals, dtype=np.float64)
        texture_coordinates = getattr(item, "texcoords", None)
        if texture_coordinates:
            uv_data = texture_coordinates[0]
            if uv_data is not None and len(uv_data) == len(vertices):
                uv_array = np.asarray(uv_data, dtype=np.float64)
                mesh.visual = trimesh.visual.TextureVisuals(uv=uv_array[:, :2])
        meshes.append(mesh)
    if not meshes:
        raise ValueError(f"No polygon meshes were found in FBX: {path}")
    return trimesh.util.concatenate(meshes)


def _low_mesh_attributes(mesh: trimesh.Trimesh):
    positions = np.asarray(mesh.vertices, dtype=np.float32)
    faces = np.asarray(mesh.faces, dtype=np.int32)
    visual_uv = getattr(mesh.visual, "uv", None)
    if visual_uv is None:
        raise ValueError("The low-poly mesh must have a UV set on its vertices.")
    uvs = np.asarray(visual_uv, dtype=np.float32)
    if uvs.shape != (len(positions), 2):
        raise ValueError(
            "Low-poly UVs must have one two-component UV coordinate per vertex. "
            "Export the low mesh from Maya as OBJ so UV seams are split correctly."
        )

    normals = _mesh_vertex_normals(mesh, positions, faces)
    tangents = _compute_tangent_frame(positions, normals, uvs, faces)
    return positions, normals, tangents, uvs, faces


def _normalize_rows(values: np.ndarray) -> np.ndarray:
    lengths = np.linalg.norm(values, axis=1, keepdims=True)
    safe_lengths = np.where(lengths > 1e-12, lengths, 1.0)
    return (values / safe_lengths).astype(np.float32, copy=False)


def _mesh_vertex_normals(mesh, positions: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Use imported normals when present; avoid trimesh's slow implicit calculation."""
    cache = getattr(mesh, "_cache", None)
    cache_values = getattr(cache, "cache", {}) if cache is not None else {}
    cached = cache_values.get("vertex_normals")
    if cached is not None:
        normals = np.asarray(cached, dtype=np.float32)
        if normals.shape == positions.shape and np.all(np.isfinite(normals)):
            if np.all(np.linalg.norm(normals, axis=1) > 1e-12):
                return _normalize_rows(normals)
    return _compute_vertex_normals(positions, faces)


def _compute_vertex_normals(positions: np.ndarray, faces: np.ndarray) -> np.ndarray:
    normals = np.zeros_like(positions, dtype=np.float64)
    triangles = positions[faces].astype(np.float64)
    face_normals = np.cross(
        triangles[:, 1] - triangles[:, 0],
        triangles[:, 2] - triangles[:, 0],
    )
    for corner in range(3):
        np.add.at(normals, faces[:, corner], face_normals)
    return _normalize_rows(normals)


def _compute_tangent_frame(positions, normals, uvs, faces):
    tangent_sum = np.zeros_like(positions, dtype=np.float64)
    bitangent_sum = np.zeros_like(positions, dtype=np.float64)
    points = positions[faces].astype(np.float64)
    uv_triangles = uvs[faces].astype(np.float64)
    edge1 = points[:, 1] - points[:, 0]
    edge2 = points[:, 2] - points[:, 0]
    uv1 = uv_triangles[:, 1] - uv_triangles[:, 0]
    uv2 = uv_triangles[:, 2] - uv_triangles[:, 0]
    determinant = uv1[:, 0] * uv2[:, 1] - uv1[:, 1] * uv2[:, 0]
    valid = np.abs(determinant) > 1e-12
    face_tangents = np.zeros_like(edge1)
    face_bitangents = np.zeros_like(edge1)
    inverse = np.zeros_like(determinant)
    inverse[valid] = 1.0 / determinant[valid]
    face_tangents[valid] = (
        edge1[valid] * uv2[valid, 1, None]
        - edge2[valid] * uv1[valid, 1, None]
    ) * inverse[valid, None]
    face_bitangents[valid] = (
        edge2[valid] * uv1[valid, 0, None]
        - edge1[valid] * uv2[valid, 0, None]
    ) * inverse[valid, None]
    weights = np.linalg.norm(np.cross(edge1, edge2), axis=1)
    face_tangents *= weights[:, None]
    face_bitangents *= weights[:, None]
    for corner in range(3):
        np.add.at(tangent_sum, faces[:, corner], face_tangents)
        np.add.at(bitangent_sum, faces[:, corner], face_bitangents)

    normals64 = normals.astype(np.float64)
    tangents = tangent_sum - normals64 * np.sum(
        normals64 * tangent_sum, axis=1, keepdims=True
    )
    tangent_lengths = np.linalg.norm(tangents, axis=1)
    invalid = tangent_lengths <= 1e-12
    if np.any(invalid):
        fallback_axis = np.zeros_like(tangents[invalid])
        fallback_axis[:, 0] = 1.0
        use_y_axis = np.abs(normals64[invalid, 0]) > 0.9
        fallback_axis[use_y_axis] = (0.0, 1.0, 0.0)
        tangents[invalid] = np.cross(fallback_axis, normals64[invalid])
        tangent_lengths[invalid] = np.linalg.norm(tangents[invalid], axis=1)
    tangents /= np.maximum(tangent_lengths[:, None], 1e-12)
    orientation = np.sum(
        np.cross(normals64, tangents) * bitangent_sum,
        axis=1,
    )
    handedness_values = np.where(orientation < 0.0, -1.0, 1.0)
    return np.column_stack((tangents, handedness_values)).astype(np.float32)


def _expand_morton_bits(values):
    values = values.astype(np.uint32, copy=False) & np.uint32(0x3FF)
    values = (values | (values << 16)) & np.uint32(0x030000FF)
    values = (values | (values << 8)) & np.uint32(0x0300F00F)
    values = (values | (values << 4)) & np.uint32(0x030C30C3)
    values = (values | (values << 2)) & np.uint32(0x09249249)
    return values


def _build_bvh(high_positions, high_normals, high_faces, leaf_size=8):
    triangles = high_positions[high_faces].astype(np.float32)
    triangle_normals = high_normals[high_faces].astype(np.float32)
    tri_min = triangles.min(axis=1)
    tri_max = triangles.max(axis=1)
    centroids = triangles.mean(axis=1)
    centroid_min = centroids.min(axis=0)
    centroid_extent = np.ptp(centroids, axis=0)
    safe_extent = np.where(centroid_extent > 1e-12, centroid_extent, 1.0)
    quantized = np.clip(
        (centroids - centroid_min) / safe_extent * 1023.0,
        0.0,
        1023.0,
    ).astype(np.uint32)
    morton = (
        _expand_morton_bits(quantized[:, 0])
        | (_expand_morton_bits(quantized[:, 1]) << np.uint32(1))
        | (_expand_morton_bits(quantized[:, 2]) << np.uint32(2))
    )
    triangle_order = np.argsort(morton, kind="stable").astype(np.int32)
    triangles = triangles[triangle_order]
    triangle_normals = triangle_normals[triangle_order]
    tri_min = tri_min[triangle_order]
    tri_max = tri_max[triangle_order]

    leaf_count = (len(triangle_order) + leaf_size - 1) // leaf_size
    padded_count = leaf_count * leaf_size
    padded_min = np.full((padded_count, 3), np.inf, dtype=np.float32)
    padded_max = np.full((padded_count, 3), -np.inf, dtype=np.float32)
    padded_min[: len(triangle_order)] = tri_min
    padded_max[: len(triangle_order)] = tri_max
    leaf_min = padded_min.reshape(leaf_count, leaf_size, 3).min(axis=1)
    leaf_max = padded_max.reshape(leaf_count, leaf_size, 3).max(axis=1)

    max_nodes = max(1, leaf_count * 2 - 1)
    node_min = np.empty((max_nodes, 3), dtype=np.float32)
    node_max = np.empty((max_nodes, 3), dtype=np.float32)
    node_data = np.zeros((max_nodes, 4), dtype=np.int32)
    node_min[:leaf_count] = leaf_min
    node_max[:leaf_count] = leaf_max
    leaf_starts = np.arange(leaf_count, dtype=np.int32) * leaf_size
    node_data[:leaf_count, 2] = leaf_starts
    node_data[:leaf_count, 3] = np.minimum(
        leaf_size,
        len(triangle_order) - leaf_starts,
    )

    level = np.arange(leaf_count, dtype=np.int32)
    node_count = leaf_count
    while len(level) > 1:
        pair_count = len(level) // 2
        left = level[: pair_count * 2 : 2]
        right = level[1 : pair_count * 2 : 2]
        new_indices = np.arange(node_count, node_count + pair_count, dtype=np.int32)
        node_min[new_indices] = np.minimum(node_min[left], node_min[right])
        node_max[new_indices] = np.maximum(node_max[left], node_max[right])
        node_data[new_indices, 0] = left
        node_data[new_indices, 1] = right
        next_level = new_indices
        if len(level) % 2:
            next_level = np.concatenate((next_level, level[-1:]))
        level = next_level
        node_count += pair_count
    root_node = int(level[0])

    packed_nodes = np.zeros(node_count, dtype=BVH_DTYPE)
    packed_nodes["bounds_min"][:, :3] = node_min[:node_count]
    packed_nodes["bounds_max"][:, :3] = node_max[:node_count]
    packed_nodes["data"] = node_data[:node_count]

    ordered_triangles_data = np.zeros((len(triangle_order), 24), dtype=np.float32)
    ordered_triangles_data[:, 0:3] = triangles[:, 0]
    ordered_triangles_data[:, 4:7] = triangles[:, 1]
    ordered_triangles_data[:, 8:11] = triangles[:, 2]
    ordered_triangles_data[:, 12:15] = triangle_normals[:, 0]
    ordered_triangles_data[:, 16:19] = triangle_normals[:, 1]
    ordered_triangles_data[:, 20:23] = triangle_normals[:, 2]
    return packed_nodes, ordered_triangles_data, root_node


def _create_gl_context():
    errors = []
    for backend in (None, "egl", "osmesa"):
        try:
            if backend is None:
                context = moderngl.create_standalone_context(require=430)
            else:
                context = moderngl.create_standalone_context(
                    require=430,
                    backend=backend,
                )
            return context
        except Exception as error:  # driver/backend availability varies by host
            errors.append(f"{backend or 'default'}: {error}")
    raise RuntimeError(
        "Could not create an OpenGL 4.3 context. Install a current GPU driver "
        "and run the baker in a desktop session. Attempts: {}".format("; ".join(errors))
    )


def _sample_offsets(antialiasing):
    """Return evenly spaced (x, y) positions in a pixel, relative to its center."""
    steps = [(index + 0.5) / antialiasing - 0.5 for index in range(antialiasing)]
    return [(x, y) for y in steps for x in steps]


def _draw_uv_gbuffer(context, framebuffer, program, vertex_array, resolution,
                     offset=(0.0, 0.0)):
    """Rasterize the low-poly UVs, shifted by a fraction of a pixel."""
    framebuffer.use()
    framebuffer.clear(0.0, 0.0, 0.0, 0.0)
    # The viewport is the whole UV tile; the narrower framebuffer crops it.
    context.viewport = (0, 0, resolution, resolution)
    program["sample_offset"].value = tuple(
        2.0 * value / resolution for value in offset
    )
    vertex_array.render(mode=moderngl.TRIANGLES)
    context.finish()


def _build_uv_gbuffer(context, attributes, resolution, active_width):
    positions, normals, tangents, uvs, faces = attributes
    packed_vertices = np.concatenate(
        (positions, normals, tangents, uvs), axis=1
    ).astype(np.float32, copy=False)
    flattened_indices = faces.reshape(-1).astype(np.int32, copy=False)

    attachments = [
        context.texture((active_width, resolution), 4, dtype="f4")
        for _ in range(5)
    ]
    for texture in attachments:
        texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        texture.repeat_x = False
        texture.repeat_y = False
    framebuffer = context.framebuffer(color_attachments=attachments)
    context.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE | moderngl.BLEND)

    program = context.program(
        vertex_shader=VERTEX_SHADER,
        fragment_shader=FRAGMENT_SHADER,
    )
    vertex_buffer = context.buffer(packed_vertices.tobytes())
    index_buffer = context.buffer(flattened_indices.tobytes())
    vertex_array = context.vertex_array(
        program,
        [
            (
                vertex_buffer,
                "3f 3f 4f 2f",
                "in_position",
                "in_normal",
                "in_tangent",
                "in_uv",
            )
        ],
        index_buffer=index_buffer,
        index_element_size=4,
    )
    _draw_uv_gbuffer(context, framebuffer, program, vertex_array, resolution)
    return framebuffer, attachments, (program, vertex_buffer, index_buffer, vertex_array)


def _trace_rays(context, gbuffer, bvh_nodes, high_triangles, resolution,
                active_width, ray_distance, flip_y, root_node, antialiasing,
                draw_gbuffer):
    if not len(bvh_nodes) or not len(high_triangles):
        raise ValueError("The high-poly mesh has no triangles for ray tracing.")
    max_storage = context.info.get("GL_MAX_SHADER_STORAGE_BLOCK_SIZE")
    if max_storage and bvh_nodes.nbytes > max_storage:
        raise MemoryError(
            "The BVH buffer is {:.1f} MiB, larger than this GPU's maximum "
            "SSBO size ({:.1f} MiB). Reduce the high-poly mesh.".format(
                bvh_nodes.nbytes / 1048576.0,
                max_storage / 1048576.0,
            )
        )
    max_bindings = int(context.info.get("GL_MAX_SHADER_STORAGE_BUFFER_BINDINGS", 8))
    if max_bindings < 8:
        raise RuntimeError(
            "The GPU exposes {} SSBO bindings; this baker needs at least 8."
            .format(max_bindings)
        )
    max_triangle_chunk = (
        max(1, int(max_storage) // 96)
        if max_storage
        else len(high_triangles)
    )
    max_triangle_count = max_triangle_chunk * 7
    if len(high_triangles) > max_triangle_count:
        raise MemoryError(
            "The high mesh has {:,} triangles, exceeding this GPU's SSBO "
            "capacity of about {:,}. Reduce the high-poly mesh or use a GPU "
            "with a larger shader-storage buffer limit.".format(
                len(high_triangles), max_triangle_count
            )
        )

    output = context.texture((active_width, resolution), 4, dtype="f4")
    output.filter = (moderngl.NEAREST, moderngl.NEAREST)
    output.repeat_x = False
    output.repeat_y = False
    node_buffer = context.buffer(bvh_nodes.tobytes())
    triangle_buffers = []
    for chunk_index in range(7):
        start = chunk_index * max_triangle_chunk
        stop = min(start + max_triangle_chunk, len(high_triangles))
        chunk = high_triangles[start:stop]
        if len(chunk) == 0:
            chunk = high_triangles[:1]
        triangle_buffers.append(context.buffer(chunk.tobytes()))
    shader = context.compute_shader(COMPUTE_SHADER)
    node_buffer.bind_to_storage_buffer(0)
    for index, buffer in enumerate(triangle_buffers, start=1):
        buffer.bind_to_storage_buffer(index)
    output.bind_to_image(0, read=True, write=True)
    offsets = _sample_offsets(antialiasing)
    uniforms = {
        "position_texture": 0,
        "normal_texture": 1,
        "tangent_texture": 2,
        "bitangent_texture": 3,
        "coverage_texture": 4,
        "image_resolution": resolution,
        "active_width": active_width,
        "root_node": int(root_node),
        "triangle_chunk_size": max_triangle_chunk,
        "ray_distance": float(ray_distance),
        "flip_green": 1 if flip_y else 0,
        "sample_count": len(offsets),
    }
    for name, value in uniforms.items():
        shader[name].value = value
    for unit, texture in enumerate(gbuffer):
        texture.use(location=unit)

    # One GPU dispatch per sample, so no single dispatch is longer than at 1x1.
    for index, offset in enumerate(offsets):
        draw_gbuffer(offset)
        shader["sample_index"].value = index
        shader.run(
            group_x=(active_width + 7) // 8,
            group_y=(resolution + 7) // 8,
            group_z=1,
        )
        context.memory_barrier()
        context.finish()
        if len(offsets) > 1 and (index + 1) % antialiasing == 0:
            _log("Antialiasing: {} of {} samples.".format(index + 1, len(offsets)))
    return output, (node_buffer, *triangle_buffers, shader)


def _apply_padding(normal_map, coverage, padding):
    if padding <= 0 or not np.any(coverage):
        return normal_map
    coverage_u8 = coverage.astype(np.uint8)
    inverse = (1 - coverage_u8).astype(np.uint8)
    distance, labels = cv2.distanceTransformWithLabels(
        inverse,
        cv2.DIST_L2,
        5,
        labelType=cv2.DIST_LABEL_PIXEL,
    )
    seed_y, seed_x = np.nonzero(coverage_u8)
    seed_labels = labels[seed_y, seed_x]
    max_label = int(labels.max())
    label_to_seed = np.full(max_label + 1, -1, dtype=np.int64)
    label_to_seed[seed_labels] = seed_y.astype(np.int64) * coverage.shape[1] + seed_x

    bleed = (~coverage) & (distance <= float(padding)) & (labels <= max_label)
    bleed_y, bleed_x = np.nonzero(bleed)
    if not len(bleed_x):
        return normal_map
    source_indices = label_to_seed[labels[bleed_y, bleed_x]]
    valid = source_indices >= 0
    bleed_y = bleed_y[valid]
    bleed_x = bleed_x[valid]
    source_indices = source_indices[valid]
    source_y = source_indices // coverage.shape[1]
    source_x = source_indices % coverage.shape[1]
    normal_map[bleed_y, bleed_x] = normal_map[source_y, source_x]
    return normal_map


def _write_image(path, normal_map):
    output_path = Path(path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    extension = output_path.suffix.lower()
    rgb = np.clip(normal_map[..., :3], 0.0, 1.0)
    if extension in (".png", ".tif", ".tiff"):
        encoded = np.rint(rgb * 65535.0).astype(np.uint16)
    elif extension == ".exr":
        encoded = rgb.astype(np.float32)
    else:
        raise ValueError("Output must use .png, .tif, .tiff, or .exr format.")
    bgr = encoded[..., ::-1].copy()
    try:
        success = cv2.imwrite(str(output_path), bgr)
    except cv2.error as error:
        raise RuntimeError(
            "OpenCV could not write '{}'. For EXR, install an OpenCV build with "
            "OpenEXR enabled; 16-bit PNG is the portable output option. {}".format(
                output_path, error
            )
        ) from error
    if not success:
        raise RuntimeError(
            "OpenCV could not write '{}'. Use a supported image extension.".format(
                output_path
            )
        )
    return output_path


def bake_normal_map(high_path, low_path, output_path, resolution=2048,
                    ray_distance=1.0, padding=16, flip_y=True, u_max=1.0,
                    antialiasing=1):
    if resolution < 16:
        raise ValueError("Resolution must be at least 16 pixels.")
    if ray_distance <= 0.0:
        raise ValueError("Ray distance must be greater than zero.")
    if padding < 0:
        raise ValueError("Padding cannot be negative.")
    if not 0.0 < u_max <= 1.0:
        raise ValueError("U max must be greater than zero and no greater than one.")
    if antialiasing < 1:
        raise ValueError("Antialiasing must be at least 1.")

    _log("Loading low-poly mesh...")
    low_mesh = _load_mesh(low_path, "Low-poly")
    _log(
        "Low-poly loaded: {:,} vertices, {:,} triangles.".format(
            len(low_mesh.vertices), len(low_mesh.faces)
        )
    )
    _log("Low-poly bounds: {} to {}.".format(
        np.array2string(low_mesh.bounds[0], precision=3),
        np.array2string(low_mesh.bounds[1], precision=3),
    ))
    low_uvs = np.asarray(getattr(low_mesh.visual, "uv", []), dtype=np.float32)
    if low_uvs.size:
        _log("Low-poly UV bounds: {} to {}.".format(
            np.array2string(low_uvs.min(axis=0), precision=4),
            np.array2string(low_uvs.max(axis=0), precision=4),
        ))
    _log("Loading high-poly mesh...")
    high_mesh = _load_mesh(high_path, "High-poly")
    _log(
        "High-poly loaded: {:,} vertices, {:,} triangles.".format(
            len(high_mesh.vertices), len(high_mesh.faces)
        )
    )
    _log("High-poly bounds: {} to {}.".format(
        np.array2string(high_mesh.bounds[0], precision=3),
        np.array2string(high_mesh.bounds[1], precision=3),
    ))
    low_attributes = _low_mesh_attributes(low_mesh)
    high_positions = np.asarray(high_mesh.vertices, dtype=np.float32)
    high_faces = np.asarray(high_mesh.faces, dtype=np.int32)
    _log("Preparing high-poly vertex normals...")
    high_normals = _mesh_vertex_normals(high_mesh, high_positions, high_faces)

    _log("Building high-poly BVH...")
    bvh_nodes, high_triangles, root_node = _build_bvh(
        high_positions,
        high_normals,
        high_faces,
    )
    _log(
        "BVH ready: {:,} triangles, {:,} nodes.".format(
            len(high_faces), len(bvh_nodes)
        )
    )

    context = _create_gl_context()
    _log(
        "GPU: {} (OpenGL {}).".format(
            context.info.get("GL_RENDERER", "Unknown renderer"),
            context.info.get("GL_VERSION", "Unknown version"),
        )
    )
    resources = []
    # Only this many pixel columns are rasterized, traced and read back.
    active_width = max(1, min(resolution, int(round(resolution * u_max))))
    try:
        _log("Rasterizing low-poly UV space...")
        _log(
            "Baking U range 0.0 to {:.3f} ({} of {} pixel columns); the rest is "
            "filled with a neutral normal.".format(u_max, active_width, resolution)
        )
        framebuffer, gbuffer, gbuffer_resources = _build_uv_gbuffer(
            context,
            low_attributes,
            resolution,
            active_width,
        )
        resources.append(framebuffer)
        resources.extend(gbuffer)
        resources.extend(gbuffer_resources)
        coverage_data = np.frombuffer(
            gbuffer[4].read(alignment=1), dtype=np.float32
        ).reshape((resolution, active_width, 4))
        coverage = coverage_data[..., 0] > 0.5
        coverage_count = int(np.count_nonzero(coverage))
        _log("Low-poly UV coverage: {:,} pixels.".format(coverage_count))
        if coverage_count == 0:
            raise RuntimeError(
                "The low-poly mesh rasterized no UV pixels. Check that its active "
                "UV set is within the baked U range of the 0-1 tile."
            )
        program, _, _, vertex_array = gbuffer_resources

        def draw_gbuffer(offset):
            _draw_uv_gbuffer(
                context, framebuffer, program, vertex_array, resolution, offset
            )

        _log(
            "Tracing high-poly rays on the GPU ({0}x{0} antialiasing)...".format(
                antialiasing
            )
        )
        output_texture, trace_resources = _trace_rays(
            context,
            gbuffer,
            bvh_nodes,
            high_triangles,
            resolution,
            active_width,
            ray_distance,
            flip_y,
            root_node,
            antialiasing,
            draw_gbuffer,
        )
        resources.append(output_texture)
        resources.extend(trace_resources)

        normal_map = np.frombuffer(output_texture.read(alignment=1), dtype=np.float32)
        normal_map = normal_map.reshape((resolution, active_width, 4))[::-1].copy()
        hit_coverage = normal_map[..., 3] > 0.5
        hit_count = int(np.count_nonzero(hit_coverage))
        _log("High-poly ray hits: {:,} pixels.".format(hit_count))
        if hit_count == 0:
            raise RuntimeError(
                "No high-poly surfaces were hit. Check that the high and low groups "
                "overlap in world space and increase the ray distance if needed."
            )
        _log("Dilating UV edges by {} px...".format(padding))
        normal_map = _apply_padding(normal_map, hit_coverage, padding)
        # (0.5, 0.5, 1.0) is the neutral normal: 128, 128, 255 in 8-bit.
        full_map = np.full((resolution, resolution, 3), (0.5, 0.5, 1.0), np.float32)
        full_map[:, :active_width] = normal_map[..., :3]
        saved_path = _write_image(output_path, full_map)
        _log(
            "Saved {} ({} x {}, 16-bit PNG or float EXR).".format(
                saved_path, resolution, resolution
            )
        )
        return saved_path
    finally:
        for resource in reversed(resources):
            try:
                resource.release()
            except Exception:
                pass
        context.release()


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Bake a tangent-space normal map with GPU ray tracing."
    )
    parser.add_argument("--high", required=True, help="High-poly mesh (.obj/.fbx).")
    parser.add_argument("--low", required=True, help="Low-poly mesh with UVs.")
    parser.add_argument("--out", required=True, help="Output .png, .tif, or .exr path.")
    parser.add_argument("--res", type=int, default=2048, help="Square output size (default: 2048).")
    parser.add_argument(
        "--ray_dist",
        type=float,
        default=1.0,
        help="Maximum frontal/rear ray distance in mesh world units (default: 1.0).",
    )
    parser.add_argument(
        "--padding",
        type=int,
        default=16,
        help="UV edge dilation in pixels (default: 16).",
    )
    parser.add_argument(
        "--u_max",
        type=float,
        default=1.0,
        help="Bake only U=0 to this value; the rest is neutral (default: 1.0).",
    )
    parser.add_argument(
        "--aa",
        type=int,
        choices=(1, 2, 4, 8),
        default=1,
        help="Antialiasing grid per pixel; 4 traces 4x4 samples (default: 1).",
    )
    parser.add_argument(
        "--flip_y",
        dest="flip_y",
        action="store_true",
        default=True,
        help="Use DirectX/Unreal negative-green convention (default).",
    )
    parser.add_argument(
        "--no_flip_y",
        dest="flip_y",
        action="store_false",
        help="Keep the OpenGL positive-green convention.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = _parse_args(argv)
    started = time.perf_counter()
    try:
        bake_normal_map(
            args.high,
            args.low,
            args.out,
            resolution=args.res,
            ray_distance=args.ray_dist,
            padding=args.padding,
            flip_y=args.flip_y,
            u_max=args.u_max,
            antialiasing=args.aa,
        )
    except Exception as error:
        print("GPU baker error: {}".format(error), file=sys.stderr, flush=True)
        return 1
    finally:
        elapsed = time.perf_counter() - started
        minutes, seconds = divmod(int(elapsed), 60)
        print(
            "Total time taken: {:.2f} seconds ({:02d}:{:02d}).".format(
                elapsed, minutes, seconds
            ),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
