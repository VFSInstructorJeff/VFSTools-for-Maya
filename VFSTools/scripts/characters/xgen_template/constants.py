"""Names, sizes, labels and option-variable keys shared by the X-Gen Template Tool modules."""

import os
import re

WORKSPACE_CONTROL_NAME = "xGenToolsWorkspaceControl"
SCROLL_LAYOUT_NAME = "xGenToolsScrollLayout"
LEGACY_WINDOW_NAME = "xGenToolsWindow"
WINDOW_TITLE = "X-Gen Template Tool"

# Names of the individual controls in the panel (also used to find them from Qt)
MENU_TEMPLATE = "xGenToolsTemplatePath"
MENU_GENERATION_GROUP = "xGenToolsGenerationGroup"
MENU_GUIDE_GROUP = "xGenToolsGuideGroup"
MENU_FROM_PREFIX = "xGenToolsFromPrefix"
MENU_TO_PREFIX = "xGenToolsToPrefix"
MENU_MATERIAL = "xGenToolsApplyMaterial"
MENU_GEO_GROUP = "xGenToolsGeoGroup"
MENU_RENDER_SIZE = "xGenToolsRenderSize"
MENU_SAMPLING_QUALITY = "xGenToolsSamplingQuality"
BUTTON_RENDER_FOLDER = "xGenToolsRenderFolderButton"
BUTTON_RENDER_LOCATION = "xGenToolsRenderLocationButton"
RENDER_FOLDER_PLACEHOLDER = "Render location..."
DROPDOWN_MENUS = (
    MENU_TEMPLATE,
    MENU_GENERATION_GROUP,
    MENU_GUIDE_GROUP,
    MENU_FROM_PREFIX,
    MENU_TO_PREFIX,
    MENU_MATERIAL,
    MENU_GEO_GROUP,
    MENU_RENDER_SIZE,
    MENU_SAMPLING_QUALITY,
)
STEP_1 = "xGenToolsStep1"
STEP_2 = "xGenToolsStep2"
STEP_3 = "xGenToolsStep3"
STEP_4 = "xGenToolsStep4"
STEP_5 = "xGenToolsStep5"
STEP_6 = "xGenToolsStep6"
STEP_7 = "xGenToolsStep7"
STEP_8 = "xGenToolsStep8"
STEP_9 = "xGenToolsStep9"
STEP_LABELS = (
    STEP_1,
    STEP_2,
    STEP_3,
    STEP_4,
    STEP_5,
    STEP_6,
    STEP_7,
    STEP_8,
    STEP_9,
)
BUTTON_SAVE_TEMPLATE = "xGenToolsSaveTemplateButton"
BUTTON_SAVE_ALL_TEMPLATES = "xGenToolsSaveAllTemplatesButton"
BUTTON_LOAD_TEMPLATE = "xGenToolsLoadButton"
BUTTON_CLEAN_START = "xGenToolsResetButton"
BUTTON_INSTALL_PLUGINS = "xGenToolsInstallPluginsButton"
BUTTON_RENDER_TEXTURES = "xGenToolsRenderTexturesButton"
FOOTER_HELP = "xGenToolsFooterHelp"
FOOTER_TOOLTIPS_TOGGLE = "xGenToolsFooterTooltipsToggle"
FOOTER_AUTHOR = "xGenToolsFooterAuthor"
FOOTER_VERSION = "xGenToolsFooterVersion"

# Layout
WINDOW_WIDTH = 180
WINDOW_CONTENT_WIDTH = WINDOW_WIDTH - 10
WINDOW_HEIGHT = 700
SECTION_HEADER_HEIGHT = 25
FIELD_HEIGHT = 20
FIELD_ROW_HEIGHT = 28
ROW_NUMBER_WIDTH = 24
FOOTER_ROW_HEIGHT = 19
FOOTER_TEXT_HEIGHT = 16
FOOTER_SIDE_PADDING = 2

# Colors
CLEAN_START_HEADER_BACKGROUND = (0.82, 0.71, 0.334)
CLEAN_START_BODY_BACKGROUND = (0.30, 0.30, 0.30)
APPLY_ROW_COLOR = (0.23, 0.22, 0.40)
STEP_NUMBER_COLOR = (0.57, 0.56, 0.78)
FIELD_COLOR = (0.16, 0.16, 0.16)

