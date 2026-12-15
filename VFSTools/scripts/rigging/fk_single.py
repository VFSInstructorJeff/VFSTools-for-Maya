"""FK Single Mirror: copy one controller's animation.

Select the animated controller, then the target controller.
"""
import maya.cmds as cmds

from rigging import anim_mirror


def fk_single():
    selected = anim_mirror.source_and_target()
    if not selected:
        return
    source, target = selected
    for attr in ('translate', 'rotate'):
        if cmds.copyKey(source, attribute=attr, option='keys'):
            cmds.pasteKey(target)
