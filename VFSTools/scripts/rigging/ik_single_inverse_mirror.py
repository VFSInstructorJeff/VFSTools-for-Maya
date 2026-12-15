"""IK Single Inverse Mirror: copy one controller's cycle, half a cycle out of phase and flipped to the other side.

Select the source controller, then the target controller.
[!] Only works if the total frame range is an even number.
"""
from rigging import anim_mirror


def ik_single_inv_mirror():
    selected = anim_mirror.source_and_target()
    if selected:
        anim_mirror.copy_inverse_cycle(*selected)
        anim_mirror.flip_ik(selected[1])
