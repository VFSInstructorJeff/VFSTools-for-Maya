#!/usr/bin/env python3
"""Headless Substance 3D Designer pipeline for repacking hair card textures.

Updates ``Hair_Texture_Repacking_06.sbs`` (graph ``HairTextureRepacking``):
    - Detaches and removes old bitmap nodes/resources connected to:
        * ColorVariationPortal -> SF6_ALBD_ColorVariation.exr
        * OpacityPortal        -> SF6_ALBD_Alpha.exr
        * NormalMapPortal      -> SF6_NRRC_NormalDX.tif
    - Updates the .sbs resource files (including ``.resources/`` external copies),
      saves a ``.bak`` safety backup, and overwrites the updated ``.sbs``.
    - Cooks the graph to a temporary ``.sbsar`` via ``sbscooker.exe``.
    - Renders all enabled outputs via ``sbsrender.exe`` respecting the graph's
      saved ``export/fromGraph/*`` metadata (destination, extension, pattern).
    - Uses Substance Automation Toolkit (``pysbs``) automatically if installed;
      otherwise uses Substance Designer's built-in XML + CLI tools out of the box.

Usage:
    python sp_export_hair_repack.py
"""

from __future__ import annotations

import copy
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SD_INSTALL_DIR = Path(r"C:\Program Files\Adobe\Adobe Substance 3D Designer")

TEXTURE_DIR = Path(
    r"E:\SF6_MODS\2_MOD_FILES\2025_SF6_Manon_ESF005_90s_Style"
    r"\[08]_RE_EXPORT_FILES\[02]_TEXTURES\[03]_HAIR_RENDERS"
)
DESIGNER_DIR = Path(
    r"E:\SF6_MODS\2_MOD_FILES\2025_SF6_Manon_ESF005_90s_Style"
    r"\[05]_DESIGNER_FILES\Hair_Texture_Repacking"
)

SBS_FILE = DESIGNER_DIR / "Hair_Texture_Repacking_06.sbs"
TARGET_GRAPH_NAME = "HairTextureRepacking"

PORTAL_TEXTURE_MAP: List[Tuple[str, str]] = [
    ("ColorVariationPortal", "SF6_ALBD_ColorVariation.exr"),
    ("OpacityPortal", "SF6_ALBD_Alpha.exr"),
    ("NormalMapPortal", "SF6_NRRC_NormalDX.tif"),
]


# ---------------------------------------------------------------------------
# Tool Detection
# ---------------------------------------------------------------------------
def _find_sd_cli(install_dir: Path) -> Dict[str, Optional[Path]]:
    """Locate Substance 3D Designer CLI executables."""
    tools: Dict[str, Optional[Path]] = {}
    for name in ("sbscooker.exe", "sbsrender.exe", "sbsmutator.exe", "sbsupdater.exe"):
        candidate = install_dir / name
        tools[name] = candidate if candidate.is_file() else None
    missing = [k for k in ("sbscooker.exe", "sbsrender.exe") if tools[k] is None]
    if missing:
        raise FileNotFoundError(
            f"Missing required Substance Designer CLI tool(s) in {install_dir}: {missing}"
        )
    return tools


def _has_pysbs() -> bool:
    try:
        import pysbs  # noqa: F401

        return True
    except ImportError:
        return False


def _sd_packages_dir(install_dir: Path) -> Optional[Path]:
    candidate = install_dir / "resources" / "packages"
    return candidate if candidate.is_dir() else None


# ---------------------------------------------------------------------------
# .sbs XML Helpers
# ---------------------------------------------------------------------------
def _collect_existing_uids(root: ET.Element) -> set:
    uids = set()
    for el in root.iter("uid"):
        val = el.attrib.get("v")
        if val and val.isdigit():
            uids.add(int(val))
    return uids


def _alloc_uid(used_uids: set) -> str:
    new_uid = (max(used_uids) + 1) if used_uids else 1600000000
    while new_uid in used_uids:
        new_uid += 1
    used_uids.add(new_uid)
    return str(new_uid)


def _find_resources_group(root: ET.Element) -> ET.Element:
    for grp in root.iter("group"):
        ident = grp.find("identifier")
        if ident is not None and ident.attrib.get("v") == "Resources":
            content = grp.find("content")
            if content is None:
                content = ET.SubElement(grp, "content")
            return content
    # Fallback: package <content>
    content = root.find("content")
    if content is None:
        raise RuntimeError("Could not find <content> section in .sbs file.")
    return content


