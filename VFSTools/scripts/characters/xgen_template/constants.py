"""Names, sizes, labels and option-variable keys shared by the X-Gen HairCards Tools modules."""

import os
import re

WORKSPACE_CONTROL_NAME = "xGenToolsWorkspaceControl"
TAB_LAYOUT_NAME = "xGenToolsTabLayout"
CREATE_SCROLL_LAYOUT_NAME = "xGenToolsCreateScrollLayout"
EXPORT_SCROLL_LAYOUT_NAME = "xGenToolsExportScrollLayout"
LEGACY_WINDOW_NAME = "xGenToolsWindow"
WINDOW_TITLE = "X-Gen HairCards Tools"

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
BUTTON_SF6_SBS_FOLDER = "xGenToolsSf6SbsFolderButton"
BUTTON_SF6_SBS_LOCATION = "xGenToolsSf6SbsLocationButton"
SF6_SBS_PLACEHOLDER = ".sbs file"
BUTTON_SF6_NOESIS_INSTALL_FOLDER = "xGenToolsSf6NoesisInstallFolderButton"
BUTTON_SF6_NOESIS_INSTALL_LOCATION = "xGenToolsSf6NoesisInstallLocationButton"
SF6_NOESIS_INSTALL_PLACEHOLDER = "Noesis install"
BUTTON_SF6_NOESIS_EXPORT_FOLDER = "xGenToolsSf6NoesisExportFolderButton"
BUTTON_SF6_NOESIS_EXPORT_LOCATION = "xGenToolsSf6NoesisExportLocationButton"
SF6_NOESIS_EXPORT_PLACEHOLDER = "Noesis export"
BUTTON_SF6_MOD_FILES_FOLDER = "xGenToolsSf6ModFilesFolderButton"
BUTTON_SF6_MOD_FILES_LOCATION = "xGenToolsSf6ModFilesLocationButton"
SF6_MOD_FILES_PLACEHOLDER = "MOD files"
BUTTON_SF6_GEOMETRY_BLENDER_FOLDER = "xGenToolsSf6GeometryBlenderFolderButton"
BUTTON_SF6_GEOMETRY_BLENDER_LOCATION = "xGenToolsSf6GeometryBlenderLocationButton"
SF6_GEOMETRY_BLENDER_PLACEHOLDER = "Blender Path"
BUTTON_SF6_GEOMETRY_FBX_FOLDER = "xGenToolsSf6GeometryFbxFolderButton"
BUTTON_SF6_GEOMETRY_FBX_LOCATION = "xGenToolsSf6GeometryFbxLocationButton"
SF6_GEOMETRY_FBX_PLACEHOLDER = "FBX Path"
BUTTON_SF6_GEOMETRY_MOD_FOLDER = "xGenToolsSf6GeometryModFolderButton"
BUTTON_SF6_GEOMETRY_MOD_LOCATION = "xGenToolsSf6GeometryModLocationButton"
SF6_GEOMETRY_MOD_PLACEHOLDER = "MOD Path"
BUTTON_SF6_EXPORT_PATH_01_FOLDER = "xGenToolsSf6ExportPath01FolderButton"
BUTTON_SF6_EXPORT_PATH_01_LOCATION = "xGenToolsSf6ExportPath01LocationButton"
SF6_EXPORT_PATH_01_PLACEHOLDER = "Folder Path 01"
BUTTON_SF6_EXPORT_PATH_02_FOLDER = "xGenToolsSf6ExportPath02FolderButton"
BUTTON_SF6_EXPORT_PATH_02_LOCATION = "xGenToolsSf6ExportPath02LocationButton"
SF6_EXPORT_PATH_02_PLACEHOLDER = "Folder Path 02"
BUTTON_SF6_EXPORT_PATH_03_FOLDER = "xGenToolsSf6ExportPath03FolderButton"
BUTTON_SF6_EXPORT_PATH_03_LOCATION = "xGenToolsSf6ExportPath03LocationButton"
SF6_EXPORT_PATH_03_PLACEHOLDER = "Folder Path 03"
BUTTON_SF6_EXPORT_PATH_04_FOLDER = "xGenToolsSf6ExportPath04FolderButton"
BUTTON_SF6_EXPORT_PATH_04_LOCATION = "xGenToolsSf6ExportPath04LocationButton"
SF6_EXPORT_PATH_04_PLACEHOLDER = "Folder Path 04"
BUTTON_GS_CURVETOOLS_FOLDER = "xGenToolsGsCurveToolsFolderButton"
BUTTON_GS_CURVETOOLS_LOCATION = "xGenToolsGsCurveToolsLocationButton"
GS_CURVETOOLS_PLACEHOLDER = "GS Curve Tools.mod"
BUTTON_GS_CURVETOOLS = "xGenToolsGsCurveToolsButton"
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
STEP_SF6_SBS = "xGenToolsStepSf6Sbs"
STEP_SF6_NOESIS_INSTALL = "xGenToolsStepSf6NoesisInstall"
STEP_SF6_NOESIS_EXPORT = "xGenToolsStepSf6NoesisExport"
STEP_SF6_MOD_FILES = "xGenToolsStepSf6ModFiles"
STEP_SF6_GEOMETRY_BLENDER = "xGenToolsStepSf6GeometryBlender"
STEP_SF6_GEOMETRY_FBX = "xGenToolsStepSf6GeometryFbx"
STEP_SF6_GEOMETRY_MOD = "xGenToolsStepSf6GeometryMod"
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
    STEP_SF6_SBS,
    STEP_SF6_NOESIS_INSTALL,
    STEP_SF6_NOESIS_EXPORT,
    STEP_SF6_MOD_FILES,
    STEP_SF6_GEOMETRY_BLENDER,
    STEP_SF6_GEOMETRY_FBX,
    STEP_SF6_GEOMETRY_MOD,
)
BUTTON_SAVE_TEMPLATE = "xGenToolsSaveTemplateButton"
BUTTON_SAVE_ALL_TEMPLATES = "xGenToolsSaveAllTemplatesButton"
BUTTON_LOAD_TEMPLATE = "xGenToolsLoadButton"
BUTTON_CLEAN_START = "xGenToolsResetButton"
BUTTON_INSTALL_PLUGINS = "xGenToolsInstallPluginsButton"
BUTTON_RENDER_TEXTURES = "xGenToolsRenderTexturesButton"
BUTTON_CREATE_SF6_MOD_FILES = "xGenToolsCreateSf6ModFilesButton"
BUTTON_SF6_GEOMETRY = "xGenToolsSf6GeometryButton"
FOOTER_HELP = "xGenToolsFooterHelp"
FOOTER_TOOLTIPS_TOGGLE = "xGenToolsFooterTooltipsToggle"
FOOTER_AUTHOR = "xGenToolsFooterAuthor"
FOOTER_VERSION = "xGenToolsFooterVersion"

