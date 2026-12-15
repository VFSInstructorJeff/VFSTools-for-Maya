"""Shared code behind the FK / IK mirror shelf buttons."""
import maya.cmds as cmds

ATTRS = ("translate", "rotate", "scale")


def source_and_target():
    """(source, target) from the selection, or None (with a warning) if two controllers aren't selected."""
    sel = cmds.ls(selection=True, long=True, type="transform")
    if len(sel) != 2:
        cmds.warning("Select the animated controller, then the target controller.")
        return None
    return sel[0], sel[1]


def hierarchy(root):
    """The controller followed by everything below it (just the controller if it has no children)."""
    children = cmds.listRelatives(root, allDescendents=True, type="transform", fullPath=True) or []
    return [root] + children[::-1]


def hierarchy_pairs(source, target):
    """Match both hierarchies up by order."""
    sources, targets = hierarchy(source), hierarchy(target)
    if len(sources) != len(targets):
        cmds.warning("The two hierarchies don't match ({} vs {} controllers), check the result.".format(
            len(sources), len(targets)))
    return list(zip(sources, targets))


def key_range(nodes):
    """(first, last) keyed frame, or None if nothing is keyed."""
    times = cmds.keyframe(nodes, query=True, timeChange=True)
    return (min(times), max(times)) if times else None


def copy_inverse_cycle(source, target):
    """Copy a cycle to the target half a cycle out of phase, with a copy before and after to keep it looping."""
    frames = key_range(source)
    if not frames:
        print("{} has no keys".format(source))
        return
    length = frames[1] - frames[0]
    half = length / 2

    for attr in ATTRS:
        if cmds.copyKey(source, attribute=attr, option="keys"):
            cmds.pasteKey(target, attribute=attr, option="replaceCompletely", timeOffset=half)
            cmds.pasteKey(target, attribute=attr, option="merge", timeOffset=half - length)
            cmds.pasteKey(target, attribute=attr, option="merge", timeOffset=half + length)


def flip_ik(target):
    """Flip an IK controller's animation to the other side of the body."""
    for attr in ("translateX", "rotateY", "rotateZ"):
        cmds.scaleKey(target, attribute=attr, valueScale=-1)
