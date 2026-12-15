"""Arnold color-variation render setup and execution."""

import os
import re
import shutil
import subprocess
import tempfile
from contextlib import ExitStack

import maya.cmds as cmds

from characters.xgen_template.constants import (
    COLOR_VARIATION_AOV,
    COLOR_VARIATION_CAMERA,
    COLOR_VARIATION_DISPLAY_LAYER,
    COLOR_VARIATION_HIDDEN_PLANE,
    COLOR_VARIATION_MATERIAL,
    GEO_GROUP_NAME,
    OPACITY_AOV,
    OPACITY_MATERIAL,
)


def apply_arnold_render_settings(resolution):
    resolution = int(resolution)
    if resolution < 1:
        raise ValueError("Select a valid Arnold render size.")
    _ensure_arnold_options()
    cmds.setAttr(
        "defaultRenderGlobals.currentRenderer", "arnold", type="string"
    )
    cmds.setAttr("defaultResolution.width", resolution)
    cmds.setAttr("defaultResolution.height", resolution)
    cmds.setAttr("defaultArnoldRenderOptions.AASamples", 6)
    return resolution, 6


def _ensure_arnold_options():
    if not cmds.pluginInfo("mtoa", query=True, loaded=True):
        cmds.loadPlugin("mtoa", quiet=True)

    import mtoa.core

    mtoa.core.createOptions()
    if not cmds.objExists("defaultArnoldRenderOptions.AASamples"):
        raise RuntimeError("Arnold did not create its render-options node.")


def validate_color_variation_setup():
    _ensure_arnold_options()
    _resolve_display_layer()
    camera = _resolve_camera()
    material = _resolve_material()
    _resolve_material_shading_group(material)
    _resolve_color_variation_aov()
    high_group = _resolve_transform(GEO_GROUP_NAME)
    _resolve_descendant_transform(high_group, COLOR_VARIATION_HIDDEN_PLANE)
    return camera, material


def validate_opacity_setup():
    """Check the opacity shader, its AOV writer, and render scene nodes."""
    _ensure_arnold_options()
    camera = _resolve_camera()
    material = _resolve_material_by_name(OPACITY_MATERIAL)
    _resolve_material_shading_group(material)
    high_group = _resolve_transform(GEO_GROUP_NAME)
    _resolve_descendant_transform(high_group, COLOR_VARIATION_HIDDEN_PLANE)

    opacity_writers = []
    for node in (
        cmds.listConnections(
            material + ".baseColor",
            source=True,
            destination=False,
        )
        or []
    ):
        if (
            cmds.nodeType(node) == "aiWriteColor"
            and cmds.attributeQuery("aovName", node=node, exists=True)
            and cmds.getAttr(node + ".aovName") == OPACITY_AOV
        ):
            opacity_writers.append(node)
    if not opacity_writers:
        raise RuntimeError(
            "No aiWriteColor shader is configured for the '{}' AOV.".format(
                OPACITY_AOV
            )
        )
    return camera, material


