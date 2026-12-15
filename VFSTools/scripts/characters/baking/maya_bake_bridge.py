"""Small Maya UI bridge for the standalone GPU normal-map baker.

Select the high-poly transform first and low-poly transform second, then run
``from characters.baking import maya_bake_bridge; maya_bake_bridge.show_ui()``.
Install the requirements.txt dependencies into a system Python on PATH. Set
VFS_GPU_BAKER_PYTHON to an explicit Python executable when needed.
"""

import os
import queue
import shutil
import subprocess
import tempfile
import threading

import maya.cmds as cmds
import maya.utils


WINDOW_NAME = "vfsGpuNormalBakerWindow"
RESOLUTION_MENU = "vfsGpuBakerResolution"
RAY_DISTANCE_FIELD = "vfsGpuBakerRayDistance"
FLIP_GREEN_CHECKBOX = "vfsGpuBakerFlipGreen"
BAKE_BUTTON = "vfsGpuBakerRun"

DEPENDENCY_CHECK = "import cv2, moderngl, glcontext, numpy, trimesh; from PIL import Image"

_ACTIVE_JOB = None
_ACTIVE_INSTALL = None


def _baker_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "gpu_baker.py")


def _system_python_command():
    override = os.environ.get("VFS_GPU_BAKER_PYTHON")
    if override:
        if not os.path.isfile(override):
            raise RuntimeError(
                "VFS_GPU_BAKER_PYTHON does not point to a file: {}".format(override)
            )
        return [override]

    for executable_name in ("python", "python3"):
        executable = shutil.which(executable_name)
        if executable:
            return [executable]
    launcher = shutil.which("py")
    if launcher:
        return [launcher, "-3"]
    raise RuntimeError(
        "Could not find system Python on PATH. Install Python and the baker "
        "requirements, or set VFS_GPU_BAKER_PYTHON to python.exe."
    )


def _check_baker_dependencies(python_command):
    """Fail early with an install command if the selected Python lacks baker packages."""
    check = subprocess.run(
        python_command + ["-c", DEPENDENCY_CHECK],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if check.returncode == 0:
        return

    requirements = os.path.join(os.path.dirname(_baker_path()), "requirements.txt")
    python_label = " ".join(python_command)
    detail = (check.stderr or check.stdout).strip().splitlines()
    missing = detail[-1] if detail else "A required Python package could not be imported."
    raise RuntimeError(
        "The GPU baker's Python environment is missing a dependency ({}).\n\n"
        "Click INSTALL PLUGINS in the X-Gen Template Tool, or install the packages "
        "yourself, then bake again:\n"
        "{} -m pip install -r \"{}\"".format(missing, python_label, requirements)
    )


def _install_script(python_command):
    """Return the PowerShell script that installs the baker's Python packages."""

    def quote(value):
        return "'{}'".format(value.replace("'", "''"))

    folder = os.path.dirname(_baker_path())
    python = "& " + " ".join(quote(part) for part in python_command)
    install = python + " -m pip install -r "
    return "\n".join(
        (
            "$Host.UI.RawUI.WindowTitle = 'Install GPU Baker Plugins'",
            "Write-Host {}".format(quote("Python: " + " ".join(python_command))),
            install + quote(os.path.join(folder, "requirements.txt")),
            "$installed = $LASTEXITCODE -eq 0",
            "if ($installed) {",
            "    " + install + quote(os.path.join(folder, "requirements-optional.txt")),
            "    if ($LASTEXITCODE -ne 0) {",
            "        Write-Host 'Optional FBX support (assimp-py) was not installed. "
            "Baking from Maya works without it.' -ForegroundColor Yellow",
            "    }",
            "    {} -c {}".format(python, quote(DEPENDENCY_CHECK)),
            "    $installed = $LASTEXITCODE -eq 0",
            "}",
            "Write-Host ''",
            "if ($installed) {",
            "    Write-Host 'The GPU baker plugins are installed.' -ForegroundColor Green",
            "} else {",
            "    Write-Host 'The plugins were NOT installed. See the messages above.' "
            "-ForegroundColor Red",
            "}",
            "Read-Host 'Press Enter to close this window'",
        )
    )


def install_plugins(*_):
    """Install the baker's Python packages in a PowerShell window."""
    global _ACTIVE_INSTALL
    if _ACTIVE_INSTALL is not None and _ACTIVE_INSTALL.poll() is None:
        cmds.warning("[GPU Normal Baker] The plugin install window is already open.")
        return
    try:
        _ACTIVE_INSTALL = subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                _install_script(_system_python_command()),
            ],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
    except (OSError, RuntimeError) as error:
        _show_error("Install Plugins", str(error))
        return
    print("[GPU Normal Baker] Installing plugins; see the PowerShell window.")