def _find_target_graph(root: ET.Element, graph_name: str) -> ET.Element:
    for g in root.iter("graph"):
        ident = g.find("identifier")
        if ident is not None and ident.attrib.get("v") == graph_name:
            return g
    raise RuntimeError(f"Graph '{graph_name}' not found in {SBS_FILE.name}.")


def _find_portal_node(graph: ET.Element, portal_name: str) -> ET.Element:
    for cn in graph.findall("./compNodes/compNode"):
        uid_el = cn.find("userId")
        if uid_el is not None and uid_el.attrib.get("v") == portal_name:
            return cn
    raise RuntimeError(
        f"Portal node '{portal_name}' not found in graph '{TARGET_GRAPH_NAME}'."
    )


def _extract_res_identifier(resource_path: str) -> Optional[str]:
    # Format: pkg:///Resources/<RES_ID>?dependency=12345
    match = re.search(r"pkg:///Resources/([^?]+)", resource_path)
    if match:
        return match.group(1)
    match = re.search(r"pkg:///([^?]+)", resource_path)
    return match.group(1) if match else None


def _is_resource_referenced(root: ET.Element, res_id: str) -> bool:
    needle = f"Resources/{res_id}?"
    needle_alt = f"Resources/{res_id}\""
    for p in root.iter("constantValueString"):
        val = p.attrib.get("v", "")
        if needle in val or val.endswith(f"Resources/{res_id}") or needle_alt in val:
            return True
    return False


def _make_unique_res_id(root: ET.Element, base_stem: str) -> str:
    existing = {
        res.find("identifier").attrib.get("v")
        for res in root.iter("resource")
        if res.find("identifier") is not None
    }
    if base_stem not in existing:
        return base_stem
    idx = 1
    while f"{base_stem}_{idx}" in existing:
        idx += 1
    return f"{base_stem}_{idx}"


def _relative_filepath(sbs_dir: Path, target_file: Path) -> str:
    try:
        rel = os.path.relpath(str(target_file), str(sbs_dir))
    except ValueError:
        rel = str(target_file)
    return rel.replace("\\", "/")


def _get_graph_export_settings(graph: ET.Element, fallback_dir: Path) -> Dict[str, object]:
    """Read saved ``export/fromGraph/*`` options and graph output labels."""
    options: Dict[str, str] = {}
    for opt in graph.findall("./options/option"):
        n = opt.find("name")
        v = opt.find("value")
        if n is not None and v is not None:
            options[n.attrib.get("v", "")] = v.attrib.get("v", "")

    dest_raw = options.get("export/fromGraph/destination", "").strip()
    destination = Path(dest_raw) if dest_raw else fallback_dir
    extension = options.get("export/fromGraph/extension", "exr").strip().lstrip(".")
    pattern = options.get("export/fromGraph/pattern", "$(label)").strip() or "$(label)"

    parent_size = (12, 12)
    raw_parent_size = options.get("defaultParentSize", "").strip().lower()
    if "x" in raw_parent_size:
        parts = raw_parent_size.split("x", 1)
        if parts[0].strip().isdigit() and parts[1].strip().isdigit():
            parent_size = (int(parts[0].strip()), int(parts[1].strip()))

    outputs: List[Dict[str, str]] = []
    for go in graph.findall("./graphOutputs/graphoutput"):
        ident_el = go.find("identifier")
        if ident_el is None:
            continue
        ident = ident_el.attrib.get("v", "")
        enabled_str = options.get(f"export/fromGraph/outputs/{ident}", "true").lower()
        if enabled_str not in ("true", "1", "yes"):
            continue
        label_el = go.find("./attributes/label")
        label = label_el.attrib.get("v", ident) if label_el is not None else ident
        out_name = pattern.replace("$(label)", label).replace("$(identifier)", ident)
        colorspace = options.get(f"export/fromGraph/outputsColorspace/{ident}", "")
        outputs.append(
            {
                "identifier": ident,
                "label": label,
                "output_name": out_name,
                "colorspace": colorspace,
            }
        )

    return {
        "destination": destination,
        "extension": extension,
        "pattern": pattern,
        "parent_size": parent_size,
        "outputs": outputs,
    }


