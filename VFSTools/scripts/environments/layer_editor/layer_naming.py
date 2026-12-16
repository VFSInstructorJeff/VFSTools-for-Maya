# ------------ IMPORT LIBRARIES/MODULES ------------
import re

from maya import cmds

from environments.layer_editor.constants import LAYER_SUFFIX, GROUP_SUFFIX

# ------------ LAYER NAMING ------------
# Every Maya layer owned by this tool ends in LAYER_SUFFIX ("_LYR"). The suffix is an internal detail:
# the tool never shows it (display_name) and never asks the user to type it. Maya's native layer editor
# still shows the full name.
#
# Maya adds a number when a name is already taken ("Wall_LYR" -> "Wall_LYR1"). That would put the number
# AFTER the suffix, so such names are always rewritten to "Wall1_LYR": the suffix is kept clean at the end.

_SUFFIX_RE = re.compile(rf"^(.*){re.escape(LAYER_SUFFIX)}(\d*)$")      # name_LYR / name_LYR12
_TRAILING_NUMBER_RE = re.compile(r"^(.*?)(\d*)$")                      # base + trailing digits


def safe_node_name(name):
    """Make a string usable as a Maya node name."""
    name = re.sub(r"[^0-9A-Za-z_]", "_", name.strip())
    if name and name[0].isdigit():
        name = "_" + name
    return name


def display_name(maya_name):
    """The name the tool shows: no suffix. 'Wall_LYR' -> 'Wall', 'Wall_LYR1' (Maya's numbering) -> 'Wall1'.
    Names without the suffix (not renamed yet, referenced layers, ...) are shown as they are."""
    match = _SUFFIX_RE.match(maya_name or "")
    if match and (match.group(1) + match.group(2)):
        return match.group(1) + match.group(2)
    return maya_name or ""


def to_maya_name(display):
    """'Wall' -> 'Wall_LYR' (no uniqueness check)."""
    return display + LAYER_SUFFIX


def _is_free(layer_name, exclude=None):
    """A layer name is free when neither it nor its group (Name_LYR_GRP) exists. The layer's own current name counts as free."""
    if layer_name == exclude:
        return True
    return not cmds.objExists(layer_name) and not cmds.objExists(layer_name + GROUP_SUFFIX)


def group_name_for(layer_name):
    """The group of a layer: 'Wall_LYR' -> 'Wall_LYR_GRP'."""
    return layer_name + GROUP_SUFFIX


def unique_plain_group_name(display):
    """A free name for a plain organizational group: 'Door' -> 'Door_GRP', or Door1_GRP, Door2_GRP... if taken."""
    candidate = display + GROUP_SUFFIX
    if not cmds.objExists(candidate):
        return candidate
    base, digits = _TRAILING_NUMBER_RE.match(display).groups()
    width = len(digits)
    number = int(digits) + 1 if digits else 1
    while True:
        candidate = f"{base}{number:0{width}d}{GROUP_SUFFIX}"
        if not cmds.objExists(candidate):
            return candidate
        number += 1


def unique_maya_name(display, exclude=None):
    """A free Maya node name for a layer shown as `display`: 'Wall' -> 'Wall_LYR'.
    If that is taken, the number goes BEFORE the suffix and counts up: Wall1_LYR, Wall2_LYR, ...
    (existing digits and their padding are kept: Name_01 -> Name_02).
    `exclude` is the layer's own current name, which doesn't count as taken."""
    display = display or "layer"
    candidate = to_maya_name(display)
    if _is_free(candidate, exclude):
        return candidate

    base, digits = _TRAILING_NUMBER_RE.match(display).groups()
    width = len(digits)
    number = int(digits) + 1 if digits else 1
    while True:
        candidate = f"{base}{number:0{width}d}{LAYER_SUFFIX}"
        if _is_free(candidate, exclude):
            return candidate
        number += 1


def clean_layer_name(maya_name):
    """The name this layer should have: with the suffix at the very end.
    'Wall' -> 'Wall_LYR', 'Wall_LYR1' -> 'Wall1_LYR' (or the next free number), 'Wall_LYR' stays."""
    match = _SUFFIX_RE.match(maya_name)
    if match and not match.group(2) and match.group(1):
        return maya_name                    # Already clean
    return unique_maya_name(display_name(maya_name), exclude=maya_name)
