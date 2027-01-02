"""Message boxes and confirmations."""

import html
import os

import maya.cmds as cmds

from characters.xgen_template.paths import (
    condensed_folder_path,
    condensed_folder_tail,
    project_root,
)
from characters.xgen_template.prefs import read_option_var_bool, write_option_var_bool
from characters.xgen_template.qt import load_qt, main_window


_RENDER_CHECKBOX_OPTION_VARS = (
    "xGenToolsRenderConvertGeometry",
    "xGenToolsRenderNormalMap",
    "xGenToolsRenderColorVariation",
    "xGenToolsRenderOpacity",
    "xGenToolsRenderHairDisplay",
)

_SF6_CHECKBOX_OPTION_VARS = (
    "xGenToolsSf6Repack",
    "xGenToolsSf6NoesisConvert",
    "xGenToolsSf6CopyToMod",
)
_SF6_GEOMETRY_CHECKBOX_OPTION_VARS = (
    "xGenToolsSf6GeometryHairCardsImport",
    "xGenToolsSf6GeometryBindToJoint",
    "xGenToolsSf6GeometryUnifiedNormals",
    "xGenToolsSf6GeometryNoesisConvert",
    "xGenToolsSf6GeometryBlenderHierarchy",
)


def show_message(title, message, icon="information"):
    cmds.confirmDialog(
        title=title,
        message=message,
        button=["OK"],
        defaultButton="OK",
        icon=icon,
    )


def show_completion_message(message):
    """Show a short, fading completion notice in Maya's active viewport."""
    cmds.inViewMessage(
        message=html.escape(message),
        position="topCenter",
        fade=True,
        fadeInTime=250,
        fadeStayTime=2200,
        fadeOutTime=500,
        alpha=0.9,
        textAlpha=1.0,
        backColor=0xCC303030,
    )


def _ask(title, text, accept_label, reject_label):
    """Show a warning confirmation and return whether accept was clicked."""
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets

    dialog = QtWidgets.QMessageBox(main_window())
    dialog.setWindowTitle(title)

    warning_icon = getattr(QtWidgets.QMessageBox, "Warning", None)
    if warning_icon is None:
        warning_icon = QtWidgets.QMessageBox.Icon.Warning
    dialog.setIcon(warning_icon)

    rich_text = getattr(QtCore.Qt, "RichText", None)
    if rich_text is None:
        rich_text = QtCore.Qt.TextFormat.RichText
    dialog.setTextFormat(rich_text)
    dialog.setText(text)

    accept_role = getattr(QtWidgets.QMessageBox, "AcceptRole", None)
    reject_role = getattr(QtWidgets.QMessageBox, "RejectRole", None)
    if accept_role is None:
        accept_role = QtWidgets.QMessageBox.ButtonRole.AcceptRole
    if reject_role is None:
        reject_role = QtWidgets.QMessageBox.ButtonRole.RejectRole
    accept_button = dialog.addButton(accept_label, accept_role)
    reject_button = dialog.addButton(reject_label, reject_role)
    dialog.setDefaultButton(reject_button)
    dialog.setEscapeButton(reject_button)

    execute = getattr(dialog, "exec", None)
    if execute is None:
        execute = dialog.exec_
    execute()
    return dialog.clickedButton() is accept_button


def confirm_clean_start(palette, descriptions):
    escaped_palette = html.escape(palette, quote=False)
    escaped_descriptions = "<br>".join(
        html.escape(description, quote=False) for description in descriptions
    )
    return _ask(
        "Clean Start?",
        "<b><i>Delete All {} Description(s)</i></b><br>"
        "from the "
        "<b><i>'{}'?</i></b><br><br>"
        "<b><i>Generation Bases</i></b> &amp; <b><i>Guide Curves</i></b><br>"
        "will <b><i>NOT</i></b> be <b><i>Deleted.</i></b><br><br>"
        "{}<br><br><b><i>Continue?</i></b>".format(
            len(descriptions), escaped_palette, escaped_descriptions
        ),
        "Yes",
        "No",
    )


def confirm_description_replacement(descriptions):
    escaped_descriptions = "<br>".join(
        html.escape(description, quote=False) for description in descriptions
    )
    return _ask(
        "Replace Existing XGen Descriptions?",
        "This will <b><i>Replace {} Existing Description(s)</i>"
        "</b>,<br>including their <b><i>Settings &amp; Bindings</i></b>:<br><br>"
        "{}<br><br><b><i>Continue?</i></b>".format(
            len(descriptions), escaped_descriptions
        ),
        "Replace",
        "Cancel",
    )


