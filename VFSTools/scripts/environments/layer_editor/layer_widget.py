# ------------ IMPORT LIBRARIES/MODULES ------------
import webbrowser
from pathlib import Path

from maya import cmds, mel

from PySide6.QtCore import Qt, Signal, QEvent, QRectF
from PySide6.QtGui import QDrag, QIcon, QColor, QPainter, QPainterPath, QFont, QFontMetrics
from PySide6.QtWidgets import (QWidget, QPushButton, QLineEdit, QHBoxLayout,
                                QVBoxLayout, QCheckBox, QComboBox, QColorDialog,
                                QFileDialog, QMessageBox, QMenu, QFrame, QLabel,
                                QSizePolicy)

from environments.layer_editor.layer_data import VFSLayerData
from environments.layer_editor.utils import hex_to_rgb, rgb_to_hex, contrast_text_color
from environments.layer_editor.constants import VISIBLE, HIDDEN, CONFIG_DROPDOWN, FOLDER_OPEN, BUG_REPORT_URL, HELP, BUG_REPORT, DRAG_HANDLE, UNDO, NEUTRAL_ROW_COLOR

# Layer display types and their labels for the cycling button
LAYER_MODES = ["N", "T", "R"]

# Baked pipeline: which part of the layer is shown / exported. H = only *_HIGH / *_high, L = only *_LOW / *_low, HL = everything
RES_MODES = ["H", "L", "HL"]
RES_TOKENS = {"H": "HIGH", "L": "LOW"}            # Used for the matching and for the exported file name
RES_NAMES = {"H": "High", "L": "Low", "HL": "High-Low (all objects)"}

# Colors of the Baked / Tiled tab (fixed, so the text stays readable whatever the layer color is)
TILED_TAB_COLOR = "#2f5d7c"
BAKED_TAB_COLOR = "#a8641a"
TAB_WIDTH = 16

# Row heights: just the top row, or with the export settings row open
COLLAPSED_HEIGHT = 30
EXPANDED_HEIGHT = 60

# Persistent mat named and renamed for RGBm exports
RGBM_SHARED_MATERIAL = "M_RGBm_shared"
OLD_SHARED_MATERIAL = "M_LEGC_shared"      # Name used before the rename; scenes that still have it get it renamed (see _get_or_create_legc_material)

# ------------ BAKED / TILED TAB ------------
# A small lateral tab on the far left of the row. The text is drawn sideways (QPushButton can't rotate its own text).

class ModeTab(QPushButton):

    def __init__(self):
        super().__init__()
        self._baked = False
        self.setFixedWidth(TAB_WIDTH)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.set_baked(False)

    def set_baked(self, baked):
        self._baked = baked
        self.setToolTip("Baked mode (click to switch to Tiled)" if baked else "Tiled mode (click to switch to Baked)")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        color = QColor(BAKED_TAB_COLOR if self._baked else TILED_TAB_COLOR)
        if self.isDown():
            color = color.darker(125)
        elif self.underMouse():
            color = color.lighter(120)

        # Rounded rect that is wider than the tab: the overshoot is clipped, so only the left corners are round
        width, height = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, width + 6, height), 5, 5)
        painter.fillPath(path, color)

        # Sideways text (reads bottom to top), centered. The font shrinks if the row is too short for it.
        text = "Baked" if self._baked else "Tiled"
        font = QFont(self.font())
        font.setBold(True)
        for pixel_size in (10, 9, 8, 7):
            font.setPixelSize(pixel_size)
            if QFontMetrics(font).horizontalAdvance(text) <= height - 4:
                break
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.translate(width / 2, height / 2)
        painter.rotate(-90)
        painter.drawText(QRectF(-height / 2, -width / 2, height, width), Qt.AlignCenter, text)


# ------------ LAYER NAME EDIT ------------
# Subclassed to emit editingFinished on focus loss so clicking outside confirms rename

class LayerNameEdit(QLineEdit):
    def focusOutEvent(self, event):
        if not self.isReadOnly():
            self.editingFinished.emit()
        super().focusOutEvent(event)


# ------------ LAYER WIDGET CLASS ------------