def render_color_variation(output_path, resolution, source_meshes):
    resolution, _ = apply_arnold_render_settings(resolution)
    if not source_meshes:
        raise RuntimeError("No source meshes are available for the Arnold render.")
    if os.path.splitext(output_path)[1].lower() != ".exr":
        raise ValueError("The color-variation render output must be an EXR file.")
    if not os.path.isdir(os.path.dirname(output_path)):
        raise RuntimeError(
            "The color-variation output folder does not exist: {}".format(
                os.path.dirname(output_path)
            )
        )

    display_layer = _resolve_display_layer()
    camera = _resolve_camera()
    material = _resolve_material()
    shading_group = _resolve_material_shading_group(material)
    aov = _resolve_color_variation_aov()
    high_group = _resolve_transform(GEO_GROUP_NAME)
    hidden_plane = _resolve_descendant_transform(
        high_group, COLOR_VARIATION_HIDDEN_PLANE
    )
    xgen_descriptions = cmds.ls(type="xgmDescription", long=True) or []
    camera_shapes = cmds.ls(type="camera", long=True) or []

    with tempfile.TemporaryDirectory(prefix="vfs_arnold_") as temporary_directory:
        temporary_stem = os.path.join(temporary_directory, "color_variation")
        temporary_output_path = temporary_stem + ".exr"
        extracted_output_path = os.path.join(
            temporary_directory,
            "color_variation_aov.exr",
        )

        with ExitStack() as cleanup:
            resolution, _ = apply_arnold_render_settings(resolution)

            cmds.setAttr(display_layer + ".visibility", True)
            _set_temporary_visibility(cleanup, high_group, True)
            for description in xgen_descriptions:
                _set_temporary_visibility(cleanup, description, False)

            cmds.sets(source_meshes, edit=True, forceElement=shading_group)
            cmds.setAttr(hidden_plane + ".visibility", False)

            for camera_shape in camera_shapes:
                renderable = bool(cmds.getAttr(camera_shape + ".renderable"))
                cleanup.callback(
                    cmds.setAttr,
                    camera_shape + ".renderable",
                    renderable,
                )
                cmds.setAttr(
                    camera_shape + ".renderable",
                    camera_shape == camera,
                )

            _enable_custom_aov(aov)

            prefix_attribute = "defaultRenderGlobals.imageFilePrefix"
            driver_attribute = "defaultArnoldDriver.aiTranslator"
            _set_temporary_string(
                cleanup,
                prefix_attribute,
                temporary_stem,
            )
            _set_temporary_string(cleanup, driver_attribute, "exr")
            # Match Save Image Options with Apply Color Management disabled.
            _set_temporary_int(
                cleanup,
                "defaultArnoldDriver.colorManagement",
                0,
            )
            _set_temporary_bool(
                cleanup,
                "defaultArnoldDriver.mergeAOVs",
                True,
            )
            _update_arnold_render_view(resolution, camera, COLOR_VARIATION_AOV)

            cursor_was_visible = cmds.waitCursor(query=True, state=True)
            cleanup.callback(cmds.waitCursor, state=cursor_was_visible)
            cmds.waitCursor(state=True)
            cmds.arnoldRender(
                width=resolution,
                height=resolution,
                camera=camera,
                saveToRenderView="0",
            )

        if (
            not os.path.isfile(temporary_output_path)
            or os.path.getsize(temporary_output_path) == 0
        ):
            raise RuntimeError(
                "Arnold did not create the color-variation render for '{}'.".format(
                    output_path
                )
            )

        _extract_rgb_aov(
            temporary_output_path,
            extracted_output_path,
            COLOR_VARIATION_AOV,
        )

        try:
            # Move outside Maya's token parser; user paths may contain brackets.
            shutil.move(extracted_output_path, output_path)
        except OSError as error:
            raise RuntimeError(
                "Could not move the Arnold render to '{}': {}".format(
                    output_path,
                    error,
                )
            ) from error

    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(
            "Arnold did not create the color-variation render at '{}'.".format(
                output_path
            )
        )
    return output_path


