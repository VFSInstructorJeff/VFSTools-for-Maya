"""Maya-side SF6 hair-card export, rig replacement, binding, and normals workflow."""

import os
import re
import tempfile

import maya.cmds as cmds

from characters.xgen_template.scene import scene_group_names

_CREATE_NODE_RE = re.compile(r"^\s*createNode\s+(\S+)(.*?)\s*;\s*$")
_NODE_NAME_RE = re.compile(r'(?:^|\s)-n\s+"((?:\\.|[^"])*)"')
_NODE_PARENT_RE = re.compile(r'(?:^|\s)-p\s+"((?:\\.|[^"])*)"')


NORMALS_ESTIMATE_SECONDS = 8
FBX_EXPORT_ESTIMATE_SECONDS = 8
RIG_UPDATE_ESTIMATE_SECONDS = 25
BIND_ESTIMATE_SECONDS = 12


class SF6HairCardsCancelled(Exception):
    """Raised when the user cancels the hair-card workflow."""


def _required_file(path, label):
    if not path:
        raise FileNotFoundError("Select the {} first.".format(label))
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("{} not found: {}".format(label, path))
    if os.path.getsize(path) == 0:
        raise RuntimeError("{} is empty: {}".format(label, path))
    return path


def _required_rig_file(path):
    path = _required_file(path, "Hair Rig File")
    if os.path.splitext(path)[1].lower() != ".ma":
        raise ValueError("The Hair Rig File must be a Maya ASCII .ma file.")
    return path


def _incremented_rig_path(rig_path):
    folder, filename = os.path.split(rig_path)
    stem, extension = os.path.splitext(filename)
    match = re.match(r"^(.*?)(\d{2})$", stem)
    if match:
        stem = match.group(1)
        first_version = int(match.group(2)) + 1
    else:
        first_version = 2

    version = first_version
    while True:
        candidate = os.path.join(
            folder,
            "{}{:02d}{}".format(stem, version, extension),
        )
        if not os.path.exists(candidate):
            return candidate
        version += 1


def _leaf_name(node):
    return node.rsplit("|", 1)[-1]


def _resolve_top_level_group(name, label):
    if name not in scene_group_names():
        raise ValueError(
            "Choose an existing top-level Outliner group for {}.".format(label)
        )
    matches = cmds.ls(name, type="transform", long=True) or []
    if len(matches) != 1:
        raise ValueError(
            "Choose one existing top-level Outliner group for {}.".format(label)
        )
    return matches[0]


def _mesh_shapes(group):
    return cmds.ls(
        group,
        dag=True,
        type="mesh",
        noIntermediate=True,
        long=True,
    ) or []


def _mesh_transforms(group):
    transforms = {
        (cmds.listRelatives(shape, parent=True, fullPath=True) or [None])[0]
        for shape in _mesh_shapes(group)
    }
    return sorted(node for node in transforms if node)


def _transfer_normals(source_group, target_group):
    source = _resolve_top_level_group(source_group, "Unified Normals Group")
    target = _resolve_top_level_group(target_group, "Hair Export Group")
    source_transforms = _mesh_transforms(source)
    if len(source_transforms) != 1:
        raise ValueError(
            "The Unified Normals Group must contain exactly one mesh sphere."
        )
    target_transforms = _mesh_transforms(target)
    if not target_transforms:
        raise ValueError("The Hair Export Group must contain hair-card meshes.")

    for target_transform in target_transforms:
        cmds.transferAttributes(
            source_transforms[0],
            target_transform,
            transferPositions=0,
            transferNormals=1,
            transferUVs=0,
            transferColors=0,
            sampleSpace=0,
        )


def _normalized_dag_path(path):
    return "|" + "|".join(
        part.rsplit(":", 1)[-1] for part in path.split("|") if part
    )


