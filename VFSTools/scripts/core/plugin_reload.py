"""Reload one VFS plug-in - the same as switching it off and on again in the Plug-in Manager.

Used by the VFS logo button on each VFS shelf.
"""
import maya.cmds as cmds
import maya.utils

from core import lifecycle


def reload_plugin(plugin_file):
    """Unload then load `plugin_file` (e.g. 'vfs_rigging.py') once the calling shelf button has finished.

    The shelf button that calls this lives on the shelf the plug-in deletes when it unloads, so
    doing the reload inside the button's own command would delete the button while it is still
    running. Deferring it lets the click finish first.
    """
    maya.utils.executeDeferred(_reload, plugin_file)


def _reload(plugin_file):
    label = plugin_file.replace(".py", "")
    try:
        if cmds.pluginInfo(plugin_file, query=True, loaded=True):
            cmds.unloadPlugin(plugin_file)
    except Exception as exc:
        cmds.warning("{} Could not unload {}: {}".format(lifecycle.TAG, label, exc))
        return                      # still loaded: reloading now would just stack up a second install
    try:
        cmds.loadPlugin(plugin_file, quiet=True)
    except Exception as exc:
        cmds.warning("{} Could not load {}: {}".format(lifecycle.TAG, label, exc))
        return
    lifecycle.log("Reloaded {}.".format(label))
