"""The dockable X-Gen Template Tool panel: building it and the callbacks behind its buttons."""

import json
import os
import re
import time

import maya.cmds as cmds

from characters.xgen_template.apply import apply_template, clean_start
from characters.xgen_template.arnold_render import (
    apply_arnold_render_settings,
    render_color_variation,
    render_opacity_map,
    validate_color_variation_setup,
    validate_opacity_setup,
)
from characters.xgen_template.constants import (
    APPLY_ROW_COLOR,
    COLOR_VARIATION_OUTPUT_FILENAME,
    OPACITY_OUTPUT_FILENAME,
    BUTTON_CLEAN_START,
    BUTTON_LOAD_TEMPLATE,
    BUTTON_RENDER_FOLDER,
    BUTTON_RENDER_LOCATION,
    BUTTON_RENDER_TEXTURES,
    BUTTON_SAVE_ALL_TEMPLATES,
    BUTTON_SAVE_TEMPLATE,
    CLEAN_START_BODY_BACKGROUND,
    CLEAN_START_HEADER_BACKGROUND,
    FIELD_COLOR,
    FIELD_HEIGHT,
    FIELD_ROW_HEIGHT,
    FOOTER_AUTHOR,
    FOOTER_HELP,
    FOOTER_ROW_HEIGHT,
    FOOTER_SIDE_PADDING,
    FOOTER_TEXT_HEIGHT,
    FOOTER_TOOLTIPS_TOGGLE,
    FOOTER_VERSION,
    GEO_GROUP_NAME,
    LEGACY_WINDOW_NAME,
    MENU_FROM_PREFIX,
    MENU_GENERATION_GROUP,
    MENU_GEO_GROUP,
    MENU_GUIDE_GROUP,
    MENU_MATERIAL,
    MENU_RENDER_SIZE,
    MENU_SAMPLING_QUALITY,
    MENU_TEMPLATE,
    MENU_TO_PREFIX,
    NORMAL_BAKE_OUTPUT_FILENAME,
    NORMAL_BAKE_RESOLUTION_OPTIONS,
    NORMAL_BAKE_SAMPLING_OPTIONS,
    NORMAL_BAKE_SEARCH_OFFSET_PERCENT,
    NORMAL_BAKE_TARGET_GROUP_NAME,
    NORMAL_BAKE_TARGET_NAMES,
    NORMAL_BAKE_UV_SET,
    OPTION_VAR_RENDER_ESTIMATE_HISTORY,
    OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY,
    OPTION_VAR_RENDER_FOLDER,
    OPTION_VAR_SAVE_TEMPLATE_DISPLAY,
    OPTION_VAR_SAVE_TEMPLATE_PATH,
    OPTION_VAR_TOOLTIPS_ENABLED,
    RENDER_FOLDER_PLACEHOLDER,
    ROW_NUMBER_WIDTH,
    SCROLL_LAYOUT_NAME,
    SELECT_GROUP_LABEL,
    SELECTED_TEMPLATE_LABEL,
    SECTION_HEADER_HEIGHT,
    STEP_1,
    STEP_2,
    STEP_3,
    STEP_4,
    STEP_5,
    STEP_6,
    STEP_7,
    STEP_8,
    STEP_9,
    STEP_NUMBER_COLOR,
    WINDOW_CONTENT_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_TITLE,
    WINDOW_WIDTH,
    WORKSPACE_CONTROL_NAME,
)
from characters.xgen_template.dialogs import (
    confirm_render_textures_run,
    confirm_save_all_overwrites,
    confirm_save_new_templates,
    show_completion_message,
    show_empty_template_folder,
    show_message,
)
from characters.xgen_template.menus import (
    persist_from_prefix_selection,
    persist_generation_group_selection,
    persist_geo_group_selection,
    persist_guide_group_selection,
    persist_material_selection,
    persist_render_size_selection,
    persist_sampling_quality_selection,
    persist_save_template_selection,
    persist_to_prefix_selection,
    refresh_from_prefix_menu,
    refresh_generation_group_menu,
    refresh_geo_group_menu,
    refresh_guide_group_menu,
    refresh_material_menu,
    refresh_prefix_menus,
    refresh_render_size_menu,
    refresh_sampling_quality_menu,
    refresh_save_template_menu,
    refresh_scene_dropdowns,
    refresh_to_prefix_menu,
    resolve_template_menu_path,
)
from characters.xgen_template.paths import (
    condensed_folder_path,
    project_root,
    resolve_template_path,
    template_json_files,
    templates_folder,
)
from characters.xgen_template.prefs import (
    read_option_var_bool,
    read_option_var_string,
    write_option_var_bool,
    write_option_var_string,
)
from characters.xgen_template.render_monitor import (
    ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT,
    RenderProgressMonitor,
    append_estimate_sample,
    arnold_render_work_units,
    estimate_duration_seconds,
    normal_map_work_units,
)
from characters.xgen_template.style import (
    apply_tooltips_enabled,
    install_dropdown_hover_effects,
    install_fast_tooltips,
    install_step_hover_effects,
    set_dropdown_placeholder_color,
    set_footer_text_color,
    style_render_folder_controls,
    set_workspace_control_fixed_width,
    style_action_button,
)
from characters.xgen_template.template_io import (
    choose_template_save_path,
    description_template_path,
    save_template,
)


def _save_template_from_window(*_):
    try:
        path = choose_template_save_path()
        if not path:
            return

        resolved_path = resolve_template_path(path)
        overwriting = os.path.isfile(resolved_path)
        output_path = save_template(path, allow_overwrite=True, confirm_overwrite=False)
        if output_path:
            saved_display = os.path.basename(output_path)
            write_option_var_string(OPTION_VAR_SAVE_TEMPLATE_DISPLAY, saved_display)
            write_option_var_string(OPTION_VAR_SAVE_TEMPLATE_PATH, output_path)
            refresh_save_template_menu()
            cmds.optionMenu(MENU_TEMPLATE, edit=True, value=saved_display)
            set_dropdown_placeholder_color(MENU_TEMPLATE, SELECTED_TEMPLATE_LABEL)
            action = "Overwrote" if overwriting else "Saved"
            show_completion_message("{} Template: {}.".format(action, saved_display))
    except Exception as error:
        cmds.warning("[X-Gen Template Tool] Save Template failed: {}".format(error))
        show_message("Save Template Error", str(error), icon="critical")


