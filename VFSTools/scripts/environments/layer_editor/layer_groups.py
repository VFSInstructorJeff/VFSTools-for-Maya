# ------------ IMPORT LIBRARIES/MODULES ------------
from maya import cmds

from environments.layer_editor.constants import GROUP_UUID_ATTR
from environments.layer_editor.layer_naming import group_name_for

# ------------ LAYER GROUPS ------------
# Every layer made by the tool owns a group at the world root: Door_LYR -> Door_LYR_GRP.
# Everything parented under that group (at any depth) is a member of the layer. The hierarchy is the source of truth.
# The link is a string attribute on the LAYER holding the group's UUID: renaming either node never breaks it,
# and a group that merely follows the naming convention (Doorknob_LYR_GRP made by hand) is NOT a layer group.


def get_group_uuid(layer):
    """The UUID stored on the layer, or None when the layer has no group (older layers)."""
    if not cmds.objExists(layer) or not cmds.attributeQuery(GROUP_UUID_ATTR, node=layer, exists=True):
        return None
    return cmds.getAttr(f"{layer}.{GROUP_UUID_ATTR}") or None


def get_group(layer):
    """Full path of the layer's group, or None when it has none (or it was deleted)."""
    uuid = get_group_uuid(layer)
    if not uuid:
        return None
    found = cmds.ls(uuid, long=True)
    return found[0] if found else None


def create_group(layer):
    """Make the empty group at the world root and link it to the layer. Returns its full path."""
    selection = cmds.ls(selection=True, long=True)     # cmds.group selects the new group: give the selection back
    group = cmds.group(empty=True, world=True, name=group_name_for(layer))
    group = cmds.ls(group, long=True)[0]
    link_group(layer, group)
    cmds.editDisplayLayerMembers(layer, group, noRecurse=True)     # The group is a member of its own layer
    if selection:
        cmds.select(selection, replace=True)
    else:
        cmds.select(clear=True)
    return group


def link_group(layer, group):
    uuid = cmds.ls(group, uuid=True)[0]
    if not cmds.attributeQuery(GROUP_UUID_ATTR, node=layer, exists=True):
        cmds.addAttr(layer, longName=GROUP_UUID_ATTR, dataType="string")
    cmds.setAttr(f"{layer}.{GROUP_UUID_ATTR}", uuid, type="string")


def parent_of(path):
    parent = cmds.listRelatives(path, parent=True, fullPath=True)
    return parent[0] if parent else None


def ancestors(path):
    """Full paths of every ancestor, deepest first: '|A|B|C' -> ['|A|B', '|A']."""
    parts = path.split("|")
    return ["|".join(parts[:i]) for i in range(len(parts) - 1, 1, -1)]


def descendants(path):
    return cmds.listRelatives(path, allDescendents=True, fullPath=True) or []


def current_layer(node):
    """Name of the display layer the node is in, or None for the defaultLayer."""
    layers = cmds.listConnections(f"{node}.drawOverride", source=True, destination=False, type="displayLayer")
    return layers[0] if layers else None


def selected_roots(within=None, outside=None):
    """The selected objects as transforms (a selected shape counts as its transform), without any whose ancestor is
    also selected (those travel with it). Full paths.
    within: only objects inside this group.  outside: leave out this group and everything inside it."""
    nodes = []
    for node in cmds.ls(selection=True, long=True, objectsOnly=True) or []:
        if not cmds.objectType(node, isAType="dagNode"):
            continue
        if cmds.objectType(node, isAType="shape"):
            node = parent_of(node)
            if not node:
                continue
        if node not in nodes:
            nodes.append(node)
    if within:
        nodes = [n for n in nodes if n.startswith(within + "|")]
    if outside:
        nodes = [n for n in nodes if n != outside and not n.startswith(outside + "|")]
    chosen = set(nodes)
    return [n for n in nodes if not any(a in chosen for a in ancestors(n))]


def selection_with_descendants():
    """Selected nodes plus all their descendants (transforms and shapes). Used by layers that have no group."""
    nodes, seen = [], set()
    for node in cmds.ls(selection=True, long=True) or []:
        candidates = [node]
        if cmds.nodeType(node) == "transform":
            candidates += descendants(node)
        for c in candidates:
            if c not in seen:
                seen.add(c)
                nodes.append(c)
    return nodes