def _selected_mesh_transforms():
    selected = cmds.ls(
        orderedSelection=True,
        selection=True,
        objectsOnly=True,
        long=True,
    ) or []
    if not selected:
        selected = cmds.ls(selection=True, objectsOnly=True, long=True) or []

    transforms = []
    for item in selected:
        if cmds.nodeType(item) == "mesh":
            parents = cmds.listRelatives(item, parent=True, fullPath=True) or []
            if parents:
                item = parents[0]
        if cmds.nodeType(item) != "transform":
            continue
        shapes = cmds.listRelatives(
            item,
            shapes=True,
            noIntermediate=True,
            fullPath=True,
            type="mesh",
        ) or []
        if shapes and item not in transforms:
            transforms.append(item)

    if len(transforms) != 2:
        raise RuntimeError(
            "Select exactly two polygon meshes in order: high-poly first, "
            "low-poly second."
        )
    return transforms[0], transforms[1]


def _export_selected_obj(transform, output_path):
    plugin_name = "objExport"
    try:
        if not cmds.pluginInfo(plugin_name, query=True, loaded=True):
            cmds.loadPlugin(plugin_name, quiet=True)
    except RuntimeError as error:
        raise RuntimeError("Maya's OBJ export plug-in could not be loaded: {}".format(error))

    previous_selection = cmds.ls(selection=True, long=True) or []
    try:
        cmds.select(transform, replace=True)
        cmds.file(
            output_path,
            force=True,
            options="groups=1;ptgroups=1;materials=0;smoothing=1;normals=1",
            type="OBJexport",
            exportSelected=True,
        )
    finally:
        if previous_selection:
            cmds.select(previous_selection, replace=True)
        else:
            cmds.select(clear=True)
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("Maya did not create the OBJ export: {}".format(output_path))


def _named_mesh_group(name):
    """Find one scene group by leaf name and confirm it contains polygon meshes."""
    matches = cmds.ls(name, type="transform", long=True) or []
    matches = [node for node in matches if node.rsplit("|", 1)[-1] == name]
    if not matches:
        raise RuntimeError("Could not find the '{}' group in the scene.".format(name))
    if len(matches) > 1:
        raise RuntimeError(
            "More than one '{}' group exists; rename or remove the duplicates first.".format(name)
        )
    mesh_shapes = cmds.listRelatives(
        matches[0], allDescendents=True, type="mesh", noIntermediate=True, fullPath=True
    ) or []
    if not mesh_shapes:
        raise RuntimeError("The '{}' group contains no polygon meshes.".format(name))
    return matches[0]


def _export_group_obj(transform, output_path, exclude_names=()):
    """Export all polygon descendants of a group as one OBJ."""
    plugin_name = "objExport"
    try:
        if not cmds.pluginInfo(plugin_name, query=True, loaded=True):
            cmds.loadPlugin(plugin_name, quiet=True)
    except RuntimeError as error:
        raise RuntimeError("Maya's OBJ export plug-in could not be loaded: {}".format(error))

    export_nodes = []
    for shape in cmds.listRelatives(
        transform, allDescendents=True, type="mesh", noIntermediate=True, fullPath=True
    ) or []:
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if not parents:
            continue
        parent = parents[0]
        leaf_name = parent.rsplit("|", 1)[-1]
        if leaf_name in exclude_names:
            continue
        siblings = cmds.listRelatives(
            parent, shapes=True, type="mesh", noIntermediate=True, fullPath=True
        )
        # Transfer Maps left its search cage in older scenes, as an extra shape.
        cages = [
            sibling
            for sibling in siblings
            if cmds.attributeQuery(
                "surfaceSamplingEnvelope", node=sibling, exists=True
            )
        ]
        if shape in cages:
            continue
        node = shape if cages else parent
        if node not in export_nodes:
            export_nodes.append(node)
    if not export_nodes:
        raise RuntimeError("The '{}' group contains no polygon meshes.".format(transform))

    previous_selection = cmds.ls(selection=True, long=True) or []
    try:
        cmds.select(export_nodes, replace=True)
        cmds.file(
            output_path,
            force=True,
            options="groups=1;ptgroups=1;materials=0;smoothing=1;normals=1",
            type="OBJexport",
            exportSelected=True,
        )
    finally:
        if previous_selection:
            cmds.select(previous_selection, replace=True)
        else:
            cmds.select(clear=True)
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("Maya did not create the OBJ export: {}".format(output_path))