def _save_all_templates_from_window(*_):
    try:
        import xgenm as xg
        import xgenm.xgGlobal as xgg
        from .template_io import current_palette

        palette = current_palette()
        descriptions = sorted(xg.descriptions(palette) or [])
        if not descriptions:
            raise RuntimeError(
                "No XGen descriptions found in collection '{}'.".format(palette)
            )

        output_paths = [
            description_template_path(description) for description in descriptions
        ]
        normalized_paths = [os.path.normcase(path) for path in output_paths]
        if len(normalized_paths) != len(set(normalized_paths)):
            raise RuntimeError(
                "Multiple XGen descriptions resolve to the same template filename."
            )

        directory_paths = [path for path in output_paths if os.path.isdir(path)]
        if directory_paths:
            raise ValueError(
                "A template output path is a folder: {}".format(
                    os.path.basename(directory_paths[0])
                )
            )

        existing_paths = [path for path in output_paths if os.path.isfile(path)]
        new_count = len(output_paths) - len(existing_paths)
        if existing_paths:
            if not confirm_save_all_overwrites(
                [os.path.basename(path) for path in existing_paths],
                new_count=new_count,
            ):
                return
        elif not confirm_save_new_templates(
            os.path.dirname(output_paths[0]), descriptions
        ):
            return

        editor = xgg.DescriptionEditor
        saved_paths = []
        for description, output_path in zip(descriptions, output_paths):
            editor.setCurrentDescription(description)
            saved_path = save_template(
                output_path,
                allow_overwrite=True,
                confirm_overwrite=False,
            )
            if saved_path:
                saved_paths.append(saved_path)

        refresh_save_template_menu()
        saved_count = len(saved_paths)
        noun = "Template" if saved_count == 1 else "Templates"
        show_completion_message(
            "Saved {} {} from {}.".format(saved_count, noun, palette)
        )
    except Exception as error:
        cmds.warning("[X-Gen Template Tool] Save All Templates failed: {}".format(error))
        show_message("Save All Templates Error", str(error), icon="critical")


def _resolve_apply_template_path():
    return resolve_template_menu_path(
        MENU_TEMPLATE,
        OPTION_VAR_SAVE_TEMPLATE_DISPLAY,
        OPTION_VAR_SAVE_TEMPLATE_PATH,
    )


def _apply_from_window(*_):
    try:
        path = _resolve_apply_template_path()
        if not path and not template_json_files():
            show_empty_template_folder(templates_folder())
            return

        generation_group = cmds.optionMenu(
            MENU_GENERATION_GROUP, query=True, value=True
        )
        guide_group = cmds.optionMenu(MENU_GUIDE_GROUP, query=True, value=True)
        from_prefix = cmds.optionMenu(MENU_FROM_PREFIX, query=True, value=True)
        to_prefix = cmds.optionMenu(MENU_TO_PREFIX, query=True, value=True)
        material = cmds.optionMenu(MENU_MATERIAL, query=True, value=True)
        result = apply_template(
            path,
            generation_group,
            guide_group,
            from_prefix,
            to_prefix,
            material,
        )
        if result is None:
            return

        warnings = list(result["map_warnings"])
        if result["preview_warning"]:
            warnings.append("Preview failed: {}".format(result["preview_warning"]))
        completion_verb = "Replaced" if result["replaced"] else "Loaded"
        completion = "{} {} Description(s)".format(
            completion_verb, len(result["descriptions"])
        )
        show_completion_message("{}.".format(completion))
        if warnings:
            show_message(
                "X-GenTools Apply Warning",
                "\n".join(warnings),
                icon="warning",
            )
    except Exception as error:
        cmds.warning("[X-GenTools] Load Template failed: {}".format(error))
        show_message("Load Template Error", str(error), icon="critical")


def _clean_start_from_window(*_):
    try:
        deleted_descriptions = clean_start()
        if deleted_descriptions is None:
            return
        if deleted_descriptions:
            show_completion_message(
                "Deleted {} Description(s).".format(len(deleted_descriptions))
            )
        else:
            show_completion_message("No descriptions to delete.")
    except Exception as error:
        cmds.warning("[X-GenTools] Clean Start failed: {}".format(error))
        show_message("Clean Start Error", str(error), icon="critical")


def _node_leaf_name(path):
    return path.rsplit("|", 1)[-1].split(":")[-1]


def _scene_transform_named(name):
    matches = cmds.ls(name, type="transform", long=True) or []
    matches = [path for path in matches if _node_leaf_name(path) == name]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one scene group named '{}'; found {}.".format(
                name, len(matches)
            )
        )
    return matches[0]


def _mesh_shapes_under_group(group_path):
    shapes = cmds.listRelatives(
        group_path,
        allDescendents=True,
        type="mesh",
        fullPath=True,
        noIntermediate=True,
    ) or []
    return [
        shape
        for shape in shapes
        if not cmds.attributeQuery(
            "surfaceSamplingEnvelope", node=shape, exists=True
        )
    ]


def _resolve_normal_map_target():
    low_group = _scene_transform_named(NORMAL_BAKE_TARGET_GROUP_NAME)
    target_shapes = []
    target_transforms = set()
    for shape in _mesh_shapes_under_group(low_group):
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if not parents:
            continue
        leaf_name = _node_leaf_name(parents[0])
        if leaf_name in NORMAL_BAKE_TARGET_NAMES:
            target_shapes.append(shape)
            target_transforms.add(parents[0])

    if len(target_transforms) != 1 or len(target_shapes) != 1:
        raise RuntimeError(
            "Expected one target mesh named '{}' or '{}' under '{}'; found {}.".format(
                NORMAL_BAKE_TARGET_NAMES[0],
                NORMAL_BAKE_TARGET_NAMES[1],
                NORMAL_BAKE_TARGET_GROUP_NAME,
                len(target_shapes),
            )
        )

    target_shape = target_shapes[0]
    uv_sets = cmds.polyUVSet(
        target_shape, query=True, allUVSets=True
    ) or []
    if NORMAL_BAKE_UV_SET not in uv_sets:
        raise RuntimeError(
            "Target mesh '{}' must have the '{}' UV set.".format(
                NORMAL_BAKE_TARGET_NAMES[0], NORMAL_BAKE_UV_SET
            )
        )
    return next(iter(target_transforms)), target_shape


def _normal_map_search_cage(target_shape):
    connections = cmds.listConnections(
        target_shape + ".message",
        source=False,
        destination=True,
        plugs=True,
    ) or []
    cages = sorted(
        {
            connection.rsplit(".", 1)[0]
            for connection in connections
            if connection.endswith(".surfaceSamplingEnvelope")
        }
    )
    if len(cages) > 1:
        raise RuntimeError(
            "Target mesh '{}' has multiple Transfer Maps search envelopes.".format(
                target_shape
            )
        )
    return cages[0] if cages else ""


