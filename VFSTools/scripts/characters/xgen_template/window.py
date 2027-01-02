"""The dockable X-Gen HairCards Tools panel: building it and the callbacks behind its buttons."""

import ast
import json
import os
import subprocess
import re
import tempfile
import time

import maya.cmds as cmds

from characters.baking import maya_bake_bridge
from characters.baking.texture_viewer import show_texture_viewer
from characters.xgen_template.apply import apply_template, clean_start
from characters.xgen_template.arnold_render import (
    apply_arnold_render_settings,
    render_color_variation,
    render_opacity_map,
    validate_color_variation_setup,
    validate_opacity_setup,
    write_exr_preview,
)
from characters.xgen_template.constants import (
    APPLY_ROW_COLOR,
    COLOR_VARIATION_OUTPUT_FILENAME,
    OPACITY_OUTPUT_FILENAME,
    BUTTON_CLEAN_START,
    BUTTON_CREATE_SF6_MOD_FILES,
    BUTTON_GS_CURVETOOLS,
    BUTTON_GS_CURVETOOLS_FOLDER,
    BUTTON_GS_CURVETOOLS_LOCATION,
    BUTTON_INSTALL_PLUGINS,
    BUTTON_LOAD_TEMPLATE,
    BUTTON_RENDER_FOLDER,
    BUTTON_RENDER_LOCATION,
    BUTTON_RENDER_TEXTURES,
    BUTTON_SAVE_ALL_TEMPLATES,
    BUTTON_SAVE_TEMPLATE,
    BUTTON_SF6_MOD_FILES_FOLDER,
    BUTTON_SF6_MOD_FILES_LOCATION,
    BUTTON_SF6_NOESIS_EXPORT_FOLDER,
    BUTTON_SF6_NOESIS_EXPORT_LOCATION,
    BUTTON_SF6_NOESIS_INSTALL_FOLDER,
    BUTTON_SF6_NOESIS_INSTALL_LOCATION,
    BUTTON_SF6_SBS_FOLDER,
    BUTTON_SF6_SBS_LOCATION,
    BUTTON_SF6_GEOMETRY,
    BUTTON_SF6_GEOMETRY_BLENDER_FOLDER,
    BUTTON_SF6_GEOMETRY_BLENDER_LOCATION,
    BUTTON_SF6_GEOMETRY_FBX_FOLDER,
    BUTTON_SF6_GEOMETRY_FBX_LOCATION,
    BUTTON_SF6_GEOMETRY_MOD_FOLDER,
    BUTTON_SF6_GEOMETRY_MOD_LOCATION,
    BUTTON_SF6_HAIR_RIG_FOLDER,
    BUTTON_SF6_HAIR_RIG_LOCATION,
    BUTTON_SF6_EXPORT_PATH_01_FOLDER,
    BUTTON_SF6_EXPORT_PATH_01_LOCATION,
    BUTTON_SF6_EXPORT_PATH_02_FOLDER,
    BUTTON_SF6_EXPORT_PATH_02_LOCATION,
    BUTTON_SF6_EXPORT_PATH_03_FOLDER,
    BUTTON_SF6_EXPORT_PATH_03_LOCATION,
    BUTTON_SF6_EXPORT_PATH_04_FOLDER,
    BUTTON_SF6_EXPORT_PATH_04_LOCATION,
    CREATE_SCROLL_LAYOUT_NAME,
    CLEAN_START_BODY_BACKGROUND,
    CLEAN_START_HEADER_BACKGROUND,
    FIELD_COLOR,
    FIELD_HEIGHT,
    FIELD_ROW_HEIGHT,
    FIELD_SF6_HAIR_PART_NAME,
    EXPORT_SCROLL_LAYOUT_NAME,
    FOOTER_AUTHOR,
    FOOTER_HELP,
    FOOTER_ROW_HEIGHT,
    FOOTER_SIDE_PADDING,
    FOOTER_TEXT_HEIGHT,
    FOOTER_TOOLTIPS_TOGGLE,
    FOOTER_VERSION,
    GEO_GROUP_NAME,
    GS_CURVETOOLS_PLACEHOLDER,
    LEGACY_WINDOW_NAME,
    MENU_FROM_PREFIX,
    MENU_GENERATION_GROUP,
    MENU_GEO_GROUP,
    MENU_GUIDE_GROUP,
    MENU_MATERIAL,
    MENU_RENDER_SIZE,
    MENU_SAMPLING_QUALITY,
    MENU_SF6_HAIR_EXPORT_GROUP,
    MENU_SF6_HAIR_RIG_JOINT,
    MENU_SF6_UNIFIED_NORMALS_GROUP,
    MENU_TEMPLATE,
    MENU_TO_PREFIX,
    NORMAL_BAKE_OUTPUT_FILENAME,
    NORMAL_BAKE_RESOLUTION_OPTIONS,
    NORMAL_BAKE_SAMPLING_OPTIONS,
    NORMAL_BAKE_TARGET_GROUP_NAME,
    OPTION_VAR_RENDER_ESTIMATE_HISTORY,
    OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY,
    OPTION_VAR_GS_CURVETOOLS_MOD_PATH,
    OPTION_VAR_RENDER_FOLDER,
    OPTION_VAR_SAVE_TEMPLATE_DISPLAY,
    OPTION_VAR_SAVE_TEMPLATE_PATH,
    OPTION_VAR_SF6_MOD_FILES_HISTORY,
    OPTION_VAR_SF6_MOD_FILES_PATH,
    OPTION_VAR_SF6_GEOMETRY_BLENDER_HISTORY,
    OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH,
    OPTION_VAR_SF6_GEOMETRY_FBX_HISTORY,
    OPTION_VAR_SF6_GEOMETRY_FBX_PATH,
    OPTION_VAR_SF6_GEOMETRY_MOD_HISTORY,
    OPTION_VAR_SF6_GEOMETRY_MOD_PATH,
    OPTION_VAR_SF6_HAIR_EXPORT_GROUP,
    OPTION_VAR_SF6_HAIR_RIG_HISTORY,
    OPTION_VAR_SF6_HAIR_RIG_JOINT,
    OPTION_VAR_SF6_HAIR_PART_NAME,
    OPTION_VAR_SF6_HAIR_RIG_PATH,
    OPTION_VAR_SF6_UNIFIED_NORMALS_GROUP,
    OPTION_VAR_SF6_NOESIS_EXPORT_HISTORY,
    OPTION_VAR_SF6_NOESIS_EXPORT_PATH,
    OPTION_VAR_SF6_NOESIS_INSTALL_HISTORY,
    OPTION_VAR_SF6_NOESIS_INSTALL_PATH,
    OPTION_VAR_SF6_SBS_HISTORY,
    OPTION_VAR_SF6_SBS_PATH,
    OPTION_VAR_TOOLTIPS_ENABLED,
    RENDER_FOLDER_PLACEHOLDER,
    ROW_NUMBER_WIDTH,
    SF6_GEOMETRY_ACCENT_COLOR,
    SF6_GEOMETRY_ROW_COLOR,
    SF6_HAIR_HUE_25_ACCENT_COLOR,
    SF6_HAIR_HUE_25_ROW_COLOR,
    SF6_HAIR_HUE_50_ACCENT_COLOR,
    SF6_HAIR_HUE_50_ROW_COLOR,
    SF6_HAIR_HUE_50_BUTTON_HOVER_BORDER_COLOR,
    SF6_HAIR_HUE_50_BUTTON_HOVER_COLOR,
    SF6_HAIR_HUE_50_BUTTON_PRESSED_BORDER_COLOR,
    SF6_HAIR_HUE_50_BUTTON_PRESSED_COLOR,
    SF6_HAIR_HUE_50_PATH_BORDER_COLOR,
    SF6_HAIR_HUE_50_PATH_PRESSED_COLOR,
    SF6_HAIR_LIGHT_BLUE_ACCENT_COLOR,
    SF6_HAIR_LIGHT_BLUE_ROW_COLOR,
    SF6_EXPORT_PATH_BORDER_COLOR,
    SF6_EXPORT_PATH_PRESSED_COLOR,
    SF6_EXPORT_PATH_ROW_COLOR,
    SF6_EXPORT_PATH_01_PLACEHOLDER,
    SF6_EXPORT_PATH_02_PLACEHOLDER,
    SF6_EXPORT_PATH_03_PLACEHOLDER,
    SF6_EXPORT_PATH_04_PLACEHOLDER,
    SF6_EXPORT_PATH_HISTORY_OPTION_VARS,
    SF6_EXPORT_PATH_OPTION_VARS,
    SELECT_GROUP_LABEL,
    SELECTED_TEMPLATE_LABEL,
    SECTION_HEADER_HEIGHT,
    SF6_MOD_FILES_PLACEHOLDER,
    SF6_GEOMETRY_BLENDER_PLACEHOLDER,
    SF6_GEOMETRY_FBX_PLACEHOLDER,
    SF6_GEOMETRY_MOD_PLACEHOLDER,
    SF6_HAIR_EXPORT_GROUP_PLACEHOLDER,
    SF6_HAIR_RIG_JOINT_PLACEHOLDER,
    SF6_HAIR_PART_NAME_PLACEHOLDER,
    SF6_HAIR_RIG_PLACEHOLDER,
    SF6_UNIFIED_NORMALS_GROUP_PLACEHOLDER,
    SF6_NOESIS_EXPORT_PLACEHOLDER,
    SF6_NOESIS_INSTALL_PLACEHOLDER,
    SF6_SBS_PLACEHOLDER,
    STEP_1,
    STEP_2,
    STEP_3,
    STEP_4,
    STEP_5,
    STEP_6,
    STEP_7,
    STEP_8,
    STEP_9,
    STEP_SF6_MOD_FILES,
    STEP_SF6_GEOMETRY_BLENDER,
    STEP_SF6_GEOMETRY_FBX,
    STEP_SF6_GEOMETRY_MOD,
    STEP_SF6_HAIR_EXPORT_GROUP,
    STEP_SF6_HAIR_RIG_FILE,
    STEP_SF6_HAIR_PART_NAME,
    STEP_SF6_HAIR_RIG_JOINT,
    STEP_SF6_UNIFIED_NORMALS_GROUP,
    STEP_SF6_NOESIS_EXPORT,
    STEP_SF6_NOESIS_INSTALL,
    STEP_SF6_SBS,
    STEP_NUMBER_COLOR,
    TAB_LAYOUT_NAME,
    WINDOW_CONTENT_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_TITLE,
    WINDOW_WIDTH,
    WORKSPACE_CONTROL_NAME,
)
from characters.xgen_template.dialogs import (
    confirm_create_sf6_geometry,
    confirm_create_sf6_mod_files,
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
    condensed_folder_tail,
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
from characters.xgen_template.scene import scene_group_names
from characters.xgen_template.render_monitor import (
    ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT,
    GPU_BAKE_FIRST_RUN_SECONDS,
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
    style_path_selector_controls,
    style_render_folder_controls,
    set_workspace_control_fixed_width,
    style_action_button,
)
from characters.xgen_template.scene import scene_group_names
from characters.xgen_template.qt import find_widget, load_qt
from characters.xgen_template.template_io import (
    choose_template_save_path,
    description_template_path,
    save_template,
)


MENU_LOW_GROUP = "xGenToolsLowGroup"
MENU_CURVES_GROUP = "xGenToolsCurvesGroup"
STEP_LOW_GROUP = "xGenToolsStepLowGroup"
STEP_CURVES_GROUP = "xGenToolsStepCurvesGroup"
OPTION_VAR_LOW_GROUP = "xGenToolsLowGroupSelection"
OPTION_VAR_CURVES_GROUP = "xGenToolsCurvesGroupSelection"
CURVES_GROUP_NAME = "EXPORT_CURVES"
BUTTON_TEMPLATE_FOLDER = "xGenToolsTemplateFolderButton"
_ADDITIONAL_HOVER_FILTERS = []


def _install_render_group_hover_effects():
    """Apply the shared hover treatment to the added render rows and menus."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    class HoverFilter(QtCore.QObject):
        def __init__(self, widget, hover_style, toggle_with_tooltips=False):
            super(HoverFilter, self).__init__(widget)
            self.widget = widget
            self.normal_style = widget.styleSheet()
            self.hover_style = hover_style
            self.toggle_with_tooltips = toggle_with_tooltips

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                enabled = (
                    not self.toggle_with_tooltips
                    or read_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, True)
                )
                self.widget.setStyleSheet(
                    self.hover_style if enabled else self.normal_style
                )
                self.widget.update()
            elif event.type() == QtCore.QEvent.Leave:
                self.widget.setStyleSheet(self.normal_style)
                self.widget.update()
            return False

    _ADDITIONAL_HOVER_FILTERS[:] = []
    for control_name in (MENU_LOW_GROUP, MENU_CURVES_GROUP):
        widget = find_widget(control_name, QtWidgets.QComboBox)
        if widget is None:
            continue
        effect = HoverFilter(
            widget,
            widget.styleSheet()
            + " QComboBox { background-color: rgb(66, 66, 66); }",
        )
        widget.setMouseTracking(True)
        widget.installEventFilter(effect)
        _ADDITIONAL_HOVER_FILTERS.append(effect)

    for control_name in (STEP_LOW_GROUP, STEP_CURVES_GROUP):
        widget = find_widget(control_name, QtWidgets.QLabel)
        if widget is None:
            continue
        effect = HoverFilter(
            widget,
            "background-color: rgb(75, 39, 84); "
            "border: 1px solid rgb(57, 21, 66); "
            "color: white; font-weight: bold;",
            toggle_with_tooltips=True,
        )
        effect.normal_style = "font-weight: bold;"
        widget.setStyleSheet(effect.normal_style)
        widget.setMouseTracking(True)
        widget.installEventFilter(effect)
        _ADDITIONAL_HOVER_FILTERS.append(effect)

    class MayaButtonHoverFilter(QtCore.QObject):
        def __init__(self, control_widget, control_name, normal_color):
            super(MayaButtonHoverFilter, self).__init__(control_widget)
            self.control_widget = control_widget
            self.control_name = control_name
            self.normal_color = normal_color

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                cmds.iconTextButton(
                    self.control_name,
                    edit=True,
                    backgroundColor=(66.0 / 255.0,) * 3,
                )
            elif (
                event.type() == QtCore.QEvent.Leave
                and not self.control_widget.underMouse()
            ):
                cmds.iconTextButton(
                    self.control_name,
                    edit=True,
                    backgroundColor=self.normal_color,
                )
            return False

    for control_name, normal_color in (
        (BUTTON_RENDER_LOCATION, FIELD_COLOR),
        (BUTTON_TEMPLATE_FOLDER, APPLY_ROW_COLOR),
    ):
        control_widget = find_widget(control_name)
        if control_widget is None:
            continue
        hover_filter = MayaButtonHoverFilter(
            control_widget, control_name, normal_color
        )
        hover_targets = [control_widget]
        hover_targets.extend(control_widget.findChildren(QtWidgets.QWidget))
        for hover_target in hover_targets:
            hover_target.setMouseTracking(True)
            hover_target.installEventFilter(hover_filter)
        _ADDITIONAL_HOVER_FILTERS.append(hover_filter)


def _install_render_group_tooltips():
    """Move rows 2 and 3 help onto their number labels like row 1."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    class SectionTooltipFilter(QtCore.QObject):
        def __init__(self, widget, tooltip_html):
            super(SectionTooltipFilter, self).__init__(widget)
            self.widget = widget
            self.tooltip_html = tooltip_html

        def eventFilter(self, watched, event):
            if event.type() == QtCore.QEvent.Enter:
                if read_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, True):
                    position = self.widget.mapToGlobal(
                        QtCore.QPoint(0, self.widget.height())
                    )
                    QtWidgets.QToolTip.showText(
                        position,
                        self.tooltip_html,
                        self.widget,
                        QtCore.QRect(),
                        2147483647,
                    )
            elif event.type() == QtCore.QEvent.Leave:
                QtWidgets.QToolTip.hideText()
            return False

    for label_name, menu_name in (
        (STEP_LOW_GROUP, MENU_LOW_GROUP),
        (STEP_CURVES_GROUP, MENU_CURVES_GROUP),
    ):
        tooltip_html = cmds.optionMenu(menu_name, query=True, annotation=True)
        if not tooltip_html:
            continue
        cmds.text(label_name, edit=True, annotation=tooltip_html)
        cmds.optionMenu(menu_name, edit=True, annotation="")
        widget = find_widget(label_name, QtWidgets.QLabel)
        if widget is None:
            continue
        widget.setToolTip("")
        effect = SectionTooltipFilter(widget, tooltip_html)
        widget.setMouseTracking(True)
        widget.installEventFilter(effect)
        _ADDITIONAL_HOVER_FILTERS.append(effect)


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
        cmds.warning("[X-Gen HairCards Tools] Save Template failed: {}".format(error))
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
        cmds.warning("[X-Gen HairCards Tools] Save All Templates failed: {}".format(error))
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


