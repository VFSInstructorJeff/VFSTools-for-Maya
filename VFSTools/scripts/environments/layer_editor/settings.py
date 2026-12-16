# ------------ IMPORT LIBRARIES/MODULES ------------
from maya import cmds

# ------------ TOOL CONFIGURATION ------------
# The user's choices from the Configuration window. Saved as Maya preferences (optionVar), so they apply to every
# scene and survive a Maya restart. Everything is on until the user turns it off.

TEMPLATE_LAYER = "template_layer"
EXPORT_BUTTONS = "export_buttons"
AUTO_GROUPS = "auto_groups"

_PREFIX = "vfsLayerTools_"


def get(key):
    name = _PREFIX + key
    if not cmds.optionVar(exists=name):
        return True
    return bool(cmds.optionVar(query=name))


def set_value(key, value):
    cmds.optionVar(intValue=(_PREFIX + key, int(bool(value))))
