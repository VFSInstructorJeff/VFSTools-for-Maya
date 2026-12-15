"""FK All Children Mirror: copy the animation of a whole controller hierarchy.

Select the animated controller, then the target controller.
[!] Only works if both hierarchies mirror each other exactly.
"""
import maya.cmds as cmds

from rigging import anim_mirror


def fk_child():
    selected = anim_mirror.source_and_target()
    if not selected:
        return
    for source, target in anim_mirror.hierarchy_pairs(*selected):
        if cmds.copyKey(source):
            cmds.pasteKey(target, option='replace')