def render_opacity_map(output_path, resolution):
    """Render opacity at the selected output size and save an RGBA EXR."""
    resolution, _ = apply_arnold_render_settings(resolution)
    if os.path.splitext(output_path)[1].lower() != ".exr":
        raise ValueError("The opacity-map render output must be an EXR file.")
    if not os.path.isdir(os.path.dirname(output_path)):
        raise RuntimeError(
            "The opacity-map output folder does not exist: {}".format(
                os.path.dirname(output_path)
            )
        )

    display_layer = _resolve_display_layer()
    camera = _resolve_camera()
    material = _resolve_material_by_name(OPACITY_MATERIAL)
    shading_group = _resolve_material_shading_group(material)
    aov = _resolve_or_create_opacity_aov()
    high_group = _resolve_transform(GEO_GROUP_NAME)
    hidden_plane = _resolve_descendant_transform(
        high_group, COLOR_VARIATION_HIDDEN_PLANE
    )
    xgen_descriptions = cmds.ls(type="xgmDescription", long=True) or []
    xgen_collections = _resolve_xgen_collections(xgen_descriptions)
    camera_shapes = cmds.ls(type="camera", long=True) or []
    if not xgen_collections:
        raise RuntimeError("No XGen collections with descriptions were found.")

    with tempfile.TemporaryDirectory(
        prefix="vfs_arnold_opacity_"
    ) as temporary_directory:
        temporary_stem = os.path.join(temporary_directory, "opacity_map")
        temporary_output_path = temporary_stem + ".exr"
        extracted_output_path = os.path.join(
            temporary_directory,
            "opacity_map_aov.exr",
        )

        with ExitStack() as cleanup:
            _set_temporary_visibility(cleanup, display_layer, False)
            _set_temporary_visibility(cleanup, high_group, True)
            for description in xgen_descriptions:
                _set_temporary_visibility(cleanup, description, True)
            for collection in xgen_collections:
                _set_temporary_visibility(cleanup, collection, True)
                _assign_material_temporarily(
                    cleanup,
                    collection,
                    shading_group,
                )

            cmds.setAttr(hidden_plane + ".visibility", False)

            for camera_shape in camera_shapes:
                renderable = bool(cmds.getAttr(camera_shape + ".renderable"))
                cleanup.callback(
                    cmds.setAttr,
                    camera_shape + ".renderable",
                    renderable,
                )
                cmds.setAttr(
                    camera_shape + ".renderable",
                    camera_shape == camera,
                )

            _enable_custom_aov(aov)
            _set_temporary_string(
                cleanup,
                "defaultRenderGlobals.imageFilePrefix",
                temporary_stem,
            )
            _set_temporary_string(
                cleanup,
                "defaultArnoldDriver.aiTranslator",
                "exr",
            )
            # Match the cheatsheet's Save Image Options setting.
            _set_temporary_int(
                cleanup,
                "defaultArnoldDriver.colorManagement",
                0,
            )
            _set_temporary_bool(
                cleanup,
                "defaultArnoldDriver.mergeAOVs",
                True,
            )
            _update_arnold_render_view(resolution, camera, OPACITY_AOV)

            cursor_was_visible = cmds.waitCursor(query=True, state=True)
            cleanup.callback(cmds.waitCursor, state=cursor_was_visible)
            cmds.waitCursor(state=True)
            cmds.arnoldRender(
                width=resolution,
                height=resolution,
                camera=camera,
                saveToRenderView="0",
            )

        if (
            not os.path.isfile(temporary_output_path)
            or os.path.getsize(temporary_output_path) == 0
        ):
            raise RuntimeError(
                "Arnold did not create the opacity-map render for '{}'.".format(
                    output_path
                )
            )

        _extract_rgb_aov(
            temporary_output_path,
            extracted_output_path,
            OPACITY_AOV,
            alpha_channel="A",
        )
        try:
            # Move outside Maya's token parser; user paths may contain brackets.
            shutil.move(extracted_output_path, output_path)
        except OSError as error:
            raise RuntimeError(
                "Could not move the opacity render to '{}': {}".format(
                    output_path,
                    error,
                )
            ) from error

    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(
            "Arnold did not create the opacity-map render at '{}'.".format(
                output_path
            )
        )
    return output_path


def _find_oiiotool(purpose):
    plugin_path = cmds.pluginInfo("mtoa", query=True, path=True)
    plugin_directory = os.path.dirname(os.path.dirname(plugin_path))
    oiiotool = os.path.join(plugin_directory, "bin", "oiiotool.exe")
    if not os.path.isfile(oiiotool):
        oiiotool = shutil.which("oiiotool")
    if not oiiotool:
        raise RuntimeError(
            "Could not find Arnold's oiiotool.exe to {}.".format(purpose)
        )
    return oiiotool