def confirm_save_all_overwrites(template_filenames, new_count=0):
    escaped_filenames = "<br>".join(
        html.escape(filename, quote=False) for filename in template_filenames
    )
    count = len(template_filenames)
    noun = "Template" if count == 1 else "Templates"
    additional_files = (
        "<br><br>This will also save {} new {}.".format(
            new_count, "Template" if new_count == 1 else "Templates"
        )
        if new_count
        else ""
    )
    return _ask(
        "Overwrite XGen Templates?",
        "<b><i>Overwrite {} {}?</i></b><br><br>{}{}"
        "<br><br><b><i>Continue?</i></b>".format(
            count, noun, escaped_filenames, additional_files
        ),
        "Yes",
        "No",
    )


def confirm_render_textures_run(
    normal_output_path,
    color_output_path,
    opacity_output_path,
    hair_display_output_path=None,
):
    dialog, layout, content_layout, QtCore, QtWidgets = _warning_dialog(
        "Render Textures?"
    )
    dialog.setMinimumWidth(420)
    rich_text = getattr(QtCore.Qt, "RichText", None)
    if rich_text is None:
        rich_text = QtCore.Qt.TextFormat.RichText

    convert_layout = QtWidgets.QHBoxLayout()
    convert_layout.setSpacing(4)
    convert_layout.setContentsMargins(0, 0, 0, 0)
    convert_checkbox = QtWidgets.QCheckBox(dialog)
    convert_checkbox.setChecked(
        read_option_var_bool(_RENDER_CHECKBOX_OPTION_VARS[0], True)
    )
    convert_checkbox.setFixedWidth(18)
    align_top = getattr(QtCore.Qt, "AlignTop", None)
    if align_top is None:
        align_top = QtCore.Qt.AlignmentFlag.AlignTop
    convert_layout.addWidget(convert_checkbox, 0, align_top)
    convert_detail = QtWidgets.QLabel(
        "<b>CONVERT TO GEOMETRY</b><br>Converts fresh every time.",
        dialog,
    )
    convert_detail.setTextFormat(rich_text)
    convert_layout.addWidget(convert_detail)
    content_layout.addLayout(convert_layout)
    content_layout.addSpacing(0)

    intro = QtWidgets.QLabel(
        "<b><i>NOTE: Render Size sets output size. Antialiasing applies to the GPU Baker only.</i></b>",
        dialog,
    )
    intro.setTextFormat(rich_text)
    intro.setWordWrap(True)
    content_layout.addWidget(intro)
    content_layout.addSpacing(6)

    def add_render_option(label, output_path, option_var_name):
        option_layout = QtWidgets.QHBoxLayout()
        option_layout.setSpacing(4)
        option_layout.setContentsMargins(0, 0, 0, 0)

        checkbox = QtWidgets.QCheckBox(dialog)
        checkbox.setChecked(read_option_var_bool(option_var_name, True))
        checkbox.toggled.connect(
            lambda checked, name=option_var_name: write_option_var_bool(
                name, checked
            )
        )
        checkbox.setFixedWidth(18)
        align_top = getattr(QtCore.Qt, "AlignTop", None)
        if align_top is None:
            align_top = QtCore.Qt.AlignmentFlag.AlignTop
        option_layout.addWidget(checkbox, 0, align_top)

        detail = QtWidgets.QLabel(dialog)
        detail.setTextFormat(rich_text)
        detail.setWordWrap(True)
        detail.setText(
            "<b>{}</b><br><i>&nbsp;&nbsp;../{}</i>".format(
                html.escape(label, quote=True),
                html.escape(os.path.basename(output_path), quote=True),
            )
        )
        option_layout.addWidget(detail)
        content_layout.addLayout(option_layout)
        content_layout.addSpacing(5)
        return checkbox

    normal_checkbox = add_render_option(
        "NORMAL MAP (gpu baker)",
        normal_output_path,
        _RENDER_CHECKBOX_OPTION_VARS[1],
    )
    color_checkbox = add_render_option(
        "COLOR VARIATION (arnold)",
        color_output_path,
        _RENDER_CHECKBOX_OPTION_VARS[2],
    )
    opacity_checkbox = add_render_option(
        "OPACITY MAP (arnold)",
        opacity_output_path,
        _RENDER_CHECKBOX_OPTION_VARS[3],
    )

    separator = QtWidgets.QFrame(dialog)
    separator_shape = getattr(QtWidgets.QFrame, "HLine", None)
    if separator_shape is None:
        separator_shape = QtWidgets.QFrame.Shape.HLine
    separator_shadow = getattr(QtWidgets.QFrame, "Sunken", None)
    if separator_shadow is None:
        separator_shadow = QtWidgets.QFrame.Shadow.Sunken
    separator.setFrameShape(separator_shape)
    separator.setFrameShadow(separator_shadow)
    content_layout.addWidget(separator)
    content_layout.addSpacing(5)

    hair_display_checkbox = add_render_option(
        "GSCT_HairDisplay (photocraft)",
        hair_display_output_path or "GSCT_HairDisplay.tga",
        _RENDER_CHECKBOX_OPTION_VARS[4],
    )

    convert_checkbox.toggled.connect(
        lambda checked: write_option_var_bool(
            _RENDER_CHECKBOX_OPTION_VARS[0], checked
        )
    )

    button_row = QtWidgets.QHBoxLayout()
    button_row.addStretch(1)
    continue_button = QtWidgets.QPushButton("Continue", dialog)
    cancel_button = QtWidgets.QPushButton("Cancel", dialog)
    cancel_button.setDefault(True)
    continue_button.clicked.connect(dialog.accept)
    cancel_button.clicked.connect(dialog.reject)
    button_row.addWidget(continue_button)
    button_row.addWidget(cancel_button)
    button_row.addStretch(1)
    layout.addLayout(button_row, 1, 0, 1, 2)

    execute = getattr(dialog, "exec", None)
    if execute is None:
        execute = dialog.exec_
    execute()

    accepted = getattr(QtWidgets.QDialog, "Accepted", None)
    if accepted is None:
        accepted = QtWidgets.QDialog.DialogCode.Accepted
    if dialog.result() != accepted:
        return None
    return (
        convert_checkbox.isChecked(),
        normal_checkbox.isChecked(),
        color_checkbox.isChecked(),
        opacity_checkbox.isChecked(),
        hair_display_checkbox.isChecked(),
    )


