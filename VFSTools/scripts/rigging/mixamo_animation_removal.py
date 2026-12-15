import maya.cmds as cmds

def fk_controller_deconstructor():
    
    controllers = cmds.ls("*_ctl", type="transform")
    correction_groups = []
    
    for ctl in controllers:
        
        joint = ctl[:-len("_ctl")]
        anim_grp = joint + "_animOffset"
        correction_grp = joint + "_correctionOffset"
        
        # Leave controllers alone that weren't made by the Mixamo Autorig button
        if not all(cmds.objExists(node) for node in (joint, anim_grp, correction_grp)):
            continue
        
        correction_groups.append(correction_grp)
        
        cmds.lockNode(ctl, lock=False)
        
        
        cmds.setAttr(ctl + '.translate', lock = False)
        cmds.setAttr(ctl + '.rotate', lock = False)
        cmds.setAttr(ctl + '.scale', lock = False)
        cmds.setAttr(ctl + '.visibility', lock = False)
        
        cmds.lockNode(anim_grp, lock=False)
        
        cmds.setAttr(anim_grp + '.translate', lock=False)
        cmds.setAttr(anim_grp + '.rotate', lock=False)
        cmds.setAttr(anim_grp + '.scale', lock=False)
        cmds.setAttr(anim_grp + '.visibility', lock=False)
            
            
        cmds.lockNode(correction_grp, lock=False)
        
        cmds.setAttr(correction_grp + '.translate', lock=False)
        cmds.setAttr(correction_grp + '.rotate', lock=False)
        cmds.setAttr(correction_grp + '.scale', lock=False)
        cmds.setAttr(correction_grp + '.visibility', lock=False)
            
        constraints = cmds.listConnections(joint, type="parentConstraint")
        if constraints:
            cmds.delete(constraints)
        
        keyTransData = cmds.copyKey(correction_grp, at = 'translate', o = 'keys')
        
        if keyTransData:
            pasteKeyData = cmds.pasteKey(joint)
            
        keyRotData = cmds.copyKey(anim_grp, at = 'rotate', o = 'keys')
        
        if keyRotData:
            pasteKeyData = cmds.pasteKey(joint)
        
    
    if not correction_groups:
        cmds.warning("No Mixamo Autorig controllers found.")
        return
    
    # Deleting a group also deletes the ones nested in it
    for correction_grp in correction_groups:
        if cmds.objExists(correction_grp):
            cmds.delete(correction_grp)
    
    cmds.inViewMessage(
        amg="Controllers <hl>removed</hl> and animation restored to joints.",
        pos="topCenter",
        fade=True
    )