def _selected_low_group():
    """Return the group with the meshes that receive the normal map."""
    low_group_name = cmds.optionMenu(MENU_LOW_GROUP, query=True, value=True)
    if not low_group_name or low_group_name == SELECT_GROUP_LABEL:
        raise RuntimeError("Select the Outliner group containing BAKE_NM_LOW.")
    low_group = _scene_transform_named(low_group_name)
    if not _mesh_shapes_under_group(low_group):
        raise RuntimeError(
            "No meshes were found under '{}'.".format(low_group_name)
        )
    return low_group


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


def _xgen_literal_number(value, attribute_name, description):
    """Resolve numeric XGen UI variables and simple arithmetic safely."""
    variables = {}
    statements = []
    for line in str(value).splitlines():
        # XGen's '#min,max' suffix is UI range metadata, not an expression.
        line = line.split("#", 1)[0]
        statements.extend(part.strip() for part in line.split(";") if part.strip())

    def evaluate(expression):
        expression = re.sub(
            r"\$([A-Za-z_]\w*)",
            lambda match: match.group(1),
            expression.strip(),
        )
        try:
            tree = ast.parse(expression, mode="eval")
        except (SyntaxError, ValueError):
            raise ValueError(expression)

        def visit(node):
            if isinstance(node, ast.Expression):
                return visit(node.body)
            if isinstance(node, ast.Constant) and isinstance(
                node.value, (int, float)
            ):
                return float(node.value)
            if isinstance(node, ast.Num):
                return float(node.n)
            if isinstance(node, ast.Name) and node.id in variables:
                return variables[node.id]
            if isinstance(node, ast.UnaryOp) and isinstance(
                node.op, (ast.UAdd, ast.USub)
            ):
                operand = visit(node.operand)
                return operand if isinstance(node.op, ast.UAdd) else -operand
            if isinstance(node, ast.BinOp) and isinstance(
                node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)
            ):
                left = visit(node.left)
                right = visit(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
                if isinstance(node.op, ast.Pow):
                    return left ** right
                return left % right
            raise ValueError(expression)

        return float(visit(tree))

    output_expression = None
    assignment_pattern = re.compile(
        r"^\$?([A-Za-z_]\w*)\s*=\s*(.+)$", re.DOTALL
    )
    for statement in statements:
        assignment = assignment_pattern.match(statement)
        if assignment:
            variables[assignment.group(1)] = evaluate(assignment.group(2))
        else:
            output_expression = statement
    try:
        if output_expression is not None:
            return evaluate(output_expression)
        if variables:
            return next(reversed(variables.values()))
        return float(str(value).strip())
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        raise RuntimeError(
            "Description '{}' uses a {} expression that cannot be resolved to "
            "one numeric value ({}). The curve-to-sweep conversion needs a "
            "single description-wide value for this setting.".format(
                description, attribute_name, value
            )
        )


def _parse_xgen_ramp(value, description):
    """Decode XGen's rampUI(x,value,interpolation:...) serialization."""
    serialized = str(value or "").strip()
    if not serialized.startswith("rampUI(") or not serialized.endswith(")"):
        raise RuntimeError(
            "Could not read the Width Ramp for description '{}' ({}).".format(
                description, serialized or "empty ramp"
            )
        )
    points = []
    for item in serialized[len("rampUI("):-1].split(":"):
        fields = item.split(",")
        if len(fields) != 3:
            raise RuntimeError(
                "Could not parse the Width Ramp for description '{}' ({}).".format(
                    description, serialized
                )
            )
        points.append((float(fields[0]), float(fields[1]), int(fields[2])))
    points.sort(key=lambda point: point[0])
    if len(points) < 2:
        raise RuntimeError(
            "The Width Ramp for description '{}' needs at least two points."
            .format(description)
        )
    return points


def _xgen_sweep_width_profile(palette, description):
    """Return the XGen width and its authored width/taper control points."""
    import xgenm as xg

    primitive = xg.getActive(palette, description, "Primitive")
    if primitive != "SplinePrimitive":
        raise RuntimeError(
            "Description '{}' uses '{}'; the curve-sweep method requires "
            "Spline primitives.".format(description, primitive)
        )

    width = _xgen_literal_number(
        xg.getAttr("width", palette, description, primitive),
        "Width",
        description,
    )
    taper = _xgen_literal_number(
        xg.getAttr("taper", palette, description, primitive),
        "Taper",
        description,
    )
    taper_start = _xgen_literal_number(
        xg.getAttr("taperStart", palette, description, primitive),
        "Taper Start",
        description,
    )
    ramp_points = _parse_xgen_ramp(
        xg.getAttr("widthRamp", palette, description, primitive),
        description,
    )
    if width <= 0.0:
        raise RuntimeError(
            "Description '{}' has a Width value of {}; it must be positive."
            .format(description, width)
        )

    # Preserve the authored XGen ramp controls instead of resampling them.
    # Sweep Mesh's regular polygon profile has a unit radius. XGen Width is a
    # cross-sectional diameter, so the Sweep Mesh profile scale is Width / 2.
    # Apply XGen's description-level taper to each authored Width Ramp control.
    ramp_controls = []
    for position, ramp_value, interpolation in ramp_points:
        if position <= taper_start:
            taper_value = 1.0
        elif taper_start >= 1.0:
            taper_value = 1.0
        else:
            taper_value = 1.0 - taper * (
                (position - taper_start) / (1.0 - taper_start)
            )
        ramp_controls.append(
            (position, max(0.0, ramp_value * taper_value), interpolation)
        )
    return width, ramp_controls


def _set_sweep_creator_width_and_taper(creator, width, ramp_controls):
    """Configure an eight-sided circular Sweep Mesh from the XGen strand data."""
    attributes = {
        "sweepProfileType": 0,
        "profilePolyType": 0,
        "profilePolySides": 8,
        "scaleProfileUniform": True,
        "scaleProfileX": width * 0.5,
        "taper": 1.0,
        "interpolationMode": 0,
        "interpolationPrecision": 100.0,
        "normalsSmoothing": 180.0,
        "createUVs": True,
    }
    for attribute, value in attributes.items():
        plug = "{}.{}".format(creator, attribute)
        if cmds.attributeQuery(attribute, node=creator, exists=True):
            cmds.setAttr(plug, value)

    ramp_attribute = "{}.taperCurve".format(creator)
    if not cmds.attributeQuery("taperCurve", node=creator, exists=True):
        raise RuntimeError(
            "Sweep Mesh creator '{}' has no taper curve attribute.".format(creator)
        )
    for index, (position, value, interpolation) in enumerate(ramp_controls):
        element = "{}[{}]".format(ramp_attribute, index)
        cmds.setAttr(element + ".taperCurve_Position", position)
        cmds.setAttr(element + ".taperCurve_FloatValue", value)
        cmds.setAttr(element + ".taperCurve_Interp", interpolation)


def _description_base_name(description):
    suffix = "_Description"
    if description.endswith(suffix):
        return description[:-len(suffix)]
    return description


def _curve_transforms_under(group):
    shapes = cmds.listRelatives(
        group,
        allDescendents=True,
        type="nurbsCurve",
        fullPath=True,
    ) or []
    transforms = set()
    for shape in shapes:
        if cmds.getAttr(shape + ".intermediateObject"):
            continue
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            transforms.add(parents[0])
    return sorted(transforms)


def _export_description_curves(palette, description, export_folder):
    """Temporarily switch a description to MEL output and export its curves."""
    import maya.mel as mel
    import xgenm as xg

    mel_renderer = "MelRenderer"
    original_renderer = xg.getActive(palette, description, "Renderer")
    expected_file = os.path.join(export_folder, description + ".mel")
    if os.path.isfile(expected_file):
        os.remove(expected_file)

    original_output_dir = None
    original_output_instances = None
    try:
        xg.setActive(palette, description, mel_renderer)
        # MelRenderer is not instantiated for every description until it is
        # activated. Query its saved settings afterward to avoid XGen
        # "Object not found" errors during startup.
        if xg.attrExists("outputDir", palette, description, mel_renderer):
            original_output_dir = xg.getAttr(
                "outputDir", palette, description, mel_renderer
            )
        if xg.attrExists("outputInstances", palette, description, mel_renderer):
            original_output_instances = xg.getAttr(
                "outputInstances", palette, description, mel_renderer
            )
        xg.setAttr(
            "outputDir",
            export_folder.replace("\\", "/"),
            palette,
            description,
            mel_renderer,
        )
        if xg.attrExists("outputInstances", palette, description, mel_renderer):
            xg.setAttr("outputInstances", "0", palette, description, mel_renderer)
        mel.eval('xgmMelRender -pb {{{}}}'.format(json.dumps(description)))
    finally:
        if original_output_dir is not None:
            xg.setAttr(
                "outputDir", original_output_dir, palette, description, mel_renderer
            )
        if original_output_instances is not None:
            xg.setAttr(
                "outputInstances",
                original_output_instances,
                palette,
                description,
                mel_renderer,
            )
        if original_renderer:
            xg.setActive(palette, description, original_renderer)

    if not os.path.isfile(expected_file):
        raise RuntimeError(
            "XGen did not create the expected curve file for '{}': {}".format(
                description, expected_file
            )
        )
    return expected_file


def _import_description_curves(mel_path, description, staging_group):
    """Source one XGen MEL export and place its curves in a named group."""
    import maya.mel as mel

    before = set(cmds.ls(assemblies=True, long=True) or [])
    escaped_path = mel_path.replace("\\", "/").replace('"', '\\"')
    mel.eval('source "{}"'.format(escaped_path))
    after = set(cmds.ls(assemblies=True, long=True) or [])
    new_roots = sorted(after - before)
    curve_roots = [root for root in new_roots if _curve_transforms_under(root)]
    if not curve_roots:
        raise RuntimeError(
            "The MEL export for '{}' did not create any NURBS curves.".format(
                description
            )
        )

    # XGen's MEL renderer normally creates one DescriptionDump group. If a Maya
    # version creates several roots, group them together to retain the same UI.
    desired_name = _description_base_name(description) + "_EXPORT_CURVES"
    if len(curve_roots) == 1:
        curve_group = cmds.rename(curve_roots[0], desired_name)
    else:
        curve_group = cmds.group(curve_roots, name=desired_name)
    curve_group = cmds.parent(curve_group, staging_group)[0]
    return curve_group


def _create_sweep_meshes_for_description(
    palette, description, curve_group, staging_group
):
    """Build and configure individual Sweep Mesh output for one description."""
    curve_transforms = _curve_transforms_under(curve_group)
    if not curve_transforms:
        raise RuntimeError(
            "No exported curves were found for description '{}'.".format(description)
        )

    width, ramp_controls = _xgen_sweep_width_profile(palette, description)
    before_shapes = set(cmds.ls(type="mesh", long=True) or [])
    before_creators = set(cmds.ls(type="sweepMeshCreator") or [])
    cmds.select(curve_transforms, replace=True)
    # Each description shares one numeric Width/Taper profile. A shared creator
    # keeps its sampled ramp on one node instead of duplicating it per strand.
    cmds.sweepMeshFromCurve(oneNodePerCurve=False)

    new_shapes = sorted(set(cmds.ls(type="mesh", long=True) or []) - before_shapes)
    mesh_transforms = set()
    for shape in new_shapes:
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            mesh_transforms.add(parents[0])
    creators = sorted(set(cmds.ls(type="sweepMeshCreator") or []) - before_creators)
    if not mesh_transforms or not creators:
        raise RuntimeError(
            "Sweep Mesh did not create meshes for description '{}'.".format(
                description
            )
        )

    for creator in creators:
        _set_sweep_creator_width_and_taper(creator, width, ramp_controls)

    group_name = _description_base_name(description) + "_SWEEP_MESHES"
    sweep_group = cmds.group(sorted(mesh_transforms), name=group_name)
    sweep_group = cmds.parent(sweep_group, staging_group)[0]
    return sweep_group


def _convert_to_sweep_geo(curves_group_name=None):
    """Export XGen descriptions as MEL curves and rebuild BAKE_NM_HIGH with sweeps."""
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

    export_folder = os.path.join(project_root(), "xgen", "export_curves")
    if not os.path.isdir(export_folder):
        os.makedirs(export_folder)

    if not cmds.pluginInfo("sweep.mll", query=True, loaded=True):
        cmds.loadPlugin("sweep.mll")

    if not curves_group_name and cmds.optionMenu(MENU_CURVES_GROUP, exists=True):
        curves_group_name = cmds.optionMenu(MENU_CURVES_GROUP, query=True, value=True)
    if not curves_group_name or curves_group_name == SELECT_GROUP_LABEL:
        curves_group_name = CURVES_GROUP_NAME

    # Build everything under a staging group first. Existing bake geometry is
    # left intact unless all descriptions export and produce configured sweeps.
    staging_group = cmds.group(empty=True, name="EXPORT_CURVES__STAGING#")
    try:
        exported_curves = [
            (
                description,
                _export_description_curves(
                    palette, description, export_folder
                ),
            )
            for description in descriptions
        ]
        # All descriptions have returned to their original Render operation
        # before any exported curve files are sourced into the scene.
        for description, mel_path in exported_curves:
            curve_group = _import_description_curves(
                mel_path, description, staging_group
            )
            _create_sweep_meshes_for_description(
                palette, description, curve_group, staging_group
            )

        staged_groups = cmds.listRelatives(
            staging_group, children=True, type="transform", fullPath=True
        ) or []
        sweep_groups = [
            child
            for child in staged_groups
            if _node_leaf_name(child).endswith("_SWEEP_MESHES")
        ]
        curve_groups = [
            child
            for child in staged_groups
            if _node_leaf_name(child).endswith("_EXPORT_CURVES")
        ]
        if len(sweep_groups) != len(descriptions):
            raise RuntimeError(
                "Created {} sweep groups for {} XGen descriptions.".format(
                    len(sweep_groups), len(descriptions)
                )
            )
        if len(curve_groups) != len(descriptions):
            raise RuntimeError(
                "Created {} curve groups for {} XGen descriptions.".format(
                    len(curve_groups), len(descriptions)
                )
            )

        existing_curve_roots = [
            path
            for path in (
                cmds.ls(curves_group_name, type="transform", long=True) or []
            )
            if _node_leaf_name(path) == curves_group_name
        ]
        if len(existing_curve_roots) > 1:
            raise RuntimeError(
                "The selected curve group name '{}' is ambiguous.".format(
                    curves_group_name
                )
            )

        # The user requested BAKE_NM_UV_PLANE2 remain as the only old child.
        preserved_plane = "BAKE_NM_UV_PLANE2"
        old_children = cmds.listRelatives(
            target_group, children=True, type="transform", fullPath=True
        ) or []
        for child in old_children:
            if _node_leaf_name(child) != preserved_plane:
                cmds.delete(child)

        for sweep_group in sweep_groups:
            cmds.parent(sweep_group, target_group)

        if existing_curve_roots:
            existing_curve_root = existing_curve_roots[0]
            previous_description_groups = [
                child
                for child in (
                    cmds.listRelatives(
                        existing_curve_root,
                        children=True,
                        type="transform",
                        fullPath=True,
                    )
                    or []
                )
                if _node_leaf_name(child).endswith("_EXPORT_CURVES")
            ]
            if previous_description_groups:
                cmds.delete(previous_description_groups)
            for curve_group in curve_groups:
                cmds.parent(curve_group, existing_curve_root)
        else:
            cmds.group(curve_groups, name=curves_group_name)
        cmds.delete(staging_group)
        _refresh_curves_group_menu()
        return True
    except Exception:
        if cmds.objExists(staging_group):
            cmds.delete(staging_group)
        raise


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
        raise RuntimeError("Select a valid normal-map antialiasing setting.")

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
                "[X-Gen HairCards Tools] Ignoring invalid render estimate history: "
                "{}"
            ).format(error)
        )
        return []
    if not isinstance(history, list):
        cmds.warning(
            "[X-Gen HairCards Tools] Render estimate history is not a list; "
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
            "[X-Gen HairCards Tools] Could not save render estimate history: {}"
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


def _write_tga_preview(tga_path, preview_path):
    """Convert a .tga texture to a temporary .png so Qt QPixmap can display it."""
    import shutil
    import subprocess

    py_exe = shutil.which("python") or shutil.which("py")
    if not py_exe:
        raise RuntimeError(
            "Could not find system python on PATH to preview '{}'.".format(tga_path)
        )
    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    code = (
        "import sys; from PIL import Image; "
        "Image.open(sys.argv[1]).convert('RGB').save(sys.argv[2], format='PNG')"
    )
    proc = subprocess.run(
        [py_exe, "-c", code, tga_path, preview_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=no_win,
    )
    if proc.returncode != 0 or not os.path.isfile(preview_path):
        raise RuntimeError(
            "Could not generate TGA preview for '{}': {}".format(
                tga_path, (proc.stdout or "").strip()
            )
        )


def _show_rendered_textures(rendered_textures):
    """Open the tabbed viewer with a tab for each finished render."""
    try:
        with tempfile.TemporaryDirectory(prefix="vfs_preview_") as preview_folder:
            entries = []
            for label, output_path in rendered_textures:
                entry = [label, output_path]
                lower_path = output_path.lower()
                if lower_path.endswith(".exr"):
                    preview_path = os.path.join(
                        preview_folder, "{}.png".format(len(entries))
                    )
                    try:
                        write_exr_preview(output_path, preview_path)
                        entry.append(preview_path)
                    except (OSError, RuntimeError) as error:
                        cmds.warning("[X-Gen HairCards Tools] {}".format(error))
                elif lower_path.endswith(".tga"):
                    preview_path = os.path.join(
                        preview_folder, "{}.png".format(len(entries))
                    )
                    try:
                        _write_tga_preview(output_path, preview_path)
                        entry.append(preview_path)
                    except (OSError, RuntimeError) as error:
                        cmds.warning("[X-Gen HairCards Tools] {}".format(error))
                entries.append(entry)
            show_texture_viewer(entries)
    except Exception as error:
        cmds.warning(
            "[X-Gen HairCards Tools] Could not open the texture viewer: {}".format(
                error
            )
        )


def _render_textures_from_window(*_):
    geometry_created = False
    normal_map_created = False
    color_variation_created = False
    opacity_map_created = False
    hair_display_created = False
    monitor = None
    bake_seconds = None
    arnold_render_seconds = None
    try:
        from characters.build_hair_display import OUT_TGA as HAIR_DISPLAY_TGA

        normal_output_path = _normal_map_output_path()
        color_output_path = _color_variation_output_path()
        opacity_output_path = _opacity_map_output_path()
        hair_display_output_path = str(HAIR_DISPLAY_TGA)
        source_group = _scene_transform_named(GEO_GROUP_NAME)
        render_options = confirm_render_textures_run(
            normal_output_path,
            color_output_path,
            opacity_output_path,
            hair_display_output_path,
        )
        if render_options is None:
            return
        (
            convert_to_geometry,
            render_normal_map,
            render_color_variation_enabled,
            render_opacity_enabled,
            render_hair_display_enabled,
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
            resolution, antialiasing, antialiasing_label = (
                _selected_normal_map_settings()
            )
            low_group = _selected_low_group()
            baker_python = maya_bake_bridge.require_baker()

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
                    "label": "NORMAL MAP (gpu baker)",
                    "settings": "{} \u00d7 {} / {}".format(
                        resolution,
                        resolution,
                        "Antialiasing {}".format(antialiasing_label),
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
        if render_hair_display_enabled:
            monitor_stages.append(
                {
                    "key": "hair_display",
                    "label": "GSCT_HairDisplay (photocraft)",
                    "settings": "PhotoCraft CLI / 32-bit TGA",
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
        if convert_to_geometry:
            monitor.start_conversion()
            curves_group_selection = cmds.optionMenu(
                MENU_CURVES_GROUP, query=True, value=True
            )
            _convert_to_sweep_geo(curves_group_selection)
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
                    "[X-Gen HairCards Tools] Could not inspect source geometry "
                    "for the time estimate; using the low-confidence baseline: "
                    "{}"
                ).format(estimate_error)
            )
            source_face_count = 0

        stage_estimates = {}
        if render_normal_map:
            normal_work_units = normal_map_work_units(
                resolution,
                antialiasing,
                source_face_count,
            )
            normal_estimate_history = _read_render_estimate_history()
            stage_estimates["normal"] = estimate_duration_seconds(
                normal_work_units,
                normal_estimate_history,
                GPU_BAKE_FIRST_RUN_SECONDS / normal_work_units,
            )
        if render_color_variation_enabled or render_opacity_enabled:
            arnold_estimate_history = _read_render_estimate_history(
                OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY
            )
            for key, stage_resolution, stage_camera_aa, enabled in (
                (
                    "color",
                    color_arnold_resolution,
                    color_camera_aa,
                    render_color_variation_enabled,
                ),
                (
                    "opacity",
                    opacity_arnold_resolution,
                    opacity_camera_aa,
                    render_opacity_enabled,
                ),
            ):
                if not enabled:
                    continue
                work_units = arnold_render_work_units(
                    stage_resolution,
                    stage_camera_aa,
                    source_face_count,
                )
                stage_estimates[key] = estimate_duration_seconds(
                    work_units,
                    arnold_estimate_history,
                    ARNOLD_INITIAL_SECONDS_PER_WORK_UNIT,
                )
        monitor.set_stage_estimates(stage_estimates)

        if _finish_if_render_canceled(
            monitor,
            bake_seconds,
            arnold_render_seconds,
        ):
            return

        if render_normal_map:
            monitor.start_texture("normal", *stage_estimates["normal"])
            bake_started = time.perf_counter()
            cmds.waitCursor(state=True)
            try:
                baked = maya_bake_bridge.bake_groups(
                    baker_python,
                    source_group,
                    low_group,
                    normal_output_path,
                    resolution,
                    antialiasing,
                    monitor.is_cancel_requested,
                )
            finally:
                cmds.waitCursor(state=False)
                bake_seconds = time.perf_counter() - bake_started

            if not baked:
                _finish_if_render_canceled(
                    monitor,
                    bake_seconds,
                    arnold_render_seconds,
                )
                return
            if (
                not os.path.isfile(normal_output_path)
                or os.path.getsize(normal_output_path) == 0
            ):
                raise RuntimeError(
                    "The GPU baker did not create the normal map at '{}'.".format(
                        normal_output_path
                    )
                )

            _record_render_estimate(
                normal_work_units, bake_seconds, normal_estimate_history
            )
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

        if render_hair_display_enabled:
            import maya.utils
            import shutil
            import subprocess
            import threading

            monitor.start_texture(
                "hair_display",
                32,
                "Baseline timing (~32s)",
            )
            monitor.set_phase(
                "hair_display",
                "Building GSCT_HairDisplay.tga with PhotoCraft CLI",
            )
            hair_script_path = os.path.normpath(
                os.path.join(
                    os.path.dirname(os.path.dirname(__file__)),
                    "build_hair_display.py",
                )
            )
            py_exe = shutil.which("python") or shutil.which("py")
            if not py_exe:
                raise RuntimeError(
                    "Could not find system python on PATH to run build_hair_display.py."
                )
            no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                [py_exe, "-u", hair_script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=no_win,
            )
            log_lines = []

            def _drain_hair_stdout():
                for raw_line in proc.stdout:
                    text = raw_line.rstrip()
                    if text:
                        log_lines.append(text)
                        maya.utils.executeDeferred(
                            lambda t=text: print("[HairTex] " + t)
                        )

            drain_thread = threading.Thread(
                target=_drain_hair_stdout, daemon=True
            )
            drain_thread.start()
            qt_app = load_qt().QtWidgets.QApplication.instance()
            while proc.poll() is None:
                if monitor.is_cancel_requested():
                    proc.terminate()
                    break
                if qt_app is not None:
                    qt_app.processEvents()
                time.sleep(0.05)
            drain_thread.join(timeout=5)
            if _finish_if_render_canceled(
                monitor,
                bake_seconds,
                arnold_render_seconds,
            ):
                return
            if proc.returncode != 0:
                raise RuntimeError(
                    "GSCT_HairDisplay (photocraft) failed with exit code {}.".format(
                        proc.returncode
                    )
                )
            if not os.path.isfile(hair_display_output_path):
                raise RuntimeError(
                    "PhotoCraft did not write '{}'.".format(
                        hair_display_output_path
                    )
                )
            hair_display_created = True
            monitor.complete_texture("hair_display")

        completed_outputs = []
        rendered_textures = []
        if render_normal_map:
            completed_outputs.append("normal map")
            rendered_textures.append(("Normal Map", normal_output_path))
        if render_color_variation_enabled:
            completed_outputs.append("color variation")
            rendered_textures.append(("Color Variation", color_output_path))
        if render_opacity_enabled:
            completed_outputs.append("opacity map")
            rendered_textures.append(("Opacity Map", opacity_output_path))
        if render_hair_display_enabled:
            completed_outputs.append("GSCT_HairDisplay")
            rendered_textures.append(("GSCT_HairDisplay", hair_display_output_path))
        try:
            monitor.finish(
                True,
                "Complete: selected texture(s) are ready.",
                bake_seconds=bake_seconds,
                render_seconds=arnold_render_seconds,
            )
        except OSError as monitor_error:
            cmds.warning(
                "[X-Gen HairCards Tools] Could not update the render monitor: "
                "{}".format(monitor_error)
            )
        show_completion_message(
            "Rendered {}.".format(" and ".join(completed_outputs))
        )
        _show_rendered_textures(rendered_textures)
        print("TASK COMPLETED")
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
                    "[X-Gen HairCards Tools] Could not update the render monitor: "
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
        if hair_display_created:
            message += "\n\nThe GSCT_HairDisplay.tga remains in sourceimages."
        cmds.warning("[X-Gen HairCards Tools] Render Textures failed: {}".format(error))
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


def _open_template_folder_from_window(*_):
    folder_path = templates_folder()
    try:
        if not os.path.isdir(folder_path):
            os.makedirs(folder_path)
        qt = load_qt()
        opened = qt.QtGui.QDesktopServices.openUrl(
            qt.QtCore.QUrl.fromLocalFile(folder_path)
        )
        if not opened:
            raise OSError("Could not open the template folder.")
    except OSError as error:
        cmds.warning(
            "[X-Gen HairCards Tools] Open template folder failed: {}".format(error)
        )
        show_message("Open Folder Error", str(error), icon="critical")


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
            "[X-Gen HairCards Tools] Select render folder failed: {}".format(error)
        )
        show_message("Render Folder Error", str(error), icon="critical")


def _install_plugins_from_window(*_):
    maya_bake_bridge.install_plugins()


def _refresh_scene_ui(*_):
    try:
        refresh_scene_dropdowns()
        _refresh_render_group_menus()
    finally:
        _refresh_render_folder_display()


def workspace_ui_script():
    return (
        "from characters import xgen_haircards_tool; " "xgen_haircards_tool._build_ui()"
    )


def show():
    """Open or restore the dockable X-Gen HairCards Tools panel."""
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
    name,
    label,
    background_color,
    tooltip,
    command,
    pressed_color,
    hover_color,
    hover_border_color=None,
    pressed_border_color=None,
    text_color="rgb(0, 0, 0)",
    hover_text_color=None,
    text_align="center",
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
        text_color=text_color,
        hover_text_color=hover_text_color,
        pressed_text_color="white",
        text_align=text_align,
        hover_border_color=hover_border_color,
        pressed_border_color=pressed_border_color,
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


def _refresh_outliner_group_menu(
    menu_name,
    option_var_name,
    default_name,
    curves_only=False,
):
    if not cmds.optionMenu(menu_name, exists=True):
        return

    group_names = scene_group_names()
    if curves_only:
        group_names = [
            name
            for name in group_names
            if name == CURVES_GROUP_NAME or _curve_transforms_under(name)
        ]
        if CURVES_GROUP_NAME not in group_names:
            group_names.append(CURVES_GROUP_NAME)
            group_names.sort(key=str.lower)
    for item in cmds.optionMenu(
        menu_name, query=True, itemListLong=True
    ) or []:
        cmds.deleteUI(item)

    if not group_names:
        cmds.menuItem(label=SELECT_GROUP_LABEL, parent=menu_name)
        cmds.optionMenu(
            menu_name,
            edit=True,
            value=SELECT_GROUP_LABEL,
            enable=False,
        )
        set_dropdown_placeholder_color(menu_name, SELECT_GROUP_LABEL)
        return

    for name in group_names:
        cmds.menuItem(label=name, parent=menu_name)

    saved_value = read_option_var_string(option_var_name, default_name)
    if saved_value in group_names:
        selected_value = saved_value
    elif default_name in group_names:
        selected_value = default_name
    else:
        selected_value = group_names[0]
    cmds.optionMenu(
        menu_name,
        edit=True,
        value=selected_value,
        enable=True,
    )
    set_dropdown_placeholder_color(menu_name, SELECT_GROUP_LABEL)


def _refresh_low_group_menu(*_):
    _refresh_outliner_group_menu(
        MENU_LOW_GROUP,
        OPTION_VAR_LOW_GROUP,
        NORMAL_BAKE_TARGET_GROUP_NAME,
    )


def _refresh_curves_group_menu(*_):
    _refresh_outliner_group_menu(
        MENU_CURVES_GROUP,
        OPTION_VAR_CURVES_GROUP,
        CURVES_GROUP_NAME,
    )


def _refresh_render_group_menus():
    _refresh_low_group_menu()
    _refresh_curves_group_menu()


def _persist_outliner_group_selection(menu_name, option_var_name):
    value = cmds.optionMenu(menu_name, query=True, value=True)
    set_dropdown_placeholder_color(menu_name, SELECT_GROUP_LABEL)
    if value and value != SELECT_GROUP_LABEL:
        write_option_var_string(option_var_name, value)


def _persist_low_group_selection(*_):
    _persist_outliner_group_selection(MENU_LOW_GROUP, OPTION_VAR_LOW_GROUP)


def _persist_curves_group_selection(*_):
    _persist_outliner_group_selection(MENU_CURVES_GROUP, OPTION_VAR_CURVES_GROUP)


def build_ui():
    # Maya may rebuild retained workspace controls and run the shelf command too.
    for child in cmds.layout(WORKSPACE_CONTROL_NAME, query=True, childArray=True) or []:
        cmds.deleteUI(child)
    cmds.setParent(WORKSPACE_CONTROL_NAME)
    cmds.columnLayout(
        adjustableColumn=True,
        rowSpacing=0,
        columnAttach=("both", 4),
        columnOffset=("right", 1),
    )
    cmds.tabLayout(
        TAB_LAYOUT_NAME,
        innerMarginWidth=0,
        innerMarginHeight=0,
        childResizable=True,
    )
    cmds.scrollLayout(
        CREATE_SCROLL_LAYOUT_NAME,
        horizontalScrollBarThickness=0,
        verticalScrollBarThickness=16,
        childResizable=True,
    )
    cmds.columnLayout(
        adjustableColumn=True,
        rowSpacing=0,
        columnAttach=("both", 4),
        columnOffset=("right", 1),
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
        backgroundColor=APPLY_ROW_COLOR,
    )
    _step_number(STEP_1, 1)
    cmds.iconTextButton(
        BUTTON_TEMPLATE_FOLDER,
        style="iconOnly",
        image="folder-closed.png",
        width=22,
        height=FIELD_HEIGHT,
        backgroundColor=APPLY_ROW_COLOR,
        annotation=_tooltip(220, "Open the <b><i>XGen template folder</i></b>."),
        command=_open_template_folder_from_window,
    )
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
        columnWidth5=(ROW_NUMBER_WIDTH, 30, 64, 18, 64),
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
    _action_button(
        BUTTON_INSTALL_PLUGINS,
        "INSTALL PLUGINS",
        (0.28, 0.19, 0.35),
        _tooltip(
            235,
            "<b><i>Installs</i></b> the Python packages the<br>"
            "<b><i>GPU Baker</i></b> needs for the Normal Map.",
            "Only needed <b><i>once per computer</i></b>.<br>"
            "Progress shows in a PowerShell window.",
        ),
        _install_plugins_from_window,
        pressed_color=(52, 34, 68),
        hover_color=(104, 72, 130),
        text_color="rgb(153, 153, 153)",
        hover_text_color="white",
    )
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
        STEP_LOW_GROUP,
        2,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_LOW_GROUP,
        _persist_low_group_selection,
        _refresh_low_group_menu,
        _tooltip(
            235,
            "<b><i>Select the Outliner group</i></b> containing<br>"
            "the <b><i>BAKE_NM_LOW</i></b> normal-map target mesh.",
        ),
    )
    cmds.setParent("..")
    _refresh_low_group_menu()

    _begin_step_row(
        STEP_CURVES_GROUP,
        3,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_CURVES_GROUP,
        _persist_curves_group_selection,
        _refresh_curves_group_menu,
        _tooltip(
            235,
            "<b><i>Select the Outliner group</i></b> for exported<br>"
            "<b><i>Description Curves</i></b>. If fresh conversion is<br>"
            "enabled, the tool replaces its generated description groups.",
        ),
    )
    cmds.setParent("..")
    _refresh_curves_group_menu()

    _begin_step_row(
        STEP_9,
        4,
        row_color=(0.31, 0.19, 0.40),
        number_color=(0.69, 0.42, 0.88),
    )
    _dropdown(
        MENU_SAMPLING_QUALITY,
        persist_sampling_quality_selection,
        refresh_sampling_quality_menu,
        _tooltip(
            235,
            "<b><i>Choose</i></b> the GPU Baker<br>"
            "<b><i>Antialiasing</i></b> from Preview to High.<br>"
            "This setting only affects Normal Map creation.",
        ),
    )
    cmds.setParent("..")
    refresh_sampling_quality_menu()

    _begin_step_row(
        STEP_8,
        5,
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
            "This sets the size for the GPU Baker and Arnold.",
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
        6,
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
        command=lambda *_: _open_path_in_explorer(
            read_option_var_string(OPTION_VAR_RENDER_FOLDER)
        ),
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
    _install_render_group_hover_effects()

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
            "using the render size and GPU Baker antialiasing.<br>"
            "<b><i>Step 2: Color Variation</i></b> Assign the<br>"
            "color-variation material, hide the bake plane,<br>"
            "and render an Arnold EXR with the configured<br>"
            "camera/pass.<br>"
            "Choose either or both textures in the confirmation dialog.",
        ),
        _render_textures_from_window,
        pressed_color=(76, 42, 104),
        hover_color=(197, 76, 255),
    )

    # GS Curve Tools loader & launcher section
    cmds.separator(height=4, style="none")
    cmds.separator(style="single", height=5)
    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=2,
        adjustableColumn=2,
        columnWidth2=(22, WINDOW_CONTENT_WIDTH - 22),
        columnAttach2=("both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=(0.25, 0.25, 0.25),
    )
    cmds.iconTextButton(
        BUTTON_GS_CURVETOOLS_FOLDER,
        style="iconOnly",
        image="folder-closed.png",
        width=22,
        height=FIELD_HEIGHT,
        backgroundColor=(0.25, 0.25, 0.25),
        annotation=_tooltip(
            235,
            "<b><i>Opens</i></b> the selected <b><i>GS Curve Tools .mod</i></b><br>"
            "folder in Windows Explorer, or prompts to pick it.",
        ),
        command=_on_gs_curvetools_folder_clicked,
    )
    cmds.iconTextButton(
        BUTTON_GS_CURVETOOLS_LOCATION,
        style="textOnly",
        label=GS_CURVETOOLS_PLACEHOLDER,
        height=FIELD_HEIGHT,
        align="left",
        backgroundColor=FIELD_COLOR,
        annotation=read_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH) or "",
        command=_choose_gs_curvetools_mod,
    )
    cmds.setParent("..")

    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_GS_CURVETOOLS,
        "GS CURVE TOOLS",
        (0.78, 0.78, 0.78),
        _tooltip(
            235,
            "<b><i>Launches</i></b> the <b><i>GS Curve Tools</i></b> UI.<br>"
            "Select a valid <b><i>.mod</i></b> file above to enable.",
        ),
        _launch_gs_curvetools,
        pressed_color=(45, 45, 45),
        hover_color=(255, 255, 255),
        text_align="center",
    )
    _refresh_gs_curvetools_ui()

    cmds.setParent("..")
    cmds.setParent("..")

    cmds.scrollLayout(
        EXPORT_SCROLL_LAYOUT_NAME,
        horizontalScrollBarThickness=0,
        verticalScrollBarThickness=16,
        childResizable=True,
    )
    cmds.columnLayout(
        adjustableColumn=True,
        rowSpacing=0,
        columnAttach=("both", 4),
        columnOffset=("right", 1),
    )

    # SF6 Mod Files workflow: 4 persistent path selectors + SF6 TEXTURES button
    cmds.separator(height=4, style="none")
    cmds.separator(style="single", height=5)
    for step_ctrl, number, icon_ctrl, loc_ctrl, placeholder, path_var, hist_var, is_file, caption, help_html in _sf6_path_row_specs():
        _build_sf6_path_row(
            step_ctrl,
            number,
            icon_ctrl,
            loc_ctrl,
            placeholder,
            path_var,
            hist_var,
            is_file,
            caption,
            help_html,
        )

    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_CREATE_SF6_MOD_FILES,
        "SF6 TEXTURES",
        (0.42, 0.84, 0.88),
        _tooltip(
            270,
            "Opens the <b><i>SF6 Mod Files</i></b> options popup.<br>"
            "<b><i>Step 1: Repack</i></b> Updates the <b><i>.sbs</i></b> graph<br>"
            "and exports packed EXR maps via Substance Designer CLI.<br>"
            "<b><i>Step 2: Convert</i></b> Converts EXRs to SF6<br>"
            "<b><i>.241101895</i></b> via headless Noesis (<code>-b</code>).<br>"
            "<b><i>Step 3: Copy</i></b> Overwrites the converted files<br>"
            "into the Fluffy Mod Manager folder.",
        ),
        _create_sf6_mod_files_from_window,
        pressed_color=(31, 62, 65),
        hover_color=(156, 255, 252),
        text_align="center",
    )

    cmds.separator(height=4, style="none")
    cmds.separator(style="single", height=5)
    _build_sf6_group_menu_row(
        STEP_SF6_HAIR_EXPORT_GROUP,
        1,
        MENU_SF6_HAIR_EXPORT_GROUP,
        _refresh_sf6_hair_export_group_menu,
        _persist_sf6_hair_export_group,
        SF6_HAIR_LIGHT_BLUE_ROW_COLOR,
        SF6_HAIR_LIGHT_BLUE_ACCENT_COLOR,
        _tooltip(
            245,
            "<b><i>Select</i></b> the top-level Outliner group containing "
            "the hair cards to export.",
        ),
    )
    _build_sf6_path_row(
        STEP_SF6_HAIR_RIG_FILE,
        2,
        BUTTON_SF6_HAIR_RIG_FOLDER,
        BUTTON_SF6_HAIR_RIG_LOCATION,
        SF6_HAIR_RIG_PLACEHOLDER,
        OPTION_VAR_SF6_HAIR_RIG_PATH,
        OPTION_VAR_SF6_HAIR_RIG_HISTORY,
        True,
        "Select Hair Rig Maya ASCII File",
        _tooltip(
            245,
            "<b><i>Select</i></b> the Maya ASCII <b><i>.ma</i></b> hair rig "
            "to update.<br>"
            "The result is saved as the next numbered sibling file.",
        ),
        file_filter="Maya ASCII (*.ma)",
    )
    _build_sf6_hair_part_name_row()

    cmds.separator(style="single", height=5)
    _build_sf6_group_menu_row(
        STEP_SF6_HAIR_RIG_JOINT,
        4,
        MENU_SF6_HAIR_RIG_JOINT,
        _refresh_sf6_hair_rig_joint_menu,
        _persist_sf6_hair_rig_joint,
        SF6_GEOMETRY_ROW_COLOR,
        SF6_GEOMETRY_ACCENT_COLOR,
        _tooltip(
            245,
            "<b><i>Choose</i></b> a joint from the selected hair rig.<br>"
            "The hair-card vertices are weighted 100% to this joint.",
        ),
    )

    cmds.separator(style="single", height=5)
    _build_sf6_group_menu_row(
        STEP_SF6_UNIFIED_NORMALS_GROUP,
        5,
        MENU_SF6_UNIFIED_NORMALS_GROUP,
        _refresh_sf6_unified_normals_group_menu,
        _persist_sf6_unified_normals_group,
        SF6_HAIR_HUE_25_ROW_COLOR,
        SF6_HAIR_HUE_25_ACCENT_COLOR,
        _tooltip(
            245,
            "<b><i>Select</i></b> the top-level group containing the single "
            "sphere used as the vertex-normal source.",
        ),
    )

    cmds.separator(style="single", height=5)
    for (
        step_ctrl,
        number,
        icon_ctrl,
        loc_ctrl,
        placeholder,
        path_var,
        hist_var,
        is_file,
        caption,
        help_html,
        file_filter,
    ) in _sf6_geometry_path_row_specs():
        _build_sf6_path_row(
            step_ctrl,
            number,
            icon_ctrl,
            loc_ctrl,
            placeholder,
            path_var,
            hist_var,
            is_file,
            caption,
            help_html,
            file_filter=file_filter,
        )

    cmds.separator(height=3, style="none")
    _action_button(
        BUTTON_SF6_GEOMETRY,
        "SF6 GEOMETRY",
        SF6_HAIR_HUE_50_ACCENT_COLOR,
        _tooltip(
            290,
            "Exports and replaces hair-card geometry in a numbered Maya rig copy, "
            "binds it to the selected skeleton joint, and transfers unified "
            "sphere normals.<br>"
            "The existing Noesis conversion and Blender RE Mesh steps remain "
            "available below.",
        ),
        _show_sf6_geometry_options,
        pressed_color=SF6_HAIR_HUE_50_BUTTON_PRESSED_COLOR,
        hover_color=SF6_HAIR_HUE_50_BUTTON_HOVER_COLOR,
        hover_border_color=SF6_HAIR_HUE_50_BUTTON_HOVER_BORDER_COLOR,
        pressed_border_color=SF6_HAIR_HUE_50_BUTTON_PRESSED_BORDER_COLOR,
        text_align="center",
    )

    cmds.separator(style="single", height=5)
    for (
        icon_ctrl,
        loc_ctrl,
        placeholder,
        path_var,
        hist_var,
        path_number,
    ) in _sf6_export_path_row_specs():
        _build_sf6_path_row(
            None,
            None,
            icon_ctrl,
            loc_ctrl,
            placeholder,
            path_var,
            hist_var,
            False,
            "Select Export Folder {}".format(path_number),
            _tooltip(
                245,
                "<b><i>Select</i></b> the folder for export path {}.<br>"
                "Right-click the path box for saved history.".format(path_number),
            ),
            show_number=False,
        )

    install_step_hover_effects()
    cmds.setParent("..")
    cmds.setParent("..")
    cmds.tabLayout(
        TAB_LAYOUT_NAME,
        edit=True,
        tabLabel=(
            (CREATE_SCROLL_LAYOUT_NAME, "Create"),
            (EXPORT_SCROLL_LAYOUT_NAME, "Export"),
        ),
    )

    try:
        qt = load_qt()
        for layout_name in (
            CREATE_SCROLL_LAYOUT_NAME,
            EXPORT_SCROLL_LAYOUT_NAME,
        ):
            scroll_widget = find_widget(layout_name)
            if scroll_widget is None:
                continue
            for scroll_area in [scroll_widget] + scroll_widget.findChildren(
                qt.QtWidgets.QScrollArea
            ):
                if isinstance(scroll_area, qt.QtWidgets.QScrollArea):
                    policy = getattr(qt.QtCore.Qt, "ScrollBarAlwaysOff", None)
                    if policy is None:
                        policy = qt.QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                    scroll_area.setHorizontalScrollBarPolicy(policy)
    except Exception:
        pass

    cmds.setParent("..")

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
        label="v1.04",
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
    _install_render_group_tooltips()
    set_footer_text_color()
    cmds.setParent("..")
    set_workspace_control_fixed_width()