def write_exr_preview(exr_path, png_path):
    """Save an EXR's RGBA as an 8-bit PNG, because Qt cannot display EXR files.

    "UnassociatedAlpha" stops oiiotool from dividing the RGB values by alpha.
    """
    result = subprocess.run(
        [
            _find_oiiotool("preview an EXR"),
            exr_path,
            "--ch",
            "R,G,B,A",
            "--attrib",
            "oiio:UnassociatedAlpha",
            "1",
            "-d",
            "uint8",
            "-o",
            png_path,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode or not os.path.isfile(png_path):
        raise RuntimeError(
            "Could not create a preview of '{}': {}".format(
                exr_path, result.stdout.strip()
            )
        )


def _extract_rgb_aov(source_path, output_path, aov_name, alpha_channel=None):
    oiiotool = _find_oiiotool("extract the '{}' AOV".format(aov_name))
    source_channels = _read_exr_channels(oiiotool, source_path)
    required_channels = {
        "{}.R".format(aov_name),
        "{}.G".format(aov_name),
        "{}.B".format(aov_name),
    }
    missing_channels = sorted(required_channels.difference(source_channels))
    if alpha_channel and alpha_channel not in source_channels:
        alpha_candidates = [
            channel
            for channel in source_channels
            if channel.endswith(".A")
            and not channel.startswith(aov_name + ".")
        ]
        if alpha_channel == "A" and alpha_candidates:
            alpha_channel = alpha_candidates[0]
        else:
            missing_channels.append(alpha_channel)
            missing_channels.sort()
    if missing_channels:
        raise RuntimeError(
            "Arnold's EXR is missing the expected '{}' channels "
            "{}; found: {}.".format(
                aov_name,
                ", ".join(missing_channels),
                ", ".join(source_channels),
            )
        )

    aov_channels = ",".join(
        "{}.{}".format(aov_name, channel)
        for channel in ("R", "G", "B")
    )
    if alpha_channel:
        command = [
            oiiotool,
            source_path,
            "--ch",
            aov_channels + "," + alpha_channel,
            "--chnames",
            "R,G,B,A",
            "-o",
            output_path,
        ]
    else:
        command = [
            oiiotool,
            source_path,
            "--ch",
            aov_channels,
            "--create",
            "{TOP.width}x{TOP.height}",
            "1",
            "--addc",
            "1",
            "--chappend",
            "--chnames",
            "R,G,B,A",
            "-o",
            output_path,
        ]
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )
    if result.returncode:
        raise RuntimeError(
            "Could not extract Arnold AOV '{}': {}".format(
                aov_name,
                result.stdout.strip(),
            )
        )
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(
            "Arnold AOV '{}' extraction did not create an EXR.".format(
                aov_name
            )
        )
    output_channels = _read_exr_channels(oiiotool, output_path)
    if output_channels != ["R", "G", "B", "A"]:
        raise RuntimeError(
            "Extracted color-variation EXR has unexpected channels: {}.".format(
                ", ".join(output_channels)
            )
        )


def _read_exr_channels(oiiotool, path):
    result = subprocess.run(
        [oiiotool, "--info", "-v", path],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
    )
    if result.returncode:
        raise RuntimeError(
            "Could not inspect Arnold EXR '{}': {}".format(
                path,
                result.stdout.strip(),
            )
        )
    for line in result.stdout.splitlines():
        if "channel list:" in line:
            return [
                channel.strip()
                for channel in line.split("channel list:", 1)[1].split(",")
            ]
    raise RuntimeError(
        "Could not read the channel list from Arnold EXR '{}'.".format(path)
    )


def _set_temporary_string(cleanup, attribute, value):
    previous_value = cmds.getAttr(attribute)
    cleanup.callback(
        cmds.setAttr,
        attribute,
        "" if previous_value is None else previous_value,
        type="string",
    )
    cmds.setAttr(attribute, value, type="string")


def _set_temporary_visibility(cleanup, node, visible):
    attribute = node + ".visibility"
    previous_value = bool(cmds.getAttr(attribute))
    cleanup.callback(cmds.setAttr, attribute, previous_value)
    cmds.setAttr(attribute, visible)


def _assign_material_temporarily(cleanup, collection, shading_group):
    previous_shading_groups = [
        node
        for node in (cmds.listSets(object=collection, type=1) or [])
        if cmds.nodeType(node) == "shadingEngine"
        and node != shading_group
    ]
    cleanup.callback(
        _restore_collection_material,
        collection,
        shading_group,
        previous_shading_groups,
    )
    cmds.sets(collection, edit=True, forceElement=shading_group)


def _restore_collection_material(collection, temporary_shading_group, previous):
    try:
        cmds.sets(
            collection,
            edit=True,
            remove=temporary_shading_group,
        )
    except RuntimeError:
        pass
    for shading_group in previous:
        if cmds.objExists(shading_group):
            cmds.sets(collection, edit=True, addElement=shading_group)


def _resolve_xgen_collections(descriptions):
    collections = []
    for description in descriptions:
        description_transforms = cmds.listRelatives(
            description,
            parent=True,
            fullPath=True,
        ) or []
        if not description_transforms:
            continue
        collection_transforms = cmds.listRelatives(
            description_transforms[0],
            parent=True,
            fullPath=True,
        ) or []
        if collection_transforms and collection_transforms[0] not in collections:
            collections.append(collection_transforms[0])
    return collections


def _set_temporary_bool(cleanup, attribute, value):
    previous_value = bool(cmds.getAttr(attribute))
    cleanup.callback(cmds.setAttr, attribute, previous_value)
    cmds.setAttr(attribute, value)


def _set_temporary_int(cleanup, attribute, value):
    previous_value = int(cmds.getAttr(attribute))
    cleanup.callback(cmds.setAttr, attribute, previous_value)
    cmds.setAttr(attribute, value)


def _enable_custom_aov(aov):
    enabled_attribute = aov.node + ".enabled"
    if not cmds.getAttr(enabled_attribute):
        cmds.setAttr(enabled_attribute, True)

    aov_mode_attribute = "defaultArnoldRenderOptions.aovMode"
    if not cmds.objExists(aov_mode_attribute):
        raise RuntimeError("Arnold AOV output mode is unavailable.")
    if not cmds.getAttr(aov_mode_attribute):
        cmds.setAttr(aov_mode_attribute, True)


def _update_arnold_render_view(resolution, camera, aov_name):
    cmds.arnoldRenderView(mode="open", w=resolution, h=resolution)
    cmds.arnoldRenderView(updateCameraList=True)
    cmds.arnoldRenderView(option=("Add Camera", camera))
    cmds.arnoldRenderView(option=("Camera", camera))
    cmds.arnoldRenderView(option=("AOV", aov_name))
    cmds.arnoldRenderView(option=("Update Full Scene", "1"))


def _resolve_display_layer():
    matches = [
        layer
        for layer in (cmds.ls(type="displayLayer") or [])
        if _leaf_name(layer) == COLOR_VARIATION_DISPLAY_LAYER
    ]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one Maya display layer named '{}'; found {}.".format(
                COLOR_VARIATION_DISPLAY_LAYER,
                len(matches),
            )
        )
    return matches[0]


