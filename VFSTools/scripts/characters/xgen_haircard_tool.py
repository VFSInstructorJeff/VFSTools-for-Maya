"""Stable entry point for the dockable X-Gen Haircard Tool panel in Maya."""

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
