# ---------- IMPORT LIBRARIES/MODULES ----------

from maya import cmds

from core import mesh
from core import paths as vfs_paths


# ---------- SETUP CONSTANTS ----------


# Colors
ORANGE = (0.247, 0.148, 0.029)
BLUE = (0.321, 0.521, 0.650) # Maya blue
LIGHTER_GRAY = (0.360, 0.360, 0.360) # Maya standard button light gray color
LIGHT_GRAY = (0.265, 0.265, 0.265) # Maya light gray
DARK_GRAY = (0.185, 0.185, 0.185) # Maya dark gray
MAGENTA = (0.200, 0.076, 0.228) # For debugging

# Directories
ICON_DIR = str(vfs_paths.ICON_DIR)  # <module root>/icons

# Maya Icons (Extract them from Maya and copy them to the custom icons folder as PySide requires a path)
CUBE = ICON_DIR + r'/polyCube.png'
CYLINDER = ICON_DIR + r'/polyCylinder.png'
SPHERE = ICON_DIR + r'/polySphere.png'
CONE = ICON_DIR + r'/polyCone.png'
TORUS = ICON_DIR + r'/polyTorus.png'
TYPE = ICON_DIR + r'/text.png'
COMBINE = ICON_DIR + r'/polyUnite.png'
SEPARATE = ICON_DIR + r'/polySeparate.png'
CENTER_PIVOT = ICON_DIR + r'/CenterPivot.png'
KILL_HIST = ICON_DIR + r'/DeleteHistory.png'
FREEZE = ICON_DIR + r'/FreezeTransform.png'
BOOL_DIFF = ICON_DIR + r'/polyBooleansDifference.png'
CIRCLE_CURVE = ICON_DIR + r'/circle.png'
CURVE_TOOL = ICON_DIR + r'/curveEP.png'
INSERT_KNOT = ICON_DIR + r'/insertKnot.png'
SWEEP_MESH = ICON_DIR + r'/polyHelix.png'
GRID = ICON_DIR + r'/Grid.png'
MATERIAL = ICON_DIR + r'/material_assign.png'

# Custom Icons
MAT_FLOOR = ICON_DIR + r'/Floor_grid_32.png'
MAT_WALL1 = ICON_DIR + r'/Wall01_grid_32.png'
MAT_WALL2 = ICON_DIR + r'/Wall02_grid_32.png'
MAT_WALL3 = ICON_DIR + r'/Wall03_grid_32.png'
MAT_WALL4 = ICON_DIR + r'/Wall04_grid_32.png'
MAT_WALL5 = ICON_DIR + r'/Wall05_grid_32.png'
MAT_MISC1 = ICON_DIR + r'/Misc01_grid_32.png'
MAT_MISC2 = ICON_DIR + r'/Misc02_grid_32.png'
MAT_MISC3 = ICON_DIR + r'/Misc03_grid_32.png'
MAT_MISC4 = ICON_DIR + r'/Misc04_grid_32.png'
MAT_MISC5 = ICON_DIR + r'/Misc05_grid_32.png'
MAT_MISC6 = ICON_DIR + r'/Misc06_grid_32.png'
MAT_MISC7 = ICON_DIR + r'/Misc07_grid_32.png'
MAT_MISC8 = ICON_DIR + r'/Misc08_grid_32.png'
MAT_MISC9 = ICON_DIR + r'/Misc09_grid_32.png'

# MISC
BUTTON_SPACING = 6


# ---------- SETUP METHODS ----------

# Defining Maya functions
global primScale
primScale = 100
global current_step_index
current_step_index = 7 # [7] is 1m
global currentCamPreview
currentCamPreview = 'Null'

def set_prim_scale(primScaleRaw):
    global primScale # Fetch global var
    newprimScale = primScaleRaw[:-2]
    primScale = int(newprimScale) # Set global var

def create_primitive(primTypeRaw):
    primType = primTypeRaw.lower()
    if primType == 'cube':
        createdPrim = cmds.polyCube()
        cmds.scale(primScale, primScale, primScale)
    elif primType == 'cylinder':
        createdPrim = cmds.polyCylinder()
        cmds.scale(primScale, primScale, primScale)
    elif primType == 'sphere':
        createdPrim = cmds.polySphere()
        cmds.scale(primScale, primScale, primScale)
    elif primType == 'cone':
        createdPrim = cmds.polyCone()
        cmds.scale(primScale, primScale, primScale)
    elif primType == 'torus':
        createdPrim = cmds.polyTorus()
        cmds.scale(primScale, primScale, primScale)
    elif primType == 'type':
        createdPrim = cmds.CreatePolygonType()
    else:
        print("Ruh-roh, something went wrong with create_primitive!")

def grid_options(*args):
    cmds.GridOptions()