def _toggle_tooltips_from_window(*_):
    new_state = not read_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, True)
    write_option_var_bool(OPTION_VAR_TOOLTIPS_ENABLED, new_state)
    apply_tooltips_enabled(new_state)
    for hover_filter in _ADDITIONAL_HOVER_FILTERS:
        if not getattr(hover_filter, "toggle_with_tooltips", False):
            continue
        hovered = new_state and hover_filter.widget.underMouse()
        hover_filter.widget.setStyleSheet(
            hover_filter.hover_style if hovered else hover_filter.normal_style
        )
    show_completion_message("Tooltips: {}.".format("ON" if new_state else "OFF"))


def _build_sf6_group_menu_row(
    step_control,
    number,
    menu_name,
    refresh_command,
    change_command,
    row_color,
    number_color,
    tooltip,
):
    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=2,
        adjustableColumn=2,
        columnWidth2=(
            ROW_NUMBER_WIDTH,
            WINDOW_CONTENT_WIDTH - ROW_NUMBER_WIDTH,
        ),
        columnAttach2=("both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=row_color,
    )
    _step_number(step_control, number, number_color=number_color)
    cmds.text(step_control, edit=True, font="boldLabelFont", annotation=tooltip)
    cmds.optionMenu(
        menu_name,
        height=FIELD_HEIGHT,
        backgroundColor=FIELD_COLOR,
        annotation=tooltip,
        beforeShowPopup=refresh_command,
        changeCommand=change_command,
    )
    cmds.setParent("..")
    refresh_command()