def list_rig_joints(rig_path):
    """Read joint DAG paths from a Maya ASCII rig without changing the open scene."""
    rig_path = _required_rig_file(rig_path)
    node_parents = {}
    joint_names = []
    with open(rig_path, "r", encoding="utf-8", errors="replace") as rig_file:
        for line in rig_file:
            match = _CREATE_NODE_RE.match(line)
            if not match:
                continue
            node_type, arguments = match.groups()
            name_match = _NODE_NAME_RE.search(arguments)
            if not name_match:
                continue
            node_name = re.sub(r"\\(.)", r"\1", name_match.group(1))
            parent_match = _NODE_PARENT_RE.search(arguments)
            parent_name = (
                re.sub(r"\\(.)", r"\1", parent_match.group(1))
                if parent_match
                else ""
            )
            if node_type in ("transform", "joint"):
                node_parents[node_name] = parent_name
            if node_type == "joint":
                joint_names.append(node_name)

    joint_paths = set()
    for joint_name in joint_names:
        ancestors = []
        visited = set()
        current_name = joint_name
        while current_name and current_name not in visited:
            visited.add(current_name)
            ancestors.append(current_name.rsplit(":", 1)[-1])
            parent_name = node_parents.get(current_name, "")
            if "|" in parent_name:
                ancestors.extend(
                    part.rsplit(":", 1)[-1]
                    for part in parent_name.split("|")
                    if part
                )
                break
            current_name = parent_name
        joint_paths.add("|" + "|".join(reversed(ancestors)))
    return sorted(joint_paths, key=str.lower)


def _find_transform_by_leaf(name, label):
    matches = [
        node
        for node in (cmds.ls(type="transform", long=True) or [])
        if _leaf_name(node) == name
    ]
    if len(matches) != 1:
        raise ValueError(
            "Expected exactly one {} named '{}'; found {}.".format(
                label,
                name,
                len(matches),
            )
        )
    return matches[0]


def _resolve_joint(path):
    matches = [
        joint
        for joint in (cmds.ls(type="joint", long=True) or [])
        if _normalized_dag_path(joint) == path
    ]
    if len(matches) != 1:
        raise ValueError(
            "The selected skeleton joint '{}' could not be resolved in the rig."
            .format(path)
        )
    return matches[0]


def _matching_material_name(part_name):
    return part_name.rsplit("__", 1)[-1]


def _assign_matching_material(part_name, hair_root):
    material_name = _matching_material_name(part_name)
    materials = cmds.ls(material_name, materials=True, long=True) or []
    if len(materials) != 1:
        raise ValueError(
            "Expected one rig material named '{}'; found {}.".format(
                material_name,
                len(materials),
            )
        )
    shading_engines = cmds.listConnections(
        materials[0],
        type="shadingEngine",
    ) or []
    shading_engines = [
        node
        for node in shading_engines
        if node != "initialShadingGroup" and node != "initialParticleSE"
    ]
    if not shading_engines:
        raise ValueError(
            "Material '{}' is not connected to a shading group.".format(
                material_name
            )
        )
    shapes = _mesh_shapes(hair_root)
    if not shapes:
        raise ValueError(
            "Hair geometry '{}' contains no mesh shapes.".format(part_name)
        )
    cmds.sets(shapes, edit=True, forceElement=shading_engines[0])


def _bind_to_joint(hair_root, joint):
    transforms = _mesh_transforms(hair_root)
    if not transforms:
        raise ValueError("Hair geometry contains no mesh transforms to bind.")
    for transform in transforms:
        skin_cluster = cmds.skinCluster(
            joint,
            transform,
            toSelectedBones=True,
            normalizeWeights=1,
            maximumInfluences=1,
            obeyMaxInfluences=True,
        )[0]
        cmds.skinPercent(
            skin_cluster,
            transform,
            transformValue=[(joint, 1.0)],
            normalize=True,
        )


