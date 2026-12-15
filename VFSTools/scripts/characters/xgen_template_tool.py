"""Provide a dockable Maya interface for saving and applying XGen templates.

The tool saves the selected XGen description's settings, palette data, and
modifier information as JSON under the project's ``xgen/templates`` folder.
It can apply a saved template across selected generation bases, matching guide
curves and prefix ranges, optionally convert curves to guides, and apply a display
material. Clean Start removes descriptions from the active collection so the user
can revise curves and rebuild. The module also provides the UI callbacks and menu
refresh helpers, validates apply targets, and uses shader-cleanup helpers to avoid
leaving unused hair-physical shader nodes behind.

The implementation lives in the ``characters.xgen_template`` package (see its
docstring for the module layout); this module is the stable entry point used by the
VFS_Characters shelf button and by Maya when it restores the docked panel.
Save All uses each description's established template filename (without a
trailing ``_Description``). For new files, it confirms the destination and
description list and offers to open the folder; existing files require overwrite
confirmation. Load Template offers the template folder when no JSON files are
available.
The Render Textures section converts the current XGen descriptions to geometry,
bakes a tangent-space normal map from BAKE_NM_HIGH onto BAKE_NM_LOW, then
renders Arnold's SF6_ALBD_ColorVariation AOV. The Arnold pass makes the
BAKE_NM_HIGH_GROUP_LYR display layer visible, assigns
SF6_ALBD_ColorVariation_Collection to the high geometry, hides XGen descriptions
and BAKE_NM_UV_PLANE2, and uses ArnoldRenderTopCamera. It enables and selects
the AOV in Arnold RenderView, updates the full scene, then extracts that AOV
from Arnold's merged EXR into the final file's standard RGBA channels with an
opaque alpha channel, so the black background is not transparent. This ensures
the ColorVariation texture is displayed when opening the EXR without applying
a color-management output transform.
Square normal-map resolution options
are 256, 512, 1024, 2048, and 4096; antialiasing options are Preview (1x1), Low
(2x2), Medium (4x4), and High (8x8). The defaults are 512 and Preview (1x1).
Arnold renders at the same size; its Camera AA is always 6. The GPU baker
(``characters.baking``) writes a 16-bit/channel TIFF. Outputs go to the saved
render location under a new numbered name each time. A floating monitor shows
elapsed time and separate approximate countdowns for baking and Arnold
rendering; successful timings improve later estimates. When the renders finish,
the monitor closes and a tabbed viewer opens to inspect them.
"""

from characters.xgen_template.apply import apply_template, clean_start
from characters.xgen_template.menus import (
    refresh_from_prefix_menu,
    refresh_generation_group_menu,
    refresh_guide_group_menu,
    refresh_material_menu,
    refresh_save_template_menu,
    refresh_to_prefix_menu,
)
from characters.xgen_template.template_io import save_template
from characters.xgen_template.window import (
    build_ui as _build_ui,
)  # Maya's saved panel layout calls this name
from characters.xgen_template.window import show

__all__ = [
    "_build_ui",
    "apply_template",
    "clean_start",
    "refresh_from_prefix_menu",
    "refresh_generation_group_menu",
    "refresh_guide_group_menu",
    "refresh_material_menu",
    "refresh_save_template_menu",
    "refresh_to_prefix_menu",
    "save_template",
    "show",
]

if __name__ == "__main__":
    show()
