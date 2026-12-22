#!/usr/bin/env python3
"""Install a 'HairTex' shelf button for build_hair_display.py into VFSTools > Character.

Run inside Maya's Script Editor (Python):
    from characters import install_maya_shelf
    install_maya_shelf.install()
"""

from __future__ import annotations

import os
import shutil
import subprocess

import maya.cmds as cmds
import maya.mel as mel

SCRIPT_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_hair_display.py")
)
BUTTON_LABEL = "HairTex"
BUTTON_TOOLTIP = (
    "Run build_hair_display.py (headless PhotoCraft CLI) to build and color-match "
    "GSCT_HairDisplay.psd and 32-bit GSCT_HairDisplay.tga."
)


def _find_or_create_character_shelf() -> str:
    shelf_top = mel.eval("$gShelfTopLevel = $gShelfTopLevel")
    existing = cmds.tabLayout(shelf_top, query=True, childArray=True) or []
    for preferred in ("VFS_Characters", "VFSTools_Character", "Character"):
        if preferred in existing:
            return preferred
    for name in existing:
        if "character" in name.lower():
            return name
    return cmds.shelfLayout("VFS_Characters", parent=shelf_top)


def _build_button_command(script_path: str) -> str:
    escaped = script_path.replace("\\", "\\\\")
    return (
        "import shutil, subprocess, threading, maya.cmds as cmds, maya.utils\n"
        f"script_path = r'{escaped}'\n"
        "py_exe = shutil.which('python') or shutil.which('py')\n"
        "if not py_exe:\n"
        "    cmds.warning('[HairTex] Could not find system python on PATH.')\n"
        "else:\n"
        "    def _run():\n"
        "        proc = subprocess.Popen(\n"
        "            [py_exe, script_path],\n"
        "            stdout=subprocess.PIPE,\n"
        "            stderr=subprocess.STDOUT,\n"
        "            text=True,\n"
        "            encoding='utf-8',\n"
        "            errors='replace',\n"
        "        )\n"
        "        for line in proc.stdout:\n"
        "            text = line.rstrip()\n"
        "            maya.utils.executeDeferred(lambda t=text: print('[HairTex] ' + t))\n"
        "        rc = proc.wait()\n"
        "        if rc == 0:\n"
        "            maya.utils.executeDeferred(lambda: cmds.inViewMessage(msg='HairTex: GSCT_HairDisplay built!', pos='topCenter', fade=True))\n"
        "        else:\n"
        "            maya.utils.executeDeferred(lambda code=rc: cmds.warning(f'[HairTex] Failed with exit code {code}.'))\n"
        "    threading.Thread(target=_run, name='VFS-HairTex', daemon=True).start()\n"
    )


def install(script_path: str = SCRIPT_PATH) -> str:
    shelf_name = _find_or_create_character_shelf()
    # Remove any previous HairTex button on this shelf to avoid duplicates
    children = cmds.shelfLayout(shelf_name, query=True, childArray=True) or []
    for child in children:
        if cmds.shelfButton(child, exists=True):
            if cmds.shelfButton(child, query=True, imageOverlayLabel=True) == BUTTON_LABEL:
                cmds.deleteUI(child)

    button = cmds.shelfButton(
        parent=shelf_name,
        label=BUTTON_LABEL,
        imageOverlayLabel=BUTTON_LABEL,
        annotation=BUTTON_TOOLTIP,
        image="textureEditor.png",
        sourceType="python",
        command=_build_button_command(script_path),
    )
    print(f"[HairTex] Installed shelf button on '{shelf_name}': {button}")
    cmds.inViewMessage(
        msg=f"Installed {BUTTON_LABEL} on {shelf_name}",
        pos="topCenter",
        fade=True,
    )
    return button


if __name__ == "__main__":
    install()