def _resolve_color_variation_aov():
    import mtoa.aovs

    aovs = [
        aov
        for aov in mtoa.aovs.AOVInterface().getAOVs()
        if aov.name == COLOR_VARIATION_AOV
    ]
    global_matches = [aov for aov in aovs if not aov.layerName]
    matches = global_matches or aovs
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one Arnold AOV named '{}'; found {}.".format(
                COLOR_VARIATION_AOV,
                len(matches),
            )
        )
    return matches[0]


def _resolve_or_create_opacity_aov():
    import mtoa.aovs

    interface = mtoa.aovs.AOVInterface()
    global_matches = [
        aov
        for aov in interface.getAOVs()
        if aov.name == OPACITY_AOV and not aov.layerName
    ]
    if len(global_matches) > 1:
        raise RuntimeError(
            "Expected one Arnold AOV named '{}'; found {}.".format(
                OPACITY_AOV,
                len(global_matches),
            )
        )
    if global_matches:
        aov = global_matches[0]
    else:
        aov = interface.addAOV(OPACITY_AOV, aovType="rgb")
        if cmds.objExists(aov.node + ".globalAov"):
            cmds.setAttr(aov.node + ".globalAov", True)

    expected_type = dict(mtoa.aovs.TYPES)["rgb"]
    # An AOV may already exist with a different output type, and some Maya/MtoA
    # builds keep the default type when adding an AOV through AOVInterface.
    # Explicitly set the node's enum so the shader writer and EXR extraction
    # both receive the required RGB channels.
    cmds.setAttr(aov.node + ".type", expected_type)
    if cmds.getAttr(aov.node + ".type") != expected_type:
        raise RuntimeError(
            "The '{}' Arnold AOV must use RGB output.".format(OPACITY_AOV)
        )
    return aov