def _next_incremented_output_path(folder_path, filename, texture_label):
    stem, extension = os.path.splitext(filename)
    base_path = os.path.join(folder_path, filename)
    if os.path.exists(base_path) and not os.path.isfile(base_path):
        raise RuntimeError(
            "The {} output path is not a file: {}".format(
                texture_label,
                base_path,
            )
        )

    version_pattern = re.compile(
        r"^{}_([0-9]+){}$".format(re.escape(stem), re.escape(extension)),
        re.IGNORECASE,
    )
    existing_versions = []
    for entry in os.listdir(folder_path):
        match = version_pattern.match(entry)
        if not match:
            continue
        version_path = os.path.join(folder_path, entry)
        if not os.path.isfile(version_path):
            raise RuntimeError(
                "The {} output path is not a file: {}".format(
                    texture_label,
                    version_path,
                )
            )
        existing_versions.append(int(match.group(1)))

    if not os.path.exists(base_path) and not existing_versions:
        return os.path.normpath(base_path)

    next_version = max(existing_versions, default=0) + 1
    while True:
        versioned_filename = "{}_{}{}".format(
            stem,
            str(next_version).zfill(3),
            extension,
        )
        output_path = os.path.normpath(
            os.path.join(folder_path, versioned_filename)
        )
        if not os.path.exists(output_path):
            return output_path
        next_version += 1


def _normal_map_output_path():
    folder_path = read_option_var_string(OPTION_VAR_RENDER_FOLDER)
    if not folder_path or not os.path.isdir(folder_path):
        raise RuntimeError(
            "Select an existing render location before baking the normal map."
        )

    return _next_incremented_output_path(
        folder_path,
        NORMAL_BAKE_OUTPUT_FILENAME,
        "normal-map",
    )


def _color_variation_output_path():
    folder_path = read_option_var_string(OPTION_VAR_RENDER_FOLDER)
    if not folder_path or not os.path.isdir(folder_path):
        raise RuntimeError(
            "Select an existing render location before rendering color variation."
        )

    return _next_incremented_output_path(
        folder_path,
        COLOR_VARIATION_OUTPUT_FILENAME,
        "color-variation",
    )


def _opacity_map_output_path():
    folder_path = read_option_var_string(OPTION_VAR_RENDER_FOLDER)
    if not folder_path or not os.path.isdir(folder_path):
        raise RuntimeError(
            "Select an existing render location before rendering the opacity map."
        )

    return _next_incremented_output_path(
        folder_path,
        OPACITY_OUTPUT_FILENAME,
        "opacity-map",
    )


def _convert_to_geo():
    import maya.mel as mel
    import xgenm as xg
    from .template_io import current_palette

    target_group = cmds.optionMenu(MENU_GEO_GROUP, query=True, value=True)
    if not target_group or target_group == SELECT_GROUP_LABEL:
        raise RuntimeError("Please select a destination group for the converted geo.")
    if not cmds.objExists(target_group):
        raise RuntimeError(
            "Destination group '{}' does not exist in the scene.".format(target_group)
        )

    palette = current_palette()
    descriptions = sorted(xg.descriptions(palette) or [])
    if not descriptions:
        raise RuntimeError(
            "No XGen descriptions found in collection '{}'.".format(palette)
        )

    before = set(cmds.ls(assemblies=True, long=True) or [])
    cmd = (
        "xgmGeoRender -pb "
        "-convertSelected 0 "
        "-combineMesh 0 "
        "-useWidthRamp 1 "
        "-insertWidthSpan 1 "
        "-widthSpanNum 10 "
        "-curvature 1.0 "
        "-uvInTiles 1 "
        "-uvLayoutType 0 "
        "-uvTileSeparation 0.0 "
        "-createStripJoints 0 "
        "-createGuideJoints 0 "
        + " ".join('"{}"'.format(desc) for desc in descriptions)
    )
    mel.eval(cmd)
    after = set(cmds.ls(assemblies=True, long=True) or [])
    created_groups = sorted(after - before)
    if created_groups:
        cmds.parent(created_groups, target_group)


def _delete_converted_geo(target_group):
    """Delete prior XGen conversion groups while preserving other scene geo."""
    convert_name = re.compile(r"_Description_convert\d*$", re.IGNORECASE)
    descendants = cmds.listRelatives(
        target_group,
        allDescendents=True,
        type="transform",
        fullPath=True,
    ) or []
    converted_groups = {
        node
        for node in descendants
        if convert_name.search(_node_leaf_name(node))
    }
    top_level_groups = []
    for node in converted_groups:
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        if not parents or parents[0] not in converted_groups:
            top_level_groups.append(node)
    if top_level_groups:
        cmds.delete(top_level_groups)
    return len(top_level_groups)


def _mesh_transforms_under_group(group_path):
    transforms = set()
    for shape in _mesh_shapes_under_group(group_path):
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            transforms.add(parents[0])
    return sorted(transforms)


def _unhide_normal_map_source_plane(source_group):
    source_name = "BAKE_NM_UV_PLANE2"
    descendants = cmds.listRelatives(
        source_group,
        allDescendents=True,
        type="transform",
        fullPath=True,
    ) or []
    matches = [
        node for node in descendants if _node_leaf_name(node) == source_name
    ]
    if len(matches) != 1:
        raise RuntimeError(
            "Expected one '{}' transform under '{}'; found {}.".format(
                source_name,
                _node_leaf_name(source_group),
                len(matches),
            )
        )

    source_transform = matches[0]
    if not cmds.getAttr(source_transform + ".visibility"):
        cmds.setAttr(source_transform + ".visibility", True)
        cmds.refresh(force=True)
    return source_transform


def _normal_map_search_offset(target_shape):
    import maya.mel as mel

    mel.eval('source "performSurfaceSampling.mel"')
    radius = float(
        mel.eval(
            "surfaceSamplingBoundingRadius({})".format(json.dumps(target_shape))
        )
    )
    if radius <= 0:
        raise RuntimeError(
            "Could not determine a valid search envelope for '{}'.".format(
                target_shape
            )
        )
    return radius * NORMAL_BAKE_SEARCH_OFFSET_PERCENT / 100.0


def _selected_normal_map_settings():
    resolution_option = cmds.optionMenu(
        MENU_RENDER_SIZE, query=True, value=True
    )
    if resolution_option not in NORMAL_BAKE_RESOLUTION_OPTIONS:
        raise RuntimeError("Select a valid normal-map render size.")

    sampling_option = cmds.optionMenu(
        MENU_SAMPLING_QUALITY, query=True, value=True
    )
    sampling_levels = dict(NORMAL_BAKE_SAMPLING_OPTIONS)
    if sampling_option not in sampling_levels:
        raise RuntimeError("Select a valid normal-map sampling quality.")

    return int(resolution_option), sampling_levels[sampling_option], sampling_option