def _write_script_editor_line(line):
    message = line.rstrip()
    if not message:
        return
    if message.lower().startswith(("gpu baker error:", "traceback")):
        cmds.warning("[GPU Normal Baker] {}".format(message))
    else:
        print("[GPU Normal Baker] {}".format(message))


def _finish_job(return_code, output_path, temp_folder):
    global _ACTIVE_JOB
    if return_code == 0:
        print("[GPU Normal Baker] Bake completed: {}".format(output_path))
        try:
            from characters.baking.texture_viewer import show_texture_viewer

            show_texture_viewer([("Normal Map", output_path)])
        except Exception as error:
            cmds.warning(
                "[GPU Normal Baker] Could not open texture viewer: {}".format(error)
            )
    else:
        cmds.warning(
            "[GPU Normal Baker] Baker exited with code {}. See the preceding "
            "Script Editor output for details.".format(return_code)
        )
    if cmds.window(WINDOW_NAME, exists=True):
        if cmds.button(BAKE_BUTTON, exists=True):
            cmds.button(BAKE_BUTTON, edit=True, enable=True, label="Bake Normal Map")
    shutil.rmtree(temp_folder, ignore_errors=True)
    _ACTIVE_JOB = None


def _launch_worker(command, output_path, temp_folder):
    global _ACTIVE_JOB
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1,
            cwd=os.path.dirname(_baker_path()),
        )
        _ACTIVE_JOB = process
    except OSError as error:
        shutil.rmtree(temp_folder, ignore_errors=True)
        error_message = str(error)
        maya.utils.executeDeferred(
            lambda message=error_message: _show_error(
                "Could not start the GPU baker", message
            )
        )
        return

    def read_output():
        for line in process.stdout:
            maya.utils.executeDeferred(
                lambda text=line: _write_script_editor_line(text)
            )
        return_code = process.wait()
        maya.utils.executeDeferred(
            lambda code=return_code: _finish_job(code, output_path, temp_folder)
        )

    threading.Thread(target=read_output, name="VFS-GPUBaker", daemon=True).start()


def _show_error(title, message):
    cmds.confirmDialog(
        title=title,
        message=message,
        button=["OK"],
        defaultButton="OK",
        icon="critical",
    )


def _start_bake(*_):
    global _ACTIVE_JOB
    if _ACTIVE_JOB is not None:
        cmds.warning("[GPU Normal Baker] A bake is already running.")
        return

    temp_folder = None
    try:
        high_transform, low_transform = _selected_mesh_transforms()
        python_command = _system_python_command()
        _check_baker_dependencies(python_command)
        baker = _baker_path()
        if not os.path.isfile(baker):
            raise RuntimeError("Could not find gpu_baker.py: {}".format(baker))

        output_path = cmds.fileDialog2(
            fileMode=0,
            dialogStyle=2,
            caption="Save Tangent-Space Normal Map",
            fileFilter="16-bit PNG (*.png);;OpenEXR (*.exr)",
            okCaption="Bake",
        )
        if not output_path:
            return
        output_path = output_path[0]
        if not os.path.splitext(output_path)[1]:
            output_path += ".png"

        resolution = int(cmds.optionMenu(RESOLUTION_MENU, query=True, value=True))
        ray_distance = float(cmds.floatField(RAY_DISTANCE_FIELD, query=True, value=True))
        flip_y = cmds.checkBox(FLIP_GREEN_CHECKBOX, query=True, value=True)
        temp_folder = tempfile.mkdtemp(prefix="vfs_gpu_bake_")
        high_obj = os.path.join(temp_folder, "high.obj")
        low_obj = os.path.join(temp_folder, "low.obj")

        _export_selected_obj(high_transform, high_obj)
        _export_selected_obj(low_transform, low_obj)

        command = python_command + [
            baker,
            "--high",
            high_obj,
            "--low",
            low_obj,
            "--out",
            output_path,
            "--res",
            str(resolution),
            "--ray_dist",
            str(ray_distance),
            "--padding",
            "16",
            "--flip_y" if flip_y else "--no_flip_y",
        ]
        cmds.button(BAKE_BUTTON, edit=True, enable=False, label="Baking...")
        print(
            "[GPU Normal Baker] Exported high '{}' and low '{}'.".format(
                high_transform, low_transform
            )
        )
        _launch_worker(command, output_path, temp_folder)
    except Exception as error:
        if temp_folder:
            shutil.rmtree(temp_folder, ignore_errors=True)
        _show_error("GPU Normal Baker", str(error))


