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
from environments.layer_editor import layer_groups as lg
from environments.layer_editor.utils import hex_to_rgb, rgb_to_hex, contrast_text_color
from environments.layer_editor.constants import VISIBLE, HIDDEN, CONFIG_DROPDOWN, FOLDER_OPEN, BUG_REPORT_URL, HELP, BUG_REPORT, DRAG_HANDLE, UNDO, NEUTRAL_ROW_COLOR, LAYER_SUFFIX
from environments.layer_editor.layer_naming import display_name, safe_node_name, unique_maya_name

# Layer display types and their labels for the cycling button
LAYER_MODES = ["N", "T", "R"]

# Baked pipeline: which part of the layer is shown / exported. HL = everything, H = only *_HIGH / *_high, L = only *_LOW / *_low
# The button cycles in exactly this order: HL -> H -> L -> HL
RES_MODES = ["HL", "H", "L"]
RES_TOKENS = {"H": "HIGH", "L": "LOW"}            # Used for the matching and for the exported file name
RES_NAMES = {"H": "High", "L": "Low", "HL": "High-Low (all objects)"}

# Viewport filter for the meshes of a layer (both pipelines). UCX meshes are the ones named UCX_*
# The button cycles in exactly this order: ALL -> GEO -> UCX -> ALL
UCX_MODES = ["ALL", "GEO", "UCX"]
UCX_LABELS = {"ALL": "All", "GEO": "Geo", "UCX": "UCX"}

# Colors of the TLD / BKD tab (fixed, so the text stays readable whatever the layer color is). The HL/H/L button uses the Baked color.
TILED_TAB_COLOR = "#2E7D32"     # Green
BAKED_TAB_COLOR = "#1A2F6B"     # Navy blue
TAB_WIDTH = 20

# Layer name box: never narrower than this many characters
NAME_MIN_CHARS = 8

EXPORT_BUTTON_WIDTH = 50
SMALL_BUTTON_WIDTH = 24
UCX_BUTTON_WIDTH = 28
ROW_SPACING = 4

# Row heights: just the top row, or with the export settings row open
COLLAPSED_HEIGHT = 30
EXPANDED_HEIGHT = 88      # Top row + two export rows
TOP_ROW_HEIGHT = COLLAPSED_HEIGHT - 8     # The top row always has this height (row height minus the 4 px margins), open or closed

# Persistent mat named and renamed for RGBm exports
RGBM_SHARED_MATERIAL = "M_RGBm_shared"
OLD_SHARED_MATERIAL = "M_LEGC_shared"      # Name used before the rename; scenes that still have it get it renamed (see _get_or_create_rgbm_material)

