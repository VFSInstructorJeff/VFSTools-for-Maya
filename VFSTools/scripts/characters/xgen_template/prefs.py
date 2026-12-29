"""Saved preferences (Maya optionVars) for the X-Gen HairCards Tools."""

import maya.cmds as cmds


def read_option_var_string(name, default=""):
    if not cmds.optionVar(exists=name):
        return default
    value = cmds.optionVar(query=name)
    return default if value is None else value


def write_option_var_string(name, value):
    cmds.optionVar(stringValue=(name, value))


def read_option_var_bool(name, default=True):
    if not cmds.optionVar(exists=name):
        return default
    return bool(cmds.optionVar(query=name))


def write_option_var_bool(name, value):
    cmds.optionVar(intValue=(name, 1 if value else 0))