def _read_render_estimate_history(
    option_var=OPTION_VAR_RENDER_ESTIMATE_HISTORY,
):
    serialized = read_option_var_string(option_var)
    if not serialized:
        return []
    try:
        history = json.loads(serialized)
    except ValueError as error:
        cmds.warning(
            (
                "[X-Gen Template Tool] Ignoring invalid render estimate history: "
                "{}"
            ).format(error)
        )
        return []
    if not isinstance(history, list):
        cmds.warning(
            "[X-Gen Template Tool] Render estimate history is not a list; "
            "using the first-run estimate."
        )
        return []
    return history


def _record_render_estimate(
    work_units,
    render_seconds,
    history,
    option_var=OPTION_VAR_RENDER_ESTIMATE_HISTORY,
):
    updated_history = append_estimate_sample(history, work_units, render_seconds)
    try:
        write_option_var_string(
            option_var,
            json.dumps(updated_history),
        )
    except RuntimeError as error:
        cmds.warning(
            "[X-Gen Template Tool] Could not save render estimate history: {}"
            .format(error)
        )


def _finish_if_render_canceled(monitor, bake_seconds, render_seconds):
    if monitor is None or not monitor.is_cancel_requested():
        return False
    monitor.finish(
        False,
        "Canceled by user.",
        bake_seconds=bake_seconds,
        render_seconds=render_seconds,
        canceled=True,
    )
    show_completion_message("Render canceled.")
    return True


