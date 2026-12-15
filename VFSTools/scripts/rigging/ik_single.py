"""IK Single Mirror: copy one controller's animation, flipped to the other side.

Select the animated controller, then the target controller.
"""
import maya.cmds as cmds

from rigging import anim_mirror


def ik_single():
    selected = anim_mirror.source_and_target()
    if not selected:
        return
    source, target = selected
    # Only flip what was just pasted, so keys the target already had on the other attributes stay as they are
    for attr, flipped in (('translate', ('translateX',)), ('rotate', ('rotateY', 'rotateZ'))):
        if cmds.copyKey(source, attribute=attr, option='keys'):
            cmds.pasteKey(target)
            for channel in flipped:
                cmds.scaleKey(target, attribute=channel, valueScale=-1)