# ---------------------------------------------------------------------------
# Headless .sbs Portal Rewiring (XML Engine)
# ---------------------------------------------------------------------------
def update_sbs_portals(
    sbs_path: Path,
    texture_dir: Path,
    graph_name: str,
    portal_map: List[Tuple[str, str]],
) -> Dict[str, object]:
    """Detach old bitmaps, import new textures, rewire portals, and save ``.sbs``."""
    print(f"[Step 2] Parsing SBS: {sbs_path}")
    tree = ET.parse(str(sbs_path))
    root = tree.getroot()
    graph = _find_target_graph(root, graph_name)
    comp_nodes_el = graph.find("compNodes")
    if comp_nodes_el is None:
        raise RuntimeError(f"Graph '{graph_name}' has no <compNodes> element.")
    res_content_el = _find_resources_group(root)
    used_uids = _collect_existing_uids(root)

    # Ensure external copy directory (<sbs_stem>.resources) exists so sbscooker & Designer see fresh bytes
    resources_dir = sbs_path.parent / f"{sbs_path.stem}.resources"
    resources_dir.mkdir(parents=True, exist_ok=True)

    by_uid: Dict[str, ET.Element] = {}
    for cn in comp_nodes_el.findall("compNode"):
        u = cn.find("uid")
        if u is not None:
            by_uid[u.attrib.get("v", "")] = cn

    for step_idx, (portal_name, tex_filename) in enumerate(portal_map, start=3):
        tex_path = texture_dir / tex_filename
        print(f"[Step {step_idx}] Rewiring {portal_name} -> {tex_filename}")

        portal_node = _find_portal_node(graph, portal_name)
        conns_el = portal_node.find("connections")
        if conns_el is None:
            conns_el = ET.SubElement(portal_node, "connections")

        # Locate existing connected bitmap node
        old_conn_el = None
        for conn in conns_el.findall("connection"):
            ident = conn.find("identifier")
            if ident is not None and ident.attrib.get("v") == "input":
                old_conn_el = conn
                break

        old_gpos = None
        old_outputsize = None
        old_format = None
        old_dep_suffix = ""
        old_res_id = None

        if old_conn_el is not None:
            conn_ref = old_conn_el.find("connRef")
            old_bmp_uid = conn_ref.attrib.get("v", "") if conn_ref is not None else ""
            old_bmp_node = by_uid.get(old_bmp_uid)

            if old_bmp_node is not None:
                # Preserve node position and bitmap color/grayscale/size parameters
                old_gpos_el = old_bmp_node.find("./GUILayout/gpos")
                if old_gpos_el is not None:
                    old_gpos = old_gpos_el.attrib.get("v")

                for param in old_bmp_node.findall(
                    "./compImplementation/compFilter/parameters/parameter"
                ):
                    pname_el = param.find("name")
                    pname = pname_el.attrib.get("v", "") if pname_el is not None else ""
                    if pname == "bitmapresourcepath":
                        cv = param.find("./paramValue/constantValueString")
                        if cv is not None:
                            raw_path = cv.attrib.get("v", "")
                            old_res_id = _extract_res_identifier(raw_path)
                            if "?" in raw_path:
                                old_dep_suffix = "?" + raw_path.split("?", 1)[1]
                    elif pname == "outputsize":
                        cv = param.find("./paramValue/constantValueInt2")
                        if cv is not None:
                            old_outputsize = cv.attrib.get("v")
                    elif pname == "format":
                        cv = param.find("./paramValue/constantValueInt32")
                        if cv is not None:
                            old_format = cv.attrib.get("v")

                # Detach and delete the old bitmap node
                comp_nodes_el.remove(old_bmp_node)
                by_uid.pop(old_bmp_uid, None)
                print(f"  - Deleted old bitmap node uid={old_bmp_uid}")

            conns_el.remove(old_conn_el)

        # Remove orphaned old resource entry if no longer referenced elsewhere
        if old_res_id and not _is_resource_referenced(root, old_res_id):
            for res in list(res_content_el.findall("resource")):
                r_ident = res.find("identifier")
                if r_ident is not None and r_ident.attrib.get("v") == old_res_id:
                    res_content_el.remove(res)
                    print(f"  - Removed orphaned resource '{old_res_id}'")

        # Copy latest texture file into <sbs_stem>.resources/
        copied_tex = resources_dir / tex_filename
        shutil.copy2(str(tex_path), str(copied_tex))
        ext_copy_rel = f"{sbs_path.stem}.resources/{tex_filename}"
        src_rel = _relative_filepath(sbs_path.parent, tex_path)
        fmt = tex_path.suffix.lstrip(".").lower()

        # Create fresh package resource entry
        new_res_id = _make_unique_res_id(root, tex_path.stem)
        new_res_uid = _alloc_uid(used_uids)
        res_el = ET.SubElement(res_content_el, "resource")
        ET.SubElement(res_el, "identifier", {"v": new_res_id})
        ET.SubElement(res_el, "uid", {"v": new_res_uid})
        ET.SubElement(res_el, "type", {"v": "bitmap"})
        ET.SubElement(res_el, "colorSpace", {"v": "[use_embedded_profile]"})
        ET.SubElement(res_el, "format", {"v": fmt})
        ET.SubElement(res_el, "filepath", {"v": src_rel})
        source_el = ET.SubElement(res_el, "source")
        ext_el = ET.SubElement(source_el, "externalcopy")
        ET.SubElement(ext_el, "filename", {"v": ext_copy_rel})

        # Create fresh bitmap compNode preserving position, outputsize, and format
        new_bmp_uid = _alloc_uid(used_uids)
        new_out_uid = _alloc_uid(used_uids)
        new_res_path = f"pkg:///Resources/{new_res_id}{old_dep_suffix}"

        bmp_el = ET.SubElement(comp_nodes_el, "compNode")
        ET.SubElement(bmp_el, "uid", {"v": new_bmp_uid})
        gui_el = ET.SubElement(bmp_el, "GUILayout")
        ET.SubElement(gui_el, "gpos", {"v": old_gpos or "-600 0 0"})
        outs_el = ET.SubElement(bmp_el, "compOutputs")
        out_el = ET.SubElement(outs_el, "compOutput")
        ET.SubElement(out_el, "uid", {"v": new_out_uid})
        ET.SubElement(out_el, "comptype", {"v": "1"})
        impl_el = ET.SubElement(bmp_el, "compImplementation")
        filt_el = ET.SubElement(impl_el, "compFilter")
        ET.SubElement(filt_el, "filter", {"v": "bitmap"})
        params_el = ET.SubElement(filt_el, "parameters")

        p_res = ET.SubElement(params_el, "parameter")
        ET.SubElement(p_res, "name", {"v": "bitmapresourcepath"})
        ET.SubElement(p_res, "relativeTo", {"v": "0"})
        pv_res = ET.SubElement(p_res, "paramValue")
        ET.SubElement(pv_res, "constantValueString", {"v": new_res_path})

        if old_outputsize is not None:
            p_sz = ET.SubElement(params_el, "parameter")
            ET.SubElement(p_sz, "name", {"v": "outputsize"})
            ET.SubElement(p_sz, "relativeTo", {"v": "0"})
            pv_sz = ET.SubElement(p_sz, "paramValue")
            ET.SubElement(pv_sz, "constantValueInt2", {"v": old_outputsize})

        if old_format is not None:
            p_fmt = ET.SubElement(params_el, "parameter")
            ET.SubElement(p_fmt, "name", {"v": "format"})
            ET.SubElement(p_fmt, "relativeTo", {"v": "0"})
            pv_fmt = ET.SubElement(p_fmt, "paramValue")
            ET.SubElement(pv_fmt, "constantValueInt32", {"v": old_format})

        # Wire new bitmap node -> Portal input pin
        new_conn = ET.SubElement(conns_el, "connection")
        ET.SubElement(new_conn, "identifier", {"v": "input"})
        ET.SubElement(new_conn, "connRef", {"v": new_bmp_uid})

        by_uid[new_bmp_uid] = bmp_el
        print(f"  + Added resource '{new_res_id}' & bitmap uid={new_bmp_uid} -> {portal_name}")

    # Create safety backup before overwriting .sbs
    backup_path = sbs_path.with_suffix(sbs_path.suffix + ".bak")
    shutil.copy2(str(sbs_path), str(backup_path))
    print(f"[Step 6] Saved backup: {backup_path}")

    tree.write(str(sbs_path), encoding="utf-8", xml_declaration=True)
    print(f"[Step 6] Saved updated SBS: {sbs_path}")

    return _get_graph_export_settings(graph, sbs_path.parent)