def confirm_create_sf6_mod_files(
    sbs_path="",
    noesis_install_dir="",
    noesis_export_dir="",
    mod_files_dir="",
):
    return _confirm_sf6_steps(
        "Create SF6 Textures?",
        "Select which SF6 texture step(s) to run:",
        (
            (
                "SF6 Textures Repack (substance designer)",
                os.path.basename(sbs_path) if sbs_path else "Default .sbs file",
                _SF6_CHECKBOX_OPTION_VARS[0],
            ),
            (
                "Texture Format Conversion (noesis)",
                condensed_folder_tail(noesis_export_dir)
                if noesis_export_dir
                else "Default Noesis export folder",
                _SF6_CHECKBOX_OPTION_VARS[1],
            ),
            (
                "Copy Textures To MOD (fluffy mod manager)",
                condensed_folder_tail(mod_files_dir)
                if mod_files_dir
                else "Default MOD files folder",
                _SF6_CHECKBOX_OPTION_VARS[2],
            ),
        ),
    )


def confirm_create_sf6_geometry(
    rig_path="",
    joint_path="",
    normals_group="",
    fbx_path="",
    mod_path="",
):
    return _confirm_sf6_steps(
        "Create SF6 Geometry?",
        "Select which SF6 geometry step(s) to run:",
        (
            (
                "HairCards Export/Import (maya rig)",
                "../{}".format(os.path.basename(rig_path))
                if rig_path
                else "Hair Rig File",
                _SF6_GEOMETRY_CHECKBOX_OPTION_VARS[0],
            ),
            (
                "Bind To Skeleton Joint",
                "..{}".format(joint_path.rsplit("|", 1)[-1])
                if joint_path
                else "Pick Hair Rig First",
                _SF6_GEOMETRY_CHECKBOX_OPTION_VARS[1],
            ),
            (
                "Unified Normals (from sphere)",
                "..{}".format(normals_group)
                if normals_group
                else "Unified Normals Group",
                _SF6_GEOMETRY_CHECKBOX_OPTION_VARS[2],
            ),
            (
                "Convert .FBX into .230110883 (noesis)",
                condensed_folder_path(fbx_path, last_folder_only=True)
                if fbx_path
                else "FBX Path",
                _SF6_GEOMETRY_CHECKBOX_OPTION_VARS[3],
            ),
            (
                "Hierarchy & Material References (blender)",
                condensed_folder_tail(mod_path) if mod_path else "MOD Path",
                _SF6_GEOMETRY_CHECKBOX_OPTION_VARS[4],
            ),
        ),
    )