def _refresh_sf6_group_menu(menu_name, placeholder, option_var_name):
    if not cmds.optionMenu(menu_name, exists=True):
        return []
    for item in cmds.optionMenu(menu_name, query=True, itemListLong=True) or []:
        cmds.deleteUI(item)

    group_names = scene_group_names()
    cmds.menuItem(
        label=placeholder,
        parent=menu_name,
        enable=False,
    )
    for group_name in group_names:
        cmds.menuItem(label=group_name, parent=menu_name)

    saved_group = read_option_var_string(option_var_name)
    selected_group = saved_group if saved_group in group_names else placeholder
    cmds.optionMenu(
        menu_name,
        edit=True,
        value=selected_group,
        enable=bool(group_names),
    )
    set_dropdown_placeholder_color(menu_name, placeholder)
    return group_names


def _refresh_sf6_hair_export_group_menu(*_):
    _refresh_sf6_group_menu(
        MENU_SF6_HAIR_EXPORT_GROUP,
        SF6_HAIR_EXPORT_GROUP_PLACEHOLDER,
        OPTION_VAR_SF6_HAIR_EXPORT_GROUP,
    )


def _persist_sf6_group_menu(menu_name, placeholder, option_var_name):
    selected_group = cmds.optionMenu(menu_name, query=True, value=True)
    set_dropdown_placeholder_color(menu_name, placeholder)
    if selected_group and selected_group != placeholder:
        write_option_var_string(option_var_name, selected_group)