def _render_textures_from_window(*_):
    geometry_created = False
    normal_map_created = False
    color_variation_created = False
    opacity_map_created = False
    monitor = None
    bake_seconds = None
    arnold_render_seconds = None
    try:
        normal_output_path = _normal_map_output_path()
        color_output_path = _color_variation_output_path()
        opacity_output_path = _opacity_map_output_path()
        source_group = _scene_transform_named(GEO_GROUP_NAME)
        render_options = confirm_render_textures_run(
            normal_output_path,
            color_output_path,
            opacity_output_path,
        )
        if render_options is None:
            return
        (
            convert_to_geometry,
            render_normal_map,
            render_color_variation_enabled,
            render_opacity_enabled,
        ) = render_options
        texture_render_options = render_options[1:]
        if not convert_to_geometry and not any(texture_render_options):
            show_completion_message("No textures selected; nothing was rendered.")
            return

        render_size_option = cmds.optionMenu(
            MENU_RENDER_SIZE, query=True, value=True
        )
        if render_size_option not in NORMAL_BAKE_RESOLUTION_OPTIONS:
            raise RuntimeError("Select a valid render size.")
        render_size = int(render_size_option)
        if render_normal_map:
            resolution, supersampling, sampling_quality = (
                _selected_normal_map_settings()
            )
        else:
            resolution = None
            supersampling = None
            sampling_quality = None

        if render_normal_map:
            target_transform, target_shape = _resolve_normal_map_target()

        if render_color_variation_enabled:
            color_arnold_resolution, color_camera_aa = render_size, 6
            validate_color_variation_setup()
        else:
            color_arnold_resolution = None
            color_camera_aa = None

        if render_opacity_enabled:
            validate_opacity_setup()
            opacity_arnold_resolution, opacity_camera_aa = render_size, 6
        else:
            opacity_arnold_resolution = None
            opacity_camera_aa = None

        active_arnold_resolutions = [
            value
            for value in (color_arnold_resolution, opacity_arnold_resolution)
            if value is not None
        ]
        arnold_resolution = (
            max(active_arnold_resolutions)
            if active_arnold_resolutions
            else None
        )
        camera_aa = (
            opacity_camera_aa
            if render_opacity_enabled
            else color_camera_aa
        )

        destination_group = cmds.optionMenu(
            MENU_GEO_GROUP, query=True, value=True
        )
        if convert_to_geometry or render_normal_map or render_color_variation_enabled:
            if (
                not destination_group
                or _node_leaf_name(destination_group) != GEO_GROUP_NAME
            ):
                raise RuntimeError(
                    "Set Step 1's destination group to '{}' so converted geometry "
                    "is available to the selected render(s).".format(GEO_GROUP_NAME)
                )

        if render_opacity_enabled or render_color_variation_enabled:
            arnold_resolution, camera_aa = apply_arnold_render_settings(
                render_size
            )
        monitor_stages = []
        if render_normal_map:
            monitor_stages.append(
                {
                    "key": "normal",
                    "label": "NORMAL MAP (transfer maps)",
                    "settings": "{} \u00d7 {} / {}".format(
                        resolution,
                        resolution,
                        "Transfer Maps sampling",
                    ),
                }
            )
        if render_color_variation_enabled:
            monitor_stages.append(
                {
                    "key": "color",
                    "label": "COLOR VARIATION (arnold)",
                    "settings": "{} \u00d7 {} / {}".format(
                        color_arnold_resolution,
                        color_arnold_resolution,
                        "Camera AA 6",
                    ),
                }
            )
        if render_opacity_enabled:
            monitor_stages.append(
                {
                    "key": "opacity",
                    "label": "OPACITY (arnold)",
                    "settings": "{} \u00d7 {} / {}".format(
                        opacity_arnold_resolution,
                        opacity_arnold_resolution,
                        "Camera AA 6",
                    ),
                }
            )
        monitor = RenderProgressMonitor(
            conversion_enabled=convert_to_geometry,
            stages=monitor_stages,
        )
        monitor.start()
        if _finish_if_render_canceled(
            monitor,
            bake_seconds,
            arnold_render_seconds,
        ):
            return
        if render_normal_map:
            _unhide_normal_map_source_plane(source_group)
        if convert_to_geometry:
            monitor.start_conversion()
            _delete_converted_geo(source_group)
            _convert_to_geo()
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                geometry_created = True
                return
            monitor.complete_conversion()
            geometry_created = True
            if not any(texture_render_options):
                monitor.finish(True, "Converted fresh geometry.")
                show_completion_message("Converted XGen descriptions to geometry.")
                return
        else:
            monitor.set_phase("prepare", "Using existing converted geometry")
        if _finish_if_render_canceled(
            monitor,
            bake_seconds,
            arnold_render_seconds,
        ):
            return
        monitor.set_phase("prepare", "Preparing selected texture renders")
        source_meshes = _mesh_transforms_under_group(source_group)
        needs_source_meshes = render_normal_map or render_color_variation_enabled
        if needs_source_meshes and not source_meshes:
            raise RuntimeError(
                "No non-intermediate source meshes were found under '{}'.".format(
                    GEO_GROUP_NAME
                )
            )

        try:
            source_face_count = sum(
                int(cmds.polyEvaluate(mesh, face=True) or 0)
                for mesh in source_meshes
            )
        except RuntimeError as estimate_error:
            cmds.warning(
                (
                    "[X-Gen Template Tool] Could not inspect source geometry "
                    "for the time estimate; using the low-confidence baseline: "
                    "{}"
                ).format(estimate_error)
            )
            source_face_count = 0

        if _finish_if_render_canceled(
            monitor,
            bake_seconds,
            arnold_render_seconds,
        ):
            return

        if render_normal_map:
            search_offset = _normal_map_search_offset(target_shape)
            search_cage = _normal_map_search_cage(target_shape)
            _unhide_normal_map_source_plane(source_group)
            work_units = normal_map_work_units(
                resolution,
                supersampling,
                source_face_count,
            )
            estimate_history = _read_render_estimate_history()
            estimated_seconds, estimate_confidence = estimate_duration_seconds(
                work_units,
                estimate_history,
            )
            output_before = (
                os.stat(normal_output_path)
                if os.path.isfile(normal_output_path)
                else None
            )
            monitor.start_texture(
                "normal",
                estimated_seconds,
                estimate_confidence,
            )
            bake_started = time.perf_counter()
            cmds.waitCursor(state=True)
            try:
                cmds.surfaceSampler(
                    target=target_transform,
                    source=source_meshes,
                    uvSet=NORMAL_BAKE_UV_SET,
                    searchOffset=search_offset,
                    maxSearchDistance=0.0,
                    searchCage=search_cage,
                    mapOutput="normal",
                    mapWidth=resolution,
                    mapHeight=resolution,
                    max=1.0,
                    mapSpace="tangent",
                    mapMaterials=True,
                    shadows=False,
                    filename=os.path.splitext(normal_output_path)[0],
                    fileFormat="tif",
                    ignoreTransforms=False,
                    superSampling=supersampling,
                    filterType=2,
                    filterSize=1.0,
                    overscan=2,
                    searchMethod=0,
                    useGeometryNormals=False,
                    ignoreMirroredFaces=False,
                    flipU=False,
                    flipV=False,
                )
            finally:
                cmds.waitCursor(state=False)
                bake_seconds = time.perf_counter() - bake_started

            if (
                not os.path.isfile(normal_output_path)
                or os.path.getsize(normal_output_path) == 0
            ):
                raise RuntimeError(
                    "Maya did not create the normal map at '{}'.".format(
                        normal_output_path
                    )
                )
            if output_before:
                output_after = os.stat(normal_output_path)
                if (
                    output_after.st_size == output_before.st_size
                    and output_after.st_mtime_ns == output_before.st_mtime_ns
                ):
                    raise RuntimeError(
                        "Maya did not update the existing normal map at '{}'.".format(
                            normal_output_path
                        )
                    )

            _record_render_estimate(work_units, bake_seconds, estimate_history)
            normal_map_created = True
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            monitor.complete_texture("normal")

        if render_color_variation_enabled:
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            monitor.set_phase(
                "prepare_arnold",
                "Preparing Arnold color-variation render",
            )
            arnold_work_units = arnold_render_work_units(
                arnold_resolution,
                camera_aa,
                source_face_count,
            )
            arnold_estimate_history = _read_render_estimate_history(
                OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY
            )
            arnold_estimated_seconds, arnold_estimate_confidence = (
                estimate_duration_seconds(
                    arnold_work_units,
                    arnold_estimate_history,
                    ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT,
                )
            )
            color_output_before = (
                os.stat(color_output_path)
                if os.path.isfile(color_output_path)
                else None
            )
            monitor.start_texture(
                "color",
                arnold_estimated_seconds,
                arnold_estimate_confidence,
            )
            arnold_started = time.perf_counter()
            render_color_variation(
                color_output_path,
                render_size,
                source_meshes,
            )
            color_render_seconds = time.perf_counter() - arnold_started
            arnold_render_seconds = color_render_seconds

            if color_output_before:
                color_output_after = os.stat(color_output_path)
                if (
                    color_output_after.st_size == color_output_before.st_size
                    and color_output_after.st_mtime_ns
                    == color_output_before.st_mtime_ns
                ):
                    raise RuntimeError(
                        "Arnold did not update the existing color-variation "
                        "EXR at '{}'.".format(color_output_path)
                    )

            _record_render_estimate(
                arnold_work_units,
                color_render_seconds,
                arnold_estimate_history,
                OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY,
            )
            color_variation_created = True
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            monitor.complete_texture("color")

        if render_opacity_enabled:
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            monitor.set_phase(
                "prepare_arnold",
                "Preparing Arnold opacity-map render",
            )
            opacity_work_units = arnold_render_work_units(
                opacity_arnold_resolution,
                opacity_camera_aa,
                source_face_count,
            )
            opacity_estimate_history = _read_render_estimate_history(
                OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY
            )
            opacity_estimated_seconds, opacity_estimate_confidence = (
                estimate_duration_seconds(
                    opacity_work_units,
                    opacity_estimate_history,
                    ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT,
                )
            )
            opacity_output_before = (
                os.stat(opacity_output_path)
                if os.path.isfile(opacity_output_path)
                else None
            )
            monitor.start_texture(
                "opacity",
                opacity_estimated_seconds,
                opacity_estimate_confidence,
            )
            monitor.set_phase(
                "arnold_render",
                "Rendering opacity map with Arnold",
            )
            opacity_started = time.perf_counter()
            render_opacity_map(
                opacity_output_path,
                render_size,
            )
            opacity_render_seconds = time.perf_counter() - opacity_started
            arnold_render_seconds = (
                (arnold_render_seconds or 0.0) + opacity_render_seconds
            )

            if opacity_output_before:
                opacity_output_after = os.stat(opacity_output_path)
                if (
                    opacity_output_after.st_size == opacity_output_before.st_size
                    and opacity_output_after.st_mtime_ns
                    == opacity_output_before.st_mtime_ns
                ):
                    raise RuntimeError(
                        "Arnold did not update the opacity-map EXR at '{}'.".format(
                            opacity_output_path
                        )
                    )

            _record_render_estimate(
                opacity_work_units,
                opacity_render_seconds,
                opacity_estimate_history,
                OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY,
            )
            opacity_map_created = True
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            monitor.complete_texture("opacity")

        completed_outputs = []
        if render_normal_map:
            completed_outputs.append("normal map")
        if render_color_variation_enabled:
            completed_outputs.append("color variation")
        if render_opacity_enabled:
            completed_outputs.append("opacity map")
        try:
            monitor.finish(
                True,
                "Complete: selected texture(s) are ready.",
                bake_seconds=bake_seconds,
                render_seconds=arnold_render_seconds,
            )
        except OSError as monitor_error:
            cmds.warning(
                "[X-Gen Template Tool] Could not update the render monitor: "
                "{}".format(monitor_error)
            )
        show_completion_message(
            "Rendered {}.".format(" and ".join(completed_outputs))
        )
    except Exception as error:
        canceled_by_user = (
            monitor is not None and monitor.is_cancel_requested()
        )
        if monitor is not None:
            try:
                monitor.finish(
                    False,
                    (
                        "Canceled by user."
                        if canceled_by_user
                        else "Render failed: {}".format(error)
                    ),
                    bake_seconds=bake_seconds,
                    render_seconds=arnold_render_seconds,
                    canceled=canceled_by_user,
                )
            except OSError as monitor_error:
                cmds.warning(
                    "[X-Gen Template Tool] Could not update the render monitor: "
                    "{}".format(monitor_error)
                )
        if canceled_by_user:
            show_completion_message("Render canceled.")
            return
        message = str(error)
        if geometry_created:
            message += (
                "\n\nConverted geometry remains in the scene."
            )
        if normal_map_created:
            message += (
                "\n\nThe normal map remains in the render folder."
            )
        if color_variation_created:
            message += (
                "\n\nThe color-variation EXR remains in the render folder."
            )
        if opacity_map_created:
            message += "\n\nThe opacity-map EXR remains in the render folder."
        cmds.warning("[X-Gen Template Tool] Render Textures failed: {}".format(error))
        show_message("Render Textures Error", message, icon="critical")