# The top-level Outliner groups the workflow expects: pre-selected in fields 2 and 3 when the scene has them
GENERATION_GROUP_NAME = "GENERATION_BASES"
GUIDE_GROUP_NAME = "GUIDE_CURVES"
GEO_GROUP_NAME = "BAKE_NM_HIGH"
NORMAL_BAKE_TARGET_GROUP_NAME = "BAKE_NM_LOW"
NORMAL_BAKE_TARGET_NAMES = ("BAKE_NM_UV_PLANE", "BAKE_NM_UV_PLANES")
NORMAL_BAKE_UV_SET = "map1"
NORMAL_BAKE_OUTPUT_FILENAME = "SF6_NRRC_NormalDX.tif"
NORMAL_BAKE_SEARCH_OFFSET_PERCENT = 34.6
NORMAL_BAKE_RESOLUTION_OPTIONS = ("256", "512", "1024", "2048", "4096")
NORMAL_BAKE_SAMPLING_OPTIONS = (
    ("Preview (1x1)", 0),
    ("Low (2x2)", 1),
    ("Medium (4x4)", 2),
    ("High (8x8)", 3),
)
NORMAL_BAKE_DEFAULT_RESOLUTION = "512"
NORMAL_BAKE_DEFAULT_SAMPLING = "Preview (1x1)"
ARNOLD_COLOR_RENDER_SETTINGS = (
    ("Preview (1x1)", 256, 6),
    ("Low (2x2)", 1024, 6),
    ("Medium (4x4)", 2048, 6),
    ("High (8x8)", 4096, 6),
)
COLOR_VARIATION_DISPLAY_LAYER = "BAKE_NM_HIGH_GROUP_LYR"
COLOR_VARIATION_AOV = "SF6_ALBD_ColorVariation"
COLOR_VARIATION_MATERIAL = "SF6_ALBD_ColorVariation_Collection"
COLOR_VARIATION_CAMERA = "ArnoldRenderTopCamera"
COLOR_VARIATION_HIDDEN_PLANE = "BAKE_NM_UV_PLANE2"
COLOR_VARIATION_OUTPUT_FILENAME = "SF6_ALBD_ColorVariation.exr"
OPACITY_AOV = "SF6_ALBD_Opacity"
OPACITY_MATERIAL = "SF6_ALBD_Opacity_Collection"
OPACITY_OUTPUT_FILENAME = "SF6_ALBD_Alpha.exr"

# Templates and scene naming
TEMPLATE_SUBDIR = os.path.join("xgen", "templates")
GEO_PATTERN = re.compile(r"^([A-Za-z])_(.+)_GEO$")
DEFAULT_XGEN_OUTPUT_RENDERER = "Arnold Renderer"

# Saved preferences (Maya optionVars)
OPTION_VAR_SAVE_TEMPLATE_PATH = "xGenTools_SaveTemplatePath"
OPTION_VAR_SAVE_TEMPLATE_DISPLAY = "xGenTools_SaveTemplateDisplay"
OPTION_VAR_GENERATION_GROUP = "xGenTools_GenerationGroup"
OPTION_VAR_GUIDE_GROUP = "xGenTools_GuideGroup"
OPTION_VAR_FROM_PREFIX = "xGenTools_FromPrefix"
OPTION_VAR_TO_PREFIX = "xGenTools_ToPrefix"
OPTION_VAR_MATERIAL = "xGenTools_Material"
OPTION_VAR_GEO_GROUP = "xGenTools_GeoGroup"
OPTION_VAR_RENDER_FOLDER = "xGenTools_RenderFolder"
OPTION_VAR_RENDER_SIZE = "xGenTools_RenderSize"
OPTION_VAR_SAMPLING_QUALITY = "xGenTools_SamplingQuality"
OPTION_VAR_RENDER_ESTIMATE_HISTORY = "xGenTools_RenderEstimateHistory"
OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY = "xGenTools_ArnoldRenderEstimateHistory"
OPTION_VAR_TOOLTIPS_ENABLED = "xGenTools_TooltipsEnabled"

# Dropdown labels
NO_CHANGE_MATERIAL = "No change"
SELECT_MATERIAL_LABEL = "Select material"
SELECT_GROUP_LABEL = "Select group"
SELECTED_TEMPLATE_LABEL = "selected template"
SELECT_PREFIX_LABEL = "Select prefix"