def _persist_sf6_hair_export_group(*_):
    _persist_sf6_group_menu(
        MENU_SF6_HAIR_EXPORT_GROUP,
        SF6_HAIR_EXPORT_GROUP_PLACEHOLDER,
        OPTION_VAR_SF6_HAIR_EXPORT_GROUP,
    )


def _refresh_sf6_unified_normals_group_menu(*_):
    _refresh_sf6_group_menu(
        MENU_SF6_UNIFIED_NORMALS_GROUP,
        SF6_UNIFIED_NORMALS_GROUP_PLACEHOLDER,
        OPTION_VAR_SF6_UNIFIED_NORMALS_GROUP,
    )


def _persist_sf6_unified_normals_group(*_):
    _persist_sf6_group_menu(
        MENU_SF6_UNIFIED_NORMALS_GROUP,
        SF6_UNIFIED_NORMALS_GROUP_PLACEHOLDER,
        OPTION_VAR_SF6_UNIFIED_NORMALS_GROUP,
    )


def _refresh_sf6_hair_rig_joint_menu(*_):
    if not cmds.optionMenu(MENU_SF6_HAIR_RIG_JOINT, exists=True):
        return []
    for item in cmds.optionMenu(
        MENU_SF6_HAIR_RIG_JOINT,
        query=True,
        itemListLong=True,
    ) or []:
        cmds.deleteUI(item)

    rig_path = read_option_var_string(OPTION_VAR_SF6_HAIR_RIG_PATH)
    joint_paths = []
    if rig_path:
        try:
            from characters import sf6_haircards_export

            joint_paths = sf6_haircards_export.list_rig_joints(rig_path)
        except (OSError, RuntimeError, ValueError) as error:
            cmds.warning(
                "[X-Gen HairCards Tools] Could not read joints from the Hair Rig: "
                "{}".format(error)
            )

    cmds.menuItem(
        label=SF6_HAIR_RIG_JOINT_PLACEHOLDER,
        parent=MENU_SF6_HAIR_RIG_JOINT,
        enable=False,
    )
    for joint_path in joint_paths:
        cmds.menuItem(
            label=joint_path,
            parent=MENU_SF6_HAIR_RIG_JOINT,
        )

    saved_joint = read_option_var_string(OPTION_VAR_SF6_HAIR_RIG_JOINT)
    selected_joint = saved_joint if saved_joint in joint_paths else (
        SF6_HAIR_RIG_JOINT_PLACEHOLDER
    )
    cmds.optionMenu(
        MENU_SF6_HAIR_RIG_JOINT,
        edit=True,
        value=selected_joint,
        enable=bool(joint_paths),
    )
    set_dropdown_placeholder_color(
        MENU_SF6_HAIR_RIG_JOINT,
        SF6_HAIR_RIG_JOINT_PLACEHOLDER,
    )
    return joint_paths


