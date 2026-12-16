from typing import Optional
import webbrowser

from maya import cmds
from maya.api import OpenMaya as om
from maya import OpenMayaUI as omui
from maya.app.general.mayaMixin import (MayaQWidgetDockableMixin as mixin)

from PySide6 import QtWidgets
from PySide6.QtCore import Qt, QSize, QTimer, Signal
from PySide6.QtGui import QIcon, QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QToolBar, QScrollArea, QLabel, QColorDialog,
                               QPushButton, QMessageBox)

from shiboken6 import isValid

from environments.layer_editor.constants import *
from environments.layer_editor.layer_data import VFSLayerData
from environments.layer_editor.layer_manager import LayerManager
from environments.layer_editor.layer_widget import LayerWidget
from environments.layer_editor.batch_export import run_batch_export
from environments.layer_editor.template_panel import TemplatePanel
from environments.layer_editor.config_dialog import ConfigDialog
from environments.layer_editor import settings
from environments.layer_editor.utils import get_main_window

# Tracks the single live MainWindow instance so its scene callbacks can be
# torn down explicitly before the UI is deleted. cmds.deleteUI() on a
# workspaceControl does NOT reliably fire Qt's closeEvent, so relying on
# closeEvent alone leaked a full set of om.MSceneMessage/MEventMessage
# callbacks (all still pointing at a dead widget) every time the tool
# was relaunched.
_current_instance = None

# Maya runs this string to rebuild the editor inside a control it restored from a saved workspace
# layout (switching workspaces and back, restarting Maya, ...). It has to be fully qualified because
# it runs in Maya's global namespace. This is what makes the tool persistent.
UI_SCRIPT = "import {0}; {0}.restore_ui()".format(__name__)

# ------------ LAYER CONTAINER ------------
# Holds the layer rows. Clicking the empty space between/below them clears the selection (like a file browser).

class LayerContainer(QWidget):
    background_clicked = Signal()

    def mousePressEvent(self, event):
        modifiers = event.modifiers()
        if event.button() == Qt.LeftButton and not (modifiers & (Qt.ControlModifier | Qt.ShiftModifier)):
            self.background_clicked.emit()
        super().mousePressEvent(event)


# ------------ MAIN WINDOW ------------

