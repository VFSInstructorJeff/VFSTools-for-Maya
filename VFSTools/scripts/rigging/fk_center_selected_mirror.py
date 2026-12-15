"""FK Center Selected Mirror: finish a cycle on center controllers (like a spine) with only its first half animated.

Select the controllers. The first half is repeated after the last key, mirrored.
"""
import maya.cmds as cmds

from rigging import anim_mirror


def center_sel_mirror():
    controllers = cmds.ls(selection=True, long=True, type='transform')
    if not controllers:
        cmds.warning("Select one or more center controllers.")
        return
    frames = anim_mirror.key_range(controllers)     # Shared range, so all of them stay in sync
    if not frames:
        cmds.warning("The selected controllers have no keys.")
        return
    first, last = frames

    for controller in controllers:
        for attr in anim_mirror.ATTRS:
            if cmds.copyKey(controller, attribute=attr, option='keys'):
                cmds.pasteKey(controller, attribute=attr, option='merge', timeOffset=last - first)
        for attr in ('translateZ', 'rotateX', 'rotateY'):
            cmds.scaleKey(controller, time=(last, None), attribute=attr, valueScale=-1)