def _persist_sf6_hair_rig_joint(*_):
    selected_joint = cmds.optionMenu(
        MENU_SF6_HAIR_RIG_JOINT,
        query=True,
        value=True,
    )
    set_dropdown_placeholder_color(
        MENU_SF6_HAIR_RIG_JOINT,
        SF6_HAIR_RIG_JOINT_PLACEHOLDER,
    )
    if selected_joint and selected_joint != SF6_HAIR_RIG_JOINT_PLACEHOLDER:
        write_option_var_string(OPTION_VAR_SF6_HAIR_RIG_JOINT, selected_joint)


def _persist_sf6_hair_part_name(*_):
    write_option_var_string(
        OPTION_VAR_SF6_HAIR_PART_NAME,
        cmds.textField(FIELD_SF6_HAIR_PART_NAME, query=True, text=True).strip(),
    )


def _build_sf6_hair_part_name_row():
    tooltip = _tooltip(
        245,
        "<b><i>Enter</i></b> the exact rig geometry name to replace.<br>"
        "The imported hair-card group will be renamed to match.",
    )
    cmds.separator(height=3, style="none")
    cmds.rowLayout(
        numberOfColumns=2,
        adjustableColumn=2,
        columnWidth2=(
            ROW_NUMBER_WIDTH,
            WINDOW_CONTENT_WIDTH - ROW_NUMBER_WIDTH,
        ),
        columnAttach2=("both", "both"),
        height=FIELD_ROW_HEIGHT,
        backgroundColor=SF6_HAIR_LIGHT_BLUE_ROW_COLOR,
    )
    _step_number(
        STEP_SF6_HAIR_PART_NAME,
        3,
        number_color=SF6_HAIR_LIGHT_BLUE_ACCENT_COLOR,
    )
    cmds.text(
        STEP_SF6_HAIR_PART_NAME,
        edit=True,
        font="boldLabelFont",
        annotation=tooltip,
    )
    cmds.textField(
        FIELD_SF6_HAIR_PART_NAME,
        text=read_option_var_string(OPTION_VAR_SF6_HAIR_PART_NAME),
        placeholderText=SF6_HAIR_PART_NAME_PLACEHOLDER,
        height=FIELD_HEIGHT,
        backgroundColor=FIELD_COLOR,
        annotation=tooltip,
        changeCommand=_persist_sf6_hair_part_name,
    )
    cmds.setParent("..")


def _sf6_path_row_specs():
    return (
        (
            STEP_SF6_NOESIS_INSTALL,
            1,
            BUTTON_SF6_NOESIS_INSTALL_FOLDER,
            BUTTON_SF6_NOESIS_INSTALL_LOCATION,
            SF6_NOESIS_INSTALL_PLACEHOLDER,
            OPTION_VAR_SF6_NOESIS_INSTALL_PATH,
            OPTION_VAR_SF6_NOESIS_INSTALL_HISTORY,
            False,
            "Select Noesis Installation Folder",
            _tooltip(
                245,
                "<b><i>Select</i></b> the folder containing<br>"
                "<b><i>Noesis.exe</i></b> (e.g. noesisv4474).<br>"
                "Right-click the path box for saved history.",
            ),
        ),
        (
            STEP_SF6_SBS,
            2,
            BUTTON_SF6_SBS_FOLDER,
            BUTTON_SF6_SBS_LOCATION,
            SF6_SBS_PLACEHOLDER,
            OPTION_VAR_SF6_SBS_PATH,
            OPTION_VAR_SF6_SBS_HISTORY,
            True,
            "Select Substance Designer .sbs File",
            _tooltip(
                245,
                "<b><i>Select</i></b> the Substance Designer<br>"
                "<b><i>.sbs file</i></b> (e.g. Hair_Texture_Repacking_06.sbs).<br>"
                "Right-click the path box for saved history.",
            ),
        ),
        (
            STEP_SF6_NOESIS_EXPORT,
            3,
            BUTTON_SF6_NOESIS_EXPORT_FOLDER,
            BUTTON_SF6_NOESIS_EXPORT_LOCATION,
            SF6_NOESIS_EXPORT_PLACEHOLDER,
            OPTION_VAR_SF6_NOESIS_EXPORT_PATH,
            OPTION_VAR_SF6_NOESIS_EXPORT_HISTORY,
            False,
            "Select Noesis Export / Working Folder",
            _tooltip(
                245,
                "<b><i>Select</i></b> the folder containing the<br>"
                "source <b><i>.exr</i></b> textures and original<br>"
                "<b><i>.241101895</i></b> files for Noesis conversion.<br>"
                "Right-click the path box for saved history.",
            ),
        ),
        (
            STEP_SF6_MOD_FILES,
            4,
            BUTTON_SF6_MOD_FILES_FOLDER,
            BUTTON_SF6_MOD_FILES_LOCATION,
            SF6_MOD_FILES_PLACEHOLDER,
            OPTION_VAR_SF6_MOD_FILES_PATH,
            OPTION_VAR_SF6_MOD_FILES_HISTORY,
            False,
            "Select Fluffy Mod Manager Destination Folder",
            _tooltip(
                245,
                "<b><i>Select</i></b> the Fluffy Mod Manager<br>"
                "<b><i>MOD destination folder</i></b> where converted<br>"
                "<b><i>.241101895</i></b> files will be copied.<br>"
                "Right-click the path box for saved history.",
            ),
        ),
    )


def _sf6_geometry_path_row_specs():
    return (
        (
            STEP_SF6_GEOMETRY_BLENDER,
            6,
            BUTTON_SF6_GEOMETRY_BLENDER_FOLDER,
            BUTTON_SF6_GEOMETRY_BLENDER_LOCATION,
            SF6_GEOMETRY_BLENDER_PLACEHOLDER,
            OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH,
            OPTION_VAR_SF6_GEOMETRY_BLENDER_HISTORY,
            True,
            "Select Blender Executable",
            _tooltip(
                245,
                "<b><i>Select</i></b> the Blender executable<br>"
                "(e.g. <b><i>blender.exe</i></b>).<br>"
                "Right-click the path box for saved history.",
            ),
            "Blender Executable (blender.exe)",
        ),
        (
            STEP_SF6_GEOMETRY_FBX,
            7,
            BUTTON_SF6_GEOMETRY_FBX_FOLDER,
            BUTTON_SF6_GEOMETRY_FBX_LOCATION,
            SF6_GEOMETRY_FBX_PLACEHOLDER,
            OPTION_VAR_SF6_GEOMETRY_FBX_PATH,
            OPTION_VAR_SF6_GEOMETRY_FBX_HISTORY,
            False,
            "Select FBX Folder",
            _tooltip(
                245,
                "<b><i>Select</i></b> the folder containing<br>"
                "the FBX files for geometry processing.<br>"
                "Right-click the path box for saved history.",
            ),
            None,
        ),
        (
            STEP_SF6_GEOMETRY_MOD,
            8,
            BUTTON_SF6_GEOMETRY_MOD_FOLDER,
            BUTTON_SF6_GEOMETRY_MOD_LOCATION,
            SF6_GEOMETRY_MOD_PLACEHOLDER,
            OPTION_VAR_SF6_GEOMETRY_MOD_PATH,
            OPTION_VAR_SF6_GEOMETRY_MOD_HISTORY,
            False,
            "Select MOD Folder",
            _tooltip(
                245,
                "<b><i>Select</i></b> the SF6 MOD destination folder.<br>"
                "Right-click the path box for saved history.",
            ),
            None,
        ),
    )


def _sf6_export_path_row_specs():
    return (
        (
            BUTTON_SF6_EXPORT_PATH_01_FOLDER,
            BUTTON_SF6_EXPORT_PATH_01_LOCATION,
            SF6_EXPORT_PATH_01_PLACEHOLDER,
            SF6_EXPORT_PATH_OPTION_VARS[0],
            SF6_EXPORT_PATH_HISTORY_OPTION_VARS[0],
            "01",
        ),
        (
            BUTTON_SF6_EXPORT_PATH_02_FOLDER,
            BUTTON_SF6_EXPORT_PATH_02_LOCATION,
            SF6_EXPORT_PATH_02_PLACEHOLDER,
            SF6_EXPORT_PATH_OPTION_VARS[1],
            SF6_EXPORT_PATH_HISTORY_OPTION_VARS[1],
            "02",
        ),
        (
            BUTTON_SF6_EXPORT_PATH_03_FOLDER,
            BUTTON_SF6_EXPORT_PATH_03_LOCATION,
            SF6_EXPORT_PATH_03_PLACEHOLDER,
            SF6_EXPORT_PATH_OPTION_VARS[2],
            SF6_EXPORT_PATH_HISTORY_OPTION_VARS[2],
            "03",
        ),
        (
            BUTTON_SF6_EXPORT_PATH_04_FOLDER,
            BUTTON_SF6_EXPORT_PATH_04_LOCATION,
            SF6_EXPORT_PATH_04_PLACEHOLDER,
            SF6_EXPORT_PATH_OPTION_VARS[3],
            SF6_EXPORT_PATH_HISTORY_OPTION_VARS[3],
            "04",
        ),
    )