def _confirm_sf6_steps(title, intro_text, options):
    dialog, layout, content_layout, QtCore, QtWidgets = _warning_dialog(title)
    dialog.setMinimumWidth(420)
    rich_text = getattr(QtCore.Qt, "RichText", None)
    if rich_text is None:
        rich_text = QtCore.Qt.TextFormat.RichText

    intro = QtWidgets.QLabel(
        "<b><i>{}</i></b>".format(html.escape(intro_text, quote=True)),
        dialog,
    )
    intro.setTextFormat(rich_text)
    intro.setWordWrap(True)
    content_layout.addWidget(intro)
    content_layout.addSpacing(6)

    checkboxes = []
    for label, detail_text, option_var_name in options:
        option_layout = QtWidgets.QHBoxLayout()
        option_layout.setSpacing(4)
        option_layout.setContentsMargins(0, 0, 0, 0)

        checkbox = QtWidgets.QCheckBox(dialog)
        checkbox.setChecked(read_option_var_bool(option_var_name, True))
        checkbox.toggled.connect(
            lambda checked, name=option_var_name: write_option_var_bool(
                name, checked
            )
        )
        checkbox.setFixedWidth(18)
        align_top = getattr(QtCore.Qt, "AlignTop", None)
        if align_top is None:
            align_top = QtCore.Qt.AlignmentFlag.AlignTop
        option_layout.addWidget(checkbox, 0, align_top)

        detail = QtWidgets.QLabel(dialog)
        detail.setTextFormat(rich_text)
        detail.setWordWrap(True)
        detail.setText(
            "<b>{}</b><br><i>&nbsp;&nbsp;{}</i>".format(
                html.escape(label, quote=True),
                html.escape(detail_text, quote=True),
            )
        )
        option_layout.addWidget(detail)
        content_layout.addLayout(option_layout)
        content_layout.addSpacing(5)
        checkboxes.append(checkbox)

    button_row = QtWidgets.QHBoxLayout()
    button_row.addStretch(1)
    continue_button = QtWidgets.QPushButton("Continue", dialog)
    cancel_button = QtWidgets.QPushButton("Cancel", dialog)
    cancel_button.setDefault(True)
    continue_button.clicked.connect(dialog.accept)
    cancel_button.clicked.connect(dialog.reject)
    button_row.addWidget(continue_button)
    button_row.addWidget(cancel_button)
    button_row.addStretch(1)
    layout.addLayout(button_row, 1, 0, 1, 2)

    execute = getattr(dialog, "exec", None)
    if execute is None:
        execute = dialog.exec_
    execute()

    accepted = getattr(QtWidgets.QDialog, "Accepted", None)
    if accepted is None:
        accepted = QtWidgets.QDialog.DialogCode.Accepted
    if dialog.result() != accepted:
        return None
    return tuple(checkbox.isChecked() for checkbox in checkboxes)


def _open_template_folder(folder_path):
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


def _warning_dialog(title):
    qt = load_qt()
    QtCore, QtWidgets = qt.QtCore, qt.QtWidgets
    dialog = QtWidgets.QDialog(main_window())
    dialog.setWindowTitle(title)

    layout = QtWidgets.QGridLayout(dialog)
    layout.setColumnStretch(1, 1)

    # dialog.style() can fail in Maya with "QProxyStyle already deleted", so
    # take the standard warning icon from a message box that is never shown.
    icon_source = QtWidgets.QMessageBox()
    icon_source.setIcon(QtWidgets.QMessageBox.Warning)
    warning_icon = QtWidgets.QLabel(dialog)
    warning_icon.setPixmap(icon_source.iconPixmap())
    align_top = getattr(QtCore.Qt, "AlignTop", None)
    if align_top is None:
        align_top = QtCore.Qt.AlignmentFlag.AlignTop
    warning_icon.setAlignment(align_top)
    layout.addWidget(warning_icon, 0, 0)

    content_layout = QtWidgets.QVBoxLayout()
    layout.addLayout(content_layout, 0, 1)
    return dialog, layout, content_layout, QtCore, QtWidgets