def require_baker():
    """Return the baker's Python command, or raise if it is not ready to bake."""
    python_command = _system_python_command()
    _check_baker_dependencies(python_command)
    return python_command


def bake_groups(
    python_command,
    high_group,
    low_group,
    output_path,
    resolution,
    antialiasing,
    is_canceled,
):
    """Bake one group onto another and wait for the result.

    ``antialiasing`` is the sample grid per pixel: 1, 2, 4 or 8. Returns False
    if ``is_canceled`` became true before the bake finished.
    """
    temp_folder = tempfile.mkdtemp(prefix="vfs_gpu_bake_")
    try:
        high_obj = os.path.join(temp_folder, "high.obj")
        low_obj = os.path.join(temp_folder, "low.obj")
        _export_group_obj(
            high_group,
            high_obj,
            exclude_names={
                "BAKE_NM_UV_PLANE",
                "BAKE_NM_UV_PLANE2",
                "BAKE_NM_UV_PLANES",
            },
        )
        _export_group_obj(low_group, low_obj)

        command = python_command + [
            _baker_path(),
            "--high", high_obj,
            "--low", low_obj,
            "--out", output_path,
            "--res", str(resolution),
            "--ray_dist", "10.0",
            "--u_max", "0.5",
            "--padding", "0",
            "--aa", str(antialiasing),
            "--flip_y",
        ]
        print(
            "[GPU Normal Baker] Starting {0} x {0} bake ({1}x{1} antialiasing): "
            "high='{2}', low='{3}', output='{4}'.".format(
                resolution, antialiasing, high_group, low_group, output_path
            )
        )
        return _run_baker(command, is_canceled)
    finally:
        shutil.rmtree(temp_folder, ignore_errors=True)


def _run_baker(command, is_canceled):
    """Run the baker, echoing its output. Returns False if it was canceled."""
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        bufsize=1,
        cwd=os.path.dirname(_baker_path()),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    lines = queue.Queue()

    def read_output():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=read_output, name="VFS-GPUBaker", daemon=True).start()

    last_line = ""
    error_line = ""
    while True:
        if is_canceled():
            # The Python launcher may run the baker as a child, so end both.
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            process.wait()
            return False
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            continue
        if line is None:
            break
        _write_script_editor_line(line)
        last_line = line.strip() or last_line
        if line.startswith("GPU baker error:"):
            error_line = line.strip()

    return_code = process.wait()
    if return_code:
        raise RuntimeError(
            error_line
            or "The GPU baker stopped with code {}. {}".format(return_code, last_line)
        )
    return True


def show_ui():
    """Create the Maya shelf tool window."""
    if cmds.window(WINDOW_NAME, exists=True):
        cmds.deleteUI(WINDOW_NAME)

    cmds.window(
        WINDOW_NAME,
        title="GPU Normal Map Baker",
        sizeable=False,
        widthHeight=(330, 190),
    )
    cmds.columnLayout(adjustableColumn=True, rowSpacing=7, columnOffset=("both", 10))
    cmds.text(
        label="Select High-Poly, then Low-Poly mesh before baking.",
        align="left",
        height=26,
    )
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnWidth2=(118, 190))
    cmds.text(label="Resolution", align="left")
    cmds.optionMenu(RESOLUTION_MENU)
    for value in ("512", "1024", "2048", "4096"):
        cmds.menuItem(label=value)
    cmds.optionMenu(RESOLUTION_MENU, edit=True, value="2048")
    cmds.setParent("..")

    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2, columnWidth2=(118, 190))
    cmds.text(label="Ray Distance", align="left")
    cmds.floatField(
        RAY_DISTANCE_FIELD,
        value=1.0,
        minValue=0.0001,
        precision=4,
    )
    cmds.setParent("..")
    cmds.checkBox(
        FLIP_GREEN_CHECKBOX,
        label="Flip green channel (Unreal / DirectX)",
        value=True,
    )
    cmds.button(
        BAKE_BUTTON,
        label="Bake Normal Map",
        height=34,
        command=_start_bake,
    )
    cmds.showWindow(WINDOW_NAME)
    return WINDOW_NAME


if __name__ == "__main__":
    show_ui()
