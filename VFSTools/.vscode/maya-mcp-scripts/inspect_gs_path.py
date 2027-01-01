import importlib
import json
import sys

import maya.cmds as cmds
import maya.OpenMayaUI as omui

try:
    from PySide6 import QtWidgets
    import shiboken6 as shiboken
except ImportError:
    from PySide2 import QtWidgets
    import shiboken2 as shiboken


scripts_dir = r"F:\VFS\VFSTools-for-Maya\VFSTools\scripts"
if scripts_dir not in sys.path:
    sys.path.insert(0, scripts_dir)

from characters.xgen_template import style, window
from characters.xgen_template.constants import (
    OPTION_VAR_GS_CURVETOOLS_MOD_PATH,
    OPTION_VAR_RENDER_FOLDER,
    OPTION_VAR_SF6_MOD_FILES_HISTORY,
    OPTION_VAR_SF6_MOD_FILES_PATH,
    OPTION_VAR_SF6_NOESIS_EXPORT_HISTORY,
    OPTION_VAR_SF6_NOESIS_EXPORT_PATH,
    OPTION_VAR_SF6_NOESIS_INSTALL_HISTORY,
    OPTION_VAR_SF6_NOESIS_INSTALL_PATH,
    OPTION_VAR_SF6_SBS_HISTORY,
    OPTION_VAR_SF6_SBS_PATH,
    STEP_7,
)

importlib.reload(style)
importlib.reload(window)
window.show()
QtWidgets.QApplication.processEvents()

control_names = (
    "xGenToolsGsCurveToolsLocationButton",
    "xGenToolsRenderLocationButton",
    "xGenToolsSf6SbsLocationButton",
    "xGenToolsSf6NoesisInstallLocationButton",
    "xGenToolsSf6NoesisExportLocationButton",
    "xGenToolsSf6ModFilesLocationButton",
)
result = {
    "workspace_control_exists": cmds.workspaceControl(
        "xGenToolsWorkspaceControl",
        query=True,
        exists=True,
    ),
    "gs_icon_controls": [
        control
        for control in (cmds.lsUI(type="iconTextButton") or [])
        if "GsCurveTools" in control
    ],
    "matching_ui_controls": [
        control
        for control in (cmds.lsUI(controls=True) or [])
        if "xGenTools" in control
    ],
    "path_fields": [],
    "path_preferences": {},
    "step_7_alignment": None,
}

step_pointer = omui.MQtUtil.findControl(STEP_7)
if step_pointer:
    step_widget = shiboken.wrapInstance(int(step_pointer), QtWidgets.QLabel)
    result["step_7_alignment"] = int(step_widget.alignment())

path_option_vars = (
    OPTION_VAR_RENDER_FOLDER,
    OPTION_VAR_GS_CURVETOOLS_MOD_PATH,
    OPTION_VAR_SF6_SBS_PATH,
    OPTION_VAR_SF6_NOESIS_INSTALL_PATH,
    OPTION_VAR_SF6_NOESIS_EXPORT_PATH,
    OPTION_VAR_SF6_MOD_FILES_PATH,
)
history_option_vars = (
    OPTION_VAR_SF6_SBS_HISTORY,
    OPTION_VAR_SF6_NOESIS_INSTALL_HISTORY,
    OPTION_VAR_SF6_NOESIS_EXPORT_HISTORY,
    OPTION_VAR_SF6_MOD_FILES_HISTORY,
)
for option_var in path_option_vars:
    exists = cmds.optionVar(exists=option_var)
    value = cmds.optionVar(query=option_var) if exists else ""
    result["path_preferences"][option_var] = {
        "exists": exists,
        "has_value": bool(value),
    }
for option_var in history_option_vars:
    exists = cmds.optionVar(exists=option_var)
    raw_history = cmds.optionVar(query=option_var) if exists else "[]"
    history = json.loads(raw_history)
    if not isinstance(history, list):
        raise ValueError(
            "Maya path history optionVar '{}' is not a list.".format(option_var)
        )
    result["path_preferences"][option_var] = {
        "exists": exists,
        "entry_count": len(history),
    }

for control_name in control_names:
    control_exists = cmds.iconTextButton(control_name, exists=True)
    field = {
        "control": control_name,
        "exists": control_exists,
        "maya_label": (
            cmds.iconTextButton(control_name, query=True, label=True)
            if control_exists
            else None
        ),
    }
    if control_exists:
        pointer = omui.MQtUtil.findControl(control_name)
        field["control_pointer"] = int(pointer) if pointer else None
        if pointer:
            widget = shiboken.wrapInstance(int(pointer), QtWidgets.QWidget)
            widgets = [widget] + widget.findChildren(QtWidgets.QWidget)
            labels = []
            for child in widgets:
                if not isinstance(child, QtWidgets.QLabel):
                    continue
                if child.objectName() != "xGenToolsPathDisplayLabel":
                    continue
                labels.append(
                    {
                        "text": child.text(),
                        "alignment": int(child.alignment()),
                        "geometry": [
                            child.x(),
                            child.y(),
                            child.width(),
                            child.height(),
                        ],
                        "parent_name": (
                            child.parentWidget().objectName()
                            if child.parentWidget() is not None
                            else None
                        ),
                        "visible": child.isVisible(),
                    }
                )
            field["widget_geometry"] = [
                widget.x(),
                widget.y(),
                widget.width(),
                widget.height(),
            ]
            field["path_labels"] = labels
    result["path_fields"].append(field)

print(json.dumps(result, indent=2))
