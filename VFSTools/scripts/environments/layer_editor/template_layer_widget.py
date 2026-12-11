# ------------ IMPORT LIBRARIES/MODULES ------------
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QColorDialog, QFileDialog

from environments.layer_editor.layer_data import VFSLayerData
from environments.layer_editor.layer_widget import LayerWidget, LAYER_MODES, RES_MODES
from environments.layer_editor.utils import hex_to_rgb
from environments.layer_editor.constants import VISIBLE, HIDDEN, TEMPLATE_LAYER_UUID

# ------------ TEMPLATE LAYER ROW ------------
# Looks like a normal layer row, but it is NOT tied to any Maya layer node.
# It only edits the TEMPLATE's *draft*: nothing is saved or applied until the user presses Apply
# (see TemplatePanel).

class TemplateLayerWidget(LayerWidget):

    IS_TEMPLATE = True

    value_set = Signal(str, object)     # The user changed a setting: field name, new value
    reset_requested = Signal()          # The user asked to clear the template (still needs Apply)

    def __init__(self, template):
        data = VFSLayerData(uuid=TEMPLATE_LAYER_UUID, maya_layer_name="")
        template.fill_display(data)
        super().__init__(data)

        self.template = template
        self._loading = False
        self._customize_ui()

    # ------------ UI TWEAKS ------------

    def _customize_ui(self):
        self.setToolTip("Settings new layers start with.\n"
                        "Changes only take effect after clicking Apply.")

        # The name field holds the base name for layers: Name_01, Name_02, ...
        self.name_edit.setReadOnly(False)
        self.name_edit.setText(self.template.get("layer_name"))
        self.name_edit.setPlaceholderText("Layer name")
        self.name_edit.setToolTip("Base name for layers: Name_01, Name_02, ...\n"
                                  "Leave empty to keep Maya's default layer names.")
        self._refresh_name_style()

        # Nothing to export, and no layer whose meshes could be filtered (the All / Geo / UCX view is per layer)
        self.export_button.setVisible(False)
        self.ucx_button.setVisible(False)

        self.color_button.setToolTip("Color layers start with")
        self.visibility_button.setToolTip("Visibility layers start with")
        self.mode_button.setToolTip("Layer mode layers start with: Normal / Template / Reference")
        self.export_toggle.setToolTip("Toggle export settings")
        self.path_button.setToolTip("Export folder layers start with (the Engine folder on Baked layers)")
        self.second_path_button.setToolTip("RGBm folder (Tiled) / Baking folder (Baked) layers start with")
        self.origin_checkbox.setToolTip("Layers start with 'move to origin' enabled")
        self.rgbm_checkbox.setToolTip("Layers start with 'run RGB Mask on export' enabled (Tiled layers)")
        self.mode_tab.setToolTip("Layers start in this mode (click to switch between Tiled and Baked)")
        self.res_button.setToolTip("Layers start on this mode: High-Low / High / Low")

    # ------------ REFRESH ------------

    def refresh(self):
        """Re-read everything from the template draft (after Reset, or after a scene change)."""
        self._loading = True
        try:
            self.data = VFSLayerData(uuid=TEMPLATE_LAYER_UUID, maya_layer_name="")
            self.template.fill_display(self.data)
            d = self.data

            self.name_edit.setText(self.template.get("layer_name"))
            self.name_edit.setCursorPosition(0)
            self.visibility_button.setChecked(not d.visibility)
            self.visibility_button.setIcon(QIcon(VISIBLE) if d.visibility else QIcon(HIDDEN))
            self.mode_button.setText(LAYER_MODES[d.display_type])
            self.origin_checkbox.setChecked(d.use_origin)
            self.rgbm_checkbox.setChecked(d.rgbm_on_export)
            # (The path boxes are filled in by _refresh_mode_ui -> _refresh_path_view)
            if d.export_path or d.rgbm_export_path or d.baking_export_path or d.rgbm_on_export:
                self.export_toggle.setChecked(True)
            self.apply_color_styles()
            self._refresh_mode_ui()     # Tab, HL/H/L button, and which second row (RGBm / Baking) is shown (also refreshes the path view)
        finally:
            self._loading = False

    def _emit_value(self, name, value):
        if not self._loading:
            self.value_set.emit(name, value)

    # ------------ OVERRIDES: edit the draft only, never touch Maya ------------

    def finish_rename(self):
        self.name_edit.setCursorPosition(0)
        self._emit_value("layer_name", self.name_edit.text().strip())

    def on_visibility_changed(self, hidden):
        self.data.visibility = not hidden
        self.visibility_button.setIcon(QIcon(HIDDEN) if hidden else QIcon(VISIBLE))
        self._emit_value("visibility", self.data.visibility)

    def cycle_layer_mode(self):
        next_mode = (self.data.display_type + 1) % len(LAYER_MODES)
        self.data.display_type = next_mode
        self.mode_button.setText(LAYER_MODES[next_mode])
        self._emit_value("display_type", next_mode)

    def on_origin_changed(self, checked):
        self.data.use_origin = checked
        self._emit_value("use_origin", checked)

    def on_rgbm_toggled(self, checked):
        self.data.rgbm_on_export = checked
        self._refresh_path_view()
        self._emit_value("rgbm_on_export", checked)

    def set_baked(self, baked):
        baked = bool(baked)
        if baked == self.data.baked:
            return
        self.data.baked = baked
        self.data.res_mode = "HL"       # Baked starts on High-Low, Tiled is always High-Low
        self._refresh_mode_ui()
        self._emit_value("baked", baked)
        self._emit_value("res_mode", "HL")

    def toggle_bake_mode(self):
        # The template has no layer contents, so there is nothing to confirm
        self.set_baked(not self.data.baked)

    def cycle_ucx_mode(self):
        pass  # The All / Geo / UCX view belongs to real layers, not to the template

    def cycle_res_mode(self):
        # No layer to look at here, so it simply cycles HL -> H -> L -> HL
        next_mode = RES_MODES[(RES_MODES.index(self.data.res_mode) + 1) % len(RES_MODES)]
        self.data.res_mode = next_mode
        self.res_button.setText(next_mode)
        self._emit_value("res_mode", next_mode)

    def _name_is_editing(self):
        return False    # The name field is always editable, but keeps the flat row look

    def pick_color(self):
        color = QColorDialog.getColor(self._picker_start_color())
        if not color.isValid():
            return
        rgb = hex_to_rgb(color.name())
        self.data.color_rgb = rgb
        self.apply_color_styles()
        self._emit_value("color_rgb", rgb)

    def pick_export_path(self):
        path = QFileDialog.getExistingDirectory(
            self,
            "Select Template Engine Export Folder" if self.data.baked else "Select Template Export Folder",
            self.data.export_path or ""
        )
        if path:
            self.data.export_path = path
            self._refresh_path_view()
            self._emit_value("export_path", path)

    def pick_second_path(self):
        if self.data.baked:
            path = QFileDialog.getExistingDirectory(self, "Select Template Baking Export Folder", self.data.baking_export_path or "")
            if path:
                self.data.baking_export_path = path
                self._refresh_path_view()
                self._emit_value("baking_export_path", path)
        else:
            path = QFileDialog.getExistingDirectory(self, "Select Template RGBm Export Folder", self.data.rgbm_export_path or "")
            if path:
                self.data.rgbm_export_path = path
                self._refresh_path_view()
                self._emit_value("rgbm_export_path", path)

    def start_rename(self):
        pass  # The name field is always editable

    def export_layer(self):
        pass  # Nothing to export

    def eventFilter(self, obj, event):
        return False  # No double-click rename, no selection

    # ------------ CONTEXT MENU / MOUSE ------------

    def show_context_menu(self, pos):
        menu = QMenu(self)
        title = menu.addAction("Template Layer")
        title.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Reset Template", self.reset_requested.emit)
        menu.exec(pos)

    def mousePressEvent(self, event):
        # Never selectable (so it can't be deleted/moved from the toolbar); right click only opens the menu
        if event.button() == Qt.RightButton:
            self.show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        pass  # No drag
