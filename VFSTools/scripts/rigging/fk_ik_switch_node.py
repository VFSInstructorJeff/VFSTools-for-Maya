"""FK/IK switch: blend one result joint between an FK and an IK joint.

Select in this order: switch controller (with a custom attribute), then the joint used when the attribute
is 1, the joint used when it is 0, and the result joint.
"""
import maya.cmds as cmds


def blendFKIKjointsNodeSetup():
    sel = cmds.ls(selection=True)
    if len(sel) != 4:
        cmds.warning("Select 4 objects: switch controller, joint for 1, joint for 0, result joint.")
        return
    switch, joint_on, joint_off, result = sel
    switch_attrs = cmds.listAttr(switch, userDefined=True)
    if not switch_attrs:
        cmds.warning("{} has no custom attribute to use as the switch.".format(switch))
        return

    for attr, label in (('translate', 'Translate'), ('rotate', 'Rotate')):
        name = '{}{}_BlendColors'.format(result.split('|')[-1], label)
        blend = cmds.shadingNode('blendColors', name=name, asUtility=True)
        cmds.connectAttr('{}.{}'.format(switch, switch_attrs[0]), blend + '.blender', force=True)
        cmds.connectAttr('{}.{}'.format(joint_on, attr), blend + '.color1', force=True)
        cmds.connectAttr('{}.{}'.format(joint_off, attr), blend + '.color2', force=True)
        cmds.connectAttr(blend + '.output', '{}.{}'.format(result, attr), force=True)
