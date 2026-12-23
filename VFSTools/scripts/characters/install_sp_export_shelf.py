#!/usr/bin/env python3
"""Install the 'SP Export' shelf button on Maya's VFS_Character shelf.

Run inside Maya's Script Editor (Python):
    from characters import install_sp_export_shelf
    install_sp_export_shelf.install()
"""

from __future__ import annotations

import os

import maya.cmds as cmds
import maya.mel as mel

SCRIPT_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "sp_export_hair_repack.py")
)
SHELF_NAME = "VFS_Character"
BUTTON_LABEL = "SP Export"
BUTTON_TOOLTIP = "SP Export - Headlessly repack hair textures in Substance Designer"


def _find_or_create_shelf(shelf_name: str = SHELF_NAME) -> str:
    shelf_top = mel.eval("$gShelfTopLevel = $gShelfTopLevel")
    existing = cmds.tabLayout(shelf_top, query=True, childArray=True) or []
    if shelf_name in existing:
        return shelf_name
    return cmds.shelfLayout(shelf_name, parent=shelf_top)


def _build_button_command(script_path: str) -> str:
    escaped = script_path.replace("\\", "\\\\")
    return (
        "import shutil, subprocess, threading, maya.cmds as cmds, maya.utils\n"
        f"script_path = r'{escaped}'\n"
        "py_exe = shutil.which('python') or shutil.which('py')\n"
        "if not py_exe:\n"
        "    cmds.warning('[SP Export] Could not find system python on PATH.')\n"
        "else:\n"
        "    cmds.inViewMessage(msg='SP Export: Starting Substance Designer repack...', pos='topCenter', fade=True, fadeStayTime=1500)\n"
        "    def _run():\n"
        "        no_win = getattr(subprocess, 'CREATE_NO_WINDOW', 0)\n"
        "        proc = subprocess.Popen([py_exe, '-u', script_path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', bufsize=1, creationflags=no_win)\n"
        "        for line in proc.stdout:\n"
        "            text = line.rstrip()\n"
        "            if text:\n"
        "                maya.utils.executeDeferred(lambda t=text: print('[SP Export] ' + t))\n"
        "        rc = proc.wait()\n"
        "        if rc == 0:\n"
        "            maya.utils.executeDeferred(lambda: cmds.inViewMessage(msg='SP Export complete!', pos='topCenter', fade=True, fadeStayTime=2500))\n"
        "        else:\n"
        "            maya.utils.executeDeferred(lambda code=rc: cmds.warning('[SP Export] Failed with exit code {}.'.format(code)))\n"
        "    threading.Thread(target=_run, name='VFS-SPExport', daemon=True).start()\n"
    )


def install(script_path: str = SCRIPT_PATH, shelf_name: str = SHELF_NAME) -> str:
    target_shelf = _find_or_create_shelf(shelf_name)
    children = cmds.shelfLayout(target_shelf, query=True, childArray=True) or []
    for child in children:
        if cmds.shelfButton(child, exists=True):
            if cmds.shelfButton(child, query=True, imageOverlayLabel=True) == BUTTON_LABEL:
                cmds.deleteUI(child)

    button = cmds.shelfButton(
        parent=target_shelf,
        label=BUTTON_LABEL,
        imageOverlayLabel=BUTTON_LABEL,
        annotation=BUTTON_TOOLTIP,
        image="render.png",
        sourceType="python",
        command=_build_button_command(script_path),
    )
    print(f"[SP Export] Installed shelf button on '{target_shelf}': {button}")
    cmds.inViewMessage(
        msg=f"Installed {BUTTON_LABEL} on {target_shelf}",
        pos="topCenter",
        fade=True,
    )
    return button


if __name__ == "__main__":
    install()