def _read_path_history(option_var_name):
    raw = read_option_var_string(option_var_name, "[]")
    try:
        items = json.loads(raw)
        if isinstance(items, list):
            return [str(p) for p in items if isinstance(p, str) and p]
    except (ValueError, TypeError):
        pass
    return []


def _record_path_history(option_var_name, path, max_entries=8):
    if not path:
        return
    history = [p for p in _read_path_history(option_var_name) if p != path]
    history.insert(0, path)
    write_option_var_string(option_var_name, json.dumps(history[:max_entries]))


def _open_path_in_explorer(target_path):
    """Open the given folder (or parent folder of a file) directly in Windows Explorer."""
    if not target_path:
        show_completion_message("No path selected yet.")
        return
    folder_path = (
        os.path.dirname(target_path)
        if os.path.isfile(target_path)
        else target_path
    )
    if not os.path.isdir(folder_path):
        show_message(
            "Open Folder Error",
            "Folder does not exist:\n{}".format(folder_path),
            icon="warning",
        )
        return
    try:
        qt = load_qt()
        opened = qt.QtGui.QDesktopServices.openUrl(
            qt.QtCore.QUrl.fromLocalFile(folder_path)
        )
        if not opened:
            raise OSError("Could not open folder in Explorer.")
    except OSError as error:
        cmds.warning("[X-Gen HairCards Tools] Open folder failed: {}".format(error))
        show_message("Open Folder Error", str(error), icon="critical")


def _open_sf6_folder_in_explorer(target_path):
    """Open a selected SF6 path, or This PC when no path has been selected."""
    if target_path:
        folder_path = (
            os.path.dirname(target_path)
            if os.path.isfile(target_path)
            else target_path
        )
        if os.path.isdir(folder_path):
            _open_path_in_explorer(target_path)
            return
    try:
        subprocess.Popen(
            ["explorer.exe", "shell:MyComputerFolder"],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as error:
        cmds.warning(
            "[X-Gen HairCards Tools] Could not open This PC: {}".format(error)
        )
        show_message("Open Folder Error", str(error), icon="critical")


def _refresh_gs_curvetools_ui():
    mod_path = read_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH)
    has_valid_mod = bool(mod_path and os.path.isfile(mod_path))
    if has_valid_mod:
        display_text = "../{}".format(os.path.basename(mod_path))
    else:
        display_text = GS_CURVETOOLS_PLACEHOLDER
    if cmds.iconTextButton(BUTTON_GS_CURVETOOLS_LOCATION, exists=True):
        cmds.iconTextButton(
            BUTTON_GS_CURVETOOLS_LOCATION,
            edit=True,
            label=display_text,
            align="left",
            annotation=mod_path or "",
        )
    style_path_selector_controls(
        BUTTON_GS_CURVETOOLS_FOLDER,
        BUTTON_GS_CURVETOOLS_LOCATION,
        has_valid_mod,
        border_color="rgb(64, 64, 64)",
        hover_color="rgb(66, 66, 66)",
        pressed_color="rgb(42, 42, 42)",
        text_align="left",
        native_hover_color=(66.0 / 255.0,) * 3,
        text_left_padding=7,
    )
    if cmds.button(BUTTON_GS_CURVETOOLS, exists=True):
        cmds.button(BUTTON_GS_CURVETOOLS, edit=True, enable=True)
    if has_valid_mod:
        _load_gs_curvetools_module(mod_path)


def _load_gs_curvetools_module(mod_path):
    """Register the .mod file's directory in MAYA_MODULE_PATH and load modules."""
    mod_dir = os.path.dirname(os.path.normpath(mod_path))
    existing = os.environ.get("MAYA_MODULE_PATH", "")
    parts = [p for p in existing.split(os.pathsep) if p]
    norm_parts = [os.path.normcase(os.path.normpath(p)) for p in parts]
    if os.path.normcase(mod_dir) not in norm_parts:
        parts.append(mod_dir)
        os.environ["MAYA_MODULE_PATH"] = os.pathsep.join(parts)
    try:
        cmds.loadModule(allModules=True)
    except Exception:
        pass
    import sys

    for candidate in (
        mod_dir,
        os.path.join(mod_dir, "scripts"),
        os.path.join(mod_dir, "gs_curvetools", "scripts"),
        os.path.join(mod_dir, "gs_curvetools"),
    ):
        if os.path.isdir(candidate) and candidate not in sys.path:
            sys.path.insert(0, candidate)


def _on_gs_curvetools_folder_clicked(*_):
    mod_path = read_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH)
    if mod_path and os.path.isfile(mod_path):
        _open_path_in_explorer(mod_path)
    else:
        _choose_gs_curvetools_mod()


def _choose_gs_curvetools_mod(*_):
    try:
        current = read_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH)
        start_dir = (
            os.path.dirname(current)
            if current and os.path.isfile(current)
            else project_root()
        )
        selected = cmds.fileDialog2(
            fileMode=1,
            dialogStyle=2,
            caption="Select GS Curve Tools .mod File",
            okCaption="Select",
            startingDirectory=start_dir,
            fileFilter="Maya Module (*.mod)",
        )
        if not selected:
            return
        chosen = os.path.normpath(selected[0])
        write_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH, chosen)
        _refresh_gs_curvetools_ui()
        show_completion_message(
            "Loaded GS Curve Tools module: {}".format(os.path.basename(chosen))
        )
    except Exception as error:
        cmds.warning(
            "[X-Gen HairCards Tools] Could not load GS Curve Tools .mod: {}".format(error)
        )
        show_message("GS Curve Tools Error", str(error), icon="critical")


def _launch_gs_curvetools(*_):
    try:
        mod_path = read_option_var_string(OPTION_VAR_GS_CURVETOOLS_MOD_PATH)
        if not mod_path or not os.path.isfile(mod_path):
            show_message(
                "GS Curve Tools",
                "Please select the GS Curve Tools .mod file first.",
                icon="warning",
            )
            return
        _load_gs_curvetools_module(mod_path)
        import gs_curvetools.main as gs_main

        for fn_name in ("main_v2", "start_v2", "main", "start"):
            fn = getattr(gs_main, fn_name, None)
            if callable(fn):
                fn()
                return
        raise RuntimeError(
            "Could not find a launch function in gs_curvetools.main."
        )
    except Exception as error:
        cmds.warning(
            "[X-Gen HairCards Tools] Could not launch GS Curve Tools: {}".format(error)
        )
        show_message("GS Curve Tools Error", str(error), icon="critical")


def _refresh_sf6_path_display(icon_ctrl, loc_ctrl, placeholder, path_var):
    current_path = read_option_var_string(path_var)
    if current_path:
        if path_var == OPTION_VAR_SF6_NOESIS_EXPORT_PATH:
            display_text = condensed_folder_path(
                current_path,
                last_folder_only=True,
            )
        elif path_var in (
            OPTION_VAR_SF6_MOD_FILES_PATH,
            OPTION_VAR_SF6_GEOMETRY_MOD_PATH,
        ) + SF6_EXPORT_PATH_OPTION_VARS:
            display_text = condensed_folder_tail(current_path, folder_count=3)
        elif path_var == OPTION_VAR_SF6_HAIR_RIG_PATH or current_path.lower().endswith(".sbs") or (
            path_var == OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH
        ):
            display_text = "../{}".format(os.path.basename(current_path))
        else:
            parent_folder = os.path.basename(os.path.normpath(current_path))
            display_text = (
                "../{}".format(parent_folder)
                if parent_folder
                else os.path.basename(current_path)
            )
    else:
        display_text = placeholder
    is_geometry_path = path_var in (
        OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH,
        OPTION_VAR_SF6_GEOMETRY_FBX_PATH,
        OPTION_VAR_SF6_GEOMETRY_MOD_PATH,
    )
    is_export_path = path_var in SF6_EXPORT_PATH_OPTION_VARS
    cmds.iconTextButton(
        loc_ctrl,
        edit=True,
        label=display_text,
        align="left",
        annotation=current_path or "",
    )
    style_path_selector_controls(
        icon_ctrl,
        loc_ctrl,
        bool(current_path),
        border_color=(
            SF6_HAIR_HUE_50_PATH_BORDER_COLOR
            if is_geometry_path
            else (
                SF6_EXPORT_PATH_BORDER_COLOR
                if is_export_path
                else "rgb(48, 99, 102)"
            )
        ),
        hover_color="rgb(66, 66, 66)",
        pressed_color=(
            SF6_HAIR_HUE_50_PATH_PRESSED_COLOR
            if is_geometry_path
            else (
                SF6_EXPORT_PATH_PRESSED_COLOR
                if is_export_path
                else "rgb(39, 74, 84)"
            )
        ),
        text_align="left",
        native_hover_color=(
            (215.0 / 255.0,) * 3
            if is_export_path
            else (66.0 / 255.0,) * 3
        ),
        text_left_padding=7,
    )


def _choose_sf6_path(
    icon_ctrl,
    loc_ctrl,
    placeholder,
    path_var,
    hist_var,
    is_file,
    caption,
    file_filter=None,
):
    try:
        current_path = read_option_var_string(path_var)
        starting_dir = (
            os.path.dirname(current_path)
            if is_file and current_path and os.path.isfile(current_path)
            else (
                current_path
                if (not is_file and current_path and os.path.isdir(current_path))
                else project_root()
            )
        )
        dialog_kwargs = dict(
            fileMode=1 if is_file else 3,
            dialogStyle=2,
            caption=caption,
            okCaption="Select",
            startingDirectory=starting_dir,
        )
        if is_file:
            dialog_kwargs["fileFilter"] = (
                file_filter or "Substance Designer (*.sbs)"
            )
        selected = cmds.fileDialog2(**dialog_kwargs)
        if not selected:
            return
        chosen = os.path.normpath(selected[0])
        write_option_var_string(path_var, chosen)
        _record_path_history(hist_var, chosen)
        _refresh_sf6_path_display(icon_ctrl, loc_ctrl, placeholder, path_var)
        if path_var == OPTION_VAR_SF6_HAIR_RIG_PATH:
            _refresh_sf6_hair_rig_joint_menu()
    except Exception as error:
        cmds.warning("[X-Gen HairCards Tools] Path selection failed: {}".format(error))
        show_message("Path Selection Error", str(error), icon="critical")


def _select_sf6_history_item(icon_ctrl, loc_ctrl, placeholder, path_var, hist_var, chosen):
    write_option_var_string(path_var, chosen)
    _record_path_history(hist_var, chosen)
    _refresh_sf6_path_display(icon_ctrl, loc_ctrl, placeholder, path_var)
    if path_var == OPTION_VAR_SF6_HAIR_RIG_PATH:
        _refresh_sf6_hair_rig_joint_menu()


def _populate_sf6_history_menu(menu_name, icon_ctrl, loc_ctrl, placeholder, path_var, hist_var):
    cmds.popupMenu(menu_name, edit=True, deleteAllItems=True)
    history = _read_path_history(hist_var)
    if not history:
        cmds.menuItem(
            parent=menu_name,
            label="(No saved paths yet)",
            enable=False,
        )
        return
    for item_path in history:
        label = (
            os.path.basename(item_path)
            if item_path.lower().endswith(".sbs")
            or path_var == OPTION_VAR_SF6_HAIR_RIG_PATH
            else condensed_folder_path(item_path, last_folder_only=True)
        )
        cmds.menuItem(
            parent=menu_name,
            label=label,
            annotation=item_path,
            command=lambda *_args, p=item_path: _select_sf6_history_item(
                icon_ctrl, loc_ctrl, placeholder, path_var, hist_var, p
            ),
        )