# ---- LAYOUT SETTINGS (adjust here if needed) ----
LAYOUT_RESOLUTION = 256
# Spacing and Margin are Shell Padding or Tile Padding divided by Map Size (in this case, 8/2048 = 0.00390625)
LAYOUT_SHELL_SPACING = 0.00390625
LAYOUT_TILE_MARGIN = 0.00390625 
LAYOUT_MUTATIONS = 1
LAYOUT_SCALE = 1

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
        self.setToolTip("Baked mode - BKD (click to switch to Tiled)" if baked else "Tiled mode - TLD (click to switch to Baked)")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.TextAntialiasing)

        color = QColor(BAKED_TAB_COLOR if self._baked else TILED_TAB_COLOR)
        if self.isDown():
            color = color.darker(125)
        elif self.underMouse():
            color = color.lighter(120)

        # Plain square rectangle: no rounded corners, so the row color never shows through behind the tab
        width, height = self.width(), self.height()
        painter.fillRect(self.rect(), color)

        # Sideways text (reads bottom to top), centered. The font shrinks if the row is too short for it.
        text = "BKD" if self._baked else "TLD"
        font = QFont(self.font())
        font.setBold(True)
        for pixel_size in (14, 13, 12, 11, 10, 9, 8, 7):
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

    IS_TEMPLATE = False     # The TEMPLATE row sets this to True (it has no Bake Test checkbox, no layer contents)
    manager = None          # The LayerManager sets itself here: Add / Remove / Empty / Create Group go through it

    # ------------ SIGNALS ------------
    selected = Signal(object)           # Emitted when the layer is selected
    path_changed = Signal(str, str)     # Emitted when export path changes: uuid, export_path
    baking_path_changed = Signal(str, str)  # uuid, baking_export_path
    rgbm_path_changed = Signal(str, str)  # uuid, rgbm_export_path
    rgbm_state_changed = Signal(str, bool)  # uuid, rgbm_applied
    rgbm_on_export_changed = Signal(str, bool)  # uuid, rgbm_on_export
    setting_changed = Signal(str, str, object)  # uuid, field name, value (baked / res_mode / ucx_mode, for the session cache)
    delete_requested = Signal(object)   # "Delete Layer" picked in the context menu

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

    # ------------ SIZE ------------

    def minimum_row_width(self):
        """Narrowest this row can get with everything on it visible (name box at its minimum, Export button included).
        Used by the main window to set its minimum width. Counts the buttons that are hidden right now
        (Export on the Template row, HL/H/L in Tiled), so the number doesn't change when the mode changes."""
        spacing = self.top_layout.spacing()
        width = self.top_layout.minimumSize().width()
        if self.export_button.isHidden():
            width += EXPORT_BUTTON_WIDTH + spacing
        if self.res_button.isHidden():
            width += SMALL_BUTTON_WIDTH + spacing
        if self.ucx_button.isHidden():
            width += UCX_BUTTON_WIDTH + spacing
        margins = self.main_layout.contentsMargins()
        return TAB_WIDTH + margins.left() + margins.right() + width

    # ------------ BUILD UI ------------

    def build_ui(self):

        # ---- TOP ROW ----
        self.top_row = QWidget()
        self.top_layout = QHBoxLayout(self.top_row)
        self.top_layout.setContentsMargins(0, 0, 0, 0)
        self.top_layout.setSpacing(ROW_SPACING)
        # Fixed height: opening the export rows must never stretch the buttons of this row
        self.top_row.setFixedHeight(TOP_ROW_HEIGHT)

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

        self.visibility_button = QPushButton(QIcon(VISIBLE), "")
        self.visibility_button.setFixedWidth(24)
        self.visibility_button.setCheckable(True)
        self.visibility_button.setToolTip("Toggle layer visibility")

        self.color_button = QPushButton()
        self.color_button.setFixedWidth(10)
        self.color_button.setFixedHeight(20)
        self.color_button.setToolTip("Pick layer color")

        self.name_edit = LayerNameEdit(self.data.display_name)      # Without the _LYR suffix
        # The name box is the flexible part of the row: it grows to the next element and shrinks first (down to NAME_MIN_CHARS)
        self.name_edit.setMinimumWidth(self.name_edit.fontMetrics().horizontalAdvance("0" * NAME_MIN_CHARS) + 12)
        self.name_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.name_edit.setReadOnly(True)
        self._refresh_name_style()
        self.name_edit.setToolTip("Layer name — double click to rename")
        self.name_edit.installEventFilter(self)

        # Baked mode only: which part of the layer is shown / exported (HL / H / L), in the Baked tab color
        self.res_button = QPushButton(self.data.res_mode)
        self.res_button.setFixedWidth(SMALL_BUTTON_WIDTH)
        self.res_button.setStyleSheet(
            f"QPushButton {{ background-color: {BAKED_TAB_COLOR}; color: #ffffff; font-weight: bold; border: 1px solid #0d1840; padding: 0px; }}"
            f"QPushButton:hover {{ background-color: #2a46a0; }}"
            f"QPushButton:pressed {{ background-color: #111f4d; }}"
        )
        self.res_button.setToolTip("Cycle High-Low / High / Low: what is shown in the viewport and exported.\nHL: shows everything.\nH: shows only the HIGH.\nL: shows only the LOW.")
        self.res_button.setVisible(False)

        self.mode_button = QPushButton(LAYER_MODES[self.data.display_type])
        self.mode_button.setFixedWidth(24)
        self.mode_button.setToolTip("Cycle layer mode: Normal / Template / Reference")

        # Which meshes of the layer are shown in the viewport: All / Geo (no UCX_ meshes) / UCX (only UCX_ meshes)
        self.ucx_button = QPushButton(UCX_LABELS["ALL"])
        self.ucx_button.setFixedWidth(UCX_BUTTON_WIDTH)
        self.ucx_button.setToolTip("Cycle All / Geo / UCX: which meshes are shown in the viewport.\n"
                                   "All: shows every mesh.\n"
                                   "Geo: shows only geometry (hides the UCX_ meshes).\n"
                                   "UCX: shows only the UCX_ meshes.")

        self.res_button.setFixedHeight(min(self.mode_button.sizeHint().height(), TOP_ROW_HEIGHT))    # Same height as the other (unstyled) buttons

        self.export_toggle = QPushButton(QIcon(CONFIG_DROPDOWN), "")
        self.export_toggle.setFixedWidth(24)
        self.export_toggle.setCheckable(True)
        self.export_toggle.setToolTip("Toggle export settings")

        self.export_button = QPushButton("Export")
        self.export_button.setFixedWidth(EXPORT_BUTTON_WIDTH)
        self.export_button.setToolTip("Export layer")

        # self.top_layout.addWidget(self.drag_handle)
        self.top_layout.addWidget(self.visibility_button)
        self.top_layout.addWidget(self.color_button)
        self.top_layout.addWidget(self.name_edit, 1)
        self.top_layout.addWidget(self.res_button)
        self.top_layout.addWidget(self.mode_button)
        self.top_layout.addWidget(self.ucx_button)
        self.top_layout.addWidget(self.export_toggle)
        self.top_layout.addWidget(self.export_button)

        # --- SEPARATOR ---
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setStyleSheet("color: rgba(255, 255, 255, 40);")
        self.separator.setVisible(False)

        # ---- BOTTOM ROWS (export settings, hidden by default) ----
        # Row 1 (both modes): folder button, path (Tiled: export path / Baked: Engine path), Origin
        # Row 2 Tiled: folder button, RGBm path, RGBm checkbox (or the Undo button once RGBm has run)
        # Row 2 Baked: folder button, Baking path, nothing else
        self.bottom_row = QWidget()
        bottom_rows_layout = QVBoxLayout(self.bottom_row)
        bottom_rows_layout.setContentsMargins(0, 0, 0, 0)
        bottom_rows_layout.setSpacing(2)

        self.path_row = QWidget()
        self.path_layout = QHBoxLayout(self.path_row)
        self.path_layout.setContentsMargins(0, 0, 0, 0)
        self.path_layout.setSpacing(ROW_SPACING)

        self.second_path_row = QWidget()
        self.second_path_layout = QHBoxLayout(self.second_path_row)
        self.second_path_layout.setContentsMargins(0, 0, 0, 0)
        self.second_path_layout.setSpacing(ROW_SPACING)

        self.path_button = QPushButton(QIcon(FOLDER_OPEN), "")
        self.path_button.setFixedWidth(24)

        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)

        self.origin_checkbox = QCheckBox("Origin")
        self.origin_checkbox.setToolTip("Move objects to origin before exporting")

        self.second_path_button = QPushButton(QIcon(FOLDER_OPEN), "")
        self.second_path_button.setFixedWidth(24)

        # Tiled: RGBm path. Baked: Baking path. Only one of the two is visible at a time.
        self.rgbm_path_edit = QLineEdit()
        self.rgbm_path_edit.setReadOnly(True)
        self.rgbm_path_edit.setPlaceholderText("No RGBm export path set")
        self.rgbm_path_edit.setToolTip("RGBm export path")

        self.baking_path_edit = QLineEdit()
        self.baking_path_edit.setReadOnly(True)
        self.baking_path_edit.setPlaceholderText("No Baking export path set")
        self.baking_path_edit.setToolTip("Baking export path")
        self.baking_path_edit.setVisible(False)

        self.bake_test_checkbox = QCheckBox("Bake Test")
        self.bake_test_checkbox.setToolTip(
            "Bake Test (Baked only): on Export, the _low meshes get an automatic UV unwrap and layout,\n"
            "and are exported ONLY to the Baking export path (nothing is sent to the Engine path).\n"
            "Respects the HL / H / L button. WARNING: overrides the UVs of the low mesh."
        )
        self.bake_test_checkbox.setVisible(False)

        self.rgbm_checkbox = QCheckBox("RGBm")
        self.rgbm_checkbox.setToolTip("Run RGB Mask UV operation on export")

        self.rgbm_undo_label = QLabel("RGBm")
        self.rgbm_undo_label.setVisible(False)

        self.rgbm_undo_button = QPushButton(QIcon(UNDO), "")
        self.rgbm_undo_button.setFixedWidth(20)
        self.rgbm_undo_button.setToolTip("Undo RGBm")
        self.rgbm_undo_button.setVisible(False)

        self.path_layout.addWidget(self.path_button)
        self.path_layout.addWidget(self.path_edit)
        self.path_layout.addWidget(self.origin_checkbox)

        self.second_path_layout.addWidget(self.second_path_button)
        self.second_path_layout.addWidget(self.rgbm_path_edit)
        self.second_path_layout.addWidget(self.baking_path_edit)
        self.second_path_layout.addWidget(self.bake_test_checkbox)
        self.second_path_layout.addWidget(self.rgbm_checkbox)
        self.second_path_layout.addWidget(self.rgbm_undo_button)
        self.second_path_layout.addWidget(self.rgbm_undo_label)

        bottom_rows_layout.addWidget(self.path_row)
        bottom_rows_layout.addWidget(self.second_path_row)

        self.bottom_row.setVisible(False)

        # ---- ADD ROWS TO MAIN LAYOUT ----
        self.main_layout.addWidget(self.top_row)
        self.main_layout.addWidget(self.separator)
        self.main_layout.addWidget(self.bottom_row)
        self.main_layout.setAlignment(Qt.AlignTop)      # Extra height goes below the rows, never into them

    def populate_ui(self):
        # Visibility button reflects current state
        self.visibility_button.setChecked(not self.data.visibility)
        self.visibility_button.setIcon(QIcon(HIDDEN) if not self.data.visibility else QIcon(VISIBLE))

        self.mode_button.setText(LAYER_MODES[self.data.display_type])
        if self.data.ucx_mode not in UCX_MODES:
            self.data.ucx_mode = "ALL"
        self.ucx_button.setText(UCX_LABELS[self.data.ucx_mode])
        self.origin_checkbox.setChecked(self.data.use_origin)

        # (The path boxes are filled in by _refresh_path_view, called from _refresh_mode_ui below)
        if self.data.export_path:
            self.export_toggle.setChecked(True)
            self.toggle_export_row(True)

        self.bake_test_checkbox.setChecked(self.data.bake_test)

        # Signals aren't connected yet, so this doesn't trigger on_rgbm_toggled
        self.rgbm_checkbox.setChecked(self.data.rgbm_on_export)

        # Baked / Tiled state (Tiled always sits on High-Low)
        if self.data.res_mode not in RES_MODES or not self.data.baked:
            self.data.res_mode = "HL"
        self._refresh_mode_ui()     # Which controls are visible for the current mode (also refreshes the path view)

        self.name_edit.setCursorPosition(0)
        self.apply_color_styles()

    def connect_signals(self):
        self.color_button.clicked.connect(self.pick_color)
        self.name_edit.editingFinished.connect(self.finish_rename)
        self.visibility_button.toggled.connect(self.on_visibility_changed)
        self.mode_button.clicked.connect(self.cycle_layer_mode)
        self.ucx_button.clicked.connect(self.cycle_ucx_mode)
        self.export_toggle.toggled.connect(self.toggle_export_row)
        self.export_button.clicked.connect(self.export_layer)
        self.path_button.clicked.connect(self.pick_export_path)
        self.second_path_button.clicked.connect(self.pick_second_path)
        self.origin_checkbox.toggled.connect(self.on_origin_changed)
        self.rgbm_checkbox.toggled.connect(self.on_rgbm_toggled)
        self.bake_test_checkbox.toggled.connect(self.on_bake_test_toggled)
        self.rgbm_undo_button.clicked.connect(self.undo_rgbm)
        self.mode_tab.clicked.connect(self.toggle_bake_mode)
        self.res_button.clicked.connect(self.cycle_res_mode)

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
        if self.manager and self.manager.auto_groups and not self.manager.layer_has_group(self):
            menu.addAction("Create Layer Group", self.create_layer_group)      # Older layers only
        menu.addSeparator()
        menu.addAction("Delete Layer", lambda: self.delete_requested.emit(self))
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

    def on_rgbm_toggled(self, checked):
        # The checkbox is a stored per-layer setting: "run RGB Mask on export"
        self.data.rgbm_on_export = checked
        self.rgbm_on_export_changed.emit(self.data.uuid, checked)
        self._refresh_path_view()

    def _should_run_rgbm(self):
        # The pass is skipped when it has already been applied (the checkbox is hidden then, but may still be ticked)
        # RGBm only belongs to the Tiled pipeline: Baked layers never run it
        return self.rgbm_checkbox.isChecked() and not self.data.rgbm_applied and not self.data.baked

    def on_bake_test_toggled(self, checked):
        if checked:
            answer = QMessageBox.warning(
                self,
                "Enable Bake Test",
                "Bake Test will OVERRIDE the UVs on the low mesh when exporting "
                "(automatic unwrap + layout).\n\nAre you sure you want to turn it on?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if answer != QMessageBox.Yes:
                self.bake_test_checkbox.blockSignals(True)
                self.bake_test_checkbox.setChecked(False)
                self.bake_test_checkbox.blockSignals(False)
                return
        self.data.bake_test = checked
        self.setting_changed.emit(self.data.uuid, "bake_test", checked)

    @staticmethod
    def _short_path(path):
        """Only the last folder of the path, shown as ".../Folder"."""
        name = Path(path).name
        return f".../{name}" if name else path      # A drive / root has no folder name: show it whole

    @classmethod
    def _show_path(cls, edit, path, default_tooltip):
        """Show the last folder in the box. The tooltip is the full path, or the usual tooltip while no path is set."""
        edit.setText(cls._short_path(path) if path else "")
        edit.setToolTip(path if path else default_tooltip)
        edit.setCursorPosition(0)

    def _refresh_path_view(self):
        # Row 1 is always the same box. Row 2 is the RGBm path in Tiled and the Baking path in Baked.
        # (Placeholders are set here too, since row 1 is the regular path in Tiled and the Engine path in Baked.)
        baked = self.data.baked
        self.rgbm_path_edit.setVisible(not baked)
        self.baking_path_edit.setVisible(baked)

        self.path_edit.setPlaceholderText("No Engine export path set")
        self._show_path(self.path_edit, self.data.export_path, "Engine export path")
        self._show_path(self.rgbm_path_edit, self.data.rgbm_export_path, "RGBm export path")
        self._show_path(self.baking_path_edit, self.data.baking_export_path, "Baking export path")
        self.path_button.setToolTip("Set Engine export folder")
        self.second_path_button.setToolTip("Set Baking export folder" if baked else "Set RGBm export folder")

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
            Baked: the HL/H/L button, and the Baking path instead of the RGBm path / checkbox / undo button.
                   (rgbm_applied is kept, so the undo button comes back when the layer goes back to Tiled.)"""
        baked = self.data.baked
        rgbm_undo_visible = self.data.rgbm_applied and not baked

        self.mode_tab.set_baked(baked)
        self.res_button.setVisible(baked)
        self.res_button.setText(self.data.res_mode)
        self.bake_test_checkbox.setVisible(baked and not self.IS_TEMPLATE)
        self.rgbm_checkbox.setVisible(not baked and not self.data.rgbm_applied)
        self.rgbm_undo_button.setVisible(rgbm_undo_visible)
        self.rgbm_undo_label.setVisible(rgbm_undo_visible)
        self._refresh_path_view()

    def _has_layer_content(self):
        """True if anything has been added to this layer's Maya layer."""
        name = self.data.maya_layer_name
        return bool(name) and cmds.objExists(name) and bool(self._layer_members())

    def toggle_bake_mode(self):
        """The BKD / TLD tab was clicked. Only asks for confirmation if the layer already has objects (shapes) in it.
        A layer with only empty groups switches without asking."""
        object_count = self._object_count() if self._has_layer_content() else 0
        if object_count:
            current, target = ("Baked (BKD)", "Tiled (TLD)") if self.data.baked else ("Tiled (TLD)", "Baked (BKD)")
            answer = QMessageBox.question(
                self,
                "Switch Workflow",
                f"Layer '{self.data.display_name}' already has {object_count} object(s) in it.\n\n"
                f"Switch this layer from {current} to {target}?"
                + ("\n\nThe objects will be regrouped to match." if self.manager and self.manager.auto_groups else ""),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if answer != QMessageBox.Yes:
                return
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

        if self.manager:
            self.manager.apply_group_structure(self.data.maya_layer_name, baked)

        self._refresh_mode_ui()
        self.setting_changed.emit(self.data.uuid, "baked", baked)
        self.setting_changed.emit(self.data.uuid, "res_mode", "HL")

    def cycle_res_mode(self):
        """HL -> H -> L -> HL. A High or Low mode with no matching objects is skipped, with one pop-up saying so."""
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
            f"No {names} objects found in layer '{self.data.display_name}'.\n\n"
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

    def _object_count(self):
        """Objects in the layer as the user sees them: just the shapes. A shape member counts as itself,
        a transform counts the shapes of itself and everything below it. Groups are never counted (an empty
        organizing group adds nothing), and intermediate (history) shapes are ignored."""
        shapes = set()
        for member in self._layer_members():
            if cmds.objectType(member, isAType="transform"):
                found = cmds.listRelatives(member, allDescendents=True, shapes=True, fullPath=True, noIntermediate=True) or []
                shapes.update(found)
            elif not cmds.getAttr(f"{member}.intermediateObject"):
                shapes.update(cmds.ls(member, long=True))
        return len(shapes)

    def _layer_members(self):
        """The layer's members, without its own group: the group is only the container, so it is never counted, exported or
        moved with the layer's contents."""
        members = cmds.editDisplayLayerMembers(self.data.maya_layer_name, q=True, fullNames=True) or []
        group = lg.get_group(self.data.maya_layer_name)
        if not group:
            return members
        if self.manager and not self.manager.auto_groups:
            # Native behaviour: a group added by hand (its children are not members) counts like any other object
            children = cmds.listRelatives(group, children=True, type="transform", fullPath=True) or []
            if any(child not in members for child in children):
                return members
        return [m for m in members if m != group]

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
            else:                                       # Groups: any case, including HIGH_GRP / LOW_GRP
                hit = name.lower().endswith(suffix) or name.upper() == f"{RES_TOKENS[mode]}_GRP"
            if hit:
                matched.append(node)

        # Keep only the top-most matches (a match inside another match is already covered)
        roots = [n for n in matched if not any(n.startswith(other + "|") for other in matched)]

        # Keep only the ones that actually hold geometry
        def has_real_geometry(root):
            return any(self._has_geometry(n) and not self._is_ucx(n) for n in [root] + self._descendant_transforms(root))

        return [root for root in roots if has_real_geometry(root)]

    def _sibling_ucx(self, roots, members=None):
        """The UCX_ meshes that sit next to the given roots, in the same group (the LOW folder), at the same
        hierarchy level as the _low pieces. UCX nested inside a root already travel with it, so they aren't repeated here.
        Roots at the top of the outliner have no group: the UCX_ meshes of the layer that are also at the top are used."""
        layer_nodes = None
        found = []
        for root in roots:
            if not self._has_geometry(root):
                continue    # A whole LOW group is the root: its UCX_ meshes are inside it and already come along
            parent = cmds.listRelatives(root, parent=True, fullPath=True)
            if parent:
                siblings = cmds.listRelatives(parent[0], children=True, type="transform", fullPath=True) or []
            else:
                if layer_nodes is None:
                    layer_nodes = self._layer_nodes(members)
                siblings = [n for n in layer_nodes if n.count("|") == 1]
            found.extend(n for n in siblings if self._is_ucx(n) and n not in roots)
        return list(dict.fromkeys(found))

    @staticmethod
    def _set_visibility(node, visible):
        try:
            if cmds.getAttr(f"{node}.visibility") != visible:
                cmds.setAttr(f"{node}.visibility", visible)
        except RuntimeError:
            pass    # Locked or connected visibility: leave that one alone

    def _apply_ucx_filter(self, node, ucx_mode):
        """Geo / UCX filter for one transform: shows or hides its MESH SHAPES (not the transform).
        Working on the shape is what lets a UCX_ mesh that is a child of a mesh stay visible while its parent mesh is hidden."""
        shapes = cmds.listRelatives(node, shapes=True, fullPath=True, type="mesh", noIntermediate=True) or []
        if not shapes:
            return
        if ucx_mode == "GEO":
            show = not self._is_ucx(node)
        elif ucx_mode == "UCX":
            show = self._is_ucx(node)
        else:
            show = True
        for shape in shapes:
            self._set_visibility(shape, show)

    def _apply_res_visibility(self, mode, ucx_mode=None):
        """Set what the viewport shows for this layer. Two filters work together, a mesh is only visible if it passes both:
            mode      HL = everything, H = only the HIGH part, L = only the LOW part (and the UCX_ meshes next to it)
            ucx_mode  ALL = everything, GEO = no UCX_ meshes, UCX = only UCX_ meshes (None = the layer's current one)
        Overrides any visibility the user set on those objects themselves."""
        if not cmds.objExists(self.data.maya_layer_name):
            return

        ucx_mode = ucx_mode or self.data.ucx_mode
        members = self._layer_members()
        nodes = self._layer_nodes(members)

        if mode == "HL":
            visible = set(nodes)
        else:
            visible = set()
            roots = self._find_res_roots(mode, members)
            for root in roots:
                visible.add(root)
                visible.update(self._descendant_transforms(root))
                # The groups above a match have to stay visible, or the match would be hidden along with them
                parts = root.split("|")
                for i in range(2, len(parts)):
                    visible.add("|".join(parts[:i]))
            if mode == "L":
                # The UCX_ meshes next to the _low pieces belong to the LOW (they are exported with it)
                for ucx in self._sibling_ucx(roots, members):
                    visible.add(ucx)
                    visible.update(self._descendant_transforms(ucx))

        cmds.undoInfo(openChunk=True, chunkName="VFSLayerViewFilter")
        try:
            for node in nodes:
                self._set_visibility(node, node in visible)
                self._apply_ucx_filter(node, ucx_mode)
        finally:
            cmds.undoInfo(closeChunk=True)

    # ------------ ALL / GEO / UCX FILTER ------------

    def cycle_ucx_mode(self):
        """ALL -> GEO -> UCX -> ALL"""
        current = self.data.ucx_mode if self.data.ucx_mode in UCX_MODES else "ALL"
        next_mode = UCX_MODES[(UCX_MODES.index(current) + 1) % len(UCX_MODES)]

        # Nothing to show in UCX mode: tell the user and skip it, going on to All instead
        if next_mode == "UCX" and not self._layer_has_ucx():
            QMessageBox.warning(
                self,
                "No UCX Meshes Found",
                f"No UCX meshes were detected in layer '{self.data.display_name}'.\n\n"
                f"Looked for meshes named UCX_*.\n\n"
                f"Now showing: All."
            )
            next_mode = UCX_MODES[(UCX_MODES.index(next_mode) + 1) % len(UCX_MODES)]     # ALL

        self._set_ucx_mode(next_mode)

    def _set_ucx_mode(self, mode):
        self.data.ucx_mode = mode
        self.ucx_button.setText(UCX_LABELS[mode])
        self._apply_res_visibility(self.data.res_mode, mode)
        self.setting_changed.emit(self.data.uuid, "ucx_mode", mode)

    def _layer_has_ucx(self):
        return any(self._is_ucx(n) and self._has_geometry(n) for n in self._layer_nodes())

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
            self._refresh_path_view()
            self.path_changed.emit(self.data.uuid, value)

        elif name == "rgbm_export_path":
            self.data.rgbm_export_path = value
            self._refresh_path_view()
            self.rgbm_path_changed.emit(self.data.uuid, value)

        elif name == "baking_export_path":
            self.data.baking_export_path = value
            self._refresh_path_view()
            self.baking_path_changed.emit(self.data.uuid, value)

        elif name == "rgbm_on_export":
            self.rgbm_checkbox.setChecked(value)
            self.data.rgbm_on_export = value
            self.rgbm_on_export_changed.emit(self.data.uuid, value)

        elif name == "baked":
            self.set_baked(value)

        elif name == "res_mode":
            # Only means something on a Baked layer. A mode with no matching objects falls back to High-Low
            # quietly, so applying the template to many layers doesn't open a pop-up per layer.
            if self.data.baked:
                self._set_res_mode(value if value == "HL" or self._find_res_roots(value) else "HL")

    def refresh_from_data(self):
        """Show the Maya-driven settings (name, visibility, mode, color) from self.data, without writing
        anything back to Maya. Used by the resync button."""
        d = self.data
        if self.name_edit.isReadOnly():     # Don't overwrite a name that is being typed
            self.name_edit.setText(d.display_name)
            self.name_edit.setCursorPosition(0)
        self.visibility_button.blockSignals(True)
        self.visibility_button.setChecked(not d.visibility)
        self.visibility_button.blockSignals(False)
        self.visibility_button.setIcon(QIcon(VISIBLE) if d.visibility else QIcon(HIDDEN))
        self.mode_button.setText(LAYER_MODES[d.display_type])
        self.ucx_button.setText(UCX_LABELS.get(d.ucx_mode, UCX_LABELS["ALL"]))
        self.apply_color_styles()

    def rename_layer(self):
        """Rename the Maya layer from the name box. The box never shows the _LYR suffix: it is added here.
        If the name is already taken the number goes before the suffix (Wall -> Wall1_LYR), and the box shows the result."""
        layer = self.data.maya_layer_name
        if not cmds.objExists(layer):
            return

        typed = safe_node_name(self.name_edit.text())
        if typed.endswith(LAYER_SUFFIX):
            typed = typed[:-len(LAYER_SUFFIX)]      # Typed it themselves: don't double it

        current = display_name(layer)
        if typed and typed != current:
            layer = cmds.rename(layer, unique_maya_name(typed, exclude=layer))
            self.data.maya_layer_name = layer

        # Empty / unchanged / adjusted names: always show the real result
        self.name_edit.setText(display_name(layer))
        self.name_edit.setCursorPosition(0)

    # ------------ CONTEXT MENU ACTIONS ------------

    def select_all(self):
        members = self._layer_members()
        all_objects = [obj for obj in members]
        for obj in members:
            descendants = cmds.listRelatives(obj, allDescendents=True, fullPath=True) or []
            all_objects.extend(descendants)
        if all_objects:
            cmds.select(all_objects)
        else:
            cmds.select(clear=True)

    def select_sm(self):
        members = self._layer_members()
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
        members = self._layer_members()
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
        """Parent the selected objects under this layer's group: they and everything below them join the layer."""
        if self.manager:
            self._show_problem("Add To Layer", self.manager.add_selection_to_layer(self))

    def remove_selection_from_layer(self):
        """Unparent the selected objects from this layer's group: they and everything below them leave the layer."""
        if self.manager:
            self._show_problem("Remove From Layer", self.manager.remove_selection_from_layer(self))

    def empty_layer(self):
        """Take everything out of this layer (unparents it from the layer's group)."""
        members = self._layer_members()
        if not members:
            QMessageBox.warning(self, "Empty Layer", "Layer is already empty.")
            return
        count = self._object_count()
        confirm = QMessageBox.question(
            self,
            "Empty Layer",
            f"Remove all {count} object(s) from {self.data.display_name}?"
            + ("\n\nThey are moved out of the layer's group." if not self.manager or self.manager.auto_groups else ""),
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes and self.manager:
            self._show_problem("Empty Layer", self.manager.empty_layer(self))

    def create_layer_group(self):
        """Older layers have no group: make one and parent the layer's objects under it."""
        confirm = QMessageBox.question(
            self,
            "Create Layer Group",
            f"Create the group for {self.data.display_name} and parent the layer's objects under it?\n\n"
            "This changes the hierarchy: the objects move under the new group, and anything below them joins the layer.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes and self.manager:
            self._show_problem("Create Layer Group", self.manager.create_group_for_layer(self))

    def _show_problem(self, title, message):
        if message:
            QMessageBox.warning(self, title, message)

    def open_help(self):
        # TODO: Add documentation URL
        pass

    def report_bug(self):
        webbrowser.open(BUG_REPORT_URL)

    # ------------ EXPORT PATH ------------

    def pick_export_path(self):
        """Row 1: the export folder in Tiled, the Engine folder in Baked."""
        path = QFileDialog.getExistingDirectory(
            self,
            "Select Engine Export Folder" if self.data.baked else "Select Export Folder",
            self.data.export_path or ""
        )
        if path:
            self.data.export_path = path
            self._refresh_path_view()
            self.path_changed.emit(self.data.uuid, path)

    def pick_second_path(self):
        """Row 2: the RGBm folder in Tiled, the Baking folder in Baked."""
        if self.data.baked:
            path = QFileDialog.getExistingDirectory(self, "Select Baking Export Folder", self.data.baking_export_path or "")
            if path:
                self.data.baking_export_path = path
                self._refresh_path_view()
                self.baking_path_changed.emit(self.data.uuid, path)
        else:
            path = QFileDialog.getExistingDirectory(self, "Select RGBm Export Folder", self.data.rgbm_export_path or "")
            if path:
                self.data.rgbm_export_path = path
                self._refresh_path_view()
                self.rgbm_path_changed.emit(self.data.uuid, path)

    # ------------ EXPORT HELPERS ------------

    def _get_top_level_members(self, members):
        """Filter members down to top-level transforms only, excluding shape nodes
        and transforms whose parent is also in the layer."""
        # HIGH_GRP / LOW_GRP are only containers: what is inside them is what gets moved to the origin
        group = lg.get_group(self.data.maya_layer_name)
        if group:
            boxes = set(lg.containers(group))
            members = [m for m in members if m not in boxes]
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

    def _get_or_create_rgbm_material(self):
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

    
    def _run_rgbm(self, members):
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
        rgbm_material = self._get_or_create_rgbm_material()
        cmds.select(valid_transforms)
        cmds.hyperShade(assign=rgbm_material)

        return {
            "valid_shapes": valid_shapes,
            "valid_transforms": valid_transforms,
            "original_shading_groups": original_shading_groups
        }

    def undo_rgbm(self):
        confirm = QMessageBox.question(
            self,
            "Undo RGBm",
            "This will delete uvSet1 from all valid meshes in this layer. Are you sure?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return

        members = self._layer_members()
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
        self.rgbm_undo_button.setVisible(False)
        self.rgbm_undo_label.setVisible(False)
        self.rgbm_checkbox.setVisible(True)
        self.data.rgbm_applied = False
        self.rgbm_state_changed.emit(self.data.uuid, False)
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

    @staticmethod
    def _fbx_export(path):
        """Every FBX export goes through here: Smoothing Groups and Smooth Mesh are ALWAYS on."""
        mel.eval("FBXExportSmoothingGroups -v true;")
        mel.eval("FBXExportSmoothMesh -v true;")
        cmds.file(path, force=True, options="v=0;smoothingGroups=1;smoothMesh=1", type="FBX export", exportSelected=True)

    def export_layer(self):
        """The Export button on this row: problems are shown in dialogs."""
        self._export(report=None)

    # ------------ BAKED EXPORT HELPERS ------------

    def _export_jobs(self, members):
        """What this export writes: a list of (file name without extension, nodes to select, folder, with UCX).
        Tiled: one file with the whole layer (LayerName) in the export folder.
        Baked, depending on the HL / H / L button:
            HL -> LOW with UCX to Engine (named after the layer, no suffix), HIGH and LOW without UCX to Baking (_HIGH / _LOW)
            H  -> HIGH without UCX to Baking
            L  -> LOW with UCX to Engine (named after the layer), LOW without UCX to Baking (only if a Baking path is set)
        The Engine LOW takes the UCX_ meshes that sit next to the _low pieces in the same group, as well as any nested inside them.
        The second value returned is the list of High / Low parts that were wanted but have no objects."""
        name = self.data.display_name      # File names never have the _LYR suffix
        if not self.data.baked:
            return [(name, list(members), self.data.export_path, True)], []

        if self.data.bake_test:
            # Bake Test: only to the Baking folder, without UCX. Respects the HL / H / L button:
            # HL -> HIGH and LOW, H -> only HIGH, L -> only LOW.
            res = self.data.res_mode
            jobs, missing = [], []
            if res in ("HL", "H"):
                high_roots = self._find_res_roots("H", members)
                if high_roots:
                    jobs.append((f"{name}_HIGH", high_roots, self.data.baking_export_path, False))
                else:
                    missing.append("HIGH")
            if res in ("HL", "L"):
                low_roots = self._find_res_roots("L", members)
                if low_roots:
                    jobs.append((f"{name}_LOW", low_roots, self.data.baking_export_path, False))
                else:
                    missing.append("LOW")
            return jobs, missing

        res = self.data.res_mode
        low_roots = self._find_res_roots("L", members) if res in ("HL", "L") else []
        high_roots = self._find_res_roots("H", members) if res in ("HL", "H") else []

        jobs, missing = [], []
        if res in ("HL", "L"):
            if low_roots:
                engine_nodes = low_roots + self._sibling_ucx(low_roots, members)
                jobs.append((name, engine_nodes, self.data.export_path, True))              # Engine: with UCX, named like the layer
            else:
                missing.append("LOW")
        if res in ("HL", "H"):
            if high_roots:
                jobs.append((f"{name}_HIGH", high_roots, self.data.baking_export_path, False))
            else:
                missing.append("HIGH")
        if res in ("HL", "L") and low_roots and self.data.baking_export_path:
            jobs.append((f"{name}_LOW", low_roots, self.data.baking_export_path, False))    # Baking: without UCX
        return jobs, missing

    def _path_check(self):
        """None if the export folders this layer needs are usable, otherwise (short reason, full message).
        Tiled: the export folder.
        Baked: HL needs Engine + Baking, H needs Baking only, L needs Engine (Baking is optional, but must exist if it is set)."""
        def check(label, path, required):
            if not path:
                if required:
                    return (f"no {label} path set", f"No {label} export path set for this layer.")
                return None
            if not Path(path).exists():
                return (f"{label} folder does not exist", f"{label} export path does not exist:\n{path}")
            return None

        if not self.data.baked:
            return check("export", self.data.export_path, True)

        if self.data.bake_test:
            return check("Baking", self.data.baking_export_path, True)     # Bake Test never touches the Engine folder

        res = self.data.res_mode
        return (check("Engine", self.data.export_path, res in ("HL", "L"))
                or check("Baking", self.data.baking_export_path, res in ("HL", "H")))

    def export_path_problem(self):
        """Short reason for the Export Selected / Export All dialog, or None if the layer's folders are fine."""
        problem = self._path_check()
        return problem[0] if problem else None

    # ------------ BAKED: PREPARE THE LOW MESHES ------------

    def _low_meshes(self, members):
        """Every mesh (transform) that is part of this layer's LOW, UCX_ meshes excluded."""
        meshes = []
        for root in self._find_res_roots("L", members):
            for node in [root] + self._descendant_transforms(root):
                if self._is_ucx(node):
                    continue
                if cmds.listRelatives(node, shapes=True, type="mesh", fullPath=True, noIntermediate=True):
                    meshes.append(node)
        return list(dict.fromkeys(meshes))

    def _unwrap_low_meshes(self, members):
        """Bake Test: automatic UV unwrap (Automatic Mapping) on every _low mesh, then ONE u3dLayout (same settings as the
        RGBm layout) for all of them together, so their shells share the 0-1 space. UCX_ meshes are left alone.
        Replaces the UVs of the current UV set. Returns None if all went well, otherwise the message to abort the export with."""
        meshes = self._low_meshes(members)
        if not meshes:
            return f"No _low meshes found in layer {self.data.display_name} for the Bake Test, so no files were exported."

        unwrapped, failed = [], []
        for mesh in meshes:
            try:
                cmds.polyAutoProjection(f"{mesh}.f[*]", layout=0, planes=6, optimize=1,
                                        insertBeforeDeformers=True, scaleMode=1, percentageSpace=0.2)
                unwrapped.append(mesh)
            except RuntimeError as error:
                lines = str(error).strip().splitlines()
                failed.append((self._short_name(mesh), lines[0] if lines else "unknown error"))

        if not unwrapped:
            return (f"The automatic UV unwrap failed on every _low mesh of layer {self.data.display_name}, "
                    f"so no files were exported.\n\n{failed[0][0]}: {failed[0][1]}")

        try:
            cmds.select(unwrapped, replace=True)
            cmds.u3dLayout(unwrapped,
                           scl=LAYOUT_SCALE,
                           resolution=LAYOUT_RESOLUTION,
                           shellSpacing=LAYOUT_SHELL_SPACING,
                           tileMargin=LAYOUT_TILE_MARGIN,
                           mutations=LAYOUT_MUTATIONS,
                           box=(0, 1, 0, 1))
        except RuntimeError as error:
            return f"The UV layout (u3dLayout) failed on the _low meshes, so no files were exported.\n\n{error}"

        if failed:
            self._warn(
                "UV Unwrap Failed",
                "The automatic UV unwrap failed on these _low meshes. They were exported anyway:\n\n" +
                "\n".join(f"{name}: {reason}" for name, reason in failed)
            )
        return None

    def _prepare_low_meshes(self, members, force=False):
        """Last step before the final BKD export, on every _low mesh (UCX_ meshes are left alone):
            1. Soften/Harden Edges following Texture Borders (polyUVBorderHard)
            2. Delete history (bakePartialHistory: the non-deformer history is deleted but deformers, such as skin clusters, are kept)
        The deleted history is permanent (not undone after the export). Transforms are NOT frozen: offsets stay.
        Returns None if all went well, otherwise the message to abort the export with."""
        if not force and self.data.res_mode not in ("HL", "L"):
            return None     # Only the HIGH is exported: no LOW to prepare 
        meshes = self._low_meshes(members)
        if not meshes:
            return None

        failed = []
        previous_selection = cmds.ls(selection=True)
        cmds.undoInfo(openChunk=True, chunkName="VFSPrepareLowMeshes")
        try:
            for mesh in meshes:
                try:
                    cmds.select(mesh, replace=True)
                    mel.eval("polyUVBorderHard")
                except RuntimeError as error:
                    lines = str(error).strip().splitlines()
                    failed.append((self._short_name(mesh), lines[0] if lines else "unknown error"))

            if len(failed) == len(meshes):
                return (f"Soften/Harden Edges (Texture Borders) failed on every _low mesh of layer {self.data.display_name}, "
                        f"so no files were exported.\n\n{failed[0][0]}: {failed[0][1]}")

            try:
                cmds.bakePartialHistory([m for m in meshes if cmds.objExists(m)], prePostDeformers=True)
            except RuntimeError as error:
                return f"Deleting history (bakePartialHistory) on the _low meshes failed, so no files were exported.\n\n{error}"
        finally:
            cmds.undoInfo(closeChunk=True)
            if previous_selection:
                cmds.select(previous_selection, replace=True)
            else:
                cmds.select(clear=True)

        if failed:
            self._warn(
                "Soften/Harden Failed",
                "Soften/Harden Edges (Texture Borders) failed on these _low meshes. They were exported anyway:\n\n" +
                "\n".join(f"{name}: {reason}" for name, reason in failed)
            )
        return None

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

    def export_layer_batch(self, report, rgbm_mode=None):
        """Export as part of Export Selected / Export All. Nothing is shown: problems are appended to
        `report` (a list of dicts) so the batch can show one summary at the end. Returns True on success.

        rgbm_mode only affects this export, the layer's settings are never changed:
            None                -> use the layer's own RGBm settings
            "skip"              -> don't run RGBm
            "use_regular_path"  -> save the RGBm file in the layer's regular export folder
        """
        return self._export(report=report, rgbm_mode=rgbm_mode)

    def _warn(self, title, message, fatal=False):
        if self._report is None:
            QMessageBox.warning(self, title, message)
        else:
            self._report.append({
                "layer": self.data.display_name,
                "title": title,
                "message": message,
                "fatal": fatal,
            })

    def _fail(self, title, message):
        self._warn(title, message, fatal=True)
        return False

    def _export(self, report=None, rgbm_mode=None):
        self._report = report
        try:
            # Export moves UCX meshes to the world and back: the layer groups must not see that as the user parenting things
            if self.manager:
                with self.manager.busy():
                    return self._export_layer(rgbm_mode)
            return self._export_layer(rgbm_mode)
        finally:
            self._report = None

    def _export_layer(self, rgbm_mode):
        bake_test = self.data.baked and self.data.bake_test     # Bake Test only exists in Baked
        run_rgbm = self._should_run_rgbm() and rgbm_mode != "skip"
        rgbm_folder = self.data.export_path if rgbm_mode == "use_regular_path" else self.data.rgbm_export_path

        problem = self._path_check()
        if problem:
            return self._fail("Export Failed", problem[1])

        # RGBm path validation
        if run_rgbm:
            if not rgbm_folder:
                return self._fail("Export Failed", "No RGBm export path set for this layer.")
            if not Path(rgbm_folder).exists():
                return self._fail("Export Failed", f"RGBm export path does not exist:\n{rgbm_folder}")

        members = self._layer_members()
        members = [obj for obj in members if cmds.nodeType(obj) == "transform"]
        if not members:
            return self._fail("Export Failed", f"No objects found in layer {self.data.display_name}.")

        # Work out what to export up front, so a missing High / Low part stops the export before anything in the scene is touched
        jobs, missing = self._export_jobs(members)
        if not jobs:
            looked_for = " and ".join(f"groups named *_{t} / objects named *_{t.lower()}" for t in missing)
            return self._fail(
                "Export Failed",
                f"No {' or '.join(missing)} objects found in layer {self.data.display_name}.\n\n"
                f"Looked for {looked_for}."
            )

        previous_selection = cmds.ls(selection=True)
        original_positions = self._move_to_origin(members) if self.data.use_origin else {}

        rgbm_ran = False
        ucx_view_reset = False
        bake_chunk_open = False
        try:
            # The All / Geo / UCX button only hides shapes in the viewport: everything is shown while exporting
            if self.data.ucx_mode != "ALL":
                self._apply_res_visibility(self.data.res_mode, "ALL")
                ucx_view_reset = True

            if run_rgbm:
                rgbm_result = self._run_rgbm(members)
                
                if rgbm_result is None:
                    # RGBm layout failed, abort the export entirely, don't write any FBX or mark RGBm as successful
                    return self._fail("Export Aborted", "RGBm layout failed, so no files were exported.")
                
                # Run RGBm and capture state for restoration
                rgbm_ran = True
                self.data.rgbm_applied = True
                self.rgbm_state_changed.emit(self.data.uuid, True)
                valid_shapes = rgbm_result.get("valid_shapes", [])
                valid_transforms = rgbm_result.get("valid_transforms", [])
                original_shading_groups = rgbm_result.get("original_shading_groups", {})

                # RGBm export
                rgbm_export_members = [
                    obj for obj in members
                    if not obj.split("|")[-1].startswith("UCX_")
                ]
                if not rgbm_export_members:
                    return self._fail(
                        "Export Failed",
                        f"No non-UCX objects found in layer {self.data.display_name} for RGBm export."
                    )

                # Rename shared RGBm mat to M_<LayerName> for the RGBm export
                target_material_name = f"M_{self.data.display_name}"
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
                    for obj in rgbm_export_members:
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


                    rgbm_export_path = f"{rgbm_folder}/{self.data.display_name}_RGBm.fbx"
                    try:
                        cmds.select(rgbm_export_members)
                        self._fbx_export(rgbm_export_path)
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

            # BKD only: every _low mesh gets Soften/Harden (Texture Borders) and its history deleted before the final export
            if self.data.baked:
                if bake_test:
                    # Unwrap + layout + prepare are one undo step, so Ctrl+Z brings back the original UVs
                    cmds.undoInfo(openChunk=True, chunkName="VFSBakeTest")
                    bake_chunk_open = True
                    if self.data.res_mode in ("HL", "L"):     # H: only the HIGH is exported, the LOW is not touched
                        unwrap_error = self._unwrap_low_meshes(members)
                        if unwrap_error:
                            return self._fail("Export Aborted", unwrap_error)
                prepare_error = self._prepare_low_meshes(members)
                if prepare_error:
                    return self._fail("Export Aborted", prepare_error)

            # Regular export (Baked: Engine / Baking files, see _export_jobs)
            exported_names = []
            for export_name, nodes, folder, with_ucx in jobs:
                detached_ucx = {}
                try:
                    # Without UCX: the UCX meshes inside the exported objects are moved out for the export
                    if self.data.baked and not with_ucx:
                        detached_ucx = self._detach_ucx(nodes)
                    cmds.select(nodes)
                    export_path = f"{folder}/{export_name}.fbx"
                    self._fbx_export(export_path)
                finally:
                    self._reattach_ucx(detached_ucx)    # Back where they were, whether the export worked or not
                exported_names.append(export_name)
            exported_names = list(dict.fromkeys(exported_names))     # LOW can be written to two folders: name it once

            if self._report is None:    # Batch exports show one summary at the end instead
                if bake_test:
                    cmds.inViewMessage(amg=f"Bake Test: {' and '.join(exported_names)} FBX file(s) exported to the Baking folder <hl>successfully</hl>.", pos='topCenter', fade=True)
                elif rgbm_ran:
                    cmds.inViewMessage(amg="RGBm and Regular FBX files exported <hl>successfully</hl>.", pos='topCenter', fade=True)
                elif len(exported_names) == 1:
                    cmds.inViewMessage(amg=f"{exported_names[0]} FBX file exported <hl>successfully</hl>.", pos='topCenter', fade=True)
                else:
                    cmds.inViewMessage(amg=f"{' and '.join(exported_names)} FBX files exported <hl>successfully</hl>.", pos='topCenter', fade=True)

            # High-Low with only one of the two parts present: that one was exported, say which one was not
            if missing:
                self._warn(
                    "Partial Export",
                    f"No {' or '.join(missing)} objects found in layer {self.data.display_name}, "
                    f"so only {' and '.join(n + '.fbx' for n in exported_names)} was exported."
                )
            return True

        finally:
            if bake_chunk_open:
                cmds.undoInfo(closeChunk=True)
            if ucx_view_reset:
                try:
                    self._apply_res_visibility(self.data.res_mode)      # Back to the layer's All / Geo / UCX view
                except RuntimeError:
                    pass
            if original_positions:
                self._restore_positions(original_positions)
            if previous_selection:
                cmds.select(previous_selection)
            else:
                cmds.select(clear=True)
            # The RGBm checkbox is a stored setting now, so it is no longer reset after export.
            # If the pass ran, it is hidden behind the Undo button until the pass is undone.
            if rgbm_ran:
                self.rgbm_checkbox.setVisible(False)
                self.rgbm_undo_label.setVisible(True)
                self.rgbm_undo_button.setVisible(True)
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
        self.rgbm_undo_label.setStyleSheet(f"color: {text_color};")

        checkbox_backing = "background: rgba(0, 0, 0, 120); border-radius: 3px; padding-right: 4px;" if light_row else ""
        checkbox_style = f"QCheckBox {{ color: #ffffff; {checkbox_backing} }}"
        self.origin_checkbox.setStyleSheet(checkbox_style)
        self.rgbm_checkbox.setStyleSheet(checkbox_style)
        self.bake_test_checkbox.setStyleSheet(checkbox_style)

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