def grid_setup(gridRaw):
    cmds.setAttr('perspShape.farClipPlane', 500000) # 5km
    cmds.setAttr('perspShape.nearClipPlane', 10) # 10cm

    try:
        newGrid = int(gridRaw[:-2])
    except ValueError:
        grid_options()
        return

    if newGrid == 50:
        cmds.grid(size = 10000, spacing = 50, divisions = 1) # 100m, grid every 50cm
        cmds.displayColor('gridAxis', 4, dormant = True)
    elif newGrid == 100:
        cmds.grid(size = 10000, spacing = 100, divisions = 1) # 100m, grid every 100cm
        cmds.displayColor('gridAxis', 4, dormant = True)
    elif newGrid == 200:
        cmds.grid(size = 10000, spacing = 200, divisions = 1) # 100m, grid every 200cm
        cmds.displayColor('gridAxis', 4, dormant = True)
    elif newGrid == 400:
        cmds.grid(size = 10000, spacing = 400, divisions = 1) # 100m, grid every 400cm
        cmds.displayColor('gridAxis', 4, dormant = True)
    else:
        print("Ruh-roh, something went wrong with grid_setup!")

def turn_on_texture():
    perspPanel = cmds.getPanel( withLabel='Persp View')
    frontPanel = cmds.getPanel( withLabel='Front View')
    topPanel = cmds.getPanel( withLabel='Top View')
    sidePanel = cmds.getPanel( withLabel='Side View')
    panel_list = [perspPanel, frontPanel, topPanel, sidePanel]
    
    for each in panel_list:
        cmds.modelEditor(each, edit = True, displayTextures = True)

def set_material(chosenMat):
    selected_objs = cmds.ls(selection = True)
    cmds.sets(selected_objs, edit = True, forceElement = chosenMat)
 
def make_UCX(selectionRaw):
    for each in selectionRaw:
        ucxMesh = cmds.duplicate(each)
        newName = "UCX_" + each
        cmds.rename(ucxMesh, newName)

def combine(*args):
    mesh.combine()

def separate(*args):
    mesh.separate()

def center_pivot(*args):
    cmds.CenterPivot()

def delete_history(*args):
    cmds.DeleteHistory()

def freeze_transformations(*args):
    cmds.FreezeTransformations()

def boolean_difference(*args):
    cmds.PolygonBooleanDifference()

def circle_curve(*args):
    cmds.CreateNURBSCircle()

def curve_tool(*args):
    cmds.EPCurveTool()

def insert_knot(*args):
    cmds.InsertKnot()

def sweep_mesh(*args):
    cmds.CreateSweepMesh()

def import_scale_man(*args):
    scale_man_dir = str(vfs_paths.ASSETS_DIR / "SM_Manny.ma")
    cmds.file(scale_man_dir, i=True)

def scale_step_snap(*args):
    # Fetch global var
    global current_step_index
    
    info = args[0]
    current_step_index = int(info)
    # Fix current_step_index received so it doesn't get out of the array range
    if (current_step_index > 11):
        print("Step Snap is already at max value.")
        current_step_index = 11
    elif (current_step_index < 0):
        print("Step Snap is already at min value")
        current_step_index = 0

    match current_step_index:
        case 0:
            cmds.manipMoveContext('Move', edit=True, snap=False, constrainAlongNormal=True)
            cmds.inViewMessage(amg='Step Snap is <hl>OFF</hl>.', pos='topCenter', fade=True)
        case 1:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=2.5, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>2.5cm</hl>.', pos='topCenter', fade=True)
        case 2:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=5, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>5cm</hl>.', pos='topCenter', fade=True)
        case 3:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=10, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>10cm</hl>.', pos='topCenter', fade=True)
        case 4:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=20, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>20cm</hl>.', pos='topCenter', fade=True)
        case 5:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=25, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>25cm</hl>.', pos='topCenter', fade=True)
        case 6:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=50, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>50cm</hl>.', pos='topCenter', fade=True)
        case 7:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=100, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>100cm</hl>.', pos='topCenter', fade=True)
        case 8:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=200, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>200cm</hl>.', pos='topCenter', fade=True)
        case 9:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=300, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>300cm</hl>.', pos='topCenter', fade=True)
        case 10:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=400, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>400cm</hl>.', pos='topCenter', fade=True)
        case 11:
            cmds.manipMoveContext('Move', edit=True, snap=True, snapValue=500, constrainAlongNormal=False)
            cmds.inViewMessage(amg='Step Snap set to <hl>500cm</hl>.', pos='topCenter', fade=True)
        case _:
            print("[!] Something went wrong with step snap setup.")

def create_camera_from_view():
    """Create a camera from the current view and scale it up so its icon is visible at level scale."""
    existing = set(cmds.ls(type='camera', long=True))
    cmds.CreateCameraFromView()
    for camera in set(cmds.ls(type='camera', long=True)) - existing:
        transform = cmds.listRelatives(camera, parent=True, fullPath=True)[0]
        cmds.setAttr(transform + '.scale', 100, 100, 100)

def auto_camera_preview():
    # Find Camera Preview panel
    camPreviewName = 'Camera Preview'
    camPreviewPanel = None

    for p in cmds.getPanel(all=True):
        if camPreviewName in (cmds.panel(p, q=True, label=True) or ''):
            camPreviewPanel = p

    if not camPreviewPanel:
        cmds.warning("No 'Camera Preview' panel found. Switch to the VFS_LevelDesign workspace first.")
        return

    # Get selected camera
    selection = cmds.ls(sl=True)
    children = cmds.listRelatives(selection[0], children=True, type='camera', fullPath=True) if selection else None
    if not children:
        cmds.warning("Select a camera to preview.")
        return

    global currentCamPreview
    currentCamPreview = children[0]

    # Look through selected camera in Camera Preview panel
    cmds.lookThru(currentCamPreview, camPreviewPanel)