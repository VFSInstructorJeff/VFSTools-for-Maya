# ------------ IMPORT LIBRARIES/MODULES ------------
import contextlib
import json
import re
import time

from maya import cmds, mel
from maya import utils as maya_utils
from maya.api import OpenMaya as om

try:
    from maya import OpenMaya as om1      # MFileIO (is a file being opened / created?) only exists in the old API
except ImportError:
    om1 = None

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from environments.layer_editor.layer_data import VFSLayerData, LayerTemplate      # Import data
from environments.layer_editor.layer_widget import LayerWidget     # Import UI
from environments.layer_editor.constants import HIDDEN, VISIBLE    # Import icons
from environments.layer_editor.layer_naming import (safe_node_name, display_name, to_maya_name,
                                                    unique_maya_name, clean_layer_name, group_name_for,
                                                    unique_plain_group_name)
from environments.layer_editor import layer_groups as lg
from environments.layer_editor import settings

# _var is to indicate a private var
# Putting this dict at module level so the information is saved even if the tool is closed
# The info only exists during the Maya session, if Maya is closed without saving it will be erased
_session_cache = {}  #  uuid (key) -> export_path (value)
_rgbm_session_cache = {}

# ------------ LAYER MANAGER CLASS ------------

class LayerManager:
    # Setup the variable name to look for in the .ma to check if there's saved layer information to pull from
    FILE_INFO_KEY = "VFSLayers"
    TEMPLATE_FILE_INFO_KEY = "VFSTemplateLayer"

    def __init__(self):
        self.layers = []
        self.auto_groups = settings.get(settings.AUTO_GROUPS)             # Off: native Maya layer / group behaviour
        self.template_enabled = settings.get(settings.TEMPLATE_LAYER)
        self.selected_entries = []        # Selected layers, in the order they are listed (top to bottom)
        self.anchor_entry = None          # Where Shift+click ranges start from
        self.on_selection_changed = None  # Optional callback so the UI can update (e.g. the Export Selected button)
        self.template = LayerTemplate()   # TEMPLATE LAYER settings (not a real layer, never in self.layers)
        self.on_layers_changed = None     # Optional callback(added, removed): the tool re-synced itself after Maya's layers changed
        self.on_delete_requested = None   # Optional callback(widget): "Delete Layer" was picked in a row's context menu
        self._attr_callbacks = {}   # uuid (key) -> (attr_cb_id, name_cb_id) (tuple value)
        self._global_callbacks = [] # Scene-wide callbacks (layer added / removed, undo / redo), see install_callbacks()
        self._busy = 0              # > 0 while the tool itself changes layers, so the callbacks don't react to its own changes
        self._graveyard = {}        # uuid -> data of layers that were deleted, so Ctrl+Z brings back ALL of their settings
        self._sync_pending = False  # A re-sync is already queued (several Maya events become a single re-sync)
        self._sync_serial = 0
        self._undo_serial = 0       # Counts undo / redo events
        self._last_undo_time = 0.0
        self._dead = False          # Set when the tool is closed: queued re-syncs are dropped
        self._pending_nodes = {}    # Nodes that got a new parent (MObjectHandle hash -> handle), handled at the next hierarchy sync
        self._group_deleted = set() # UUIDs of layers whose group was just deleted
        self._group_parents = {}    # group UUID -> parent UUID (None = world) as of the last sync: where a cancelled nested group goes back
        self._hier_pending = False  # A hierarchy sync is already queued
        self._groups_dying = set()  # UUIDs of groups being deleted right now (their layer is deleted in the same step)
        self._pending_paths = set() # Paths the group watcher found changed (handled at the next hierarchy sync)
        self._snapshots = {}        # group path -> what was under it at the last look (the watcher compares against it)
        self._poll_timer = None
        self._hier_serial = 0

    DEBUG = False       # True: prints what the layer group detection sees (Script Editor), for tracking down problems

    def _log(self, message):
        if self.DEBUG:
            om.MGlobal.displayInfo(f"[VFS Layer Groups] {message}")

    @contextlib.contextmanager
    def busy(self):
        """Wrap the tool's OWN layer changes in this so the Maya callbacks ignore them."""
        self._busy += 1
        try:
            yield
        finally:
            self._busy -= 1

    # ------------ CREATE LAYER METHOD ------------

    # Pass only name and if it should be empty or if it should contain the user selection
    # `name` is the name as the tool shows it: the _LYR suffix is added here
    def create_layer(self, empty=True, name="layer1"):
        # empty=False: the selected objects are parented under the new layer's group (which is what makes them members)
        roots = lg.selected_roots() if not empty and self.auto_groups else []
        members = [] if empty or self.auto_groups else cmds.ls(selection=True, long=True, type="dagNode")
        group = None

        cmds.undoInfo(openChunk=True, chunkName="VFSCreateLayer")
        try:
            with self.busy():
                # The TEMPLATE LAYER's name (if set) replaces the default: Name_01, Name_02, ...
                display = safe_node_name(self._next_template_layer_name() or name)

                # Make Maya layer (named Name_LYR, or Name1_LYR... if that or its group is taken). Always empty: the group fills it
                maya_layer = cmds.createDisplayLayer(e=True, n=unique_maya_name(display))
                maya_layer = self._ensure_suffix(maya_layer)     # Safety net, in case Maya still changed the name

                # Its group at the world root: Name_LYR_GRP
                if self.auto_groups:
                    group = lg.create_group(maya_layer)
                elif members:       # Native "new layer from selection": the selected objects, nothing is re-parented
                    cmds.editDisplayLayerMembers(maya_layer, *members, noRecurse=True)

                # Get the maya layer UUID (best way of consistently keeping track of any changes made to a layer, since all other info is mutable)
                uuid = cmds.ls(maya_layer, uuid=True)[0]
                # Make VFS layer data using the Maya layer UUID and name
                data = VFSLayerData(uuid=uuid, maya_layer_name=maya_layer)

                # Read the real values Maya gave the new layer (color, visibility, mode) instead of keeping
                # the dataclass defaults, so the widget matches what load() will read when the scene reopens
                self._sync_from_maya(data)

                # Copy the settings the user applied in the TEMPLATE LAYER over the presets
                self.apply_template(data)

                # Build the widget with the data
                widget = LayerWidget(data)
                # Connect LayerManager methods to LayerWidget Signals so widgets can emit signals to the manager
                self.connect_widget(widget)

                # A template that starts layers on Baked High or Low: hide the other part right away
                widget.apply_saved_res_visibility()

                # Create entry layer with data from VFSLayerData and widget from LayerWidget
                entry = {"data": data, "widget": widget}
                # Insert at position 0 to mimick native Maya layer ordering
                self.layers.insert(0, entry)
                self._attach_node_callback(entry)
                self._update_group_parents()

            # Outside busy() on purpose: the parenting is seen by the hierarchy sync, which puts the objects in the layer
            if roots:
                roots = [r for r in roots if r != group and not r.startswith(group + "|")]
                if roots:
                    try:
                        cmds.parent(*roots, group)
                    except RuntimeError as e:
                        om.MGlobal.displayWarning(f"Could not move the selection under {group.split('|')[-1]}: {e}")

            if self.auto_groups:
                self.apply_group_structure(maya_layer, data.baked)      # Baked: HIGH_GRP / LOW_GRP
                if not empty:
                    cmds.select(clear=True)
        finally:
            cmds.undoInfo(closeChunk=True)

        return widget

    # ------------ GROUP STRUCTURE (BKD / TLD) ------------

    def apply_group_structure(self, layer, baked, nodes=None):
        """Baked: HIGH_GRP / LOW_GRP under the layer group, with the contents (or just `nodes`) sorted into them.
        Tiled: everything directly under the layer group. Layers without a group are left alone."""
        group = lg.get_group(layer) if self.auto_groups else None
        if not group:
            return
        selection = cmds.ls(selection=True, long=True) or []
        selection = cmds.ls(selection, uuid=True) if selection else []       # Paths change when re-parented
        cmds.undoInfo(openChunk=True, chunkName="VFSLayerGroupStructure")
        try:
            with self.busy():
                if baked:
                    lg.distribute(layer, group, nodes)
                else:
                    lg.flatten(group)
                selection = cmds.ls(selection, long=True) if selection else []
                if selection:
                    cmds.select(selection, replace=True)
                else:
                    cmds.select(clear=True)
        finally:
            cmds.undoInfo(closeChunk=True)

    def set_auto_groups(self, enabled):
        """Turned on / off in the Configuration window. The scene is left as it is: only later actions are affected."""
        self.auto_groups = bool(enabled)
        self._pending_nodes.clear()
        self._pending_paths.clear()
        self._group_deleted.clear()
        self._groups_dying.clear()
        self._snapshots = {}
        for entry in self.layers:       # Re-register: the group callbacks only exist while the option is on
            self._remove_node_callback(entry["data"].uuid)
            self._attach_node_callback(entry)
        self._update_group_parents()

    def connect_widget(self, widget):
        """Connect a LayerWidget's signals to the manager (selection + session cache)."""
        widget.selected.connect(self.on_layer_selected)
        widget.path_changed.connect(self.update_session_cache)
        widget.rgbm_path_changed.connect(self.update_session_cache_rgbm_path)
        widget.baking_path_changed.connect(self.update_session_cache_baking_path)
        widget.rgbm_state_changed.connect(self.update_session_cache_rgbm)
        widget.rgbm_on_export_changed.connect(self.update_session_cache_rgbm_on_export)
        widget.setting_changed.connect(self.update_session_cache_setting)
        widget.delete_requested.connect(self._on_delete_requested)
        widget.manager = self       # The context menu actions (Add / Remove / Empty ...) go through the manager

    def _on_delete_requested(self, widget):
        if self.on_delete_requested:
            self.on_delete_requested(widget)

    # ------------ TEMPLATE LAYER ------------

    @staticmethod
    def _safe_node_name(name):
        """Make a string usable as a Maya node name."""
        return safe_node_name(name)

    def _next_template_layer_name(self):
        """Next free 'Name_NN' (as shown in the tool, no suffix) for a new layer, or None if the TEMPLATE LAYER has no name."""
        base = self._safe_node_name(self.template.applied.get("layer_name", ""))
        if not base or not self.template_enabled:
            return None
        pattern = re.compile(rf"^{re.escape(base)}_(\d+)$")
        # Compare the names as the tool shows them (without the _LYR suffix)
        numbers = [int(m.group(1)) for m in (pattern.match(display_name(l)) for l in cmds.ls(type="displayLayer")) if m]
        number = max(numbers, default=0) + 1
        while cmds.objExists(to_maya_name(f"{base}_{number:02d}")):
            number += 1
        return f"{base}_{number:02d}"

    def apply_template(self, data):
        """New layers: copy the applied TEMPLATE LAYER settings onto this layer's data AND its Maya node.
        Settings the user never set are left alone (normal presets)."""
        applied = self.template.apply_to(data) if self.template_enabled else []
        if not applied:
            return

        layer = data.maya_layer_name

        if "visibility" in applied:
            cmds.setAttr(f"{layer}.visibility", data.visibility)
        if "display_type" in applied:
            cmds.setAttr(f"{layer}.displayType", data.display_type)
        if "color_rgb" in applied:
            if data.color_rgb is None:
                cmds.setAttr(f"{layer}.overrideRGBColors", 0)
                cmds.setAttr(f"{layer}.color", 0)
            else:
                r, g, b = data.color_rgb
                cmds.setAttr(f"{layer}.overrideRGBColors", 1)
                cmds.setAttr(f"{layer}.overrideColorRGB", r, g, b)

        # Keep the session cache in step so these survive closing/reopening the tool unsaved
        if "export_path" in applied:
            self.update_session_cache(data.uuid, data.export_path)
        if "rgbm_export_path" in applied:
            self.update_session_cache_rgbm_path(data.uuid, data.rgbm_export_path)
        if "baking_export_path" in applied:
            self.update_session_cache_baking_path(data.uuid, data.baking_export_path)
        if "rgbm_on_export" in applied:
            self.update_session_cache_rgbm_on_export(data.uuid, data.rgbm_on_export)
        for name in ("baked", "res_mode"):
            if name in applied:
                self.update_session_cache_setting(data.uuid, name, getattr(data, name))

        if {"visibility", "display_type", "color_rgb"} & set(applied):
            from maya import mel
            mel.eval("updateLayerEditor();")

    def apply_overrides(self, field_names):
        """Existing layers: push the applied TEMPLATE LAYER values for these settings onto ALL layers."""
        from maya import mel

        cmds.undoInfo(openChunk=True, chunkName="VFSTemplateOverride")
        try:
            for entry in self.layers:
                for name in field_names:
                    if name == "layer_name":
                        continue
                    entry["widget"].apply_template_value(name, self.template.applied[name])

            if "layer_name" in field_names:
                self._rename_all_layers(self.template.applied["layer_name"])

            mel.eval("updateLayerEditor();")
        finally:
            cmds.undoInfo(closeChunk=True)

    def _rename_all_layers(self, base):
        """Rename every layer to Name_01, Name_02, ... (the oldest/bottom layer gets 01, like new layers do).
        The Maya names get the _LYR suffix: Name_01_LYR, Name_02_LYR, ..."""
        base = self._safe_node_name(base)
        if not base:
            return

        ordered = [e for e in reversed(self.layers) if cmds.objExists(e["data"].maya_layer_name)]

        with self.busy():
            # Two passes through temporary names so a layer can't collide with another layer's old name
            for i, entry in enumerate(ordered):
                group = lg.get_group(entry["data"].maya_layer_name) if self.auto_groups else None
                if group:
                    cmds.rename(group, f"__vfs_rename_grp_{i}__")
                entry["data"].maya_layer_name = cmds.rename(entry["data"].maya_layer_name, f"__vfs_rename_{i}__")

            width = max(2, len(str(len(ordered))))
            for i, entry in enumerate(ordered, 1):
                new_name = cmds.rename(entry["data"].maya_layer_name, unique_maya_name(f"{base}_{i:0{width}d}"))
                entry["data"].maya_layer_name = new_name
                group = lg.get_group(new_name) if self.auto_groups else None
                if group:
                    cmds.rename(group, group_name_for(new_name))        # Name_01_LYR -> Name_01_LYR_GRP
                entry["widget"].name_edit.setText(display_name(new_name))
                entry["widget"].name_edit.setCursorPosition(0)

    # Saved straight away on Apply (not only before a scene save), so it survives closing/reopening the tool.
    # fileInfo lives in the scene, so a new scene starts with a blank TEMPLATE LAYER.
    def save_template(self):
        cmds.fileInfo(self.TEMPLATE_FILE_INFO_KEY, json.dumps(self.template.to_dict()))

    def load_template(self):
        raw = cmds.fileInfo(self.TEMPLATE_FILE_INFO_KEY, q=True)
        loaded = {}
        if raw:
            try:
                loaded = json.loads(raw[0].replace('\\"', '"'))
            except Exception as e:
                print(f"Failed to parse TEMPLATE LAYER fileInfo: {e}")
        self.template.load_dict(loaded)

    # ------------ REMOVE LAYER METHODS ------------

    def remove_selected(self):
        # If no layers are selected, return
        if not self.selected_entries:
            return
        # Remove every selected layer (a copy of the list, since remove_layer edits the selection)
        # One undo chunk: a single Ctrl+Z brings all of them back
        cmds.undoInfo(openChunk=True, chunkName="VFSDeleteLayers")
        try:
            for entry in list(self.selected_entries):
                self.remove_layer(entry["widget"])
        finally:
            cmds.undoInfo(closeChunk=True)
        mel.eval("updateLayerEditor();")      # Refresh Maya's own layer editor

    def remove_layer(self, widget, keep_group=False):
        """
            There are 4 steps to layer removal:
            1. Removing all callbacks associated with the layer
            2. Removing the Maya layer (a normal, undoable Maya delete: the native layer editor updates too).
               Its group stays as a plain Name_GRP group with everything in it,
               unless keep_group is set (the group is gone already, or becomes a plain organizational group)
            3. Removing the PySide/VFS layer widget
            4. Removing the layer info from the Layer Manager
            The layer's settings are kept in the session cache / graveyard on purpose: if the deletion is undone
            (Ctrl+Z), the layer comes back with its export paths and settings (see resync()).
        """
        # Iterate through layers until the widget info matches the selected widget, if none match, make entry = None
        # Using next() to get the first result that matches and then stop iterating
        entry = next(
            (x for x in self.layers if x["widget"] == widget),
            None
        )

        if not entry:
            return

        # Get UUID and name from the entry's data
        uuid = entry["data"].uuid
        layer_name = entry["data"].maya_layer_name

        # Keep ALL of the layer's settings in case the deletion is undone
        self._graveyard[uuid] = entry["data"].to_dict()

        group = None if keep_group or not self.auto_groups else lg.get_group(layer_name)

        # Remove node callbacks
        self._remove_node_callback(uuid)

        # Delete the Maya layer
        with self.busy():
            if group and cmds.objExists(group):
                # The group stays, with everything in it, as a plain organizational group: Name_LYR_GRP -> Name_GRP
                cmds.rename(group, unique_plain_group_name(display_name(layer_name)))
            if cmds.objExists(layer_name):
                cmds.delete(layer_name)

        # Unparent widget from UI and schedule deletion
        widget.setParent(None)
        widget.deleteLater()

        # Remove it from Layer Manager list (and the selection)
        self.layers.remove(entry)
        if entry in self.selected_entries:
            self.selected_entries.remove(entry)
            self._notify_selection_changed()
        if self.anchor_entry is entry:
            self.anchor_entry = None

    # ------------ SELECT LAYER METHOD ------------

    def on_layer_selected(self, widget):
        """A layer was clicked. Works like a file browser:
            click            -> only this layer
            Ctrl+click       -> add/remove this layer
            Shift+click      -> every layer from the last clicked one to this one
            Ctrl+Shift+click -> add that range to the current selection
        """
        entry = next((x for x in self.layers if x["widget"] == widget), None)
        if entry is None:
            return

        modifiers = QGuiApplication.keyboardModifiers()
        ctrl = bool(modifiers & Qt.ControlModifier)
        shift = bool(modifiers & Qt.ShiftModifier)

        if shift and self.anchor_entry in self.layers:
            start = self.layers.index(self.anchor_entry)
            end = self.layers.index(entry)
            low, high = min(start, end), max(start, end)
            selection = self.layers[low:high + 1]
            if ctrl:
                selection = list(self.selected_entries) + [e for e in selection if e not in self.selected_entries]
            # The anchor stays put, so the range can be adjusted with further Shift+clicks
        elif ctrl:
            selection = list(self.selected_entries)
            if entry in selection:
                selection.remove(entry)
            else:
                selection.append(entry)
            self.anchor_entry = entry
        else:
            selection = [entry]
            self.anchor_entry = entry

        self._set_selection(selection)

    def clear_selection(self):
        self._set_selection([])
        self.anchor_entry = None

    def _set_selection(self, entries):
        chosen = [e for e in self.layers if e in entries]   # Keep list order (top to bottom)
        for entry in self.layers:
            entry["widget"].set_selected(entry in chosen)
        self.selected_entries = chosen
        self._notify_selection_changed()

    def _notify_selection_changed(self):
        if self.on_selection_changed:
            self.on_selection_changed()

    # ------------ REORDER LAYERS METHODS ------------

    def move_selected_up(self):
        self._move_selected("up")

    def move_selected_down(self):
        self._move_selected("down")

    def _move_selected(self, direction):
        """Move all selected layers one step, keeping them in the same order relative to each other.
        A selected layer that is blocked (at the edge, or behind another blocked one) stays where it is."""
        if not self.selected_entries:
            return

        selected_ids = {id(e) for e in self.selected_entries}
        indices = [i for i, e in enumerate(self.layers) if id(e) in selected_ids]
        if direction == "down":
            indices.reverse()       # Start from the bottom so layers don't step on each other

        step = -1 if direction == "up" else 1
        for index in indices:
            neighbour = index + step
            if neighbour < 0 or neighbour >= len(self.layers):
                continue
            if id(self.layers[neighbour]) in selected_ids:
                continue
            self.move_layer(self.layers[index]["widget"], direction)

    def move_layer(self, widget, direction):
        index = next(
            (i for i, x in enumerate(self.layers) if x["widget"] == widget),
            None
        )

        if index is None:
            return
        if direction == "up" and index == 0:
            return
        if direction == "down" and index == len(self.layers) - 1:
            return

        new_index = index - 1 if direction == "up" else index + 1

        # Swap displayOrder values in Maya between the two affected layers
        layer_a = self.layers[index]["data"].maya_layer_name
        layer_b = self.layers[new_index]["data"].maya_layer_name

        order_a = cmds.getAttr(f"{layer_a}.displayOrder")
        order_b = cmds.getAttr(f"{layer_b}.displayOrder")

        # Find the truly adjacent layer in Maya's order if not contiguous
        if abs(order_a - order_b) != 1:
            offset = 1 if direction == "up" else -1
            target_order = order_a + offset
            for entry in self.layers:
                name = entry["data"].maya_layer_name
                if cmds.getAttr(f"{name}.displayOrder") == target_order:
                    layer_b = name
                    order_b = target_order
                    break

        with self.busy():       # The tool's own reorder: the displayOrder callback must not react to it
            cmds.setAttr(f"{layer_a}.displayOrder", order_b)
            cmds.setAttr(f"{layer_b}.displayOrder", order_a)

        # Reorder in self.layers to match
        self.layers.insert(new_index, self.layers.pop(index))

        # Refresh Maya's layer editor
        from maya import mel
        mel.eval("updateLayerEditor();")

    # ------------ MAYA LAYER CALLBACKS (scene-wide) ------------
    # Keep the tool in step with the native Maya layer system: layers created / deleted / restored (undo, redo),
    # renamed and reordered anywhere in Maya. Every one of these only QUEUES a re-sync (see _request_sync).

    def install_callbacks(self):
        """Register the scene-wide callbacks. Pair every call with remove_callbacks()."""
        self.remove_callbacks()
        self._dead = False
        self._global_callbacks = [
            om.MDGMessage.addNodeAddedCallback(self._on_layer_node_added, "displayLayer"),      # Also fires when a delete is undone
            om.MDGMessage.addNodeRemovedCallback(self._on_layer_node_removed, "displayLayer"),  # Also fires when a creation is undone
            om.MDagMessage.addParentAddedCallback(self._on_parent_added),                       # Anything parented / unparented: layer groups decide membership
            om.MDagMessage.addAllDagChangesCallback(self._on_dag_change),                       # Same, from the other angle (outliner drag & drop reports as a child added)
            om.MEventMessage.addEventCallback("Undo", self._on_undo_redo),
            om.MEventMessage.addEventCallback("Redo", self._on_undo_redo),
        ]

        # Second, independent way to notice hierarchy changes (outliner drag & drop, scripts, anything): a light watcher
        # that compares what is under each layer group. It slows itself down in big scenes.
        self._snapshots = {}
        if self._poll_timer is None:
            self._poll_timer = QTimer()
            self._poll_timer.setSingleShot(True)
            self._poll_timer.timeout.connect(self._poll_groups)
        self._poll_timer.start(1000)

    def remove_callbacks(self):
        """Remove EVERY callback this manager registered: the scene-wide ones and each layer's own."""
        self._dead = True
        if self._poll_timer is not None:
            self._poll_timer.stop()
        for callback_id in self._global_callbacks:
            try:
                om.MMessage.removeCallback(callback_id)
            except RuntimeError:
                pass    # Already removed
        self._global_callbacks = []
        for uuid in list(self._attr_callbacks):
            self._remove_node_callback(uuid)

    def _on_layer_node_added(self, *args):
        self._request_sync()

    def _on_layer_node_removed(self, *args):
        # The node is already going away: never touch it here, just queue the re-sync
        self._request_sync()

    def _poll_groups(self):
        """The watcher. Never raises: a hiccup here must not bother the user's Maya."""
        if self._dead:
            return
        started = time.perf_counter()
        try:
            self._poll_group_changes()
        except Exception as e:      # noqa: BLE001
            self._log(f"watcher error: {e}")
        elapsed = time.perf_counter() - started
        # Look again soon, but spend at most ~5% of the time on it (heavy scenes are checked less often)
        self._poll_timer.start(int(max(400, min(5000, elapsed * 1000 * 20))))

    def _poll_group_changes(self):
        if not self.auto_groups or self._busy or self._hier_pending:
            return
        if self._file_io_active():
            return

        group_map = self._group_map()
        snapshots = {group: frozenset(lg.descendants(group)) for group in group_map}
        previous, self._snapshots = self._snapshots, snapshots
        if set(previous) != set(snapshots):         # A group appeared / disappeared (undo, redo...): re-link it
            self._repair_group_links()

        # Right after an undo / redo the scene is shown as it is (see _run_hierarchy): just take the new picture
        if time.monotonic() - self._last_undo_time < 2.0:
            return

        changed = False
        for group, layer in group_map.items():
            before = previous.get(group)
            if before is None or before == snapshots[group]:
                continue
            changed = True
            self._log(f"watcher: contents of {group} changed")
            self._pending_paths.add(group)
            self._pending_paths.update(snapshots[group] - before)       # What came in
            self._pending_paths.update(cmds.editDisplayLayerMembers(layer, q=True, fullNames=True) or [])     # What may have left
        if changed:
            self._request_hierarchy_sync()

    def _on_dag_change(self, msg_type, child, parent, client_data=None):
        try:
            if msg_type in (om.MDagMessage.kParentAdded, om.MDagMessage.kChildAdded):
                self._on_parent_added(child, parent)
        except Exception as e:      # noqa: BLE001
            self._log(f"dag change ignored: {e}")

    def _on_parent_added(self, child, parent, client_data=None):
        if self._busy or self._dead:
            return
        if self._file_io_active():      # Opening / importing: thousands of events, nothing to do
            return
        try:
            # Maya hands DAG callbacks the child as an MDagPath (not an MObject): keep the node itself, the path changes
            node = child.node() if hasattr(child, "node") else child
            handle = om.MObjectHandle(node)
            self._pending_nodes[handle.hashCode()] = handle
        except Exception as e:      # noqa: BLE001  A callback must never print errors into the user's Maya
            self._log(f"parent event ignored ({type(child).__name__}): {e}")
            return
        self._log("parent event")
        self._request_hierarchy_sync()

    @staticmethod
    def _any_true(checks):
        """True when any of the (module, class name, function name) checks says so. Missing ones are skipped: which of
        these exist depends on the Maya version."""
        for module, class_name, function_name in checks:
            owner = getattr(module, class_name, None) if module else None
            check = getattr(owner, function_name, None)
            try:
                if check and check():
                    return True
            except RuntimeError:
                pass
        return False

    def _file_io_active(self):
        """A scene is being opened, imported, referenced or created: nodes appear / disappear without the user doing it."""
        return self._any_true([(om1, "MFileIO", "isReadingFile"), (om1, "MFileIO", "isNewingFile"),
                               (om, "MFileIO", "isReadingFile"), (om, "MFileIO", "isNewingFile")])

    def _scene_changing(self):
        """Also true while Maya undoes / redoes: nodes disappear there without the user deleting them."""
        return self._file_io_active() or self._any_true([
            (om, "MGlobal", "isUndoing"), (om, "MGlobal", "isRedoing"),
            (om1, "MGlobal", "isUndoing"), (om1, "MGlobal", "isRedoing")])

    def _on_group_about_to_delete(self, layer_uuid, modifier=None):
        """A layer group is being deleted (outliner, script...). Its children go with it, so its layer goes too: the layer's
        deletion is added to Maya's OWN deletion (the modifier), so one Ctrl+Z brings back the group, the layer and the membership."""
        if not self.auto_groups or self._busy or self._dead or self._scene_changing():
            return
        entry = next((e for e in self.layers if e["data"].uuid == layer_uuid), None)
        if entry is None:
            return
        layer = entry["data"].maya_layer_name
        group_uuid = lg.get_group_uuid(layer)
        if group_uuid:
            self._groups_dying.add(group_uuid)
        if modifier is not None and cmds.objExists(layer):
            try:
                sel = om.MSelectionList()
                sel.add(layer)
                modifier.deleteNode(sel.getDependNode(0))
                self._log(f"group of {layer} deleted: layer deleted in the same step")
            except RuntimeError as e:
                self._log(f"could not add the layer deletion to the group deletion: {e}")
        # Fallback (the layer is still there, e.g. the modifier was refused): the hierarchy sync deletes it, as its own step
        self._group_deleted.add(layer_uuid)
        self._request_hierarchy_sync()

    def _on_layer_about_to_delete(self, layer_uuid, modifier=None):
        """A layer is being deleted by someone else (Maya's layer editor, a script): its group stops being a layer group.
        It becomes Name_GRP in the same undo step, so Ctrl+Z restores both."""
        if not self.auto_groups or self._busy or self._dead or self._scene_changing() or modifier is None:
            return
        entry = next((e for e in self.layers if e["data"].uuid == layer_uuid), None)
        if entry is None:
            return
        layer = entry["data"].maya_layer_name
        group = lg.get_group(layer)
        if not group or lg.get_group_uuid(layer) in self._groups_dying:      # No group, or it is going away with the layer
            return
        try:
            sel = om.MSelectionList()
            sel.add(group)
            modifier.renameNode(sel.getDependNode(0), unique_plain_group_name(display_name(layer)))
            self._log(f"layer {layer} deleted: its group renamed in the same step")
        except RuntimeError as e:
            self._log(f"could not rename the group of {layer}: {e}")

    def _on_undo_redo(self, *args):
        # Only remembered, the layer callbacks above already queued whatever needs syncing.
        # Used so that an undo is never "corrected" by the suffix check (that would fight the user's Ctrl+Z)
        self._undo_serial += 1
        self._last_undo_time = time.monotonic()

    def _request_sync(self):
        """Queue ONE re-sync for when Maya is idle. Doing it inside the callback is unsafe (the scene is mid-change)
        and several events (a delete also renumbers displayOrder) collapse into a single re-sync this way."""
        if self._busy or self._dead or self._sync_pending:
            return
        self._sync_pending = True
        self._sync_serial = self._undo_serial
        maya_utils.executeDeferred(self._run_sync)

    def _run_sync(self):
        self._sync_pending = False
        if self._dead:
            return
        # A change that came from undo / redo is shown as it is: renaming it back to the suffixed name would
        # create a new undo step and make Ctrl+Z impossible to continue
        from_undo = (self._undo_serial != self._sync_serial) or (time.monotonic() - self._last_undo_time < 0.5)
        try:
            added, removed = self.resync(enforce_suffix=not from_undo)
            self._repair_group_links()
            if self.on_layers_changed:
                self.on_layers_changed(added, removed)
        except RuntimeError:
            pass    # Widgets already deleted during tool shutdown / scene switch, safe to ignore

    # ------------ LAYER GROUPS (hierarchy = membership) ------------
    # Name_LYR owns Name_LYR_GRP at the world root. Parent something under the group and it (and everything below it)
    # is in the layer; unparent it and it goes back to the defaultLayer. Layers are only ever made by the tool, never
    # from the hierarchy. A LYR_GRP parented under another LYR_GRP is merged into that layer (see _merge_group).

    def _request_hierarchy_sync(self):
        """Queue ONE hierarchy sync for when Maya is idle (many parent events collapse into a single pass)."""
        if self._busy or self._dead or self._hier_pending:
            return
        self._hier_pending = True
        self._hier_serial = self._undo_serial
        maya_utils.executeDeferred(self._run_hierarchy)

    def _run_hierarchy(self):
        self._hier_pending = False
        if self._dead or not self.auto_groups:
            return
        # Same rule as _run_sync: a change that came from undo / redo is shown as it is (the layer membership is part of
        # the undo queue already, "correcting" it would fight the user's Ctrl+Z)
        from_undo = (self._undo_serial != self._hier_serial) or (time.monotonic() - self._last_undo_time < 0.5)
        handles = list(self._pending_nodes.values())
        extra_paths = list(self._pending_paths)
        orphans = list(self._group_deleted)
        self._pending_nodes.clear()
        self._pending_paths.clear()
        self._group_deleted.clear()
        self._log(f"hierarchy sync: {len(handles)} node event(s), {len(extra_paths)} watcher path(s), undo={from_undo}")
        self._groups_dying.clear()
        try:
            self._repair_group_links()
        except RuntimeError:
            pass

        try:
            if not from_undo and any(lg.get_group_uuid(e["data"].maya_layer_name) for e in self.layers):
                removed = self._delete_orphaned_layers(orphans)
                removed += self._merge_nested_groups()
                self._apply_hierarchy_membership(handles, extra_paths)
                self._sync_group_names()
                if removed and self.on_layers_changed:
                    self.on_layers_changed([], removed)
            self._update_group_parents()
        except RuntimeError:
            pass    # Widgets already deleted during tool shutdown / scene switch, safe to ignore

    def _repair_group_links(self):
        """Make sure every layer that has a group is listening to it. After an undo / redo the layer and its group can come
        back at different moments; this re-attaches whatever is missing (it only registers callbacks: nothing to undo)."""
        for entry in self.layers:
            layer = entry["data"].maya_layer_name
            if not cmds.objExists(layer):
                continue
            expected = 5 if self.auto_groups and lg.get_group(layer) else 3
            if len(self._attr_callbacks.get(entry["data"].uuid, ())) != expected:
                self._remove_node_callback(entry["data"].uuid)
                self._attach_node_callback(entry)
                self._log(f"re-linked {layer}")

    def _group_map(self):
        """{full path of the group: layer name} for every layer whose group exists."""
        result = {}
        for entry in self.layers:
            layer = entry["data"].maya_layer_name
            if cmds.objExists(layer):
                group = lg.get_group(layer)
                if group:
                    result[group] = layer
        return result

    def _update_group_parents(self):
        """Remember where each group sits, so a nested group that is cancelled can go back."""
        parents = {}
        for group in self._group_map():
            parent = lg.parent_of(group)
            parents[cmds.ls(group, uuid=True)[0]] = cmds.ls(parent, uuid=True)[0] if parent else None
        self._group_parents = parents

    def _apply_hierarchy_membership(self, handles, extra_paths=()):
        paths = list(extra_paths)
        for handle in handles:
            if handle.isValid() and handle.isAlive():
                try:
                    paths.append(om.MDagPath.getAPathTo(handle.object()).fullPathName())
                except RuntimeError:
                    pass
        self._apply_membership_for_paths(paths)

    def reconcile_membership(self):
        """Full pass: every layer with a group gets exactly what is under its group (the Resync button). Slower than the
        automatic pass, which only looks at what was just parented."""
        group_map = self._group_map()
        if not self.auto_groups or not group_map:
            return
        paths = list(group_map)
        for layer in set(group_map.values()):
            paths += cmds.editDisplayLayerMembers(layer, q=True, fullNames=True) or []      # Members that left the group
        self._apply_membership_for_paths(paths)

    def _apply_membership_for_paths(self, paths):
        """Put the nodes (and everything below them) in the layer of the group they are under, or back in the
        defaultLayer when they are not under a layer group. Layers without a group are never touched."""
        if not paths:
            return

        group_map = self._group_map()
        linked = {e["data"].maya_layer_name for e in self.layers if lg.get_group_uuid(e["data"].maya_layer_name)}
        if not group_map and not linked:
            return

        nodes, seen = [], set()
        for path in paths:
            if not cmds.objExists(path):
                continue
            for node in [path] + lg.descendants(path):
                if node not in seen:
                    seen.add(node)
                    nodes.append(node)

        targets = {}    # layer name -> nodes that have to go there
        for node in nodes:
            # A layer group is a member of its own layer (and never leaves it); everything else follows its nearest group
            owner = node if node in group_map else next((a for a in lg.ancestors(node) if a in group_map), None)
            current = lg.current_layer(node)
            if owner:
                wanted = group_map[owner]
                if current != wanted:
                    targets.setdefault(wanted, []).append(node)
            elif current in linked:
                targets.setdefault("defaultLayer", []).append(node)

        if not targets:
            return
        cmds.undoInfo(openChunk=True, chunkName="VFSLayerMembership")
        try:
            with self.busy():
                for layer, layer_nodes in targets.items():
                    try:
                        cmds.editDisplayLayerMembers(layer, *layer_nodes, noRecurse=True)
                    except RuntimeError:
                        for node in layer_nodes:        # One bad node (referenced, locked...) must not block the rest
                            try:
                                cmds.editDisplayLayerMembers(layer, node, noRecurse=True)
                            except RuntimeError:
                                pass
        finally:
            cmds.undoInfo(closeChunk=True)

    def _delete_orphaned_layers(self, layer_uuids):
        """A layer group was deleted in the outliner (its children went with it): its layer goes too."""
        removed = []
        for layer_uuid in layer_uuids:
            entry = next((e for e in self.layers if e["data"].uuid == layer_uuid), None)
            if entry is None:
                continue
            layer = entry["data"].maya_layer_name
            if not cmds.objExists(layer) or lg.get_group(layer):
                continue    # The group is back (or was never gone)
            cmds.undoInfo(openChunk=True, chunkName="VFSDeleteLayerWithGroup")
            try:
                self.remove_layer(entry["widget"], keep_group=True)
            finally:
                cmds.undoInfo(closeChunk=True)
            removed.append(layer)
        return removed

    def _merge_nested_groups(self):
        """A layer group parented under another layer group: ask, then merge it into the outer layer (or put it back)."""
        removed = []
        for _ in range(50):     # Safety net
            group_map = self._group_map()
            nested = []
            for group, layer in group_map.items():
                owner = next((a for a in lg.ancestors(group) if a in group_map), None)
                if owner:
                    nested.append((group.count("|"), group, layer, group_map[owner]))
            if not nested:
                break
            _, group, layer, outer_layer = min(nested)      # Outermost first
            if self._confirm_merge(layer, outer_layer):
                removed.append(self._merge_group(group, layer, outer_layer))
            else:
                if not self._restore_group_parent(group):
                    break
        return removed

    @staticmethod
    def _confirm_merge(layer, outer_layer):
        inner, outer = display_name(layer), display_name(outer_layer)
        answer = QMessageBox.question(
            QApplication.activeWindow(), "Merge Layer Group",
            f"'{inner}' was parented under the '{outer}' layer group.\n\n"
            f"All of its contents will be moved to the '{outer}' layer, and the '{inner}' layer will be deleted. "
            f"'{inner}' becomes a regular group that is only there to organize the hierarchy.\n\nContinue?",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        return answer == QMessageBox.Yes

    def _merge_group(self, group, layer, outer_layer):
        """Everything under `group` (and the group) joins the outer layer, the inner layer is deleted, the group is renamed
        Name_GRP. One undo step. Returns the deleted layer's name."""
        entry = next(e for e in self.layers if e["data"].maya_layer_name == layer)
        display = display_name(layer)
        group_uuid = cmds.ls(group, uuid=True)[0]
        contents = [group] + lg.descendants(group)

        cmds.undoInfo(openChunk=True, chunkName="VFSMergeLayerGroup")
        try:
            with self.busy():
                cmds.editDisplayLayerMembers(outer_layer, *contents, noRecurse=True)
            self.remove_layer(entry["widget"], keep_group=True)
            with self.busy():
                cmds.rename(cmds.ls(group_uuid, long=True)[0], unique_plain_group_name(display))
        finally:
            cmds.undoInfo(closeChunk=True)
        return layer

    def _restore_group_parent(self, group):
        """The user cancelled the merge: put the group back where it was before it was parented."""
        group_uuid = cmds.ls(group, uuid=True)[0]
        previous = self._group_parents.get(group_uuid)
        previous = (cmds.ls(previous, long=True) or [None])[0] if previous else None
        cmds.undoInfo(openChunk=True, chunkName="VFSCancelLayerGroupMove")
        try:
            with self.busy():
                try:
                    if previous:
                        cmds.parent(group, previous)
                    else:
                        cmds.parent(group, world=True)
                except RuntimeError:
                    om.MGlobal.displayWarning("Could not put the layer group back where it was.")
                    return False
        finally:
            cmds.undoInfo(closeChunk=True)
        return True

    def _sync_group_names(self):
        """Every group is named after its layer: Name_LYR -> Name_LYR_GRP. A group renamed by hand gets its name back."""
        if not self.auto_groups:
            return
        todo = []
        for entry in self.layers:
            layer = entry["data"].maya_layer_name
            if not cmds.objExists(layer):
                continue
            group = lg.get_group(layer)
            if not group:
                continue
            wanted = group_name_for(layer)
            if re.fullmatch(re.escape(wanted) + r"\d*", group.split("|")[-1]):     # Maya's own numbering is accepted
                continue
            todo.append((cmds.ls(group, uuid=True)[0], wanted))
        if not todo:
            return
        cmds.undoInfo(openChunk=True, chunkName="VFSGroupNames")
        try:
            with self.busy():
                # Two passes through temporary names so a group can't collide with another group's old name
                for i, (group_uuid, _) in enumerate(todo):
                    try:
                        cmds.rename(cmds.ls(group_uuid, long=True)[0], f"__vfs_group_{i}__")
                    except RuntimeError:
                        pass    # Referenced / locked
                for group_uuid, wanted in todo:
                    try:
                        cmds.rename(cmds.ls(group_uuid, long=True)[0], wanted)
                    except RuntimeError:
                        pass
        finally:
            cmds.undoInfo(closeChunk=True)

    # ---- Context menu actions (each returns an error message to show, or None) ----

    def add_selection_to_layer(self, widget):
        """Parent the selection under the layer's group: it and everything below it joins the layer."""
        layer = widget.data.maya_layer_name
        group = lg.get_group(layer)
        if not self.auto_groups:       # Native "Add Selected Objects"
            nodes = cmds.ls(selection=True, long=True, type="dagNode")
            if not nodes:
                return "Nothing is currently selected."
            cmds.editDisplayLayerMembers(layer, *nodes, noRecurse=True)
            return None
        if not group:       # Older layer without a group: membership only
            nodes = lg.selection_with_descendants()
            if not nodes:
                return "Nothing is currently selected."
            cmds.editDisplayLayerMembers(layer, *nodes, noRecurse=True)
            return None

        if not cmds.ls(selection=True):
            return "Nothing is currently selected."
        roots = lg.selected_roots(outside=group)
        if not roots:
            return "The selected objects are already in this layer."
        cmds.undoInfo(openChunk=True, chunkName="VFSAddToLayer")
        try:
            uuids = cmds.ls(roots, uuid=True)
            cmds.parent(*roots, group)
            if widget.data.baked:
                self.apply_group_structure(layer, True, cmds.ls(uuids, long=True))
        except RuntimeError as e:
            return f"Maya could not parent the selection under the layer group:\n{e}"
        finally:
            cmds.undoInfo(closeChunk=True)
        return None

    def remove_selection_from_layer(self, widget):
        """Unparent the selection from the layer's group (to the world): it and everything below it leaves the layer."""
        layer = widget.data.maya_layer_name
        group = lg.get_group(layer)
        if not self.auto_groups:       # Native "Remove Selected Objects"
            nodes = cmds.ls(selection=True, long=True, type="dagNode")
            if not nodes:
                return "Nothing is currently selected."
            cmds.editDisplayLayerMembers("defaultLayer", *nodes, noRecurse=True)
            return None
        if not group:       # Older layer without a group: membership only
            nodes = lg.selection_with_descendants()
            if not nodes:
                return "Nothing is currently selected."
            cmds.editDisplayLayerMembers("defaultLayer", *nodes, noRecurse=True)
            return None

        if not cmds.ls(selection=True):
            return "Nothing is currently selected."
        roots = lg.selected_roots(within=group)
        boxes = lg.containers(group)       # HIGH_GRP / LOW_GRP stay: selecting one takes out what is in it
        roots = [n for r in roots for n in (cmds.listRelatives(r, children=True, fullPath=True) or [] if r in boxes else [r])]
        if not roots:
            return "None of the selected objects are in this layer."
        cmds.undoInfo(openChunk=True, chunkName="VFSRemoveFromLayer")
        try:
            cmds.parent(*roots, world=True)
        except RuntimeError as e:
            return f"Maya could not unparent the selection:\n{e}"
        finally:
            cmds.undoInfo(closeChunk=True)
        return None

    def empty_layer(self, widget):
        """Unparent everything directly under the layer's group (to the world)."""
        layer = widget.data.maya_layer_name
        group = lg.get_group(layer)
        if not group or not self.auto_groups:       # Membership only
            members = cmds.editDisplayLayerMembers(layer, q=True, fullNames=True) or []
            if members:
                cmds.editDisplayLayerMembers("defaultLayer", *members, noRecurse=True)
            return None
        children = cmds.listRelatives(group, children=True, type="transform", fullPath=True) or []
        boxes = lg.containers(group)
        children = [n for c in children for n in (cmds.listRelatives(c, children=True, fullPath=True) or [] if c in boxes else [c])]
        if children:
            cmds.undoInfo(openChunk=True, chunkName="VFSEmptyLayer")
            try:
                cmds.parent(*children, world=True)
            except RuntimeError as e:
                return f"Maya could not unparent the objects:\n{e}"
            finally:
                cmds.undoInfo(closeChunk=True)
        return None

    def layer_has_group(self, widget):
        return lg.get_group(widget.data.maya_layer_name) is not None

    def create_group_for_layer(self, widget):
        """For layers made before layer groups existed: make the layer's group and parent its objects under it."""
        entry = next((x for x in self.layers if x["widget"] == widget), None)
        layer = widget.data.maya_layer_name
        if not self.auto_groups or entry is None or lg.get_group(layer):
            return None

        members = cmds.editDisplayLayerMembers(layer, q=True, fullNames=True) or []
        transforms = [m for m in members if cmds.objectType(m, isAType="transform")]
        chosen = set(transforms)
        group_map = self._group_map()
        roots = [t for t in transforms if t not in group_map and not any(a in chosen for a in lg.ancestors(t))]

        cmds.undoInfo(openChunk=True, chunkName="VFSCreateLayerGroup")
        try:
            with self.busy():
                lg.create_group(layer)
                self._remove_node_callback(entry["data"].uuid)
                self._attach_node_callback(entry)
                self._update_group_parents()
            if roots:       # Not busy: the hierarchy sync puts everything below them in the layer too
                group = lg.get_group(layer)
                try:
                    cmds.parent(*roots, group)
                except RuntimeError as e:
                    return f"The group was made, but Maya could not parent some objects under it:\n{e}"
            self.apply_group_structure(layer, entry["data"].baked)
        finally:
            cmds.undoInfo(closeChunk=True)
        return None

    # ------------ NODE CALLBACKS (one set per layer) ------------

    def _attach_node_callback(self, entry):
        data = entry["data"]

        try:
            sel = om.MSelectionList()
            sel.add(data.maya_layer_name)
            node = sel.getDependNode(0)

            attr_cb_id = om.MNodeMessage.addAttributeChangedCallback(
                node,
                lambda msg, plug, other, cd: self._on_node_attr_changed(msg, plug, data, entry["widget"])
            )

            name_cb_id = om.MNodeMessage.addNameChangedCallback(
                node,
                lambda node, old_name, cd: self._on_node_renamed(node, old_name, data, entry["widget"])
            )

            layer_uuid = data.uuid
            # Layer deleted (in Maya's own layer editor, ...): its group becomes a plain Name_GRP in the SAME undo step
            layer_delete_cb_id = om.MNodeMessage.addNodeAboutToDeleteCallback(
                node, lambda node, modifier, cd: self._on_layer_about_to_delete(layer_uuid, modifier))

            ids = [attr_cb_id, name_cb_id, layer_delete_cb_id]

            # The layer's group: tell us when it is deleted (the layer goes with it) or renamed (the name is put back)
            group = lg.get_group(data.maya_layer_name) if self.auto_groups else None
            if group:
                group_sel = om.MSelectionList()
                group_sel.add(group)
                group_node = group_sel.getDependNode(0)
                ids.append(om.MNodeMessage.addNodeAboutToDeleteCallback(
                    group_node, lambda node, modifier, cd: self._on_group_about_to_delete(layer_uuid, modifier)))
                ids.append(om.MNodeMessage.addNameChangedCallback(
                    group_node, lambda node, old_name, cd: self._request_hierarchy_sync()))

            self._attr_callbacks[data.uuid] = tuple(ids)
        except Exception as e:
            print(f"Failed to attach callback to {data.maya_layer_name}: {e}")

    def _remove_node_callback(self, uuid):
        if uuid in self._attr_callbacks:
            for callback_id in self._attr_callbacks.pop(uuid):
                try:
                    om.MMessage.removeCallback(callback_id)
                except RuntimeError:
                    pass    # Already gone (the node was deleted)

    def _on_node_attr_changed(self, msg, plug, data, widget):
        if self._busy:
            return
        try:
            attr_name = plug.partialName()

            if attr_name == "v":  # visibility
                maya_vis = cmds.getAttr(f"{data.maya_layer_name}.visibility")
                if data.visibility != maya_vis:
                    data.visibility = maya_vis
                    widget.visibility_button.blockSignals(True)
                    widget.visibility_button.setChecked(not maya_vis)
                    widget.visibility_button.setIcon(QIcon(HIDDEN) if not maya_vis else QIcon(VISIBLE))
                    widget.visibility_button.blockSignals(False)

            elif attr_name == "dt":  # displayType
                data.display_type = cmds.getAttr(f"{data.maya_layer_name}.displayType")
                widget.mode_button.setText(["N", "T", "R"][data.display_type])

            elif attr_name in ("c", "ovrgb", "ovcr", "ovcg", "ovcb"):  # index color, RGB toggle, RGB channels
                data.color_rgb = self._read_layer_color(data.maya_layer_name)
                widget.apply_color_styles()

            elif attr_name in ("do", "displayOrder") and (msg & om.MNodeMessage.kAttributeSet):  # Reordered in Maya's layer editor
                self._request_sync()

        except RuntimeError:
            pass  # Widget already deleted during tool shutdown, safe to ignore

    def _on_node_renamed(self, node, old_name, data, widget):
        if self._busy:
            return
        try:
            new_name = om.MFnDependencyNode(node).name()
            data.maya_layer_name = new_name
            widget.name_edit.setText(display_name(new_name))     # The _LYR suffix is never shown
            widget.name_edit.setCursorPosition(0)

            # Renamed in Maya's own editor without the suffix (or Maya numbered it: Wall_LYR1): queue a fix
            if self._can_rename(new_name) and clean_layer_name(new_name) != new_name:
                self._request_sync()
            else:
                self._request_hierarchy_sync()      # The group follows the layer's name
        except RuntimeError:
            pass  # Widget already deleted during tool shutdown, safe to ignore

    # ------------ LAYER SUFFIX (_LYR) ------------

    def _can_rename(self, name):
        """Referenced, namespaced and locked layers can't (or shouldn't) be renamed, they are left as they are."""
        if ":" in name:
            return False
        try:
            if cmds.referenceQuery(name, isNodeReferenced=True):
                return False
            if cmds.lockNode(name, q=True, lock=True)[0]:
                return False
        except RuntimeError:
            return False
        return True

    def _ensure_suffix(self, name):
        """Rename one layer so it ends in _LYR (Wall -> Wall_LYR, Wall_LYR1 -> Wall1_LYR). Returns its (new) name."""
        if not self._can_rename(name):
            return name
        target = clean_layer_name(name)
        if target == name:
            return name
        try:
            with self.busy():
                return cmds.rename(name, target)
        except RuntimeError:
            return name

    def _fix_suffixes(self, names):
        """_ensure_suffix for a list of layer names, as one undo step. Returns the names in the same order."""
        if not any(self._can_rename(n) and clean_layer_name(n) != n for n in names):
            return list(names)
        cmds.undoInfo(openChunk=True, chunkName="VFSLayerSuffix")
        try:
            return [self._ensure_suffix(n) for n in names]
        finally:
            cmds.undoInfo(closeChunk=True)

    def _read_layer_color(self, layer):
        """The layer's color as an RGB 0-1 tuple, or None when it has no custom color.

        Layers that were never given a color sit on color index 0, Maya's default. That index is
        deliberately NOT converted to an RGB value (the converted value never matched what Maya shows,
        which made the color shift when a scene was reopened), the layer is simply treated as uncolored.
        """
        if cmds.getAttr(f"{layer}.overrideRGBColors"):
            r, g, b = cmds.getAttr(f"{layer}.overrideColorRGB")[0]
            return (r, g, b)
        color_index = cmds.getAttr(f"{layer}.color")
        if color_index == 0:
            return None
        return self._index_to_rgb(color_index)

    def _index_to_rgb(self, index):
        """Convert Maya color index to RGB 0-1 tuple."""
        r, g, b = cmds.colorIndex(index, q=True)
        return (r, g, b)

    # ------------ SESSION CACHE ------------

    def update_session_cache(self, uuid, export_path):
        """Called whenever a layer's export path changes."""
        if uuid not in _session_cache or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid]["export_path"] = export_path

    def update_session_cache_rgbm(self, uuid, rgbm_applied):
        if uuid not in _session_cache or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid]["rgbm_applied"] = rgbm_applied

    def update_session_cache_rgbm_on_export(self, uuid, rgbm_on_export):
        if uuid not in _session_cache or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid]["rgbm_on_export"] = rgbm_on_export

    def update_session_cache_rgbm_path(self, uuid, rgbm_export_path):
        if uuid not in _session_cache  or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid]["rgbm_export_path"] = rgbm_export_path

    def update_session_cache_baking_path(self, uuid, baking_export_path):
        if uuid not in _session_cache or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid]["baking_export_path"] = baking_export_path

    def update_session_cache_setting(self, uuid, name, value):
        """Baked / Tiled settings (baked, res_mode)."""
        if uuid not in _session_cache or isinstance(_session_cache[uuid], str):
            _session_cache[uuid] = {}
        _session_cache[uuid][name] = value

    def _apply_session_cache(self, data):
        """Fill in export_path from session cache if not already set."""
        # Add temporarily to _apply_session_cache at the top
        if data.uuid in _session_cache:
            cached = _session_cache[data.uuid]
            if isinstance(cached, str):
                # Legacy format (plain string was the export path)
                data.export_path = cached
                return
            if "export_path" in cached:
                data.export_path = cached["export_path"]
            if "rgbm_export_path" in cached:
                data.rgbm_export_path = cached["rgbm_export_path"]
            if "baking_export_path" in cached:
                data.baking_export_path = cached["baking_export_path"]
            if "rgbm_applied" in cached:
                data.rgbm_applied = cached["rgbm_applied"]
            if "rgbm_on_export" in cached:
                data.rgbm_on_export = cached["rgbm_on_export"]
            for name in ("baked", "res_mode", "ucx_mode", "bake_test"):
                if name in cached:
                    setattr(data, name, cached[name])
                
    # ------------ SAVE ------------

    def save(self):
        payload = [x["data"].to_dict() for x in self.layers]
        cmds.fileInfo(self.FILE_INFO_KEY, json.dumps(payload))

    # ------------ LOAD ------------

    def _read_saved_layers(self):
        """The layer data saved in the scene's fileInfo, keyed by UUID."""
        saved = {}
        raw = cmds.fileInfo(self.FILE_INFO_KEY, q=True)
        if raw:
            try:
                raw_str = raw[0].replace('\\"', '"')
                payload = json.loads(raw_str)
                saved = {item["uuid"]: item for item in payload}
            except (json.JSONDecodeError, Exception) as e:
                print(f"Failed to parse fileInfo: {e}")
        return saved

    def _make_entry(self, layer_name, uuid, saved_item=None):
        """Build the data + widget for an existing Maya layer and attach its callbacks (not added to self.layers)."""
        if saved_item:
            data = VFSLayerData.from_dict(saved_item)
            data.maya_layer_name = layer_name
        else:
            data = VFSLayerData(uuid=uuid, maya_layer_name=layer_name)

        # Always overwrite Maya-native fields with live values
        self._sync_from_maya(data)

        # Fill in export_path from session cache if not set by fileInfo
        self._apply_session_cache(data)

        widget = LayerWidget(data)
        self.connect_widget(widget)

        entry = {"data": data, "widget": widget}
        self._attach_node_callback(entry)
        return entry

    def load(self):
        # Read fileInfo, keyed by UUID for quick lookup
        saved = self._read_saved_layers()

        # Maya's layer stack is the source of truth
        maya_layers = [l for l in cmds.ls(type="displayLayer") if l != "defaultLayer"]

        # Every layer ends in _LYR: layers from older scenes / created in Maya's own editor are renamed now
        maya_layers = self._fix_suffixes(maya_layers)

        # Sort by displayOrder descending so highest = first in the VFS list
        maya_layers.sort(key=lambda l: cmds.getAttr(f"{l}.displayOrder"), reverse=True)

        widgets = []
        for layer_name in maya_layers:
            uuid = cmds.ls(layer_name, uuid=True)[0]

            entry = self._make_entry(layer_name, uuid, saved.get(uuid))
            self.layers.append(entry)
            widgets.append(entry["widget"])

        self._pending_nodes.clear()
        self._pending_paths.clear()
        self._group_deleted.clear()
        self._snapshots = {}
        self._sync_group_names()
        self._update_group_parents()

        return widgets

    def _saved_for(self, uuid, saved):
        """Saved data for a layer that has no row: first what the tool remembered when the layer was deleted
        (undo brings it back exactly as it was), then what the scene's fileInfo says."""
        return self._graveyard.pop(uuid, None) or saved.get(uuid)

    def resync(self, enforce_suffix=True, reconcile=False):
        """Make the tool match the layers that actually exist in Maya (layers deleted, restored with undo,
        created, renamed or reordered anywhere in Maya). Runs by itself from the Maya callbacks, and from the Resync button:
            1. rows whose Maya layer is gone are removed (the layer's settings are kept in case it comes back)
            2. Maya layers that have no row yet get one
            3. every other row re-reads its name, visibility, mode and color from Maya
            4. rows follow Maya's layer order
        enforce_suffix: also rename layers that don't end in _LYR (never done for changes that came from undo / redo).
        Returns (added layer names, removed layer names)."""
        maya_layers = [l for l in cmds.ls(type="displayLayer") if l != "defaultLayer"]
        if enforce_suffix:
            maya_layers = self._fix_suffixes(maya_layers)
        maya_by_uuid = {cmds.ls(l, uuid=True)[0]: l for l in maya_layers}

        # 1. Layers deleted in Maya
        removed = []
        for entry in list(self.layers):
            if entry["data"].uuid not in maya_by_uuid:
                removed.append(entry["data"].maya_layer_name)
                self._discard_entry(entry)

        # 2. Layers that exist in Maya but not here
        known = {entry["data"].uuid for entry in self.layers}
        saved = self._read_saved_layers()
        added = []
        for uuid, layer_name in maya_by_uuid.items():
            if uuid not in known:
                self.layers.append(self._make_entry(layer_name, uuid, self._saved_for(uuid, saved)))
                added.append(layer_name)

        # 3. Everything else: re-read from Maya, re-attach callbacks (a restored node can leave stale ones)
        for entry in self.layers:
            data = entry["data"]
            if data.maya_layer_name in added:
                continue
            data.maya_layer_name = maya_by_uuid[data.uuid]
            self._sync_from_maya(data)
            entry["widget"].refresh_from_data()
            self._remove_node_callback(data.uuid)
            self._attach_node_callback(entry)

        # 4. Maya's order: highest displayOrder first, like load()
        self.layers.sort(key=lambda e: cmds.getAttr(f"{e['data'].maya_layer_name}.displayOrder"), reverse=True)

        # 5. Groups follow their layer's name (Name_LYR -> Name_LYR_GRP)
        if enforce_suffix:
            self._sync_group_names()
        if reconcile:
            self.reconcile_membership()
        self._update_group_parents()

        return added, removed

    def _discard_entry(self, entry):
        """Drop a row whose Maya layer no longer exists. Unlike remove_layer() this never touches Maya,
        and keeps the layer's settings (so they come back if the deletion is undone)."""
        self._graveyard[entry["data"].uuid] = entry["data"].to_dict()
        self._remove_node_callback(entry["data"].uuid)      # The node is already gone, its callbacks may be too: handled inside

        widget = entry["widget"]
        widget.setParent(None)
        widget.deleteLater()

        self.layers.remove(entry)
        if entry in self.selected_entries:
            self.selected_entries.remove(entry)
            self._notify_selection_changed()
        if self.anchor_entry is entry:
            self.anchor_entry = None

    def _sync_from_maya(self, data: VFSLayerData):
        """Overwrite Maya-native fields with current values from the layer stack."""
        layer = data.maya_layer_name

        data.visibility = cmds.getAttr(f"{layer}.visibility")
        data.display_type = cmds.getAttr(f"{layer}.displayType")

        data.color_rgb = self._read_layer_color(layer)