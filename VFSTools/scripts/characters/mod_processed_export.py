"""Automate headless Noesis SF6 texture export (.exr -> .241101895) and copy to mod folder.

Adds / runs as the ``MOD_Processed`` shelf button on Maya's ``VFS_Characters`` shelf.

Uses Noesis ``?cmode`` with ``-b`` (batch mode supported by ``fmt_RE_MESH.py``) so the
"Choose a tex file to inject" dialog is skipped automatically and the matching original
``.tex.241101895`` file in the source directory is injected silently.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading

# ---------------------------------------------------------------------------
# Configuration (raw strings handle spaces and [ ] brackets safely)
# ---------------------------------------------------------------------------
SOURCE_DIR = (
    r"E:\SF6_MODS\2_MOD_FILES\2025_SF6_Manon_ESF005_90s_Style"
    r"\[08]_RE_EXPORT_FILES\[02]_TEXTURES\[02]_MOD\PRODUCT\000\02"
)
DEST_DIR = (
    r"E:\SF6_MODS\[1] MOD TOOLS\[4]_FLUFFY_MOD_MANAGER_(mod_changer)"
    r"\Games\SF6\Mods\MANON_[C1]_90's_Style_by_KragaPhan"
    r"\natives\stm\product\model\esf\esf005\000\02"
)
NOESIS_EXE = (
    r"E:\SF6_MODS\[1] MOD TOOLS\[3]_NOESIS_(model_viewer)\noesisv4474\Noesis.exe"
)

TARGET_FILES = (
    "esf005_000_02_hair_1_cmask.tex.exr",
    "esf005_000_02_hair_albd.tex.exr",
    "esf005_000_02_hair_atos.tex.exr",
    "esf005_000_02_hair_nrrc.tex.exr",
)

SF6_TEX_EXT = ".241101895"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _output_filename(exr_filename: str) -> str:
    """Convert ``name.tex.exr`` -> ``name.tex.241101895`` (no ``out`` suffix)."""
    stem = exr_filename[:-4] if exr_filename.lower().endswith(".exr") else exr_filename
    return f"{stem}{SF6_TEX_EXT}"


def _log(msg: str) -> None:
    try:
        import maya.utils

        maya.utils.executeDeferred(lambda m=msg: print(m))
    except ImportError:
        print(msg, flush=True)


def _warn(msg: str) -> None:
    try:
        import maya.cmds as cmds
        import maya.utils

        maya.utils.executeDeferred(lambda m=msg: cmds.warning(m))
    except ImportError:
        print(f"WARNING: {msg}", flush=True)


def _in_view_message(msg: str, stay_ms: int = 2500) -> None:
    try:
        import maya.cmds as cmds
        import maya.utils

        maya.utils.executeDeferred(
            lambda m=msg, t=stay_ms: cmds.inViewMessage(
                msg=m, pos="topCenter", fade=True, fadeStayTime=t
            )
        )
    except ImportError:
        pass


def _resolve_noesis_exe(noesis_install_dir: str | None = None) -> str:
    if noesis_install_dir:
        candidate = os.path.join(noesis_install_dir, "Noesis.exe")
        if os.path.isfile(candidate):
            return candidate
        if os.path.isfile(noesis_install_dir):
            return noesis_install_dir
        raise FileNotFoundError(f"Noesis.exe not found in: {noesis_install_dir}")
    return NOESIS_EXE


def convert_textures_noesis(
    noesis_install_dir: str | None = None,
    export_dir: str | None = None,
    log_fn=None,
) -> list[tuple[str, str]]:
    """Run only the headless Noesis EXR -> SF6 .241101895 conversion step."""
    emit = log_fn or _log
    noesis_exe = _resolve_noesis_exe(noesis_install_dir)
    src_dir = export_dir or SOURCE_DIR

    if not os.path.isfile(noesis_exe):
        raise FileNotFoundError(f"Noesis executable not found: {noesis_exe}")
    if not os.path.isdir(src_dir):
        raise FileNotFoundError(f"Noesis export directory not found: {src_dir}")

    exported_paths = []
    for exr_name in TARGET_FILES:
        src_exr = os.path.join(src_dir, exr_name)
        if not os.path.isfile(src_exr):
            raise FileNotFoundError(f"Input EXR not found: {src_exr}")

        out_name = _output_filename(exr_name)
        dst_tex = os.path.join(src_dir, out_name)

        # Explicitly pass target .tex.241101895 path and -b (batch/no-prompt)
        # so fmt_RE_MESH.py injects the matching original silently without appending "out".
        cmd = [noesis_exe, "?cmode", src_exr, dst_tex, "-b"]
        emit(f"[MOD_Processed] Exporting: {exr_name} -> {out_name}")

        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_NO_WINDOW,
        )
        if proc.stdout and proc.stdout.strip():
            for line in proc.stdout.strip().splitlines():
                emit(f"  [Noesis] {line}")

        if proc.returncode != 0:
            raise RuntimeError(
                f"Noesis failed on '{exr_name}' with exit code {proc.returncode}."
            )

        # Safety cleanup: if Noesis ever writes .texout.241101895, rename it cleanly.
        texout_name = out_name.replace(".tex.", ".texout.")
        texout_path = os.path.join(src_dir, texout_name)
        if os.path.isfile(texout_path):
            os.replace(texout_path, dst_tex)

        if not os.path.isfile(dst_tex):
            raise FileNotFoundError(f"Expected exported file missing: {dst_tex}")

        exported_paths.append((out_name, dst_tex))
        emit(f"[MOD_Processed] OK: {dst_tex}")

    return exported_paths


def copy_textures_to_mod(
    export_dir: str | None = None,
    mod_dir: str | None = None,
    log_fn=None,
) -> list[str]:
    """Run only the file copy step: copy the 4 .241101895 textures to the mod folder."""
    emit = log_fn or _log
    src_dir = export_dir or SOURCE_DIR
    dst_dir = mod_dir or DEST_DIR

    if not os.path.isdir(src_dir):
        raise FileNotFoundError(f"Noesis export directory not found: {src_dir}")
    os.makedirs(dst_dir, exist_ok=True)

    emit(f"[MOD_Processed] Copying {len(TARGET_FILES)} file(s) to mod folder:")
    emit(f"  {dst_dir}")
    copied = []
    for exr_name in TARGET_FILES:
        out_name = _output_filename(exr_name)
        src_tex = os.path.join(src_dir, out_name)
        if not os.path.isfile(src_tex):
            raise FileNotFoundError(f"Converted texture not found to copy: {src_tex}")
        mod_dst = os.path.join(dst_dir, out_name)
        shutil.copy2(src_tex, mod_dst)
        copied.append(mod_dst)
        emit(f"[MOD_Processed] Copied: {mod_dst}")
    return copied


def _run_export() -> None:
    convert_textures_noesis()
    copy_textures_to_mod()
    _log("TASK COMPLETED")
    _in_view_message("MOD_Processed: TASK COMPLETED", stay_ms=2500)


def run_mod_processed(async_mode: bool = True) -> None:
    """Entry point for the Maya ``MOD_Processed`` shelf button."""
    _in_view_message("MOD_Processed: Starting Noesis export...", stay_ms=1500)

    def _worker() -> None:
        try:
            _run_export()
        except Exception as error:
            _warn(f"[MOD_Processed] Failed: {error}")
            _in_view_message("MOD_Processed: FAILED (see Script Editor)", stay_ms=3000)

    if async_mode:
        threading.Thread(target=_worker, name="VFS-MODProcessed", daemon=True).start()
    else:
        _worker()


if __name__ == "__main__":
    run_mod_processed(async_mode=False)