def _refresh_render_folder_display(*_):
    folder_path = read_option_var_string(OPTION_VAR_RENDER_FOLDER)
    display_path = (
        condensed_folder_path(folder_path, last_folder_only=True)
        if folder_path
        else RENDER_FOLDER_PLACEHOLDER
    )
    location_annotation = _render_folder_annotation(folder_path)
    cmds.iconTextButton(
        BUTTON_RENDER_LOCATION,
        edit=True,
        label=display_path,
        annotation=location_annotation,
    )
    style_render_folder_controls(bool(folder_path))


def _render_folder_annotation(folder_path):
    return folder_path or ""


def _choose_render_folder(*_):
    try:
        starting_directory = read_option_var_string(OPTION_VAR_RENDER_FOLDER)
        if not os.path.isdir(starting_directory):
            renders_directory = os.path.join(project_root(), "Renders")
            starting_directory = (
                renders_directory
                if os.path.isdir(renders_directory)
                else project_root()
            )

        selected = cmds.fileDialog2(
            fileMode=3,
            dialogStyle=2,
            caption="Select Texture Output Folder",
            okCaption="Select",
            startingDirectory=starting_directory,
        )
        if not selected:
            return

        write_option_var_string(
            OPTION_VAR_RENDER_FOLDER,
            os.path.normpath(selected[0]),
        )
        _refresh_render_folder_display()
    except Exception as error:
        cmds.warning(
            "[X-Gen Template Tool] Select render folder failed: {}".format(error)
        )
        show_message("Render Folder Error", str(error), icon="critical")


def _refresh_scene_ui(*_):
    try:
        refresh_scene_dropdowns()
    finally:
        _refresh_render_folder_display()


def workspace_ui_script():
    return (
        "from characters import xgen_template_tool; " "xgen_template_tool._build_ui()"
    )


def show():
    """Open or restore the dockable X-Gen Template Tool panel."""
    if cmds.window(LEGACY_WINDOW_NAME, exists=True):
        cmds.deleteUI(LEGACY_WINDOW_NAME)

    shared_options = dict(
        label=WINDOW_TITLE,
        initialWidth=WINDOW_WIDTH,
        minimumWidth=WINDOW_WIDTH,
        widthProperty="fixed",
        loadImmediately=True,
        checksPlugins=True,
        requiredPlugin="xgenToolkit",
        uiScript=workspace_ui_script(),
    )
    if cmds.workspaceControl(WORKSPACE_CONTROL_NAME, query=True, exists=True):
        cmds.workspaceControl(
            WORKSPACE_CONTROL_NAME, edit=True, restore=True, **shared_options
        )
        build_ui()
        return

    cmds.workspaceControl(
        WORKSPACE_CONTROL_NAME,
        retain=True,
        initialHeight=WINDOW_HEIGHT,
        dockToMainWindow=("right", False),
        **shared_options
    )
    build_ui()


# ---------------------------------------------------------------------------
# Building the panel
# ---------------------------------------------------------------------------


def _bullet(text):
    return "<tr><td width='8' valign='top'>\u2022</td><td>{}</td></tr>".format(text)


def _tooltip(width, *bullets):
    """HTML help text: a dark table with one bulleted row per item."""
    return (
        "<span style='color: #ffffff;'>"
        "<table cellspacing='0' cellpadding='3' border='0' width='{}' "
        "bgcolor='#3b3b3b'>{}</table></span>"
    ).format(width, "".join(_bullet(text) for text in bullets))


_PREFIX_RANGE_TOOLTIP = _tooltip(
    270,
    "<b><i>Select</i></b> the <b><i>Prefix Range</i></b> to "
    "<b><i>Apply</i></b> across the<br>"
    "<b><i>Generation Bases</i></b> &amp; the matching "
    "<b><i>Guide Curves</i></b>.",
)

_WORKFLOW_TOOLTIP = (
    "<span style='color: #ffffff;'>"
    "<table cellspacing='0' cellpadding='3' border='0' width='304' "
    "bgcolor='#3b3b3b'>"
    "<tr><td align='left'>"
    "<b><i>[[ WORKFLOW ]]</i></b></td></tr>"
    "<tr><td>"
    "<table cellspacing='0' cellpadding='3' border='0' width='298'>"
    + "".join(
        _bullet(text)
        for text in (
            "Prepare your " "<b><i>Generation Bases &amp; Guide Curves</i></b>.",
            "Finalize a "
            "<b><i>Description</i></b> under an existing "
            "<b><i>Collection</i></b>.",
            "<b><i>Save Template</i></b> "
            "saves <b><i>All Settings</i></b> on <b><i>All Tabs</i></b>, "
            "<b><i>Set Stray Percentages</i></b> "
            "&amp; <b><i>Modifiers</i></b> to a "
            "<b><i>.json File</i></b>.",
            "<b><i>Select</i></b> your "
            "<b><i>Template</i></b>, <b><i>Generation Base</i></b> | "
            "<b><i>Guide Curve</i></b><br>"
            "outliner groups, <b><i>Prefix Range</i></b> &amp; the display "
            "<b><i>Material</i></b>.",
            "<b><i>Load Template</i></b> "
            "applies the template to all<br>"
            "the <b><i>Generation Bases</i></b> in the "
            "<b><i>Range Specified</i></b>.",
            "<b><i>Clean Start</i></b> will "
            "remove <b><i>All Descriptions</i></b>. Tweak the<br>"
            "curves &amp; reload the template. "
            "<b><i>Iterate until happy. :-D</i></b>",
        )
    )
    + "</table></td></tr>"
    "</table></span>"
)