def _build_sf6_path_row(
    step_ctrl,
    number,
    icon_ctrl,
    loc_ctrl,
    placeholder,
    path_var,
    hist_var,
    is_file,
    caption,
    help_html,
    file_filter=None,
    show_number=True,
):
    is_geometry_path = path_var in (
        OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH,
        OPTION_VAR_SF6_GEOMETRY_FBX_PATH,
        OPTION_VAR_SF6_GEOMETRY_MOD_PATH,
    )
    is_export_path = path_var in SF6_EXPORT_PATH_OPTION_VARS
    row_color = (
        SF6_HAIR_HUE_50_ROW_COLOR
        if is_geometry_path
        else (
            SF6_EXPORT_PATH_ROW_COLOR
            if is_export_path
            else SF6_HAIR_LIGHT_BLUE_ROW_COLOR
        )
    )
    number_color = (
        SF6_HAIR_HUE_50_ACCENT_COLOR
        if is_geometry_path
        else (
            (0.78, 0.78, 0.78)
            if is_export_path
            else SF6_HAIR_LIGHT_BLUE_ACCENT_COLOR
        )
    )
    cmds.separator(height=3, style="none")
    if show_number:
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
            backgroundColor=row_color,
        )
        _step_number(step_ctrl, number, number_color=number_color)
        cmds.text(step_ctrl, edit=True, font="boldLabelFont", annotation=help_html)
    else:
        cmds.rowLayout(
            numberOfColumns=2,
            adjustableColumn=2,
            columnWidth2=(22, WINDOW_CONTENT_WIDTH - 22),
            columnAttach2=("both", "both"),
            height=FIELD_ROW_HEIGHT,
            backgroundColor=row_color,
        )
    browse_cb = lambda *_args: _choose_sf6_path(
        icon_ctrl,
        loc_ctrl,
        placeholder,
        path_var,
        hist_var,
        is_file,
        caption,
        file_filter,
    )
    cmds.iconTextButton(
        icon_ctrl,
        style="iconOnly",
        image="folder-closed.png",
        width=22,
        height=FIELD_HEIGHT,
        backgroundColor=row_color,
        command=lambda *_args: _open_sf6_folder_in_explorer(
            read_option_var_string(path_var)
        ),
    )
    cmds.iconTextButton(
        loc_ctrl,
        style="textOnly",
        label=placeholder,
        height=FIELD_HEIGHT,
        align="left",
        backgroundColor=FIELD_COLOR,
        annotation=read_option_var_string(path_var) or "",
        command=browse_cb,
    )
    popup_name = "{}_HistoryMenu".format(loc_ctrl)
    cmds.popupMenu(
        popup_name,
        parent=loc_ctrl,
        button=3,
        postMenuCommand=lambda *_args: _populate_sf6_history_menu(
            popup_name, icon_ctrl, loc_ctrl, placeholder, path_var, hist_var
        ),
    )
    cmds.setParent("..")
    _refresh_sf6_path_display(icon_ctrl, loc_ctrl, placeholder, path_var)


def _show_sf6_geometry_options(*_):
    import maya.utils
    from characters import sf6_geometry_export, sf6_haircards_export

    def _menu_value(menu_name, placeholder):
        if not cmds.optionMenu(menu_name, exists=True):
            return ""
        value = cmds.optionMenu(menu_name, query=True, value=True)
        return "" if value == placeholder else value

    export_group = _menu_value(
        MENU_SF6_HAIR_EXPORT_GROUP,
        SF6_HAIR_EXPORT_GROUP_PLACEHOLDER,
    )
    joint_path = _menu_value(
        MENU_SF6_HAIR_RIG_JOINT,
        SF6_HAIR_RIG_JOINT_PLACEHOLDER,
    )
    normals_group = _menu_value(
        MENU_SF6_UNIFIED_NORMALS_GROUP,
        SF6_UNIFIED_NORMALS_GROUP_PLACEHOLDER,
    )
    rig_path = read_option_var_string(OPTION_VAR_SF6_HAIR_RIG_PATH)
    part_name = cmds.textField(
        FIELD_SF6_HAIR_PART_NAME,
        query=True,
        text=True,
    ).strip()

    options = confirm_create_sf6_geometry(
        rig_path=rig_path,
        joint_path=joint_path,
        normals_group=normals_group,
        fbx_path=read_option_var_string(OPTION_VAR_SF6_GEOMETRY_FBX_PATH),
        mod_path=read_option_var_string(OPTION_VAR_SF6_GEOMETRY_MOD_PATH),
    )
    if options is None:
        return
    run_haircards, run_bind, run_normals, run_noesis, run_blender = options
    if not any(options):
        show_completion_message("No SF6 geometry steps selected.")
        return

    stages = []
    if run_normals:
        stages.append(
            {
                "key": "sf6_geometry_normals",
                "label": "Unified Normals (from sphere)",
                "settings": "Vertex Normals only / World space",
            }
        )
    if run_haircards or run_bind:
        if run_haircards:
            stages.append(
                {
                    "key": "sf6_geometry_hair_export",
                    "label": "HairCards Export (temporary FBX)",
                    "settings": "Exports the selected Outliner group",
                }
            )
        rig_update_settings = (
            "Replaces the named geometry and saves the next .ma increment"
            if run_haircards
            else "Binds the existing named geometry and saves the next .ma increment"
        )
        stages.append(
            {
                "key": "sf6_geometry_hair_import",
                "label": "HairCards Rig Update",
                "settings": rig_update_settings,
            }
        )
    if run_bind:
        stages.append(
            {
                "key": "sf6_geometry_hair_bind",
                "label": "Bind To Skeleton Joint",
                "settings": "100% vertex weights / Matching material assignment",
            }
        )
    if run_noesis:
        stages.append(
            {
                "key": "sf6_geometry_noesis",
                "label": "Convert .FBX into .230110883 (noesis)",
                "settings": "Headless ?cmode / Inject MESH",
            }
        )
    if run_blender:
        stages.append(
            {
                "key": "sf6_geometry_blender",
                "label": "Hierarchy & Material References (blender)",
                "settings": "Background RE Mesh import / export",
            }
        )

    monitor = RenderProgressMonitor(
        conversion_enabled=False,
        stages=stages,
        continue_on_finish=True,
        title="SF6 Geometry Progress",
    )
    try:
        monitor.start()
        qt_app = load_qt().QtWidgets.QApplication.instance()

        def _pump():
            if qt_app is not None:
                qt_app.processEvents()

        def _log(message):
            maya.utils.executeDeferred(lambda text=message: print(text))

        def _start_stage(key, estimated_seconds, confidence, label):
            monitor.start_texture(key, estimated_seconds, confidence)
            monitor.set_phase(key, label)
            _pump()

        sf6_haircards_export.run_haircards_workflow(
            export_group=export_group,
            rig_path=rig_path,
            part_name=part_name,
            joint_path=joint_path,
            normals_group=normals_group,
            export_haircards=run_haircards,
            bind_to_joint=run_bind,
            transfer_normals=run_normals,
            start_stage=_start_stage,
            complete_stage=monitor.complete_texture,
            is_cancel_requested=monitor.is_cancel_requested,
            log_fn=_log,
        )
        if run_noesis or run_blender:
            sf6_geometry_export.run_sf6_geometry(
                noesis_install_dir=read_option_var_string(
                    OPTION_VAR_SF6_NOESIS_INSTALL_PATH
                ),
                blender_exe=read_option_var_string(
                    OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH
                ),
                fbx_dir=read_option_var_string(OPTION_VAR_SF6_GEOMETRY_FBX_PATH),
                mod_dir=read_option_var_string(OPTION_VAR_SF6_GEOMETRY_MOD_PATH),
                run_noesis=run_noesis,
                run_blender=run_blender,
                start_stage=_start_stage,
                complete_stage=monitor.complete_texture,
                is_cancel_requested=monitor.is_cancel_requested,
                pump_events=_pump,
                log_fn=_log,
            )
        monitor.finish(True, "Complete: SF6 geometry is ready.")
        show_completion_message("SF6 geometry created.")
        print("TASK COMPLETED")
    except (
        sf6_geometry_export.SF6GeometryCancelled,
        sf6_haircards_export.SF6HairCardsCancelled,
    ):
        monitor.finish(False, "Canceled by user.", canceled=True)
        show_completion_message("SF6 geometry creation canceled.")
    except Exception as error:
        if monitor is not None:
            try:
                monitor.finish(False, "Failed: {}".format(error))
            except OSError:
                pass
        cmds.warning(
            "[X-Gen HairCards Tools] Create SF6 Geometry failed: {}".format(error)
        )
        show_message("Create SF6 Geometry Error", str(error), icon="critical")


def _create_sf6_mod_files_from_window(*_):
    import maya.utils
    import shutil
    import subprocess
    import threading
    from characters import mod_processed_export

    monitor = None
    try:
        sbs_path = read_option_var_string(OPTION_VAR_SF6_SBS_PATH)
        noesis_install_dir = read_option_var_string(OPTION_VAR_SF6_NOESIS_INSTALL_PATH)
        noesis_export_dir = read_option_var_string(OPTION_VAR_SF6_NOESIS_EXPORT_PATH)
        mod_files_dir = read_option_var_string(OPTION_VAR_SF6_MOD_FILES_PATH)

        options = confirm_create_sf6_mod_files(
            sbs_path=sbs_path,
            noesis_install_dir=noesis_install_dir,
            noesis_export_dir=noesis_export_dir,
            mod_files_dir=mod_files_dir,
        )
        if options is None:
            return
        run_repack, run_noesis, run_copy = options
        if not any(options):
            show_completion_message("No SF6 mod steps selected; nothing was run.")
            return

        stages = []
        if run_repack:
            stages.append(
                {
                    "key": "sf6_repack",
                    "label": "SF6 Textures Repack (substance designer)",
                    "settings": os.path.basename(sbs_path) if sbs_path else "Default .sbs",
                }
            )
        if run_noesis:
            stages.append(
                {
                    "key": "sf6_noesis",
                    "label": "Texture Format Conversion (noesis)",
                    "settings": "Headless ?cmode -b / .241101895",
                }
            )
        if run_copy:
            stages.append(
                {
                    "key": "sf6_copy",
                    "label": "Copy Textures To MOD (fluffy mod manager)",
                    "settings": "Overwrite 4 .241101895 files",
                }
            )

        monitor = RenderProgressMonitor(
            conversion_enabled=False,
            stages=stages,
            continue_on_finish=True,
            title="Create SF6 Mod Files Progress",
        )
        monitor.start()
        qt_app = load_qt().QtWidgets.QApplication.instance()

        def _pump():
            if qt_app is not None:
                qt_app.processEvents()

        # Step 1: SF6 Textures Repack (Substance Designer CLI)
        if run_repack:
            monitor.start_texture("sf6_repack", 25, "Baseline timing (~25s)")
            monitor.set_phase("sf6_repack", "Repacking textures with Substance Designer CLI")
            repack_script = os.path.normpath(
                os.path.join(
                    os.path.dirname(os.path.dirname(__file__)),
                    "sp_export_hair_repack.py",
                )
            )
            py_exe = shutil.which("python") or shutil.which("py")
            if not py_exe:
                raise RuntimeError("Could not find system python on PATH.")
            cmd = [py_exe, "-u", repack_script]
            if sbs_path:
                cmd.extend(["--sbs", sbs_path])
            no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=no_win,
            )

            def _drain():
                for raw_line in proc.stdout:
                    text = raw_line.rstrip()
                    if text:
                        maya.utils.executeDeferred(
                            lambda t=text: print("[SP Export] " + t)
                        )

            drain = threading.Thread(target=_drain, daemon=True)
            drain.start()
            while proc.poll() is None:
                if monitor.is_cancel_requested():
                    proc.terminate()
                    break
                _pump()
                time.sleep(0.05)
            drain.join(timeout=5)
            if monitor.is_cancel_requested():
                monitor.finish(False, "Canceled by user.", canceled=True)
                show_completion_message("SF6 mod file creation canceled.")
                return
            if proc.returncode != 0:
                raise RuntimeError(
                    "SF6 Textures Repack failed with exit code {}.".format(proc.returncode)
                )
            monitor.complete_texture("sf6_repack")

        # Step 2: Texture Format Conversion (Noesis) ONLY
        if run_noesis:
            monitor.start_texture("sf6_noesis", 15, "Baseline timing (~15s)")
            monitor.set_phase("sf6_noesis", "Converting EXRs to .241101895 via Noesis")
            _pump()
            mod_processed_export.convert_textures_noesis(
                noesis_install_dir=noesis_install_dir or None,
                export_dir=noesis_export_dir or None,
                log_fn=lambda msg: print(msg),
            )
            monitor.complete_texture("sf6_noesis")

        # Step 3: Copy Textures To MOD (Fluffy Mod Manager) ONLY
        if run_copy:
            monitor.start_texture("sf6_copy", 2, "Baseline timing (~2s)")
            monitor.set_phase("sf6_copy", "Copying .241101895 files to mod folder")
            _pump()
            mod_processed_export.copy_textures_to_mod(
                export_dir=noesis_export_dir or None,
                mod_dir=mod_files_dir or None,
                log_fn=lambda msg: print(msg),
            )
            monitor.complete_texture("sf6_copy")

        # Finish: do NOT open evaluation tabs; Continue button turns green & clickable
        monitor.finish(True, "Complete: SF6 mod files are ready.")
        show_completion_message("SF6 mod files created.")
        print("TASK COMPLETED")
    except Exception as error:
        if monitor is not None:
            try:
                monitor.finish(False, "Failed: {}".format(error))
            except OSError:
                pass
        cmds.warning("[X-Gen HairCards Tools] Create SF6 Mod Files failed: {}".format(error))
        show_message("Create SF6 Mod Files Error", str(error), icon="critical")


def _footer_spacer():
    cmds.text(
        label="",
        width=FOOTER_SIDE_PADDING,
        height=FOOTER_TEXT_HEIGHT,
        backgroundColor=CLEAN_START_BODY_BACKGROUND,
    )
