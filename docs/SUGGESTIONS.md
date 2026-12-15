# Suggestions

Things found while reviewing `develop` (508f21b) that were left alone, because they change how the tools
behave for people or need a decision from the team. Most useful first.

## Behaviour

1. **Grid materials are added to every scene.** `leveldesign/callbacks.py` imports the grid materials after every
   New and Open, so any scene somebody opens, also a character or a rig, gets 14 materials and unsaved changes.
   A shelf button, or importing them the first time one is needed, would keep other scenes clean.
2. **Every import flattens all namespaces.** The same file merges every namespace in the scene into the root after
   any import, not only the ones that import created. Comparing the namespaces before and after would limit it.
3. **The README tells people to pull `main`, which is 24 commits behind `develop`.** Regular merges, or a tagged
   release, would get fixes to students sooner.

## Clean-up

4. **About 50 MB of duplicate textures.** Every `.tga` in `assets/LD_MATS` is identical to the one in
   `assets/LevelDesign_Textures`, and no code loads that folder or `MayaLDToolsMaterials.ma`. Scenes that point
   at `LD_MATS` are already redirected on open when the Level Design plug-in is loaded; check nobody opens old
   scenes without it, then delete both.
5. **Other files nothing uses:** `workspaces/Coding.json`, `workspaces/VFS_LD.json`, `environments/ucx.py`,
   `DEFAULT_CONTROLLER_DATA` in `mixamo_animation_editor.py`, and `rigging/Mockup.psd` (a design file that ships
   to every user). The 30 tracked `.mayaSwatches` files are thumbnails Maya regenerates; add them to `.gitignore`.
6. **Tools that still live inside shelf files:** the Renamer, the Arc Tool and the four Cube buttons (the same
   code with a different size). Moving them to `scripts/` makes them testable, as was done here for the UV tools.
7. **The baking window has no shelf button.** Its export slots are fixed here, but decide whether the Layer Tools
   replaced it. If it stays, save its paths as JSON instead of pickle, which can run code when a file is loaded.

## Maintenance

8. **Line endings.** Two shelf files are stored with Windows line endings and the rest without, which is why
   `shelf_VFS_LevelDesign.mel` shows over 1600 changed lines between `main` and `develop`. Add `* text=auto` to
   `.gitattributes` and run `git add --renormalize .` once the open branches are merged.
9. **Package names such as `core` and `characters` are very general.** Another Maya tool with a `core` package
   would break ours. Moving everything under one `vfstools` package removes the risk.
10. **Three very large files:** `karoly_controlly_editor.py` (2034 lines), `layer_widget.py` (1933) and
    `import_export_weights.py` (1552). Splitting the window code from the code that changes the scene would let
    the second part be tested.
11. **No license.** The repository is public, but without a LICENSE file others have no clear permission to reuse it.