def _action_button(
    name, label, background_color, tooltip, command, pressed_color, hover_color
):
    cmds.button(
        name,
        label=label,
        height=SECTION_HEADER_HEIGHT,
        backgroundColor=background_color,
        annotation=tooltip,
        command=command,
    )
    style_action_button(
        name,
        pressed_color=pressed_color,
        hover_color=hover_color,
        pressed_text_color="white",
    )


def _begin_step_row(
    step_control, number, row_color=APPLY_ROW_COLOR, number_color=STEP_NUMBER_COLOR
):
    """Separator + a two-column row holding the numbered label; the caller adds the dropdown and closes the row."""
    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=2,
        adjustableColumn=2,
        columnWidth2=(ROW_NUMBER_WIDTH, WINDOW_CONTENT_WIDTH - ROW_NUMBER_WIDTH),
        columnAttach2=("both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=row_color,
    )
    _step_number(step_control, number, number_color=number_color)


def _step_number(step_control, number, number_color=STEP_NUMBER_COLOR):
    cmds.text(
        step_control,
        label=str(number),
        align="center",
        height=24,
        backgroundColor=number_color,
    )


def _dropdown(menu_name, change_command, popup_command, tooltip):
    cmds.optionMenu(
        menu_name,
        height=FIELD_HEIGHT,
        backgroundColor=FIELD_COLOR,
        changeCommand=change_command,
        beforeShowPopup=popup_command,
        annotation=tooltip,
    )


