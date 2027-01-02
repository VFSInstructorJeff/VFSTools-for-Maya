"""Headless Noesis and Blender processing for the SF6 geometry workflow."""

import contextlib
import importlib
import os
import subprocess
import sys
import tempfile
import threading
import time


FBX_FILENAME = "esf005_001_02.mesh.fbx"
MESH_FILENAME = "esf005_001_02.mesh.230110883"
MDF_FILENAME = "esf005_001_02_v00.mdf2.31"
NOESIS_ESTIMATE_SECONDS = 3
BLENDER_ESTIMATE_SECONDS = 8


class SF6GeometryCancelled(Exception):
    """Raised when the user cancels a running geometry process."""


def _required_file(path, label):
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("{} not found: {}".format(label, path))
    if os.path.getsize(path) == 0:
        raise RuntimeError("{} is empty: {}".format(label, path))
    return path


def _required_directory(path, label):
    if not path:
        raise FileNotFoundError("Select the {} folder first.".format(label))
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise FileNotFoundError("{} folder not found: {}".format(label, path))
    return path


def _resolve_noesis_exe(path):
    if not path:
        raise FileNotFoundError("Select the Noesis installation folder first.")
    path = os.path.abspath(path)
    if os.path.isdir(path):
        path = os.path.join(path, "Noesis.exe")
    return _required_file(path, "Noesis.exe")


def _resolve_blender_exe(path):
    if not path:
        raise FileNotFoundError("Select blender.exe first.")
    path = os.path.abspath(path)
    if os.path.isdir(path):
        path = os.path.join(path, "blender.exe")
    return _required_file(path, "blender.exe")


