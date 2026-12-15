"""IK All Children Inverse Mirror: copy a hierarchy's cycle, half a cycle out of phase.

Select the source controller, then the target controller. Only the selected controller is flipped to
the other side; its children follow it.
[!] Only works if the total frame range is an even number.
"""
from rigging import anim_mirror


def ik_child_inv_mirror():
    selected = anim_mirror.source_and_target()
    if not selected:
        return
    for source, target in anim_mirror.hierarchy_pairs(*selected):
        anim_mirror.copy_inverse_cycle(source, target)
    anim_mirror.flip_ik(selected[1])