def build_ui():
    if cmds.scrollLayout(SCROLL_LAYOUT_NAME, exists=True):
        cmds.deleteUI(SCROLL_LAYOUT_NAME)
    # Maya may rebuild retained workspace controls and run the shelf command too.
    for child in cmds.layout(WORKSPACE_CONTROL_NAME, query=True, childArray=True) or []:
        cmds.deleteUI(child)
    cmds.setParent(WORKSPACE_CONTROL_NAME)
    cmds.columnLayout(
        adjustableColumn=True,
        rowSpacing=0,
        columnAttach=("both", 4),
    )

    _action_button(
        BUTTON_SAVE_TEMPLATE,
        "SAVE TEMPLATE",
        (0.52, 0.72, 0.53),
        _tooltip(
            225,
            "<b><i>Saves</i></b> or "
            "<b><i>Overwrites</i></b> a <b><i>.json File</i></b> "
            "<b><i>Template</i></b><br>"
            "of the current <b><i>Selected Description</i></b>.",
            "Saved into " "<b><i>/xgen/template</i></b> folder.",
        ),
        _save_template_from_window,
        pressed_color=(46, 75, 48),
        hover_color=(99, 184, 102),
    )

    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_SAVE_ALL_TEMPLATES,
        "SAVE ALL TEMPLATES",
        (0.36, 0.56, 0.37),
        _tooltip(
            225,
            "<b><i>Saves</i></b> or "
            "<b><i>Overwrites</i></b> <b><i>.json File</i></b> "
            "<b><i>Templates</i></b><br>"
            "for all <b><i>Descriptions</i></b> in the current <b><i>Collection</i></b>.",
            "Saved into " "<b><i>/xgen/template</i></b> folder.",
        ),
        _save_all_templates_from_window,
        pressed_color=(34, 58, 36),
        hover_color=(69, 143, 71),
    )

    # Row 1: Selected Template Dropdown
    _begin_step_row(STEP_1, 1)
    _dropdown(
        MENU_TEMPLATE,
        persist_save_template_selection,
        refresh_save_template_menu,
        _tooltip(
            210,
            "<b><i>Select</i></b> the <b><i>Saved Template</i></b> you want<br>"
            "to apply to your <b><i>Generation Bases</i></b>.",
        ),
    )
    cmds.setParent("..")
    refresh_save_template_menu()

    # Row 2: Generation Bases Group
    _begin_step_row(STEP_2, 2)
    _dropdown(
        MENU_GENERATION_GROUP,
        persist_generation_group_selection,
        refresh_generation_group_menu,
        _tooltip(
            235,
            "<b><i>Select</i></b> the <b><i>Top-Level Group</i></b> in the "
            "<b><i>Outliner</i></b> "
            "containing the <b><i>Generation Bases</i></b>.",
        ),
    )
    cmds.setParent("..")
    refresh_generation_group_menu()

    # Row 3: Guide Curves Group
    _begin_step_row(STEP_3, 3)
    _dropdown(
        MENU_GUIDE_GROUP,
        persist_guide_group_selection,
        refresh_guide_group_menu,
        _tooltip(
            235,
            "<b><i>Select</i></b> the <i>Top-Level Group</i> in the "
            "<b><i>Outliner</i></b><br>"
            "containing the <b><i>Guide Curves</i></b>.",
        ),
    )
    cmds.setParent("..")
    refresh_guide_group_menu()

    # Row 4: Prefix Range (From / To)
    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=5,
        adjustableColumn=3,
        columnWidth5=(ROW_NUMBER_WIDTH, 30, 44, 16, 48),
        columnAttach5=("both", "both", "both", "both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=APPLY_ROW_COLOR,
    )
    _step_number(STEP_4, 4)
    cmds.text(label="From", align="center", height=24)
    _dropdown(
        MENU_FROM_PREFIX,
        persist_from_prefix_selection,
        refresh_from_prefix_menu,
        _PREFIX_RANGE_TOOLTIP,
    )
    cmds.text(label="To", align="center", height=24)
    _dropdown(
        MENU_TO_PREFIX,
        persist_to_prefix_selection,
        refresh_to_prefix_menu,
        _PREFIX_RANGE_TOOLTIP,
    )
    cmds.setParent("..")
    refresh_prefix_menus()

    # Row 5: Material Selection
    _begin_step_row(STEP_5, 5)
    _dropdown(
        MENU_MATERIAL,
        persist_material_selection,
        refresh_material_menu,
        _tooltip(
            250,
            "<b><i>Choose</i></b> the <b><i>Material</i></b> for all the "
            "<b><i>Descriptions</i></b><br>"
            "within the <b><i>Specified</i></b> <b><i>Range</i></b>.",
        ),
    )
    cmds.setParent("..")
    refresh_material_menu()
    cmds.scriptJob(
        event=("SceneOpened", _refresh_scene_ui),
        parent=WORKSPACE_CONTROL_NAME,
        replacePrevious=True,
    )

    # LOAD TEMPLATE Button
    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_LOAD_TEMPLATE,
        "LOAD TEMPLATE",
        (0.53, 0.52, 0.78),
        _tooltip(
            350,
            "<b><i>Creates "
            "Descriptions</i></b> under the <b><i>Selected Collection</i></b> "
            "by pairing<br>"
            "<b><i>Generation Bases</i></b> to <b><i>Guide Curves</i></b> by "
            "naming convention<br>"
            "<b><i>Across The Range</i></b>.",
            "<b><i>Copies All "
            "Settings</i></b> from the <b><i>Template</i></b> including "
            "<b><i>Modifiers</i></b>.",
            "Applies the selected "
            "<b><i>Material</i></b> to the <b><i>Collection</i></b>.",
            "<b><i>Hides</i></b> the "
            "<b><i>XGen Description Guides</i></b> &amp; "
            "<b><i>Previews All Descriptions</i></b>.",
        ),
        _apply_from_window,
        pressed_color=(51, 49, 77),
        hover_color=(105, 102, 199),
    )

    # CLEAN START Button
    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_CLEAN_START,
        "CLEAN START",
        CLEAN_START_HEADER_BACKGROUND,
        _tooltip(
            255,
            "<b><i>Deletes All Descriptions</i></b> from the "
            "<b><i>Collection</i></b>.<br>"
            "<b><i>Tweak The Curves</i></b> then "
            "<b><i>Reload The Template</i></b>.",
        ),
        _clean_start_from_window,
        pressed_color=(83, 66, 2),
        hover_color=(214, 183, 57),
    )

    # Render-texture workflow: destination group and render settings.
    cmds.separator(height=4, style="none")
    cmds.separator(style="single", height=5)
    _begin_step_row(
        STEP_6,
        1,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_GEO_GROUP,
        persist_geo_group_selection,
        refresh_geo_group_menu,
        _tooltip(
            235,
            "<b><i>Select BAKE_NM_HIGH</i></b> so converted<br>"
            "<b><i>Description Geometry</i></b> is included<br>"
            "with the normal-map bake sources.",
        ),
    )
    cmds.setParent("..")
    refresh_geo_group_menu()

    _begin_step_row(
        STEP_9,
        2,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_SAMPLING_QUALITY,
        persist_sampling_quality_selection,
        refresh_sampling_quality_menu,
        _tooltip(
            235,
            "<b><i>Choose</i></b> Transfer Maps<br>"
            "<b><i>Supersampling Quality</i></b> from Preview to High.<br>"
            "This setting only affects Normal Map creation.",
        ),
    )
    cmds.setParent("..")
    refresh_sampling_quality_menu()

    _begin_step_row(
        STEP_8,
        3,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_RENDER_SIZE,
        persist_render_size_selection,
        refresh_render_size_menu,
        _tooltip(
            235,
            "<b><i>Choose</i></b> the square output<br>"
            "<b><i>Render Size</i></b> from 256 to 4096.<br>"
            "This sets the size for Transfer Maps and Arnold.",
        ),
    )
    cmds.setParent("..")
    refresh_render_size_menu()

    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=3,
        adjustableColumn=3,
        columnWidth3=(
            ROW_NUMBER_WIDTH,
            22,
            WINDOW_CONTENT_WIDTH - ROW_NUMBER_WIDTH - 22,
        ),
        columnAttach3=("both", "both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=(0.31, 0.19, 0.40),
    )
    _step_number(
        STEP_7,
        4,
        number_color=(0.69, 0.42, 0.88),
    )
    render_location_help = _tooltip(
        250,
        "<b><i>Select</i></b> the folder where baked "
        "<b><i>Texture Maps</i></b> will be saved.",
    )
    cmds.text(STEP_7, edit=True, annotation=render_location_help)
    cmds.iconTextButton(
        BUTTON_RENDER_FOLDER,
        style="iconOnly",
        image="folder-closed.png",
        width=22,
        height=FIELD_HEIGHT,
        backgroundColor=(0.31, 0.19, 0.40),
        command=_choose_render_folder,
    )
    cmds.iconTextButton(
        BUTTON_RENDER_LOCATION,
        style="textOnly",
        label=RENDER_FOLDER_PLACEHOLDER,
        height=FIELD_HEIGHT,
        align="left",
        backgroundColor=FIELD_COLOR,
        annotation=_render_folder_annotation(
            read_option_var_string(OPTION_VAR_RENDER_FOLDER)
        ),
        command=_choose_render_folder,
    )
    cmds.setParent("..")
    _refresh_render_folder_display()

    install_dropdown_hover_effects()
    install_step_hover_effects()

    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_RENDER_TEXTURES,
        "RENDER TEXTURES",
        (0.69, 0.42, 0.88),
        _tooltip(
            270,
            "Convert the current XGen descriptions when<br>"
            "either texture is selected.<br>"
            "<b><i>Step 1: Normal Map</i></b> Bake from<br>"
            "<b><i>BAKE_NM_HIGH</i></b> onto <b><i>BAKE_NM_LOW</i></b><br>"
            "using the render size and Transfer Maps quality controls.<br>"
            "<b><i>Step 2: Color Variation</i></b> Assign the<br>"
            "color-variation material, hide the bake plane,<br>"
            "and render an Arnold EXR with the configured<br>"
            "camera/pass.<br>"
            "Choose either or both textures in the confirmation dialog.",
        ),
        _render_textures_from_window,
        pressed_color=(76, 42, 104),
        hover_color=(158, 86, 224),
    )

    # Footer
    cmds.separator(height=2, style="none")
    cmds.rowLayout(
        numberOfColumns=6,
        adjustableColumn=3,
        columnWidth6=(
            FOOTER_SIDE_PADDING,
            18,
            WINDOW_CONTENT_WIDTH - 45 - 18 - 18 - FOOTER_SIDE_PADDING * 2,
            45,
            18,
            FOOTER_SIDE_PADDING,
        ),
        columnAttach6=("both", "both", "both", "both", "both", "both"),
        height=FOOTER_ROW_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
    )
    _footer_spacer()
    cmds.iconTextButton(
        FOOTER_HELP,
        style="iconOnly",
        image="help.png",
        width=18,
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
        annotation=_WORKFLOW_TOOLTIP,
    )
    cmds.text(
        FOOTER_AUTHOR,
        label="InstructorJeff",
        align="left",
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
    )
    cmds.text(
        FOOTER_VERSION,
        label="V1.01",
        align="right",
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
    )
    cmds.iconTextButton(
        FOOTER_TOOLTIPS_TOGGLE,
        style="iconOnly",
        image="aic_warning.png",
        width=18,
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
        annotation=_tooltip(195, "Toggles <b><i>ON/OFF</i></b> All <b><i>Tool Tips</i></b>."),
        command=_toggle_tooltips_from_window,
    )
    _footer_spacer()
    install_fast_tooltips()
    set_footer_text_color()
    cmds.setParent("..")

    cmds.setParent("..")
    set_workspace_control_fixed_width()


def _toggle_tooltips_from_window(*_):
    new_state = not read_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, True)
    write_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, new_state)
    apply_tooltips_enabled(new_state)
    show_completion_message("Tooltips: {}.".format("ON" if new_state else "OFF"))


def _footer_spacer():
    cmds.text(
        label="",
        width=FOOTER_SIDE_PADDING,
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
    )