def confirm_save_new_templates(template_directory, descriptions):
    display_descriptions = [
        description[:-len("_Description")]
        if description.endswith("_Description")
        else description
        for description in descriptions
    ]
    escaped_descriptions = "<br>".join(
        html.escape(description, quote=False) for description in display_descriptions
    )
    count = len(display_descriptions)
    noun = "Description" if count == 1 else "Descriptions"
    dialog, layout, content_layout, QtCore, QtWidgets = _warning_dialog(
        "Save New XGen Templates?"
    )
    rich_text = getattr(QtCore.Qt, "RichText", None)
    if rich_text is None:
        rich_text = QtCore.Qt.TextFormat.RichText

    location_label = QtWidgets.QLabel(dialog)
    location_label.setTextFormat(rich_text)
    location_label.setText(
        "New templates will be saved to:<br><b><i>{}</i></b>".format(
            html.escape(condensed_folder_path(template_directory), quote=True)
        )
    )
    location_label.setWordWrap(True)
    content_layout.addWidget(location_label)

    open_button = QtWidgets.QPushButton("Open", dialog)
    open_button.clicked.connect(
        lambda *_: _open_template_folder(template_directory)
    )
    open_row = QtWidgets.QHBoxLayout()
    open_row.addWidget(open_button)
    open_row.addStretch(1)
    content_layout.addLayout(open_row)
    content_layout.addSpacing(8)

    descriptions_label = QtWidgets.QLabel(dialog)
    descriptions_label.setTextFormat(rich_text)
    descriptions_label.setText(
        "<b><i>Saving {} {}...</i></b><br><br>{}<br><br>"
        "<b><i>Continue?</i></b>".format(
            count,
            noun,
            escaped_descriptions,
        )
    )
    descriptions_label.setWordWrap(True)
    content_layout.addWidget(descriptions_label)

    button_row = QtWidgets.QHBoxLayout()
    button_row.addStretch(1)
    yes_button = QtWidgets.QPushButton("Yes", dialog)
    no_button = QtWidgets.QPushButton("No", dialog)
    no_button.setDefault(True)
    yes_button.clicked.connect(dialog.accept)
    no_button.clicked.connect(dialog.reject)
    button_row.addWidget(yes_button)
    button_row.addWidget(no_button)
    layout.addLayout(button_row, 1, 0, 1, 2)

    execute = getattr(dialog, "exec", None)
    if execute is None:
        execute = dialog.exec_
    execute()
    accepted = getattr(QtWidgets.QDialog, "Accepted", None)
    if accepted is None:
        accepted = QtWidgets.QDialog.DialogCode.Accepted
    return dialog.result() == accepted


def show_empty_template_folder(template_directory):
    dialog, layout, content_layout, QtCore, QtWidgets = _warning_dialog(
        "No XGen Templates Found"
    )
    rich_text = getattr(QtCore.Qt, "RichText", None)
    if rich_text is None:
        rich_text = QtCore.Qt.TextFormat.RichText

    location_label = QtWidgets.QLabel(dialog)
    location_label.setTextFormat(rich_text)
    location_label.setText(
        "No .json template files were found in:<br><b><i>{}</i></b>".format(
            html.escape(condensed_folder_path(template_directory), quote=True)
        )
    )
    location_label.setWordWrap(True)
    content_layout.addWidget(location_label)

    open_button = QtWidgets.QPushButton("Open", dialog)
    open_button.clicked.connect(
        lambda *_: _open_template_folder(template_directory)
    )
    open_row = QtWidgets.QHBoxLayout()
    open_row.addWidget(open_button)
    open_row.addStretch(1)
    content_layout.addLayout(open_row)
    content_layout.addSpacing(8)

    continue_label = QtWidgets.QLabel(dialog)
    continue_label.setTextFormat(rich_text)
    continue_label.setText("<b><i>Continue?</i></b>")
    content_layout.addWidget(continue_label)

    button_row = QtWidgets.QHBoxLayout()
    button_row.addStretch(1)
    ok_button = QtWidgets.QPushButton("OK", dialog)
    ok_button.setDefault(True)
    ok_button.clicked.connect(dialog.accept)
    button_row.addWidget(ok_button)
    button_row.addStretch(1)
    layout.addLayout(button_row, 1, 0, 1, 2)

    execute = getattr(dialog, "exec", None)
    if execute is None:
        execute = dialog.exec_
    execute()


def confirm_template_overwrite(output_path):
    return _ask(
        "Overwrite Template?",
        template_overwrite_text(output_path),
        "Overwrite",
        "Cancel",
    )


def template_overwrite_text(output_path):
    relative_path = os.path.relpath(output_path, project_root()).replace("\\", "/")
    return (
        "<div style='text-align: left;'>"
        "A file already exists at:<br>{}"
        "</div>"
        "<div style='text-align: center; margin-top: 8px;'>"
        "Overwrite it with selected description?"
        "</div>"
    ).format(html.escape(relative_path, quote=True))