def _new_imported_hair_root(imported_nodes):
    transforms = cmds.ls(imported_nodes or [], type="transform", long=True) or []
    candidates = [node for node in transforms if _mesh_shapes(node)]
    candidate_set = set(candidates)
    roots = []
    for node in candidates:
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        while parents and parents[0] in candidate_set:
            node = parents[0]
            parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        if node not in roots:
            roots.append(node)
    if len(roots) != 1:
        raise RuntimeError(
            "The temporary FBX should contain one top-level hair group; found {}."
            .format(len(roots))
        )
    return roots[0]


def _replace_hair_geometry(fbx_path, part_name):
    previous = _find_transform_by_leaf(part_name, "hair geometry to replace")
    if not _mesh_shapes(previous):
        raise ValueError(
            "The existing hair part '{}' does not contain mesh geometry.".format(
                part_name
            )
        )
    cmds.delete(previous)

    namespace = "__sf6HairImport"
    suffix = 1
    while cmds.namespace(exists=namespace):
        namespace = "__sf6HairImport{}".format(suffix)
        suffix += 1
    imported_nodes = cmds.file(
        fbx_path,
        i=True,
        type="FBX",
        ignoreVersion=True,
        namespace=namespace,
        mergeNamespacesOnClash=False,
        returnNewNodes=True,
    )
    imported_root = _new_imported_hair_root(imported_nodes)
    renamed_root = cmds.rename(imported_root, part_name)
    if not _mesh_shapes(renamed_root):
        raise RuntimeError("The imported FBX contains no hair-card meshes.")


def _save_updated_rig(output_path):
    cmds.file(rename=output_path)
    cmds.file(save=True, force=True, type="mayaAscii", options="v=0;")
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("Maya did not save the updated rig to '{}'.".format(output_path))


def _save_scene_copy(path):
    cmds.file(
        path,
        exportAll=True,
        force=True,
        type="mayaAscii",
        options="v=0;",
    )
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError("Could not create a temporary copy of the current scene.")


def _restore_scene(path, original_scene, was_modified, selection):
    cmds.file(path, open=True, force=True, prompt=False)
    cmds.file(rename=original_scene or "untitled")
    if was_modified:
        dirty_marker = cmds.createNode("network")
        cmds.delete(dirty_marker)
    existing_selection = [
        node for node in selection if cmds.objExists(node)
    ]
    if existing_selection:
        cmds.select(existing_selection, replace=True)
    else:
        cmds.select(clear=True)


