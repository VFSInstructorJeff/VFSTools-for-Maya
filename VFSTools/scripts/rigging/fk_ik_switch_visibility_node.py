"""FK/IK switch visibility: show one object when the switch is 1 and the other when it is 0.

Select in this order: switch controller (with a custom attribute), object shown at 1, object shown at 0.
"""
import maya.cmds as cmds


def visNodeSetup():
    sel = cmds.ls(selection=True)
    if len(sel) != 3:
        cmds.warning("Select 3 objects: switch controller, object shown at 1, object shown at 0.")
        return
    switch, shown_on, shown_off = sel
    switch_attrs = cmds.listAttr(switch, userDefined=True)
    if not switch_attrs:
        cmds.warning("{} has no custom attribute to use as the switch.".format(switch))
        return

    switch_plug = '{}.{}'.format(switch, switch_attrs[0])
    reverse = cmds.shadingNode('reverse', name=switch.split('|')[-1] + '_Visibility_Reverse', asUtility=True)
    cmds.connectAttr(switch_plug, shown_on + '.visibility', force=True)
    cmds.connectAttr(switch_plug, reverse + '.inputX', force=True)
    cmds.connectAttr(reverse + '.outputX', shown_off + '.visibility', force=True)