# Layout
WINDOW_CONTENT_WIDTH = 200
WINDOW_WIDTH = WINDOW_CONTENT_WIDTH + 16 + 16  # 200px content + 16px scrollbar + frame/breather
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

# SF6 Geometry colors are the SF6 accent palette shifted -26 degrees in hue.
SF6_GEOMETRY_ROW_COLOR = (48 / 255.0, 102 / 255.0, 82 / 255.0)
SF6_GEOMETRY_ACCENT_COLOR = (107 / 255.0, 224 / 255.0, 183 / 255.0)
SF6_GEOMETRY_BUTTON_HOVER_COLOR = (156, 255, 209)
SF6_GEOMETRY_BUTTON_HOVER_BORDER_COLOR = (138, 237, 191)
SF6_GEOMETRY_BUTTON_PRESSED_COLOR = (31, 65, 53)
SF6_GEOMETRY_BUTTON_PRESSED_BORDER_COLOR = (13, 47, 35)
SF6_GEOMETRY_PATH_BORDER_COLOR = "rgb(48, 102, 82)"
SF6_GEOMETRY_PATH_PRESSED_COLOR = "rgb(39, 84, 75)"
SF6_GEOMETRY_STEP_HOVER_BACKGROUND = "rgb(30, 63, 52)"
SF6_GEOMETRY_STEP_HOVER_BORDER = "rgb(21, 66, 57)"

