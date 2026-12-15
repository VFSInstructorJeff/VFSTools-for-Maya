"""Combine / separate that keep our naming convention. Shared by the Environments and Level Design tools."""
import maya.cmds as cmds


def _leaf(name):
    """'|group|wall_geo' -> 'wall_geo'"""
    return name.split("|")[-1]


def _selected_meshes():
    """Full paths of the selected transforms that directly hold a mesh, in selection order."""
    return [node for node in cmds.ls(selection=True, long=True, type="transform")
            if cmds.listRelatives(node, shapes=True, noIntermediate=True, type="mesh")]


def _clean(node):
    """Center the pivot, delete history and freeze transformations."""
    cmds.xform(node, centerPivots=True)
    cmds.delete(node, constructionHistory=True)
    cmds.makeIdentity(node, apply=True, translate=True, rotate=True, scale=True, normal=0, preserveNormals=True)


def combined_name(names):
    """['wall_geo', 'floor_geo'] -> 'wall_floor_geo'  |  ['a', 'b'] -> 'a_b'"""
    if "_" not in names[0]:
        return "_".join(names)
    suffix = names[0].rsplit("_", 1)[1]
    return "_".join([name.rsplit("_", 1)[0] for name in names] + [suffix])


def separated_names(name, count):
    """The reverse of combined_name: 'wall_floor_geo', 2 -> ['wall_geo', 'floor_geo'].

    When the name doesn't have enough parts for every piece they are numbered: 'rock', 2 -> ['rock_01', 'rock_02'].
    """
    parts = name.split("_")
    if count == len(parts):
        return parts
    if count < len(parts):
        return ["{}_{}".format(part, parts[-1]) for part in parts[:count]]
    return ["{}_{:02d}".format(name, index + 1) for index in range(count)]


def combine(*args):
    """Combine the selected meshes under the first one's parent. Returns the new transform, or None."""
    meshes = _selected_meshes()
    if len(meshes) < 2:
        cmds.warning("Select two or more polygon objects to combine.")
        return None

    parent = cmds.listRelatives(meshes[0], parent=True, fullPath=True)
    name = combined_name([_leaf(mesh) for mesh in meshes])
    result = cmds.polyUnite(meshes, name=name)[0]
    if parent and cmds.objExists(parent[0]):
        result = cmds.parent(result, parent[0])[0]      # Keeps the world position, also under a moved group
    _clean(result)
    cmds.select(result, replace=True)
    return result


def separate(*args):
    """Split each selected mesh into its shells. Returns the new transforms."""
    meshes = _selected_meshes()
    if not meshes:
        cmds.warning("Select a combined polygon object to separate.")
        return []

    results = []
    for mesh in meshes:
        if cmds.polyEvaluate(mesh, shell=True) < 2:
            cmds.warning("{} is a single piece, there is nothing to separate.".format(_leaf(mesh)))
            continue

        parent = cmds.listRelatives(mesh, parent=True, fullPath=True)
        group_uuid = cmds.ls(mesh, uuid=True)[0]        # polySeparate turns the original transform into a group
        shells = cmds.polySeparate(mesh, constructionHistory=False)
        uuids = cmds.ls(shells, uuid=True, type="transform")

        for uuid in uuids:
            shell = cmds.ls(uuid, long=True)[0]
            if parent:
                cmds.parent(shell, parent[0])
            else:
                cmds.parent(shell, world=True)
            _clean(cmds.ls(uuid, long=True)[0])

        # Remove the leftover group (before renaming, so its name is free), unless it holds something else
        group = cmds.ls(group_uuid, long=True)
        if group and not cmds.listRelatives(group[0], children=True, type="transform"):
            cmds.delete(group[0])

        for uuid, name in zip(uuids, separated_names(_leaf(mesh), len(uuids))):
            cmds.rename(cmds.ls(uuid, long=True)[0], name)
        results.extend(uuids)

    results = [cmds.ls(uuid)[0] for uuid in results]
    if results:
        cmds.select(results, replace=True)
    return results