class LayerWidget(QWidget):

    # ------------ SIGNALS ------------
    selected = Signal(object)           # Emitted when the layer is selected
    path_changed = Signal(str, str)     # Emitted when export path changes: uuid, export_path
    legc_path_changed = Signal(str, str)  # uuid, legc_export_path
    legc_state_changed = Signal(str, bool)  # uuid, legc_applied
    legc_on_export_changed = Signal(str, bool)  # uuid, legc_on_export
    setting_changed = Signal(str, str, object)  # uuid, field name, value (baked / res_mode / include_ucx, for the session cache)

    def __init__(self, data: VFSLayerData):
        super().__init__()
        self.data = data
        self._report = None                                 # Set while exporting as part of a batch (see _warn)
        self._text_color = "#dcdcdc"                        # Updated by apply_color_styles()
        self._name_overlay = "rgba(255, 255, 255, 10)"
        self.setFixedHeight(COLLAPSED_HEIGHT)
        self.setAttribute(Qt.WA_StyledBackground, True)

        # [Baked/Tiled tab] [the usual rows]. The tab spans the full height of the row (also when the export row is open)
        self.root_layout = QHBoxLayout(self)
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.mode_tab = ModeTab()
        self.content = QWidget()
        self.root_layout.addWidget(self.mode_tab)
        self.root_layout.addWidget(self.content, 1)

        self.main_layout = QVBoxLayout(self.content)
        self.main_layout.setSpacing(2)
        self.main_layout.setContentsMargins(4, 4, 4, 4)
        self.build_ui()
        self.populate_ui()
        self.connect_signals()

    # ------------ BUILD UI ------------

    def build_ui(self):

        # ---- TOP ROW ----
        self.top_row = QWidget()
        self.top_layout = QHBoxLayout(self.top_row)
        self.top_layout.setContentsMargins(0, 0, 0, 0)

        '''
        TODO: Get draggable feature working. For now, just commenting this out since it doesn't work currently.
        drag_handle_icon = QIcon(DRAG_HANDLE)
        drag_handle_pixmap = drag_handle_icon.pixmap(20, 20)
        self.drag_handle = QLabel()
        self.drag_handle.setPixmap(drag_handle_pixmap)
        self.drag_handle.setFixedWidth(16)
        self.drag_handle.setCursor(Qt.SizeVerCursor)
        self.top_layout.insertWidget(0, self.drag_handle)
        '''

        self.color_button = QPushButton()
        self.color_button.setFixedWidth(20)
        self.color_button.setToolTip("Pick layer color")

        self.name_edit = LayerNameEdit(self.data.maya_layer_name)
        self.name_edit.setMinimumWidth(80)
        self.name_edit.setReadOnly(True)
        self._refresh_name_style()
        self.name_edit.setToolTip("Layer name — double click to rename")
        self.name_edit.installEventFilter(self)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        # Baked mode only: which part of the layer is shown / exported (H / L / HL)
        self.res_button = QPushButton(self.data.res_mode)
        self.res_button.setFixedWidth(24)
        self.res_button.setToolTip("Cycle High / Low / High-Low: what is shown in the viewport and exported.\nHigh-Low shows everything and exports the HIGH and LOW as two separate files.")
        self.res_button.setVisible(False)

        self.visibility_button = QPushButton(QIcon(VISIBLE), "")
        self.visibility_button.setFixedWidth(24)
        self.visibility_button.setCheckable(True)
        self.visibility_button.setToolTip("Toggle layer visibility")

        self.mode_button = QPushButton(LAYER_MODES[self.data.display_type])
        self.mode_button.setFixedWidth(24)
        self.mode_button.setToolTip("Cycle layer mode: Normal / Template / Reference")

        self.export_toggle = QPushButton(QIcon(CONFIG_DROPDOWN), "")
        self.export_toggle.setFixedWidth(24)
        self.export_toggle.setCheckable(True)
        self.export_toggle.setToolTip("Toggle export settings")

        self.export_button = QPushButton("Export")
        self.export_button.setFixedWidth(60)
        self.export_button.setToolTip("Export layer")

        # self.top_layout.addWidget(self.drag_handle)
        self.top_layout.addWidget(self.color_button)
        self.top_layout.addWidget(self.name_edit)
        self.top_layout.addWidget(spacer)
        self.top_layout.addWidget(self.res_button)
        self.top_layout.addWidget(self.visibility_button)
        self.top_layout.addWidget(self.mode_button)
        self.top_layout.addWidget(self.export_toggle)
        self.top_layout.addWidget(self.export_button)

        # --- SEPARATOR ---
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setStyleSheet("color: rgba(255, 255, 255, 40);")
        self.separator.setVisible(False)

        # ---- BOTTOM ROW (export settings, hidden by default) ----
        self.bottom_row = QWidget()
        self.bottom_layout = QHBoxLayout(self.bottom_row)
        self.bottom_layout.setContentsMargins(0, 0, 0, 0)

        self.path_button = QPushButton(QIcon(FOLDER_OPEN), "")
        self.path_button.setFixedWidth(24)
        self.path_button.setToolTip("Set export folder")

        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("No export path set")
        self.path_edit.setToolTip("Export path")

        self.legc_path_edit = QLineEdit()
        self.legc_path_edit.setReadOnly(True)
        self.legc_path_edit.setPlaceholderText("No RGB Mask export path set")
        self.legc_path_edit.setToolTip("RGB Mask export path")
        self.legc_path_edit.setVisible(False)

        self.origin_checkbox = QCheckBox("Origin")
        self.origin_checkbox.setToolTip("Move objects to origin before exporting")

        self.legc_checkbox = QCheckBox("RGBm")
        self.legc_checkbox.setToolTip("Run RGB Mask UV operation on export")

        # Baked mode only: takes the place of the RGBm checkbox
        self.ucx_checkbox = QCheckBox("Include UCX")
        self.ucx_checkbox.setToolTip("Also export the UCX collision meshes that belong to the exported geometry")
        self.ucx_checkbox.setVisible(False)

        self.legc_undo_label = QLabel("RGBm")
        self.legc_undo_label.setVisible(False)

        self.legc_undo_button = QPushButton(QIcon(UNDO), "")
        self.legc_undo_button.setFixedWidth(20)
        self.legc_undo_button.setToolTip("Undo RGBm")
        self.legc_undo_button.setVisible(False)
        
        self.bottom_layout.addWidget(self.path_button)
        self.bottom_layout.addWidget(self.path_edit)
        self.bottom_layout.addWidget(self.legc_path_edit)
        self.bottom_layout.addWidget(self.origin_checkbox)
        self.bottom_layout.addWidget(self.legc_checkbox)
        self.bottom_layout.addWidget(self.ucx_checkbox)
        self.bottom_layout.addWidget(self.legc_undo_button)
        self.bottom_layout.addWidget(self.legc_undo_label)

        self.bottom_row.setVisible(False)

        # ---- ADD ROWS TO MAIN LAYOUT ----
        self.main_layout.addWidget(self.top_row)
        self.main_layout.addWidget(self.separator)
        self.main_layout.addWidget(self.bottom_row)

    def populate_ui(self):
        # Visibility button reflects current state
        self.visibility_button.setChecked(not self.data.visibility)
        self.visibility_button.setIcon(QIcon(HIDDEN) if not self.data.visibility else QIcon(VISIBLE))

        self.mode_button.setText(LAYER_MODES[self.data.display_type])
        self.origin_checkbox.setChecked(self.data.use_origin)

        if self.data.export_path:
            self.path_edit.setText(self.data.export_path)
            self.export_toggle.setChecked(True)
            self.toggle_export_row(True)

        if self.data.legc_export_path:
            self.legc_path_edit.setText(self.data.legc_export_path)

        # Signals aren't connected yet, so this doesn't trigger on_legc_toggled
        self.legc_checkbox.setChecked(self.data.legc_on_export)

        # Baked / Tiled state (Tiled always sits on High-Low)
        if self.data.res_mode not in RES_MODES or not self.data.baked:
            self.data.res_mode = "HL"
        self.ucx_checkbox.setChecked(self.data.include_ucx)
        self._refresh_mode_ui()     # Which controls are visible for the current mode (also refreshes the path view)

        self.name_edit.setCursorPosition(0)
        self.apply_color_styles()

    def connect_signals(self):
        self.color_button.clicked.connect(self.pick_color)
        self.name_edit.editingFinished.connect(self.finish_rename)
        self.visibility_button.toggled.connect(self.on_visibility_changed)
        self.mode_button.clicked.connect(self.cycle_layer_mode)
        self.export_toggle.toggled.connect(self.toggle_export_row)
        self.export_button.clicked.connect(self.export_layer)
        self.path_button.clicked.connect(self.pick_export_path)
        self.origin_checkbox.toggled.connect(self.on_origin_changed)
        self.legc_checkbox.toggled.connect(self.on_legc_toggled)
        self.legc_undo_button.clicked.connect(self.undo_legc)
        self.mode_tab.clicked.connect(self.toggle_bake_mode)
        self.res_button.clicked.connect(self.cycle_res_mode)
        self.ucx_checkbox.toggled.connect(self.on_include_ucx_toggled)

    # ------------ EVENT FILTER ------------

    def eventFilter(self, obj, event):
        if obj == self.name_edit:
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self.start_rename()
                return True
            if event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.LeftButton:
                    self.selected.emit(self)
        return super().eventFilter(obj, event)

    # ------------ RENAME ------------

    def start_rename(self):
        self.name_edit.setReadOnly(False)
        self._refresh_name_style()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    def finish_rename(self):
        self.name_edit.setReadOnly(True)
        self._refresh_name_style()
        self.name_edit.setCursorPosition(0)
        self.rename_layer()

    # ------------ SELECTION ------------

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selected.emit(self)
        elif event.button() == Qt.RightButton:
            self.show_context_menu(event.globalPosition().toPoint())
        # Handled here. Calling super() would mark the click as unhandled, so it would bubble up to the
        # layer list's "click on empty space clears the selection" and deselect this row again.
        event.accept()

    def set_selected(self, is_selected: bool):
        """Toggle visual selected state."""
        self.setProperty("selected", is_selected)
        self.style().unpolish(self)
        self.style().polish(self)

    # ------------ CONTEXT MENU ------------

    def show_context_menu(self, pos):
        menu = QMenu(self)

        # Title — disabled so it acts as a label
        title = menu.addAction("VFS Layer Tools")
        title.setEnabled(False)
        menu.addSeparator()

        menu.addAction("Select All", self.select_all)
        menu.addAction("Select SM", self.select_sm)
        menu.addAction("Select UCX", self.select_ucx)
        menu.addSeparator()
        menu.addAction("Add To Layer", self.add_selection_to_layer)
        menu.addAction("Remove From Layer", self.remove_selection_from_layer)
        menu.addAction("Empty Layer", self.empty_layer)
        menu.addSeparator()
        menu.addAction("Help", self.open_help)
        menu.addAction("Report A Bug", self.report_bug)

        menu.exec(pos)

    # ------------ EXPORT ROW TOGGLE ------------

    def toggle_export_row(self, checked):
        self.bottom_row.setVisible(checked)
        self.separator.setVisible(checked)
        self.export_toggle.setIcon(QIcon(CONFIG_DROPDOWN))
        self.setFixedHeight(EXPANDED_HEIGHT if checked else COLLAPSED_HEIGHT)

    # ------------ RGBm TOGGLE ------------

    def on_legc_toggled(self, checked):
        # The checkbox is a stored per-layer setting: "run RGB Mask on export"
        self.data.legc_on_export = checked
        self.legc_on_export_changed.emit(self.data.uuid, checked)
        self._refresh_path_view()

    def _should_run_legc(self):
        # The pass is skipped when it has already been applied (the checkbox is hidden then, but may still be ticked)
        # RGBm only belongs to the Tiled pipeline: Baked layers never run it
        return self.legc_checkbox.isChecked() and not self.data.legc_applied and not self.data.baked

    def _refresh_path_view(self):
        # Show the RGBm export path while RGBm is active, the regular export path otherwise
        show_legc = self._should_run_legc()
        self.path_edit.setVisible(not show_legc)
        self.legc_path_edit.setVisible(show_legc)

    # ------------ MAYA UPDATES ------------

    def on_visibility_changed(self, hidden):
        # Button is checked when layer is HIDDEN, so we invert
        self.data.visibility = not hidden
        cmds.setAttr(f"{self.data.maya_layer_name}.visibility", not hidden)
        self.visibility_button.setIcon(QIcon(HIDDEN) if hidden else QIcon(VISIBLE))
        mel.eval("updateLayerEditor();")

    def cycle_layer_mode(self):
        # Cycle through Normal (0) -> Template (1) -> Reference (2) -> Normal (0)
        next_mode = (self.data.display_type + 1) % len(LAYER_MODES)
        self.data.display_type = next_mode
        self.mode_button.setText(LAYER_MODES[next_mode])
        cmds.setAttr(f"{self.data.maya_layer_name}.displayType", next_mode)

    def on_origin_changed(self, checked):
        self.data.use_origin = checked

    # ------------ BAKED / TILED MODE ------------

    def _refresh_mode_ui(self):
        """Show the controls that belong to the current mode.
            Tiled: exactly the original row (RGBm checkbox, or the RGBm undo button once RGBm was applied).
            Baked: the H/L/HL button, and the Include UCX checkbox instead of the RGBm checkbox / RGBm undo button.
                   (legc_applied is kept, so the undo button comes back when the layer goes back to Tiled.)"""
        baked = self.data.baked
        legc_undo_visible = self.data.legc_applied and not baked

        self.mode_tab.set_baked(baked)
        self.res_button.setVisible(baked)
        self.res_button.setText(self.data.res_mode)
        self.ucx_checkbox.setVisible(baked)
        self.legc_checkbox.setVisible(not baked and not self.data.legc_applied)
        self.legc_undo_button.setVisible(legc_undo_visible)
        self.legc_undo_label.setVisible(legc_undo_visible)
        self._refresh_path_view()

    def toggle_bake_mode(self):
        self.set_baked(not self.data.baked)

    def set_baked(self, baked):
        baked = bool(baked)
        if baked == self.data.baked:
            return

        previous_res_mode = self.data.res_mode
        self.data.baked = baked
        self.data.res_mode = "HL"     # Baked starts on High-Low, and Tiled always shows everything

        # Leaving Baked while only High or Low was shown: show the whole layer again
        if previous_res_mode != "HL":
            self._apply_res_visibility("HL")

        self._refresh_mode_ui()
        self.setting_changed.emit(self.data.uuid, "baked", baked)
        self.setting_changed.emit(self.data.uuid, "res_mode", "HL")

    def on_include_ucx_toggled(self, checked):
        self.data.include_ucx = checked
        self.setting_changed.emit(self.data.uuid, "include_ucx", checked)

    def cycle_res_mode(self):
        """H -> L -> HL -> H. A High or Low mode with no matching objects is skipped, with one pop-up saying so."""
        current = self.data.res_mode if self.data.res_mode in RES_MODES else "HL"
        start = RES_MODES.index(current)

        missing = []
        candidate = current
        for step in range(1, len(RES_MODES) + 1):
            candidate = RES_MODES[(start + step) % len(RES_MODES)]
            if candidate == "HL" or self._find_res_roots(candidate):
                break
            missing.append(candidate)

        if candidate != current:
            self._set_res_mode(candidate)

        if missing:
            self._warn_no_res_objects(missing, candidate)

    def _set_res_mode(self, mode):
        self._apply_res_visibility(mode)
        self.data.res_mode = mode
        self.res_button.setText(mode)
        self.setting_changed.emit(self.data.uuid, "res_mode", mode)

    def apply_saved_res_visibility(self):
        """For a layer that was just created with a Baked High/Low template: show only that part.
        Falls back to High-Low quietly when nothing matches."""
        if self.data.baked and self.data.res_mode in RES_TOKENS:
            mode = self.data.res_mode if self._find_res_roots(self.data.res_mode) else "HL"
            self._set_res_mode(mode)

    def _warn_no_res_objects(self, missing, now_showing):
        names = " or ".join(RES_TOKENS[m] for m in missing)
        patterns = " and ".join(f"groups named *_{RES_TOKENS[m]} / objects named *_{RES_TOKENS[m].lower()}" for m in missing)
        QMessageBox.warning(
            self,
            "No Objects Found",
            f"No {names} objects found in layer '{self.data.maya_layer_name}'.\n\n"
            f"Looked for {patterns}.\n\n"
            f"Now showing: {RES_NAMES[now_showing]}."
        )

    # ------------ HIGH / LOW MATCHING ------------

    @staticmethod
    def _short_name(node):
        return node.split("|")[-1].split(":")[-1]       # No path, no namespace

    @staticmethod
    def _is_ucx(node):
        return node.split("|")[-1].startswith("UCX_")

    @staticmethod
    def _has_geometry(node):
        return bool(cmds.listRelatives(node, shapes=True, fullPath=True, noIntermediate=True))

    @staticmethod
    def _descendant_transforms(node):
        return cmds.listRelatives(node, allDescendents=True, fullPath=True, type="transform") or []

    def _layer_members(self):
        return cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []

    def _layer_nodes(self, members=None):
        """Every transform in the layer: the members and everything below them (full paths, no duplicates)."""
        nodes = []
        for member in (self._layer_members() if members is None else members):
            if not cmds.objectType(member, isAType="transform"):
                continue
            nodes.append(member)
            nodes.extend(self._descendant_transforms(member))
        return list(dict.fromkeys(nodes))

    def _find_res_roots(self, mode, members=None):
        """The top-most nodes in this layer that make up the High ("H") or Low ("L") geometry.

        - A GROUP (transform without a shape) matches when its name ends in _HIGH / _LOW, in any letter case.
        - A MESH (transform with a shape) matches when its name ends in _high / _low, exactly like that.
        Everything under a match belongs to it. UCX meshes never match by themselves (they only come along
        when they sit under a match), and a match with no geometry in it (an empty group) doesn't count."""
        suffix = "_" + RES_TOKENS[mode].lower()

        matched = []
        for node in self._layer_nodes(members):
            if self._is_ucx(node):
                continue
            name = self._short_name(node)
            if self._has_geometry(node):
                hit = name.endswith(suffix)             # Meshes: case sensitive
            else:
                hit = name.lower().endswith(suffix)     # Groups: any case
            if hit:
                matched.append(node)

        # Keep only the top-most matches (a match inside another match is already covered)
        roots = [n for n in matched if not any(n.startswith(other + "|") for other in matched)]

        # Keep only the ones that actually hold geometry
        def has_real_geometry(root):
            return any(self._has_geometry(n) and not self._is_ucx(n) for n in [root] + self._descendant_transforms(root))

        return [root for root in roots if has_real_geometry(root)]

    def _apply_res_visibility(self, mode):
        """Show only the High / Low part of the layer (or everything for "HL") by setting the objects' visibility.
        Overrides any visibility the user set on those objects themselves."""
        if not cmds.objExists(self.data.maya_layer_name):
            return

        members = self._layer_members()
        nodes = self._layer_nodes(members)

        if mode == "HL":
            visible = set(nodes)
        else:
            visible = set()
            for root in self._find_res_roots(mode, members):
                visible.add(root)
                visible.update(self._descendant_transforms(root))
                # The groups above a match have to stay visible, or the match would be hidden along with them
                parts = root.split("|")
                for i in range(2, len(parts)):
                    visible.add("|".join(parts[:i]))

        cmds.undoInfo(openChunk=True, chunkName="VFSHighLowMode")
        try:
            for node in nodes:
                try:
                    cmds.setAttr(f"{node}.visibility", node in visible)
                except RuntimeError:
                    pass    # Locked or connected visibility: leave that one alone
        finally:
            cmds.undoInfo(closeChunk=True)

    def apply_template_value(self, name, value):
        """Set one setting on this layer from the TEMPLATE LAYER: data, Maya node and UI."""
        if name == "visibility":
            self.visibility_button.blockSignals(True)
            self.visibility_button.setChecked(not value)
            self.visibility_button.blockSignals(False)
            self.on_visibility_changed(not value)       # Button is checked when the layer is HIDDEN

        elif name == "display_type":
            self.data.display_type = value
            self.mode_button.setText(LAYER_MODES[value])
            cmds.setAttr(f"{self.data.maya_layer_name}.displayType", value)

        elif name == "color_rgb":
            layer = self.data.maya_layer_name
            if value is None:
                cmds.setAttr(f"{layer}.overrideRGBColors", 0)
                cmds.setAttr(f"{layer}.color", 0)
                self.data.color_rgb = None
            else:
                cmds.setAttr(f"{layer}.overrideRGBColors", 1)
                cmds.setAttr(f"{layer}.overrideColorRGB", value[0], value[1], value[2])
                self.data.color_rgb = tuple(value)
            self.apply_color_styles()

        elif name == "use_origin":
            self.origin_checkbox.setChecked(value)
            self.data.use_origin = value

        elif name == "export_path":
            self.data.export_path = value
            self.path_edit.setText(value)
            self.path_changed.emit(self.data.uuid, value)

        elif name == "legc_export_path":
            self.data.legc_export_path = value
            self.legc_path_edit.setText(value)
            self.legc_path_changed.emit(self.data.uuid, value)

        elif name == "legc_on_export":
            self.legc_checkbox.setChecked(value)
            self.data.legc_on_export = value
            self.legc_on_export_changed.emit(self.data.uuid, value)

        elif name == "baked":
            self.set_baked(value)

        elif name == "res_mode":
            # Only means something on a Baked layer. A mode with no matching objects falls back to High-Low
            # quietly, so applying the template to many layers doesn't open a pop-up per layer.
            if self.data.baked:
                self._set_res_mode(value if value == "HL" or self._find_res_roots(value) else "HL")

        elif name == "include_ucx":
            self.ucx_checkbox.setChecked(value)

    def refresh_from_data(self):
        """Show the Maya-driven settings (name, visibility, mode, color) from self.data, without writing
        anything back to Maya. Used by the resync button."""
        d = self.data
        if self.name_edit.isReadOnly():     # Don't overwrite a name that is being typed
            self.name_edit.setText(d.maya_layer_name)
            self.name_edit.setCursorPosition(0)
        self.visibility_button.blockSignals(True)
        self.visibility_button.setChecked(not d.visibility)
        self.visibility_button.blockSignals(False)
        self.visibility_button.setIcon(QIcon(VISIBLE) if d.visibility else QIcon(HIDDEN))
        self.mode_button.setText(LAYER_MODES[d.display_type])
        self.apply_color_styles()

    def rename_layer(self):
        new_name = self.name_edit.text()
        if not cmds.objExists(self.data.maya_layer_name):
            return
        new_layer_name = cmds.rename(self.data.maya_layer_name, new_name)
        self.data.maya_layer_name = new_layer_name

    # ------------ CONTEXT MENU ACTIONS ------------

    def select_all(self):
        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        all_objects = [obj for obj in members]
        for obj in members:
            descendants = cmds.listRelatives(obj, allDescendents=True, fullPath=True) or []
            all_objects.extend(descendants)
        if all_objects:
            cmds.select(all_objects)
        else:
            cmds.select(clear=True)

    def select_sm(self):
        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        sm_members = []
        for obj in members:
            all_nodes = [obj] + (cmds.listRelatives(obj, allDescendents=True, fullPath=True) or [])
            for node in all_nodes:
                short_name = node.split("|")[-1]
                if not short_name.startswith("UCX_") and cmds.nodeType(node) == "transform":
                    children = cmds.listRelatives(node, children=True, fullPath=True) or []
                    has_shape = any(cmds.nodeType(c) in ("mesh", "nurbsSurface", "nurbsCurve", "lattice") for c in children)
                    if has_shape:
                        sm_members.append(node)
        if sm_members:
            cmds.select(sm_members)
        else:
            cmds.select(clear=True)

    def select_ucx(self):
        """Select all UCX meshes in this layer."""
        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        ucx_members = []
        for obj in members:
            children = cmds.listRelatives(obj, allDescendents=True, fullPath=True) or []
            for child in children:
                if child.split("|")[-1].startswith("UCX_"):
                    ucx_members.append(child)
        if ucx_members:
            cmds.select(ucx_members)
        else:
            cmds.select(clear=True)

    def add_selection_to_layer(self):
        """Add currently selected Maya objects to this layer."""
        selection = cmds.ls(selection=True)
        if not selection:
            QMessageBox.warning(self, "Add To Layer", "Nothing is currently selected.")
            return
        cmds.editDisplayLayerMembers(self.data.maya_layer_name, *selection)

    def remove_selection_from_layer(self):
        """Remove currently selected Maya objects from this layer."""
        selection = cmds.ls(selection=True)
        if not selection:
            QMessageBox.warning(self, "Remove From Layer", "Nothing is currently selected.")
            return
        cmds.editDisplayLayerMembers("defaultLayer", *selection)

    def empty_layer(self):
        """Remove all objects from this layer."""
        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        if not members:
            QMessageBox.warning(self, "Empty Layer", "Layer is already empty.")
            return
        confirm = QMessageBox.question(
            self,
            "Empty Layer",
            f"Remove all {len(members)} object(s) from {self.data.maya_layer_name}?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            cmds.editDisplayLayerMembers("defaultLayer", *members)

    def open_help(self):
        # TODO: Add documentation URL
        pass

    def report_bug(self):
        webbrowser.open(BUG_REPORT_URL)

    # ------------ EXPORT PATH ------------

    def pick_export_path(self):
        is_legc = self._should_run_legc()
        current_path = self.data.legc_export_path if is_legc else self.data.export_path

        path = QFileDialog.getExistingDirectory(
            self,
            "Select RGBm Export Folder" if is_legc else "Select Export Folder",
            current_path or ""
        )
        if path:
            if is_legc:
                self.data.legc_export_path = path
                self.legc_path_edit.setText(path)
                self.legc_path_changed.emit(self.data.uuid, path)
            else:
                self.data.export_path = path
                self.path_edit.setText(path)
                self.path_changed.emit(self.data.uuid, path)

    # ------------ EXPORT HELPERS ------------

    def _get_top_level_members(self, members):
        """Filter members down to top-level transforms only, excluding shape nodes
        and transforms whose parent is also in the layer."""
        member_set = set(members)
        top_level = []
        for obj in members:
            if cmds.nodeType(obj) != "transform":
                continue
            parent = cmds.listRelatives(obj, parent=True, fullPath=True)
            if parent and parent[0] in member_set:
                continue
            top_level.append(obj)
        return top_level

    def _move_to_origin(self, members):
        """Move each top-level object to origin and return their original positions."""
        top_level = self._get_top_level_members(members)
        original_positions = {}
        for obj in top_level:
            pos = cmds.xform(obj, q=True, worldSpace=True, rotatePivot=True)
            original_positions[obj] = pos
            cmds.move(0, 0, 0, obj, worldSpace=True, rotatePivotRelative=True)
        return original_positions

    def _restore_positions(self, original_positions):
        """Restore each top-level object to its original position."""
        for obj, pos in original_positions.items():
            if cmds.objExists(obj):
                cmds.move(pos[0], pos[1], pos[2], obj, worldSpace=True, rotatePivotRelative=True)

    def _capture_shading_groups(self, valid_shapes):
        """Capture per-face and per-mesh shading group assignments for valid shapes."""
        # Build lookup sets for shapes and their parent transform names
        valid_shape_set = set(valid_shapes)
        valid_shape_short = {s.split("|")[-1] for s in valid_shapes}
        valid_transform_short = set()
        for shape in valid_shapes:
            try:
                parent = cmds.listRelatives(shape, parent=True, fullPath=True)
                if parent:
                    valid_transform_short.add(parent[0].split("|")[-1])
            except ValueError as value_error_msg:
                self._warn(
                    "RGBm Material Saving Failed",
                    f"Something went wrong with the RGBm Material Saving procedure.\n\n{value_error_msg}\n\nTry deleting history on the affected mesh."
                )

        # Get all SGs connected to valid shapes, deduplicated
        all_sgs = set()
        for shape in valid_shapes:
            sgs = cmds.listConnections(shape, type="shadingEngine") or []
            all_sgs.update(sgs)

        original_shading_groups = {}  # sg -> [components]

        for sg in all_sgs:
            sg_members = cmds.sets(sg, q=True) or []
            relevant_components = []

            for member in sg_members:
                if "." in member:
                    # Face-level assignment: node name before "." is the transform name
                    node_name = member.split(".")[0]
                    node_name = node_name.split("|")[-1]
                    if node_name in valid_transform_short:
                        relevant_components.append(member)
                else:
                    # Whole mesh assignment: check against shape names
                    short = member.split("|")[-1]
                    if member in valid_shape_set or short in valid_shape_short:
                        relevant_components.append(member)

            if relevant_components:
                original_shading_groups[sg] = relevant_components

        return original_shading_groups

    def _restore_shading_groups(self, original_shading_groups):
        """Restore per-face and per-mesh shading group assignments."""
        for sg, components in original_shading_groups.items():
            if not cmds.objExists(sg):
                continue
            valid_components = [c for c in components if cmds.objExists(c.split(".")[0])]
            if valid_components:
                cmds.sets(valid_components, edit=True, forceElement=sg)
        # Force viewport refresh to clear any stale shading group visualization
        cmds.refresh(force=True)

    # ------------ RGBm ------------

    def _get_or_create_legc_material(self):
        """
        Return the shared RGBm material, or creating the M and the SG the first time it's needed.
        """

        # Scenes that already ran RGBm still have the material under its old name: rename it (and its shading group) instead of leaving it behind
        if not cmds.objExists(RGBM_SHARED_MATERIAL) and cmds.objExists(OLD_SHARED_MATERIAL):
            cmds.rename(OLD_SHARED_MATERIAL, RGBM_SHARED_MATERIAL)
            if cmds.objExists(f"{OLD_SHARED_MATERIAL}SG"):
                cmds.rename(f"{OLD_SHARED_MATERIAL}SG", f"{RGBM_SHARED_MATERIAL}SG")

        if cmds.objExists(RGBM_SHARED_MATERIAL):
            return RGBM_SHARED_MATERIAL

        material = cmds.shadingNode("standardSurface", asShader=True, name=RGBM_SHARED_MATERIAL)
        shading_group = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=f"{material}SG")
        cmds.connectAttr(f"{material}.outColor", f"{shading_group}.surfaceShader", force=True)
        return material

    
    def _run_legc(self, members):
        """Run RGBm: duplicate map1 as uvSet1, layout all shells together,
        freeze transforms, delete history, then assign standardSurface1."""

        # ---- LAYOUT SETTINGS (adjust here if needed) ----
        LAYOUT_RESOLUTION = 256
        # Spacing and Margin are Shell Padding or Tile Padding divided by Map Size (in this case, 8/2048 = 0.00390625)
        LAYOUT_SHELL_SPACING = 0.00390625
        LAYOUT_TILE_MARGIN = 0.00390625 
        LAYOUT_MUTATIONS = 1
        LAYOUT_SCALE = 1

        # Get top level transforms only
        top_level = self._get_top_level_members(members)

        # Expand to include all descendant transforms
        all_transforms = []
        for obj in top_level:
            all_transforms.append(obj)
            descendants = cmds.listRelatives(obj, allDescendents=True, fullPath=True, type="transform") or []
            all_transforms.extend(descendants)

        skipped = []
        failed = []
        valid_shapes = []

        for transform in all_transforms:
            short_name = transform.split("|")[-1]

            # Skip UCX and group nodes by transform name
            if short_name.startswith("UCX_") or short_name.endswith("_grp"):
                continue

            # Get shape nodes from this transform
            # noIntermediate excludes orig/intermediate shapes (e.g. history left behind by a previous RGBm + Undo RGBm pass)
            shapes = cmds.listRelatives(transform, shapes=True, fullPath=True, type="mesh", noIntermediate=True) or []

            for shape in shapes:
                existing_uvsets = cmds.polyUVSet(shape, q=True, allUVSets=True) or []
                if "uvSet1" in existing_uvsets:
                    skipped.append(short_name)
                    continue

                if not existing_uvsets:
                    continue

                first_uvset = existing_uvsets[0]

                # We're creating a new UV set instead of duplicating the existing map1 to avoid a Maya bug
                # Where reordering the UV sets overrides them, undoing the layout of the RGBm UV set
                try:
                    # Create new empty UV set called uvSet1
                    cmds.select(shape)
                    cmds.polyUVSet(create=True, uvSet = "uvSet1")
                    cmds.polyCopyUV(shape, uvSetNameInput = first_uvset, uvSetName = "uvSet1")

                    # Reorder uvSet1 to be first
                    mel.eval(f'polyUVSet -reorder -uvSet "uvSet1" -newUVSet "{first_uvset}" {shape};')

                    # Set uvSet1 as current
                    cmds.polyUVSet(shape, currentUVSet=True, uvSet="uvSet1")

                except RuntimeError as runtime_error_msg:
                    # If there's an error, it prob means there's history still holding onto a "uvSet1" name
                    # Skip it and keep going
                    failed.append(short_name)
                    print(f"RGBm UV setup failed on '{short_name}': {runtime_error_msg}")
                    continue

                valid_shapes.append(shape)

        if skipped:
            self._warn(
                "RGBm Skipped",
                "The following meshes already have a uvSet1 and were skipped:\n\n" +
                "\n".join(skipped)
            )

        if failed:
            self._warn(
                "RGBm UV Setup Failed",
                "The following meshes failed to set up uvSet1 and were skipped. "
                "Try deleting history on these meshes and running RGBm again:\n\n" + "\n".join(failed)
            )

        if not valid_shapes:
            return {}

        try:
            # Layout all valid mesh UV shells together in a single operation
            #uv_faces = [f"{shape}.f[*]" for shape in valid_shapes]
            cmds.select(valid_shapes)
            cmds.polyUVSet(currentUVSet=True, uvSet="uvSet1")
            cmds.u3dLayout( valid_shapes,
                            scl = LAYOUT_SCALE,
                            resolution=LAYOUT_RESOLUTION,
                            shellSpacing=LAYOUT_SHELL_SPACING,
                            tileMargin=LAYOUT_TILE_MARGIN,
                            mutations=LAYOUT_MUTATIONS,
                            box=(0, 1, 0, 1)
                            )
        except RuntimeError as runtime_error_msg:
            self._warn(
                "RGBm Layout Failed",
                f"Something went wrong with the RGBm Layout procedure.\n\n{runtime_error_msg}"
            )

        # Get transforms from valid shapes
        valid_transforms = [
            cmds.listRelatives(shape, parent=True, fullPath=True)[0]
            for shape in valid_shapes
        ]

        # Freeze transforms
        cmds.makeIdentity(valid_transforms, apply=True, translate=True, rotate=True, scale=True, normal=False)

        # Delete history
        cmds.delete(valid_transforms, constructionHistory=True)

        # Deleting history can rename shape nodes, so valid_shapes paths can be invalid, so we re-query shapes from the transforms
        valid_shapes = []
        for transform in valid_transforms:
            shapes = cmds.listRelatives(transform, shapes=True, fullPath=True, type="mesh") or []
            valid_shapes.extend(shapes)

        # Capture per-face shading group assignments before material assignment
        original_shading_groups = self._capture_shading_groups(valid_shapes)

        # Assign shared RGBm mat to all valid meshes
        legc_material = self._get_or_create_legc_material()
        cmds.select(valid_transforms)
        cmds.hyperShade(assign=legc_material)

        return {
            "valid_shapes": valid_shapes,
            "valid_transforms": valid_transforms,
            "original_shading_groups": original_shading_groups
        }

    def undo_legc(self):
        confirm = QMessageBox.question(
            self,
            "Undo RGBm",
            "This will delete uvSet1 from all valid meshes in this layer. Are you sure?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return

        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        if not members:
            QMessageBox.warning(self, "Undo RGBm", "No objects found in this layer.")
            return

        # Get all transforms
        top_level = self._get_top_level_members(members)
        all_transforms = []
        for obj in top_level:
            all_transforms.append(obj)
            descendants = cmds.listRelatives(obj, allDescendents=True, fullPath=True, type="transform") or []
            all_transforms.extend(descendants)

        processed = []
        skipped = []

        for transform in all_transforms:
            short_name = transform.split("|")[-1]
            if short_name.startswith("UCX_") or short_name.endswith("_grp"):
                continue

            shapes = cmds.listRelatives(transform, shapes=True, fullPath=True, type="mesh", noIntermediate=True) or []
            for shape in shapes:
                try:
                    existing_uvsets = cmds.polyUVSet(shape, q=True, allUVSets=True) or []
                    if "uvSet1" not in existing_uvsets:
                        skipped.append(short_name)
                        continue

                    # If uvSet1 is on top, move map1 to top first
                    if existing_uvsets[0] == "uvSet1" and "map1" in existing_uvsets:
                        mel.eval(f'polyUVSet -reorder -uvSet "map1" -newUVSet "uvSet1" {shape};')
                        cmds.polyUVSet(shape, currentUVSet=True, uvSet="map1")

                    # Delete uvSet1
                    cmds.polyUVSet(shape, delete=True, uvSet="uvSet1")
                    # polyUVSet -delete leaves intermediate "orig" shape that still references uvSet1
                    # This leaves some history that might give artists issues if they undo and redo RGBm
                    # We clear history to avoid any issues
                    cmds.delete(transform, constructionHistory=True)

                    processed.append(short_name)

                except RuntimeError as e:
                    QMessageBox.warning(self, "Undo RGBm Failed",
                        f"Could not undo RGBm on {short_name}:\n\n{e}")

        # Swap button back to checkbox
        self.legc_undo_button.setVisible(False)
        self.legc_undo_label.setVisible(False)
        self.legc_checkbox.setVisible(True)
        self.data.legc_applied = False
        self.legc_state_changed.emit(self.data.uuid, False)
        self._refresh_path_view()

        # Build result message
        msg_parts = []
        if processed:
            msg_parts.append(f"uvSet1 removed from: {', '.join(processed)}")
        if skipped:
            msg_parts.append(f"No uvSet1 found on: {', '.join(skipped)}")

        cmds.inViewMessage(
            amg="RGBm <hl>undone</hl> successfully.",
            pos="topCenter",
            fade=True
        )

    # ------------ EXPORT ------------

    def export_layer(self):
        """The Export button on this row: problems are shown in dialogs."""
        self._export(report=None)

    # ------------ BAKED EXPORT HELPERS ------------

    def _export_jobs(self, members):
        """What this export writes: a list of (file name without extension, nodes to select).
        Tiled: one file with the whole layer (LayerName).
        Baked: H -> LayerName_HIGH, L -> LayerName_LOW, HL -> both of them, as two separate files.
        The second value returned is the list of High / Low parts that were wanted but have no objects."""
        name = self.data.maya_layer_name
        if not self.data.baked:
            return [(name, list(members))], []

        wanted = list(RES_TOKENS) if self.data.res_mode == "HL" else [self.data.res_mode]
        jobs, missing = [], []
        for mode in wanted:
            roots = self._find_res_roots(mode, members)
            if roots:
                jobs.append((f"{name}_{RES_TOKENS[mode]}", roots))
            else:
                missing.append(RES_TOKENS[mode])
        return jobs, missing

    def _detach_ucx(self, nodes):
        """Temporarily move every UCX mesh nested under `nodes` to the world so it isn't exported with them.
        Returns what _reattach_ucx needs to put them back."""
        ucx_nodes = []
        for obj in nodes:
            if cmds.objExists(obj):
                ucx_nodes.extend(d for d in self._descendant_transforms(obj) if self._is_ucx(d))
        ucx_nodes = list(dict.fromkeys(ucx_nodes))     # Dedupe, preserve order

        detached = {}   # new_path -> (original_parent, original_short_name)
        for ucx in ucx_nodes:
            if not cmds.objExists(ucx):     # Was nested in another UCX mesh that already moved (it travels with it)
                continue
            original_parent = cmds.listRelatives(ucx, parent=True, fullPath=True)
            original_parent = original_parent[0] if original_parent else None
            original_short_name = ucx.split("|")[-1]

            # Track by UUID so the exact node is found again even if Maya renamed it to avoid a name clash at the world root
            node_uuid = cmds.ls(ucx, uuid=True)[0]
            cmds.parent(ucx, world=True)
            detached[cmds.ls(node_uuid, long=True)[0]] = (original_parent, original_short_name)
        return detached

    def _reattach_ucx(self, detached):
        for new_path, (original_parent, original_short_name) in detached.items():
            if original_parent and cmds.objExists(new_path) and cmds.objExists(original_parent):
                reparented = cmds.parent(new_path, original_parent)[0]
                reparented_long = cmds.ls(reparented, long=True)[0]
                if reparented_long.split("|")[-1] != original_short_name:     # Restore the exact name if Maya changed it
                    cmds.rename(reparented_long, original_short_name)

    def export_layer_batch(self, report, legc_mode=None):
        """Export as part of Export Selected / Export All. Nothing is shown: problems are appended to
        `report` (a list of dicts) so the batch can show one summary at the end. Returns True on success.

        legc_mode only affects this export, the layer's settings are never changed:
            None                -> use the layer's own RGBm settings
            "skip"              -> don't run RGBm
            "use_regular_path"  -> save the RGBm file in the layer's regular export folder
        """
        return self._export(report=report, legc_mode=legc_mode)

    def _warn(self, title, message, fatal=False):
        if self._report is None:
            QMessageBox.warning(self, title, message)
        else:
            self._report.append({
                "layer": self.data.maya_layer_name,
                "title": title,
                "message": message,
                "fatal": fatal,
            })

    def _fail(self, title, message):
        self._warn(title, message, fatal=True)
        return False

    def _export(self, report=None, legc_mode=None):
        self._report = report
        try:
            return self._export_layer(legc_mode)
        finally:
            self._report = None

    def _export_layer(self, legc_mode):
        run_legc = self._should_run_legc() and legc_mode != "skip"
        legc_folder = self.data.export_path if legc_mode == "use_regular_path" else self.data.legc_export_path

        if not self.data.export_path:
            return self._fail("Export Failed", "No export path set for this layer.")

        if not Path(self.data.export_path).exists():
            return self._fail("Export Failed", f"Export path does not exist:\n{self.data.export_path}")

        # RGBm path validation
        if run_legc:
            if not legc_folder:
                return self._fail("Export Failed", "No RGBm export path set for this layer.")
            if not Path(legc_folder).exists():
                return self._fail("Export Failed", f"RGBm export path does not exist:\n{legc_folder}")

        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        members = [obj for obj in members if cmds.nodeType(obj) == "transform"]
        if not members:
            return self._fail("Export Failed", f"No objects found in layer {self.data.maya_layer_name}.")

        # Work out what to export up front, so a missing High / Low part stops the export before anything in the scene is touched
        jobs, missing = self._export_jobs(members)
        if not jobs:
            looked_for = " and ".join(f"groups named *_{t} / objects named *_{t.lower()}" for t in missing)
            return self._fail(
                "Export Failed",
                f"No {' or '.join(missing)} objects found in layer {self.data.maya_layer_name}.\n\n"
                f"Looked for {looked_for}."
            )

        previous_selection = cmds.ls(selection=True)
        original_positions = self._move_to_origin(members) if self.data.use_origin else {}

        legc_ran = False
        try:
            if run_legc:
                legc_result = self._run_legc(members)
                
                if legc_result is None:
                    # RGBm layout failed, abort the export entirely, don't write any FBX or mark RGBm as successful
                    return self._fail("Export Aborted", "RGBm layout failed, so no files were exported.")
                
                # Run RGBm and capture state for restoration
                legc_ran = True
                self.data.legc_applied = True
                self.legc_state_changed.emit(self.data.uuid, True)
                valid_shapes = legc_result.get("valid_shapes", [])
                valid_transforms = legc_result.get("valid_transforms", [])
                original_shading_groups = legc_result.get("original_shading_groups", {})

                # RGBm export
                legc_export_members = [
                    obj for obj in members
                    if not obj.split("|")[-1].startswith("UCX_")
                ]
                if not legc_export_members:
                    return self._fail(
                        "Export Failed",
                        f"No non-UCX objects found in layer {self.data.maya_layer_name} for RGBm export."
                    )

                # Rename shared RGBm mat to M_<LayerName> for the RGBm export
                target_material_name = f"M_{self.data.maya_layer_name}"
                exported_material_name = None
                if cmds.objExists(RGBM_SHARED_MATERIAL):
                    exported_material_name = cmds.rename(RGBM_SHARED_MATERIAL, target_material_name)
                    if exported_material_name != target_material_name:
                        print(
                            f"Warning: '{RGBM_SHARED_MATERIAL}' could not be renamed to "
                            f"'{target_material_name}' (name already in use elsewhere in the "
                            f"scene). Exported RGBm material will be named '{exported_material_name}' instead." # warns if Maya had to alter the name
                        )  

                try:
                    ucx_descendants = []
                    for obj in legc_export_members:
                        if cmds.objExists(obj):
                            descendants = cmds.listRelatives(obj, allDescendents=True, fullPath=True, type="transform") or []
                            ucx_descendants.extend(d for d in descendants if d.split("|")[-1].startswith("UCX_"))
                    ucx_descendants = list(dict.fromkeys(ucx_descendants)) # Dedupe, preserve order

                    detached_ucx = {} # new_path -> (original_parent, original_short_name)
                    for ucx in ucx_descendants:
                        if not cmds.objExists(ucx):
                            continue
                        original_parent = cmds.listRelatives(ucx, parent=True, fullPath=True)
                        original_parent = original_parent[0] if original_parent else None
                        original_short_name = ucx.split("|")[-1]

                        # Track by UUID so we can reliably re-find this exact node even if Maya
                        # auto-renamed it to resolve a collision with another UCX_ node at world root
                        node_uuid = cmds.ls(ucx, uuid=True)[0]

                        cmds.parent(ucx, world=True)
                        new_path = cmds.ls(node_uuid, long=True)[0]
                        detached_ucx[new_path] = (original_parent, original_short_name)


                    legc_export_path = f"{legc_folder}/{self.data.maya_layer_name}_RGBm.fbx"
                    try:
                        cmds.select(legc_export_members)
                        cmds.file(legc_export_path, force=True, options="v=0;smoothingGroups=1", type="FBX export", exportSelected=True)
                    finally:
                        # Reattach UCX meshes back to their original parents, regardless of export success
                        for new_path, (original_parent, original_short_name) in detached_ucx.items():
                            if original_parent and cmds.objExists(new_path) and cmds.objExists(original_parent):
                                reparented = cmds.parent(new_path, original_parent)[0]
                                reparented_long = cmds.ls(reparented, long=True)[0]
                                # Restore exact og name if it got renamed by Maya while detached
                                if reparented_long.split("|")[-1] != original_short_name:
                                    cmds.rename(reparented_long, original_short_name)
                finally:
                    # Rename the material back to standardSurface1 so it stays shared/reusable
                    if exported_material_name and cmds.objExists(exported_material_name):
                        cmds.rename(exported_material_name, RGBM_SHARED_MATERIAL)

                # Restore original materials
                self._restore_shading_groups(original_shading_groups)

                # Restore UV order: map1 on top, uvSet1 below, map1 as current
                for shape in valid_shapes:
                    if cmds.objExists(shape):
                        existing_uvsets = cmds.polyUVSet(shape, q=True, allUVSets=True) or []
                        if "uvSet1" in existing_uvsets and "map1" in existing_uvsets:
                            mel.eval(f'polyUVSet -reorder -uvSet "map1" -newUVSet "uvSet1" {shape};')
                        cmds.polyUVSet(shape, currentUVSet=True, uvSet="map1")

                # Freeze and delete history again after UV restore
                if valid_transforms:
                    existing_transforms = [t for t in valid_transforms if cmds.objExists(t)]
                    if existing_transforms:
                        cmds.makeIdentity(existing_transforms, apply=True, translate=True, rotate=True, scale=True, normal=False)
                        cmds.delete(existing_transforms, constructionHistory=True)

            # Regular export (Baked: one file per High / Low part)
            exported_names = []
            for export_name, nodes in jobs:
                detached_ucx = {}
                try:
                    # Baked without Include UCX: the UCX meshes inside the exported objects are moved out for the export
                    if self.data.baked and not self.data.include_ucx:
                        detached_ucx = self._detach_ucx(nodes)
                    cmds.select(nodes)
                    export_path = f"{self.data.export_path}/{export_name}.fbx"
                    cmds.file(export_path, force=True, options="v=0;smoothingGroups=1", type="FBX export", exportSelected=True)
                finally:
                    self._reattach_ucx(detached_ucx)    # Back where they were, whether the export worked or not
                exported_names.append(export_name)

            if self._report is None:    # Batch exports show one summary at the end instead
                if legc_ran:
                    cmds.inViewMessage(amg="RGBm and Regular FBX files exported <hl>successfully</hl>.", pos='topCenter', fade=True)
                elif len(exported_names) == 1:
                    cmds.inViewMessage(amg=f"{exported_names[0]} FBX file exported <hl>successfully</hl>.", pos='topCenter', fade=True)
                else:
                    cmds.inViewMessage(amg=f"{' and '.join(exported_names)} FBX files exported <hl>successfully</hl>.", pos='topCenter', fade=True)

            # High-Low with only one of the two parts present: that one was exported, say which one was not
            if missing:
                self._warn(
                    "Partial Export",
                    f"No {' or '.join(missing)} objects found in layer {self.data.maya_layer_name}, "
                    f"so only {' and '.join(exported_names)}.fbx was exported."
                )
            return True

        finally:
            if original_positions:
                self._restore_positions(original_positions)
            if previous_selection:
                cmds.select(previous_selection)
            else:
                cmds.select(clear=True)
            # The RGBm checkbox is a stored setting now, so it is no longer reset after export.
            # If the pass ran, it is hidden behind the Undo button until the pass is undone.
            if legc_ran:
                self.legc_checkbox.setVisible(False)
                self.legc_undo_label.setVisible(True)
                self.legc_undo_button.setVisible(True)
            self._refresh_path_view()

    # ------------ COLOR ------------

    def pick_color(self):
        color = QColorDialog.getColor(self._picker_start_color())
        if not color.isValid():
            return

        hex_color = color.name()
        rgb = hex_to_rgb(hex_color)
        self.data.color_rgb = rgb

        cmds.setAttr(f"{self.data.maya_layer_name}.overrideRGBColors", 1)
        cmds.setAttr(f"{self.data.maya_layer_name}.overrideColorRGB", rgb[0], rgb[1], rgb[2])

        self.apply_color_styles()

    def _picker_start_color(self):
        rgb = self.data.color_rgb
        return QColor(rgb_to_hex(rgb)) if rgb else QColor("#ffffff")

    def _name_is_editing(self):
        return not self.name_edit.isReadOnly()

    def _refresh_name_style(self):
        if self._name_is_editing():
            self.name_edit.setStyleSheet("")    # Normal text field look while typing
        else:
            self.name_edit.setStyleSheet(
                f"QLineEdit {{ border: none; background: {self._name_overlay}; color: {self._text_color}; }}"
            )

    def apply_color_styles(self):
        """Color the row from the layer color.

        The row IS the layer color, so what you picked is what you see. The name text is black or white,
        whichever is easier to read on that color. Layers with no custom color use the neutral row and a
        dashed gray swatch.

        The selection outline and the checkboxes (check mark + label) are always white: checkboxes keep
        a dark box whatever the row color is. On light rows the checkboxes get a dark backing so the white
        stays readable.

        Text colors are set on this row's own widgets only. A style sheet rule like "all QLabels inside
        this row" would also reach pop-up dialogs opened from the row, which keep Maya's gray background.
        """
        rgb = self.data.color_rgb
        cls = type(self).__name__

        if rgb is None:
            row_color, text_color = NEUTRAL_ROW_COLOR, "#dcdcdc"
            swatch = "background-color: #555555; border: 1px dashed #9a9a9a;"
        else:
            hex_color = rgb_to_hex(rgb)
            row_color = hex_color
            text_color = contrast_text_color(rgb)
            swatch = f"background-color: {hex_color}; border: 1px solid {text_color};"

        light_row = text_color == "#111111"
        self._text_color = text_color
        self._name_overlay = "rgba(0, 0, 0, 30)" if light_row else "rgba(255, 255, 255, 10)"

        self.color_button.setStyleSheet(swatch)
        self._refresh_name_style()
        self.legc_undo_label.setStyleSheet(f"color: {text_color};")

        checkbox_backing = "background: rgba(0, 0, 0, 120); border-radius: 3px; padding-right: 4px;" if light_row else ""
        checkbox_style = f"QCheckBox {{ color: #ffffff; {checkbox_backing} }}"
        self.origin_checkbox.setStyleSheet(checkbox_style)
        self.legc_checkbox.setStyleSheet(checkbox_style)
        self.ucx_checkbox.setStyleSheet(checkbox_style)

        self.setStyleSheet(f"""
            {cls} {{
                background-color: {row_color};
            }}
            {cls}[selected=true] {{
                background-color: {row_color};
                border: 2px solid #ffffff;
            }}
        """)

    # ------------ DRAG ------------

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton:
            drag = QDrag(self)
            drag.exec(Qt.MoveAction)  # TODO: Implement drag-to-reorder