def run_haircards_workflow(
    export_group,
    rig_path,
    part_name,
    joint_path,
    normals_group,
    export_haircards,
    bind_to_joint,
    transfer_normals,
    start_stage,
    complete_stage,
    is_cancel_requested,
    log_fn,
):
    """Transfer normals, export the hair FBX, update a numbered rig copy, and bind it."""
    if not (export_haircards or bind_to_joint or transfer_normals):
        return None

    export_root = None
    part_name = (part_name or "").strip()
    if export_haircards or bind_to_joint:
        rig_path = _required_rig_file(rig_path)
        if not part_name:
            raise ValueError("Enter the Hair Part Name first.")
    if export_haircards:
        export_root = _resolve_top_level_group(export_group, "Hair Export Group")
        if not _mesh_shapes(export_root):
            raise ValueError("The Hair Export Group must contain hair-card meshes.")
    if transfer_normals:
        normals_root = _resolve_top_level_group(
            normals_group,
            "Unified Normals Group",
        )
        if not _mesh_shapes(normals_root):
            raise ValueError("The Unified Normals Group must contain a mesh sphere.")
        if export_root is None:
            export_root = _resolve_top_level_group(
                export_group,
                "Hair Export Group",
            )
        if not _mesh_shapes(export_root):
            raise ValueError("The Hair Export Group must contain hair-card meshes.")
    if bind_to_joint and not joint_path:
        raise ValueError("Choose a skeleton joint first.")

    output_path = _incremented_rig_path(rig_path) if rig_path else None
    selected_nodes = cmds.ls(selection=True, long=True) or []
    if transfer_normals:
        start_stage(
            "sf6_geometry_normals",
            NORMALS_ESTIMATE_SECONDS,
            "Baseline timing (~{}s)".format(NORMALS_ESTIMATE_SECONDS),
            "Transferring the sphere's vertex normals to the hair cards in World space",
        )
        _transfer_normals(normals_group, export_group)
        complete_stage("sf6_geometry_normals")
        log_fn("[SF6 Geometry] Transferred unified normals in World space.")

    if is_cancel_requested():
        raise SF6HairCardsCancelled()

    if not (export_haircards or bind_to_joint):
        return None

    original_scene = cmds.file(query=True, sceneName=True)
    was_modified = cmds.file(query=True, modified=True)
    with tempfile.TemporaryDirectory(prefix="sf6_haircards_") as temp_dir:
        backup_scene = os.path.join(temp_dir, "source_scene.ma")
        _save_scene_copy(backup_scene)

        try:
            fbx_path = None
            if export_haircards:
                fbx_path = os.path.join(temp_dir, "haircards.fbx")
                start_stage(
                    "sf6_geometry_hair_export",
                    FBX_EXPORT_ESTIMATE_SECONDS,
                    "Baseline timing (~{}s)".format(FBX_EXPORT_ESTIMATE_SECONDS),
                    "Exporting the selected hair-card group to a temporary FBX",
                )
                cmds.select(export_root, replace=True)
                cmds.file(
                    fbx_path,
                    force=True,
                    options="v=0;",
                    type="FBX export",
                    exportSelected=True,
                    preserveReferences=True,
                )
                if not os.path.isfile(fbx_path) or os.path.getsize(fbx_path) == 0:
                    raise RuntimeError("Maya did not create the temporary hair FBX.")
                complete_stage("sf6_geometry_hair_export")
                log_fn("[SF6 Geometry] Exported temporary FBX: {}".format(fbx_path))

            if is_cancel_requested():
                raise SF6HairCardsCancelled()

            start_stage(
                "sf6_geometry_hair_import",
                RIG_UPDATE_ESTIMATE_SECONDS,
                "Baseline timing (~{}s)".format(RIG_UPDATE_ESTIMATE_SECONDS),
                "Opening the rig, replacing the selected hair part, and saving a numbered copy",
            )
            cmds.file(rig_path, open=True, force=True, prompt=False)
            if export_haircards:
                _replace_hair_geometry(fbx_path, part_name)
                os.remove(fbx_path)
                log_fn("[SF6 Geometry] Removed the temporary FBX after import.")

            hair_root = _find_transform_by_leaf(part_name, "hair geometry")
            if bind_to_joint:
                if is_cancel_requested():
                    raise SF6HairCardsCancelled()
                start_stage(
                    "sf6_geometry_hair_bind",
                    BIND_ESTIMATE_SECONDS,
                    "Baseline timing (~{}s)".format(BIND_ESTIMATE_SECONDS),
                    "Binding every hair-card vertex at 100% to the selected skeleton joint",
                )
                joint = _resolve_joint(joint_path)
                _bind_to_joint(hair_root, joint)
                log_fn(
                    "[SF6 Geometry] Bound '{}' 100% to '{}'.".format(
                        part_name,
                        joint_path,
                    )
                )
                _assign_matching_material(part_name, hair_root)
                complete_stage("sf6_geometry_hair_bind")
            else:
                _assign_matching_material(part_name, hair_root)

            if is_cancel_requested():
                raise SF6HairCardsCancelled()
            _save_updated_rig(output_path)
            complete_stage("sf6_geometry_hair_import")
            log_fn("[SF6 Geometry] Saved updated rig: {}".format(output_path))
            return output_path
        finally:
            try:
                _restore_scene(
                    backup_scene,
                    original_scene,
                    was_modified,
                    selected_nodes,
                )
            except Exception as error:
                raise RuntimeError(
                    "Failed to restore the original Maya scene from '{}': {}"
                    .format(backup_scene, error)
                ) from error
