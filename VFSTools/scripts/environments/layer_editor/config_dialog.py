# ------------ IMPORT LIBRARIES/MODULES ------------
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QVBoxLayout, QCheckBox

from environments.layer_editor import settings

# (setting, label, tooltip)
OPTIONS = [
    (settings.TEMPLATE_LAYER, "Template Layer",
     "Show the TEMPLATE LAYER and give new layers its settings."),
    (settings.EXPORT_BUTTONS, "Export Selected / Export All",
     "Show the Export Selected and Export All buttons under the layer list."),
    (settings.AUTO_GROUPS, "Auto Group Creation",
     "Create and manage layer groups. Off: layers and groups behave as in native Maya."),
]


class ConfigDialog(QDialog):
    option_changed = Signal(str, bool)      # setting, new value

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Layer Tools Configuration")
        self.setMinimumWidth(260)
        layout = QVBoxLayout(self)
        for key, label, tip in OPTIONS:
            box = QCheckBox(label)
            box.setToolTip(tip)
            box.setChecked(settings.get(key))
            box.toggled.connect(lambda checked, k=key: self.option_changed.emit(k, checked))
            layout.addWidget(box)
