# VFS-Tools-for-Maya V 2.0.0

---
Contribution Members
1. GD67 Jose Munguia
2. GD68 Ivy Medina
3. GD76 Roman Karoly
4. GD71 Laura Renis
---

VFS Tools is a Maya **module** with four plug-ins, one per category, that can be loaded and unloaded through the Plug-In Manager while Maya is running.

- `vfs_environments.py` - Layer editor and UV tools. Loads the VFS_Environments shelf.
- `vfs_characters.py` - X-Gen Template Tool and baking tools. Loads the VFS_Characters shelf.
- `vfs_rigging.py` - FK/IK switch + mirror tools, Mixamo tools, Karoly Controlly editor, batch skin weights. Loads the VFS_Rigging shelf.
- `vfs_leveldesign.py` - Loads the VFS_LevelDesign shelf and workspace, grid materials, VFS hotkeys, and the modular kit.

Requires Maya 2025 or newer (the tools use PySide6).


## How to install

0. Close Maya.
1. [DOWNLOAD] Download ZIP and extract the content **somewhere permanent** (Maya loads the tools from there) OR
   [CLONE REPO] Clone the VFSTools-for-Maya repo to your REPOS folder (at C:/Users/Public/Repos). Pull from main to get updates.
2. Double-click installer.cmd (the only file you need to run). It registers the VFSTools folder next to it as a Maya module (writes `Documents/maya/modules/VFSTools.mod`). Everything else lives inside `VFSTools`; you don't need to open it.
3. Open Maya (if Maya is already open, close it and open it again). All four plug-ins load automatically the first time.

If the installer doesn't work, create the file `Documents/maya/modules/VFSTools.mod` yourself containing one line, with the real path to the `VFSTools` folder (the one *inside* `VFSTools-for-Maya`):

```
+ VFSTools 2.0.0 C:/path/to/VFSTools-for-Maya/VFSTools
```

## Loading / unloading categories

- **Windows > Settings/Preferences > Plug-in Manager**: tick *Loaded* to load or untick to unload a category; tick *Auto load* to have it start with Maya. Your choice is remembered.

Unloading removes that category's shelf, scene callbacks and open tool windows (and, for Level Design, switches your hotkey set back).



## For developers

```
VFSTools-for-Maya/
    installer.cmd             registers the VFSTools folder as a Maya module (the only thing users run)
    README.md
    VFSTools/                 <- the Maya module
        VFSTools.mod              module definition (adds scripts/, plug-ins/, icons/ to Maya's paths)
        plug-ins/vfs_*.py         thin Maya plug-ins: initializePlugin -> setup.install(), uninitializePlugin -> setup.uninstall()
        scripts/
            userSetup.py          first-run defaults only (loads + auto-loads each plug-in once)
            core/                 shared helpers: paths, shelf, workspace, favorites, lifecycle, plugin_reload, mesh
            environments/         setup.py + uv/, layer_editor/
            characters/           setup.py + xgen_template/, baking/
            rigging/              setup.py + the FK/IK/Mixamo/Controlly/weights tools
            leveldesign/          setup.py + level_design_tools, materials, callbacks, hotkeys
        shelves/  hotkeys/  workspaces/  icons/    loaded explicitly by each category's setup.py
        assets/                   LevelDesign_Materials.ma + LevelDesign_Textures, modular_kit, SM_Manny
    tests/                    checks that run in Maya without opening its window
    docs/SUGGESTIONS.md       known issues and ideas that still need a decision
```

The packages in `scripts/` are top-level Python packages (`import core`, `from environments import setup`, ...), so keep their names distinctive: another tool on the same Python path with a top-level `core` would clash with ours.

Rules of thumb:
- Anything a category registers at load time (shelf, callback, hotkey, workspace) belongs in that category's `setup.py`, with the matching undo in `uninstall()`.
- Don't import one category from another at module level; shared code goes in `core`.
- Shelf buttons and runtime commands must `import` what they use. They can no longer rely on names leaked into Maya's global namespace by `userSetup.py`.
- Never use absolute paths. Use `core.paths` (`MODULE_ROOT`, `ICON_DIR`, `ASSETS_DIR`, ...).
- Shelf buttons should only import and call a function. Code pasted into a `.mel` can't be tested, and copies drift apart.
- To pick up code edits without restarting Maya: unload then load the plug-in (its modules are purged on unload).

### Running the tests

This runs Maya in the background with throwaway preferences.

```
"C:\Program Files\Autodesk\Maya2026\bin\mayapy.exe" tests\run_tests.py
```