def _resolve_camera():
    matches = []
    for shape in cmds.ls(type="camera", long=True) or []:
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        shape_name = _leaf_name(shape)
        parent_name = _leaf_name(parents[0]) if parents else ""
        if (
            _is_named_node(shape_name, COLOR_VARIATION_CAMERA)
            or _is_named_node(
                shape_name,
                COLOR_VARIATION_CAMERA + "Shape",
            )
            or _is_named_node(parent_name, COLOR_VARIATION_CAMERA)
        ):
            matches.append(shape)
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one camera named '{}'; found {}.".format(
                COLOR_VARIATION_CAMERA,
                len(matches),
            )
        )
    return matches[0]


def _resolve_transform(name):
    matches = cmds.ls(name, type="transform", long=True) or []
    matches = [node for node in matches if _leaf_name(node) == name]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one transform named '{}'; found {}.".format(
                name,
                len(matches),
            )
        )
    return matches[0]


def _resolve_descendant_transform(parent, name):
    descendants = (
        cmds.listRelatives(
            parent,
            allDescendents=True,
            type="transform",
            fullPath=True,
        )
        or []
    )
    matches = [node for node in descendants if _leaf_name(node) == name]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one '{}' transform under '{}'; found {}.".format(
                name,
                parent,
                len(matches),
            )
        )
    return matches[0]


def _resolve_material():
    return _resolve_material_by_name(COLOR_VARIATION_MATERIAL)


def _resolve_material_by_name(material_name):
    materials = [
        material
        for material in cmds.ls(materials=True) or []
    ]
    matches = [
        material
        for material in materials
        if _leaf_name(material) == material_name
    ]
    if not matches:
        matches = [
            material
            for material in materials
            if _is_numbered_name(_leaf_name(material), material_name)
        ]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one material named '{}'; found {}.".format(
                material_name,
                len(matches),
            )
        )
    return matches[0]


def _resolve_material_shading_group(material):
    shading_groups = sorted(
        set(
            cmds.listConnections(
                material,
                source=False,
                destination=True,
                type="shadingEngine",
            )
            or []
        )
    )
    if len(shading_groups) != 1:
        raise RuntimeError(
            "Material '{}' must connect to exactly one shading group; found {}."
            .format(material, len(shading_groups))
        )
    return shading_groups[0]


def _leaf_name(node):
    return node.rsplit("|", 1)[-1].split(":")[-1]


def _is_named_node(candidate, name):
    return candidate == name or _is_numbered_name(candidate, name)


def _is_numbered_name(candidate, name):
    return re.fullmatch(re.escape(name) + r"\d+", candidate) is not None