def _terminate_process(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _run_process(
    command,
    working_directory,
    label,
    is_cancel_requested,
    pump_events,
    log_fn,
):
    if is_cancel_requested():
        raise SF6GeometryCancelled()

    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = subprocess.Popen(
            command,
            cwd=working_directory,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=no_window,
        )
    except OSError as error:
        raise RuntimeError("Could not start {}: {}".format(label, error)) from error

    output_lines = []

    def _drain_output():
        for raw_line in process.stdout:
            line = raw_line.rstrip()
            if line:
                output_lines.append(line)
                log_fn("  [{}] {}".format(label, line))

    reader = threading.Thread(target=_drain_output, daemon=True)
    reader.start()
    try:
        while process.poll() is None:
            if is_cancel_requested():
                _terminate_process(process)
                raise SF6GeometryCancelled()
            pump_events()
            time.sleep(0.05)
        reader.join()
        if process.returncode != 0:
            details = "\n".join(output_lines[-10:])
            raise RuntimeError(
                "{} failed with exit code {}.{}".format(
                    label,
                    process.returncode,
                    "\n" + details if details else "",
                )
            )
    finally:
        _terminate_process(process)
        reader.join()
        if process.stdout is not None:
            process.stdout.close()


def _verify_output(path, label):
    if not os.path.isfile(path):
        raise RuntimeError("{} did not create '{}'.".format(label, path))
    if os.path.getsize(path) == 0:
        raise RuntimeError("{} created an empty file: {}".format(label, path))


def _run_blender_script(
    blender_exe,
    script_path,
    input_path,
    mdf_path,
    output_path,
    cancel_requested,
    pump_events,
    log_fn,
):
    command = [
        blender_exe,
        "--background",
        "--python",
        script_path,
        "--",
        "--input",
        input_path,
        "--mdf",
        mdf_path,
        "--output",
        output_path,
    ]
    _run_process(
        command,
        os.path.dirname(blender_exe),
        "Blender",
        cancel_requested,
        pump_events,
        log_fn,
    )
    _verify_output(output_path, "Blender RE Mesh export")


def run_sf6_geometry(
    noesis_install_dir,
    blender_exe,
    fbx_dir,
    mod_dir,
    run_noesis,
    run_blender,
    start_stage,
    complete_stage,
    is_cancel_requested,
    pump_events,
    log_fn,
):
    """Run selected SF6 geometry stages, staging files before replacing outputs."""
    if not run_noesis and not run_blender:
        raise ValueError("Select at least one SF6 geometry step.")

    fbx_dir = _required_directory(fbx_dir, "FBX")
    if run_blender:
        mod_dir = _required_directory(mod_dir, "MOD")
        mdf_path = os.path.join(mod_dir, MDF_FILENAME)
    else:
        mod_dir = ""
        mdf_path = ""
    intermediate_path = os.path.join(fbx_dir, MESH_FILENAME)
    script_path = os.path.abspath(__file__)

    noesis_exe = None
    if run_noesis:
        noesis_exe = _resolve_noesis_exe(noesis_install_dir)
        fbx_path = _required_file(os.path.join(fbx_dir, FBX_FILENAME), "FBX input")
        injection_path = _required_file(intermediate_path, "Noesis injection mesh")
    if run_blender:
        blender_exe = _resolve_blender_exe(blender_exe)
        _required_file(mdf_path, "SF6 MDF")
        if not run_noesis:
            _required_file(intermediate_path, "Noesis mesh input")

    noesis_output = None
    blender_output = None
    blender_input = intermediate_path

    with contextlib.ExitStack() as temporary_directories:
        if run_noesis:
            noesis_temp_dir = temporary_directories.enter_context(
                tempfile.TemporaryDirectory(
                    prefix="sf6_geometry_noesis_", dir=fbx_dir
                )
            )
            noesis_output = os.path.join(noesis_temp_dir, MESH_FILENAME)
            noesis_command = [
                noesis_exe,
                "?cmode",
                fbx_path,
                noesis_output,
                "-meshfile",
                injection_path,
            ]
            start_stage(
                "sf6_geometry_noesis",
                NOESIS_ESTIMATE_SECONDS,
                "Baseline timing (~{}s)".format(NOESIS_ESTIMATE_SECONDS),
                "Converting the FBX and injecting the matching MESH with Noesis",
            )
            _run_process(
                noesis_command,
                os.path.dirname(noesis_exe),
                "Noesis",
                is_cancel_requested,
                pump_events,
                log_fn,
            )
            _verify_output(noesis_output, "Noesis mesh conversion")
            complete_stage("sf6_geometry_noesis")
            blender_input = noesis_output

        if run_blender:
            blender_temp_dir = temporary_directories.enter_context(
                tempfile.TemporaryDirectory(
                    prefix="sf6_geometry_blender_", dir=mod_dir
                )
            )
            blender_output = os.path.join(blender_temp_dir, MESH_FILENAME)
            start_stage(
                "sf6_geometry_blender",
                BLENDER_ESTIMATE_SECONDS,
                "Baseline timing (~{}s)".format(BLENDER_ESTIMATE_SECONDS),
                "Importing and exporting the RE Mesh with Blender",
            )
            _run_blender_script(
                blender_exe,
                script_path,
                blender_input,
                mdf_path,
                blender_output,
                is_cancel_requested,
                pump_events,
                log_fn,
            )
            complete_stage("sf6_geometry_blender")

        if is_cancel_requested():
            raise SF6GeometryCancelled()

        if noesis_output:
            os.replace(noesis_output, intermediate_path)
            log_fn(
                "[SF6 Geometry] Updated Noesis intermediate: {}".format(
                    intermediate_path
                )
            )
        if blender_output:
            mod_output = os.path.join(mod_dir, MESH_FILENAME)
            os.replace(blender_output, mod_output)
            log_fn("[SF6 Geometry] Updated MOD mesh: {}".format(mod_output))


def _run_blender_import_export(input_path, mdf_path, output_path):
    bpy = importlib.import_module("bpy")

    if not hasattr(bpy.ops, "re_mesh") or not hasattr(
        bpy.ops.re_mesh, "importfile"
    ):
        raise RuntimeError("The RE Mesh Editor add-on is not enabled in Blender.")
    if not hasattr(bpy.ops.re_mesh, "exportfile"):
        raise RuntimeError("The RE Mesh Editor export operator is unavailable.")

    addon_preferences = None
    for addon in bpy.context.preferences.addons:
        if hasattr(addon.preferences, "textureCachePath") and hasattr(
            addon.preferences, "showConsole"
        ):
            addon_preferences = addon.preferences
            break
    if addon_preferences is None:
        raise RuntimeError("Could not find the RE Mesh Editor add-on preferences.")
    # The add-on's optional console toggle crashes under Blender --background.
    addon_preferences.showConsole = False

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    print("Removing Blender startup objects.", flush=True)
    result = bpy.ops.re_mesh.importfile(
        directory=os.path.dirname(input_path),
        files=[{"name": os.path.basename(input_path)}],
        mdfPath=mdf_path,
        loadMaterials=True,
        loadMDFData=True,
        createCollections=True,
        mergeGroups=False,
        rotate90=True,
    )
    if "FINISHED" not in result:
        raise RuntimeError("The RE Mesh Editor could not import the Noesis mesh.")
    print("Imported Noesis mesh and MDF references.", flush=True)

    collection_name = bpy.context.scene.get("REMeshLastImportedCollection", "")
    collection = bpy.data.collections.get(collection_name)
    if collection is None or not any(
        obj.type == "MESH" for obj in collection.all_objects
    ):
        raise RuntimeError("Blender did not import any RE Mesh geometry.")

    result = bpy.ops.re_mesh.exportfile(
        filepath=output_path,
        filename_ext=".230110883",
        targetCollection=collection.name,
    )
    if "FINISHED" not in result:
        raise RuntimeError("The RE Mesh Editor could not export the MOD mesh.")
    print("Exported SF6 RE Mesh.", flush=True)


def _blender_arguments(argv):
    if "--" not in argv:
        return []
    return argv[argv.index("--") + 1 :]


def main():
    import argparse
    import traceback

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--mdf", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(_blender_arguments(sys.argv))

    try:
        _run_blender_import_export(
            os.path.abspath(args.input),
            os.path.abspath(args.mdf),
            os.path.abspath(args.output),
        )
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)


if __name__ == "__main__":
    main()