# The top-level Outliner groups the workflow expects: pre-selected in fields 2 and 3 when the scene has them
GENERATION_GROUP_NAME = "GENERATION_BASES"
GUIDE_GROUP_NAME = "GUIDE_CURVES"
GEO_GROUP_NAME = "BAKE_NM_HIGH"
NORMAL_BAKE_TARGET_GROUP_NAME = "BAKE_NM_LOW"
NORMAL_BAKE_OUTPUT_FILENAME = "SF6_NRRC_NormalDX.tif"
NORMAL_BAKE_RESOLUTION_OPTIONS = ("256", "512", "1024", "2048", "4096")
# GPU Baker antialiasing: label, and the sample grid traced per pixel.
NORMAL_BAKE_SAMPLING_OPTIONS = (
    ("Preview (1x1)", 1),
    ("Low (2x2)", 2),
    ("Medium (4x4)", 4),
    ("High (8x8)", 8),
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
OPTION_VAR_RENDER_ESTIMATE_HISTORY = "xGenTools_GpuBakeEstimateHistory"
OPTION_VAR_ARNOLD_RENDER_ESTIMATE_HISTORY = "xGenTools_ArnoldRenderEstimateHistory"
OPTION_VAR_TOOLTIPS_ENABLED = "xGenTools_TooltipsEnabled"
OPTION_VAR_SF6_SBS_PATH = "xGenTools_Sf6SbsPath"
OPTION_VAR_SF6_SBS_HISTORY = "xGenTools_Sf6SbsHistory"
OPTION_VAR_SF6_NOESIS_INSTALL_PATH = "xGenTools_Sf6NoesisInstallPath"
OPTION_VAR_SF6_NOESIS_INSTALL_HISTORY = "xGenTools_Sf6NoesisInstallHistory"
OPTION_VAR_SF6_NOESIS_EXPORT_PATH = "xGenTools_Sf6NoesisExportPath"
OPTION_VAR_SF6_NOESIS_EXPORT_HISTORY = "xGenTools_Sf6NoesisExportHistory"
OPTION_VAR_SF6_MOD_FILES_PATH = "xGenTools_Sf6ModFilesPath"
OPTION_VAR_SF6_MOD_FILES_HISTORY = "xGenTools_Sf6ModFilesHistory"
OPTION_VAR_SF6_GEOMETRY_BLENDER_PATH = "xGenTools_Sf6GeometryBlenderPath"
OPTION_VAR_SF6_GEOMETRY_BLENDER_HISTORY = "xGenTools_Sf6GeometryBlenderHistory"
OPTION_VAR_SF6_GEOMETRY_FBX_PATH = "xGenTools_Sf6GeometryFbxPath"
OPTION_VAR_SF6_GEOMETRY_FBX_HISTORY = "xGenTools_Sf6GeometryFbxHistory"
OPTION_VAR_SF6_GEOMETRY_MOD_PATH = "xGenTools_Sf6GeometryModPath"
OPTION_VAR_SF6_GEOMETRY_MOD_HISTORY = "xGenTools_Sf6GeometryModHistory"
SF6_EXPORT_PATH_OPTION_VARS = (
    "xGenTools_Sf6ExportPath01",
    "xGenTools_Sf6ExportPath02",
    "xGenTools_Sf6ExportPath03",
    "xGenTools_Sf6ExportPath04",
)
SF6_EXPORT_PATH_HISTORY_OPTION_VARS = (
    "xGenTools_Sf6ExportPath01History",
    "xGenTools_Sf6ExportPath02History",
    "xGenTools_Sf6ExportPath03History",
    "xGenTools_Sf6ExportPath04History",
)
OPTION_VAR_GS_CURVETOOLS_MOD_PATH = "xGenTools_GsCurveToolsModPath"

# Dropdown labels
NO_CHANGE_MATERIAL = "No change"
SELECT_MATERIAL_LABEL = "Select material"
SELECT_GROUP_LABEL = "Select group"
SELECTED_TEMPLATE_LABEL = "selected template"
SELECT_PREFIX_LABEL = "Prefix"