# ---------------------------------------------------------------------------
# Headless Cook & Render (sbscooker.exe + sbsrender.exe)
# ---------------------------------------------------------------------------
def _run_cli(cmd: List[str], label: str) -> str:
    print(f"[{label}] Running: {' '.join(cmd)}")
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_NO_WINDOW,
    )
    if proc.stdout.strip():
        for line in proc.stdout.strip().splitlines():
            print(f"  [{label}] {line}")
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}.")
    return proc.stdout


def cook_and_render(
    tools: Dict[str, Optional[Path]],
    sbs_path: Path,
    graph_name: str,
    export_settings: Dict[str, object],
) -> List[Path]:
    """Cook ``.sbs`` to a temporary ``.sbsar`` and render all enabled outputs."""
    cooker = tools["sbscooker.exe"]
    renderer = tools["sbsrender.exe"]
    assert cooker is not None and renderer is not None

    dest_dir: Path = export_settings["destination"]  # type: ignore[assignment]
    extension: str = export_settings["extension"]  # type: ignore[assignment]
    parent_w, parent_h = export_settings.get("parent_size", (12, 12))  # type: ignore[misc]
    outputs: List[Dict[str, str]] = export_settings["outputs"]  # type: ignore[assignment]

    dest_dir.mkdir(parents=True, exist_ok=True)
    exported_files: List[Path] = []

    temp_dir = Path(tempfile.mkdtemp(prefix="vfs_sbs_cook_"))
    try:
        sbsar_name = sbs_path.stem
        sbsar_path = temp_dir / f"{sbsar_name}.sbsar"

        cook_cmd = [
            str(cooker),
            "--inputs",
            str(sbs_path),
            "--output-path",
            str(temp_dir),
            "--output-name",
            sbsar_name,
        ]
        packages_dir = _sd_packages_dir(SD_INSTALL_DIR)
        if packages_dir is not None:
            cook_cmd.extend(["--alias", f"sbs://{packages_dir.as_posix()}"])

        _run_cli(cook_cmd, "sbscooker")
        if not sbsar_path.is_file():
            raise RuntimeError(f"Expected cooked archive not found: {sbsar_path}")

        print(
            f"[Step 6] Rendering {len(outputs)} output(s) at parent size "
            f"{2 ** parent_w}x{2 ** parent_h} ($outputsize@{parent_w},{parent_h}) "
            f"to: {dest_dir}"
        )
        for out in outputs:
            ident = out["identifier"]
            out_name = out["output_name"]
            render_cmd = [
                str(renderer),
                "render",
                "--input",
                str(sbsar_path),
                "--input-graph",
                graph_name,
                "--input-graph-output",
                ident,
                "--set-value",
                f"$outputsize@{parent_w},{parent_h}",
                "--output-path",
                str(dest_dir),
                "--output-name",
                out_name,
                "--output-format",
                extension,
            ]
            if extension.lower() == "exr":
                render_cmd.extend(["--exr-format-compression", "zip"])
            _run_cli(render_cmd, f"sbsrender:{ident}")
            expected_file = dest_dir / f"{out_name}.{extension}"
            exported_files.append(expected_file)
            print(f"  -> Exported: {expected_file}")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return exported_files


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
def main(sbs_path: Optional[Path] = None) -> None:
    target_sbs = Path(sbs_path) if sbs_path else SBS_FILE
    print("=== SP Export: Hair Texture Repacking ===")
    print(f"[Init] pysbs detected: {_has_pysbs()} (using Substance Designer CLI + XML)")
    tools = _find_sd_cli(SD_INSTALL_DIR)

    # Step 1: Validate input textures and .sbs file
    print("[Step 1] Validating input textures and target .sbs...")
    for _, tex_name in PORTAL_TEXTURE_MAP:
        tex_path = TEXTURE_DIR / tex_name
        if not tex_path.is_file():
            raise FileNotFoundError(f"Missing input texture: {tex_path}")
        print(f"  OK: {tex_path}")

    if not target_sbs.is_file():
        raise FileNotFoundError(f"Missing Substance Designer file: {target_sbs}")
    print(f"  OK: {target_sbs}")

    # Steps 2-6: Update portals, save .sbs, cook & render outputs
    export_settings = update_sbs_portals(
        target_sbs, TEXTURE_DIR, TARGET_GRAPH_NAME, PORTAL_TEXTURE_MAP
    )
    exported = cook_and_render(tools, target_sbs, TARGET_GRAPH_NAME, export_settings)

    print(f"[Done] Exported {len(exported)} texture(s):")
    for path in exported:
        print(f"  - {path}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Headless Substance Designer hair texture repack.")
    parser.add_argument("--sbs", type=Path, default=None, help="Override path to Hair_Texture_Repacking_06.sbs")
    args = parser.parse_args()
    main(sbs_path=args.sbs)