class MainWindow(mixin, QWidget):

    UI_OBJECT_NAME = "LayerToolsWindow"

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None, restore=False):
        global _current_instance

        # Clean up the previous instance's callbacks *before* its UI gets
        # torn down, since deleteUI won't do this for us.
        if _current_instance is not None:
            _current_instance._teardown_callbacks()
            _current_instance = None

        # NOTE: the workspaceControl is deliberately never deleted here. Deleting a docked control
        # and recreating it crashes Maya. main() reuses an open window instead.


        super().__init__(get_main_window() if not parent else parent)

        self.setObjectName(self.UI_OBJECT_NAME)
        self.setWindowTitle("VFS Layer Tools")
        self.setAcceptDrops(True)
        self.resize(350, 300)

        self.window_layout = QVBoxLayout(self)

        self.toolbar = QToolBar()
        self.toolbar.setIconSize(QSize(20, 20))
        self.window_layout.addWidget(self.toolbar)

        self.layer_container = LayerContainer()
        self.layer_layout = QVBoxLayout(self.layer_container)
        self.layer_layout.setAlignment(Qt.AlignTop)
        self.layer_layout.setSpacing(2)
        self.layer_layout.setContentsMargins(0, 0, 0, 0)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidget(self.layer_container)
        self.scroll_area.setWidgetResizable(True)                               # Make container stretch to fill the scroll area width
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)    # No horizontal scrollbar since layers should always
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)       # Scrollbar only appears when there's more layers than the window can show
        self.window_layout.addWidget(self.scroll_area, 1)     # Stretch 1: the layer list takes all the extra height when the window is resized

        # Export buttons: under the layer list, above the hint/version labels
        self.export_bar = QWidget()
        export_layout = QHBoxLayout(self.export_bar)
        export_layout.setContentsMargins(0, 0, 0, 0)
        self.export_selected_button = QPushButton("Export Selected")
        self.export_all_button = QPushButton("Export All")
        export_layout.addWidget(self.export_selected_button)
        export_layout.addWidget(self.export_all_button)
        self.window_layout.addWidget(self.export_bar)

        # Hint on the left, version on the right: both on the same line
        self.footer = QWidget()
        footer_layout = QHBoxLayout(self.footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        self.hint_label = QLabel("Right click layer for more options")
        self.tool_version = QLabel("VFS Layer Tools v5.0.0")
        self.tool_version.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        footer_layout.addWidget(self.hint_label)
        footer_layout.addStretch()
        footer_layout.addWidget(self.tool_version)
        self.window_layout.addWidget(self.footer)

        self.layer_manager = LayerManager()
        self.layer_manager.on_selection_changed = self._update_export_buttons
        self.layer_manager.on_layers_changed = self._on_layers_synced           # Layers changed in Maya (created / deleted / undo / rename / reorder)
        self.layer_manager.on_delete_requested = self.delete_layer_from_menu    # "Delete Layer" in a row's right click menu
        self.layer_container.background_clicked.connect(self.layer_manager.clear_selection)
        self.export_selected_button.clicked.connect(self.export_selected_layers)
        self.export_all_button.clicked.connect(self.export_all_layers)
        self._update_export_buttons()
        self._refreshing = False

        self._setup_color_palette()
        self.setup_toolbar()
        self._setup_template_panel()
        self._config_dialog = None
        self._apply_visibility_settings()
        self._update_minimum_width()
        self.load_existing_layers()

        # Scene callbacks
        self._save_callback = om.MSceneMessage.addCallback(
            om.MSceneMessage.kBeforeSave,
            lambda *args: self.layer_manager.save()
        )
        self._new_callback = om.MSceneMessage.addCallback(
            om.MSceneMessage.kAfterNew,
            lambda *args: QTimer.singleShot(0, self.refresh_layers)
        )
        self._open_callback = om.MSceneMessage.addCallback(
            om.MSceneMessage.kAfterOpen,
            lambda *args: QTimer.singleShot(0, self.refresh_layers)
        )

        # Maya layer callbacks (layers added / deleted / restored with undo, renamed, reordered).
        # Registered by the layer manager, removed again in _teardown_callbacks()
        self.layer_manager.install_callbacks()

        _current_instance = self

        if restore:
            # Maya already created the control from the saved layout - just put the UI inside it
            _attach_to_restored_control(self)
        else:
            self.show(dockable=True, retain=False, uiScript=UI_SCRIPT)

    # --------------------------------
    # Setup Custom Color Palette
    # --------------------------------

    def _setup_color_palette(self):
        index = 0
        for row in LAYER_PALETTE:
            for hex_color in row:
                QColorDialog.setStandardColor(index, QColor(hex_color))
                index += 1

    # --------------------------------
    # Toolbar
    # --------------------------------

    def setup_toolbar(self):
        new_layer = self.toolbar.addAction(QIcon(LAYER_NEW), "")
        add_layer = self.toolbar.addAction(QIcon(LAYER_ADD), "")
        delete_layer = self.toolbar.addAction(QIcon(LAYER_DELETE), "")
        move_up = self.toolbar.addAction(QIcon(LAYER_UP), "")
        move_down = self.toolbar.addAction(QIcon(LAYER_DOWN), "")

        new_layer.triggered.connect(lambda: self.add_layer(empty=True))
        add_layer.triggered.connect(lambda: self.add_layer(empty=False))
        delete_layer.triggered.connect(self.delete_selected_layer)
        move_up.triggered.connect(self.move_selected_up)
        move_down.triggered.connect(self.move_selected_down)

        # Push subsequent buttons to the right
        spacer = QWidget()
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.toolbar.addWidget(spacer)

        resync_btn = self.toolbar.addAction(QIcon(RESYNC), "")
        config_btn = self.toolbar.addAction(QIcon(CONFIG_DROPDOWN), "")
        help_btn = self.toolbar.addAction(QIcon(HELP), "")
        bug_btn = self.toolbar.addAction(QIcon(BUG_REPORT), "")

        resync_btn.triggered.connect(self.resync_layers)
        config_btn.triggered.connect(self.open_configuration)

        help_btn.triggered.connect(lambda: webbrowser.open(HELP_URL) if HELP_URL else None) # TODO: Add documentation
        bug_btn.triggered.connect(lambda: webbrowser.open(BUG_REPORT_URL))

        new_layer.setToolTip("Create new empty layer")
        add_layer.setToolTip("Create new layer from selection")
        delete_layer.setToolTip("Delete selected layer(s)")
        move_up.setToolTip("Move selected layer(s) up")
        move_down.setToolTip("Move selected layer(s) down")
        resync_btn.setToolTip("Resync with Maya's layers\n"
                              "The tool already follows Maya's layers by itself (created, deleted, restored with Ctrl+Z, renamed, reordered).\n"
                              "Use this only as a manual fallback if the list ever looks out of date.")
        config_btn.setToolTip("Configuration")
        help_btn.setToolTip("Open documentation")
        bug_btn.setToolTip("Report a bug")

    # --------------------------------
    # Template Layer
    # --------------------------------

    def _update_minimum_width(self):
        """The window can't get narrower than a layer row at its minimum (name box at 8 characters, Export button visible)."""
        row = self.template_panel.row.minimum_row_width()
        margins = self.window_layout.contentsMargins()
        scrollbar = self.scroll_area.verticalScrollBar().sizeHint().width()
        self.setMinimumWidth(row + margins.left() + margins.right() + 2 * self.scroll_area.frameWidth() + scrollbar)

    def _setup_template_panel(self):
        # Pinned at the very top, above the toolbar, so it stands out from the layers and never scrolls
        # away or gets selected/moved/deleted like a real layer
        self.layer_manager.load_template()
        self.template_panel = TemplatePanel(self.layer_manager)
        self.window_layout.insertWidget(0, self.template_panel)

    # --------------------------------
    # Configuration
    # --------------------------------

    def open_configuration(self):
        if self._config_dialog is None:
            self._config_dialog = ConfigDialog(self)
            self._config_dialog.option_changed.connect(self._on_option_changed)
        self._config_dialog.show()
        self._config_dialog.raise_()
        self._config_dialog.activateWindow()

    def _on_option_changed(self, key, enabled):
        settings.set_value(key, enabled)
        if key == settings.AUTO_GROUPS:
            self.layer_manager.set_auto_groups(enabled)
        else:
            self._apply_visibility_settings()

    def _apply_visibility_settings(self):
        enabled = settings.get(settings.TEMPLATE_LAYER)
        self.layer_manager.template_enabled = enabled
        self.template_panel.setVisible(enabled)
        self.export_bar.setVisible(settings.get(settings.EXPORT_BUTTONS))

    # --------------------------------
    # Layer Operations
    # --------------------------------

    def add_layer(self, empty=True):
        widget = self.layer_manager.create_layer(empty=empty)
        self.layer_layout.insertWidget(0, widget, alignment=Qt.AlignTop)

    def delete_selected_layer(self):
        entries = list(self.layer_manager.selected_entries)
        if not entries:
            return

        # Deleting one layer needs no confirmation (as before), several at once do
        if len(entries) > 1:
            answer = QMessageBox.question(
                self, "Delete Layers",
                f"Delete {len(entries)} selected layers?\n\nThe objects in them are not deleted.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if answer != QMessageBox.Yes:
                return

        widgets = [entry["widget"] for entry in entries]
        self.layer_manager.remove_selected()
        for widget in widgets:
            self.layer_layout.removeWidget(widget)

    def delete_layer_from_menu(self, widget):
        """The Delete Layer item of a row's context menu. A row that is part of the selection deletes the whole selection,
        any other row deletes just itself. Same rules (and confirmation) as the toolbar's delete button."""
        entry = next((x for x in self.layer_manager.layers if x["widget"] == widget), None)
        if entry is None:
            return
        if entry not in self.layer_manager.selected_entries:
            self.layer_manager._set_selection([entry])
            self.layer_manager.anchor_entry = entry
        self.delete_selected_layer()

    def move_selected_up(self):
        self.layer_manager.move_selected_up()
        self._sync_layout_order()

    def move_selected_down(self):
        self.layer_manager.move_selected_down()
        self._sync_layout_order()

    def _sync_layout_order(self):
        """Make the rows on screen match the order in the layer manager."""
        entries = self.layer_manager.layers
        for entry in entries:
            self.layer_layout.removeWidget(entry["widget"])
        for index, entry in enumerate(entries):
            self.layer_layout.insertWidget(index, entry["widget"], alignment=Qt.AlignTop)

    def resync_layers(self):
        """Make the list match Maya's layers (see LayerManager.resync)."""
        added, removed = self.layer_manager.resync(reconcile=True)
        self._sync_layout_order()
        self._update_export_buttons()

        if added or removed:
            parts = []
            if added:
                parts.append(f"<hl>{len(added)}</hl> added")
            if removed:
                parts.append(f"<hl>{len(removed)}</hl> removed")
            message = "Layers resynced: " + ", ".join(parts) + "."
        else:
            message = "Layers are already <hl>in sync</hl> with Maya."
        cmds.inViewMessage(amg=message, pos="topCenter", fade=True)

    # --------------------------------
    # Export
    # --------------------------------

    def _update_export_buttons(self):
        count = len(self.layer_manager.selected_entries)
        self.export_selected_button.setEnabled(count > 0)
        self.export_selected_button.setText(f"Export Selected ({count})" if count else "Export Selected")

    def export_selected_layers(self):
        run_batch_export(self, list(self.layer_manager.selected_entries))

    def export_all_layers(self):
        run_batch_export(self, list(self.layer_manager.layers))

    def load_existing_layers(self):
        widgets = self.layer_manager.load()
        for widget in widgets:
            self.layer_layout.addWidget(widget, alignment=Qt.AlignTop)

    def refresh_layers(self):
        self._refreshing = True
        try:
            for entry in self.layer_manager.layers:
                self.layer_manager._remove_node_callback(entry["data"].uuid)
                widget = entry["widget"]
                if isValid(widget):
                    widget.setParent(None)
                    widget.deleteLater()
    
            self.layer_manager.layers = []
            self.layer_manager.selected_entries = []
            self.layer_manager.anchor_entry = None
            self._update_export_buttons()
    
            self.load_existing_layers()

            # The TEMPLATE LAYER lives in the scene's fileInfo, so re-read it for the new/opened scene
            self.layer_manager.load_template()
            self.template_panel.refresh()
        finally:
            self._refreshing = False

    # --------------------------------
    # Maya Layer Sync
    # --------------------------------

    def _on_layers_synced(self, added, removed):
        """The layer manager re-synced itself with Maya's layers: bring the rows on screen in line."""
        if self._refreshing or not isValid(self):
            return
        self._sync_layout_order()
        self._update_export_buttons()

    # --------------------------------
    # Cleanup
    # --------------------------------

    def closeEvent(self, event):
        global _current_instance
        self._teardown_callbacks()
        if _current_instance is self:
            _current_instance = None
        super().closeEvent(event)

    def _teardown_callbacks(self):
        """Remove layer + scene callbacks. Called from closeEvent, and also
        called directly on the previous instance from __init__ since
        cmds.deleteUI() does not reliably trigger closeEvent."""
        # The layer manager removes ITS callbacks: the scene-wide layer ones and each layer's own
        self.layer_manager.remove_callbacks()

        for cb in (self._save_callback, self._new_callback, self._open_callback):
            try:
                om.MSceneMessage.removeCallback(cb)
            except RuntimeError:
                pass  # Already removed


def _attach_to_restored_control(widget):
    """Only valid while Maya is running our uiScript: moves the widget into the control Maya restored."""
    restored_control = omui.MQtUtil.getCurrentParent()
    widget_ptr = omui.MQtUtil.findControl(widget.objectName())
    omui.MQtUtil.addWidgetToMayaLayout(int(widget_ptr), int(restored_control))


def restore_ui():
    """uiScript entry point. Rebuilds the editor (or re-attaches the one that is still alive)."""
    if _current_instance is not None and isValid(_current_instance):
        _attach_to_restored_control(_current_instance)
    else:
        MainWindow(restore=True)


def main():
    """Show the layer editor. If it is already open (floating or docked), bring that one to the front
    instead of deleting and rebuilding it."""
    control = MainWindow.UI_OBJECT_NAME + "WorkspaceControl"
    if (_current_instance is not None and isValid(_current_instance)
            and cmds.workspaceControl(control, exists=True)):
        cmds.workspaceControl(control, edit=True, restore=True)
        cmds.workspaceControl(control, edit=True, visible=True)
        return _current_instance
    return MainWindow()


if __name__ == "__main__":
    main()