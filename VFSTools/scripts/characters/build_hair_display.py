#!/usr/bin/env python3
"""Headless PhotoCraft CLI pipeline for assembling and color-matching GSCT_HairDisplay textures.

Assembles:
    1. COLOR OVERLAY (hardlight) - full-canvas vector rectangle (Hard Light), luminance-matched to ChunLi_Hair.tga
    2. SSS (exclusion)           - Alpha (A) channel of *_hair_atos.tex.exr (Exclusion)
    3. ALBEDO                    - RGB channels of *_hair_albd.tex.exr (Normal)
    4. OPACITY                   - Red (R) channel of *_hair_atos.tex.exr (Normal)
    + Alpha 1 document channel populated from the Opacity map (exported as 32-bit TGA).

Usage:
    python build_hair_display.py
"""

from __future__ import annotations

import colorsys
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
PHOTOCRAFT_ROOT = Path(r"C:\Program Files\ArtCraft\PhotoCraft")
AUTOMATION_ROOT = Path(r"E:\SF6_MODS\2_MOD_FILES\2025_SF6_Manon_ESF005_90s_Style")
SOURCE_EXR_DIR = (
    AUTOMATION_ROOT
    / r"[08]_RE_EXPORT_FILES\[02]_TEXTURES\[02]_MOD\PRODUCT\000\02"
)
OUTPUT_DIR = AUTOMATION_ROOT / r"06_SF6HairCards\sourceimages"

ALBD_EXR = SOURCE_EXR_DIR / "esf005_000_02_hair_albd.tex.exr"
ATOS_EXR = SOURCE_EXR_DIR / "esf005_000_02_hair_atos.tex.exr"
REFERENCE_TGA = OUTPUT_DIR / "ChunLi_Hair.tga"

OUT_PSD = OUTPUT_DIR / "GSCT_HairDisplay.psd"
OUT_TGA = OUTPUT_DIR / "GSCT_HairDisplay.tga"

INITIAL_OVERLAY_HEX = "#332616"
DOC_NAME = "GSCT_HairDisplay"

# ---------------------------------------------------------------------------
# Pre-Flight Dependency Check (OpenEXR prioritized over imageio)
# ---------------------------------------------------------------------------
def check_dependencies() -> str:
    """Verify numpy, Pillow, and EXR reader availability.

    Prioritizes the official ``OpenEXR`` library (precompiled Windows wheels on
    Python 3.11+ with direct named-channel extraction). Falls back to
    ``imageio`` only if ``OpenEXR`` is unavailable.

    Returns:
        ``"openexr"`` or ``"imageio"`` indicating the active EXR backend.
    """
    missing_core: List[str] = []
    for pkg, import_name in (("numpy", "numpy"), ("Pillow", "PIL")):
        try:
            __import__(import_name)
        except ImportError:
            missing_core.append(pkg)

    backend: Optional[str] = None
    try:
        import OpenEXR  # noqa: F401

        backend = "openexr"
    except ImportError:
        try:
            import imageio.v3  # noqa: F401

            backend = "imageio"
            print(
                "[Pre-Flight] Warning: 'OpenEXR' not found; falling back to 'imageio'. "
                "Recommended: pip install OpenEXR numpy Pillow"
            )
        except ImportError:
            pass

    if missing_core or backend is None:
        to_install = list(missing_core)
        if backend is None:
            to_install.insert(0, "OpenEXR")
        print(
            "[Pre-Flight] ERROR: Missing required Python packages.\n"
            f"Run: pip install {' '.join(to_install)}\n"
            "('OpenEXR' is prioritized over 'imageio' because it ships precompiled "
            "Windows wheels for Python 3.11+ and reads named R/A channels directly "
            "into NumPy arrays without external FreeImage DLL binaries.)",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"[Pre-Flight] Dependencies OK (EXR backend: {backend}).")
    return backend


# ---------------------------------------------------------------------------
# EXR Channel Extraction
# ---------------------------------------------------------------------------
def read_exr_channels(
    exr_path: Path, channel_names: Tuple[str, ...], backend: str
) -> Tuple[Dict[str, "np.ndarray"], int, int]:
    """Read named grayscale channels from an EXR file as float32 NumPy arrays in [0, 1].

    Args:
        exr_path: Path to the ``.exr`` file.
        channel_names: Tuple of channel names to extract (e.g. ``("R",)`` or ``("R", "A")``).
        backend: ``"openexr"`` or ``"imageio"``.

    Returns:
        ``(channels_dict, width, height)`` where each array has shape ``(height, width)``.
    """
    import numpy as np

    if not exr_path.is_file():
        raise FileNotFoundError(f"Source EXR not found: {exr_path}")

    if backend == "openexr":
        import OpenEXR

        # Prefer the modern OpenEXR.File API (OpenEXR 3.x), falling back to InputFile.
        if hasattr(OpenEXR, "File"):
            with OpenEXR.File(str(exr_path)) as exr_file:
                channels = exr_file.channels()
                available = list(channels.keys())
                result: Dict[str, np.ndarray] = {}
                height = width = 0
                for name in channel_names:
                    key = _resolve_channel_key(available, name)
                    arr = np.asarray(channels[key].pixels, dtype=np.float32)
                    if arr.ndim == 3:
                        # Packed RGBA/RGB array — pick the requested component.
                        idx = {"R": 0, "G": 1, "B": 2, "A": 3}.get(name.upper(), 0)
                        arr = arr[..., min(idx, arr.shape[2] - 1)]
                    height, width = arr.shape[:2]
                    result[name] = np.clip(arr, 0.0, 1.0)
                return result, width, height

        import Imath

        exr = OpenEXR.InputFile(str(exr_path))
        header = exr.header()
        dw = header["dataWindow"]
        width = dw.max.x - dw.min.x + 1
        height = dw.max.y - dw.min.y + 1
        available = list(header["channels"].keys())
        pt = Imath.PixelType(Imath.PixelType.FLOAT)
        result = {}
        for name in channel_names:
            key = _resolve_channel_key(available, name)
            raw = exr.channel(key, pt)
            arr = np.frombuffer(raw, dtype=np.float32).reshape((height, width))
            result[name] = np.clip(arr, 0.0, 1.0)
        exr.close()
        return result, width, height

    # Fallback: imageio
    import imageio.v3 as iio

    img = np.asarray(iio.imread(str(exr_path)), dtype=np.float32)
    if img.ndim == 2:
        height, width = img.shape
        return {name: np.clip(img, 0.0, 1.0) for name in channel_names}, width, height
    height, width, num_ch = img.shape
    mapping = {"R": 0, "G": 1, "B": 2, "A": 3}
    result = {}
    for name in channel_names:
        idx = mapping.get(name.upper(), 0)
        if idx >= num_ch:
            raise KeyError(
                f"Channel '{name}' not present in {exr_path} (found {num_ch} channels)."
            )
        result[name] = np.clip(img[..., idx], 0.0, 1.0)
    return result, width, height


def _resolve_channel_key(available: List[str], requested: str) -> str:
    if requested in available:
        return requested
    # Handle case-insensitive or dotted EXR channel names (e.g., "RGBA.R").
    req_upper = requested.upper()
    for key in available:
        if key.upper() == req_upper or key.upper().endswith("." + req_upper):
            return key
    # OpenEXR 3.x File API groups planar R/G/B/A channels into a packed "RGBA" / "RGB" entry.
    if req_upper in ("R", "G", "B", "A"):
        for packed in ("RGBA", "RGB"):
            if packed in available and (req_upper != "A" or packed == "RGBA"):
                return packed
    raise KeyError(f"Channel '{requested}' not found. Available: {available}")


def save_grayscale_png(array_01: "np.ndarray", output_path: Path) -> None:
    """Save a [0, 1] float32 grayscale array as an 8-bit RGB PNG for CLI layer import."""
    import numpy as np
    from PIL import Image

    u8 = np.clip(np.round(array_01 * 255.0), 0, 255).astype(np.uint8)
    rgb = np.stack([u8, u8, u8], axis=-1)
    Image.fromarray(rgb, mode="RGB").save(str(output_path), format="PNG")


def save_rgb_png(rgb_01: "np.ndarray", output_path: Path) -> None:
    """Save a [0, 1] float32 (H, W, 3) RGB array as an 8-bit RGB PNG for CLI layer import."""
    import numpy as np
    from PIL import Image

    u8 = np.clip(np.round(rgb_01 * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(str(output_path), format="PNG")


# ---------------------------------------------------------------------------
# Step 5: Python Luminance-Matching Against ChunLi_Hair.tga (Fully Opaque)
# ---------------------------------------------------------------------------
def _hex_to_rgb01(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected #RRGGBB hex color, got: {hex_color}")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _rgb01_to_hex(rgb: Tuple[float, float, float]) -> str:
    r, g, b = (int(round(max(0.0, min(1.0, c)) * 255.0)) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def _hard_light(base: "np.ndarray", blend: "np.ndarray") -> "np.ndarray":
    """Standard Photoshop/PhotoCraft Hard Light blend formula."""
    import numpy as np

    return np.where(
        blend <= 0.5,
        2.0 * base * blend,
        1.0 - 2.0 * (1.0 - base) * (1.0 - blend),
    )


def _perceived_luminance(rgb: "np.ndarray") -> "np.ndarray":
    """Rec. 709 perceived luminance Y = 0.2126 R + 0.7152 G + 0.0722 B."""
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def match_overlay_to_reference(
    base_stack_rgb: "np.ndarray",
    initial_hex: str,
    reference_tga_path: Path,
) -> str:
    """Optimize the Hard Light overlay brightness to match ``ChunLi_Hair.tga``.

    Args:
        base_stack_rgb: Simulated RGB composite below the overlay, shape ``(H, W, 3)`` in ``[0, 1]``.
        initial_hex: Starting overlay hex color (e.g. ``"#332616"``); its HSV hue/saturation
            ratio is preserved while Value is optimized.
        reference_tga_path: Path to the fully opaque reference TGA (``ChunLi_Hair.tga``).

    Returns:
        Optimized ``"#RRGGBB"`` hex color string.
    """
    import numpy as np
    from PIL import Image

    if not reference_tga_path.is_file():
        raise FileNotFoundError(f"Reference TGA not found: {reference_tga_path}")

    ref_img = Image.open(str(reference_tga_path)).convert("RGB")
    ref_rgb = np.asarray(ref_img, dtype=np.float32) / 255.0
    ref_lum = _perceived_luminance(ref_rgb)
    ref_mean = float(np.mean(ref_lum))
    ref_median = float(np.median(ref_lum))
    ref_p15 = float(np.percentile(ref_lum, 15))

    print(
        f"[Color Match] Reference '{reference_tga_path.name}' (full opaque RGB): "
        f"mean Y={ref_mean:.4f}, median Y={ref_median:.4f}, p15 Y={ref_p15:.4f}"
    )

    r0, g0, b0 = _hex_to_rgb01(initial_hex)
    hue, sat, val0 = colorsys.rgb_to_hsv(r0, g0, b0)

    def _eval_value(candidate_val: float) -> Tuple[float, float, float, float]:
        cr, cg, cb = colorsys.hsv_to_rgb(hue, sat, max(0.0, min(1.0, candidate_val)))
        overlay = np.array([cr, cg, cb], dtype=np.float32).reshape((1, 1, 3))
        comp = np.clip(_hard_light(base_stack_rgb, overlay), 0.0, 1.0)
        lum = _perceived_luminance(comp)
        mean_y = float(np.mean(lum))
        median_y = float(np.median(lum))
        p15_y = float(np.percentile(lum, 15))
        # Combined error favoring full-image mean & median perceived luminance
        err = 0.55 * abs(mean_y - ref_mean) + 0.45 * abs(median_y - ref_median)
        return err, mean_y, median_y, p15_y

    # Coarse grid search over HSV Value [0.0 .. 1.0] to avoid local plateaus
    best_val = val0
    best_metrics = _eval_value(val0)
    for v in np.linspace(0.0, 1.0, 41):
        metrics = _eval_value(float(v))
        if metrics[0] < best_metrics[0]:
            best_val = float(v)
            best_metrics = metrics

    # Fine binary/ternary refinement around the best coarse Value
    lo = max(0.0, best_val - 0.05)
    hi = min(1.0, best_val + 0.05)
    for _ in range(20):
        m1 = lo + (hi - lo) / 3.0
        m2 = hi - (hi - lo) / 3.0
        e1 = _eval_value(m1)
        e2 = _eval_value(m2)
        if e1[0] < e2[0]:
            hi = m2
            if e1[0] < best_metrics[0]:
                best_val, best_metrics = m1, e1
        else:
            lo = m1
            if e2[0] < best_metrics[0]:
                best_val, best_metrics = m2, e2

    matched_rgb = colorsys.hsv_to_rgb(hue, sat, best_val)
    matched_hex = _rgb01_to_hex(matched_rgb)
    print(
        f"[Color Match] Initial overlay: {initial_hex.upper()}  ->  "
        f"Matched overlay: {matched_hex}  "
        f"(simulated mean Y={best_metrics[1]:.4f}, median Y={best_metrics[2]:.4f}, "
        f"p15 Y={best_metrics[3]:.4f})"
    )
    return matched_hex


# ---------------------------------------------------------------------------
# PhotoCraft CLI Discovery & Headless Session Client
# ---------------------------------------------------------------------------
def locate_photocraft_cli(root: Path) -> Path:
    direct = root / "photocraft-cli.exe"
    if direct.is_file():
        return direct
    for candidate in root.rglob("photocraft-cli.exe"):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Could not locate photocraft-cli.exe under: {root}")


def discover_commands(cli_path: Path) -> Dict[str, Dict[str, Any]]:
    """Query ``photocraft-cli commands --json`` and index commands by ID."""
    out = subprocess.check_output(
        [str(cli_path), "commands", "--json"],
        text=True,
        encoding="utf-8",
        creationflags=_NO_WINDOW,
    )
    entries = json.loads(out)
    registry = {entry["id"]: entry for entry in entries}
    required = [
        "file.new",
        "file.placeEmbedded",
        "layer.setProps",
        "shape.create",
        "select.all",
        "select.deselect",
        "edit.copy",
        "edit.pasteSpecial.pasteInPlace",
        "channel.new",
        "channel.target",
        "channel.list",
    ]
    missing = [cid for cid in required if cid not in registry]
    if missing:
        raise RuntimeError(
            f"photocraft-cli is missing expected command IDs: {missing}"
        )
    print(
        f"[CLI Discovery] Verified {len(registry)} PhotoCraft commands "
        f"({len(required)} required IDs present)."
    )
    return registry


class PhotoCraftSession:
    """Persistent headless ``photocraft-cli serve`` client over stdio JSON lines."""

    def __init__(self, cli_path: Path, read_roots: List[Path], write_root: Path):
        cmd = [str(cli_path), "serve"]
        for root in read_roots:
            cmd.extend(["--automation-read-root", str(root)])
        cmd.extend(["--automation-write-root", str(write_root)])

        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            creationflags=_NO_WINDOW,
        )
        self._next_id = 1

    def call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        req_id = self._next_id
        self._next_id += 1
        payload = json.dumps({"id": req_id, "method": method, "params": params or {}})
        assert self._proc.stdin is not None and self._proc.stdout is not None
        self._proc.stdin.write(payload + "\n")
        self._proc.stdin.flush()

        line = self._proc.stdout.readline()
        if not line:
            stderr = self._proc.stderr.read() if self._proc.stderr else ""
            raise RuntimeError(
                f"photocraft-cli serve terminated unexpectedly during '{method}'.\n{stderr}"
            )
        resp = json.loads(line)
        if "error" in resp and resp["error"]:
            raise RuntimeError(
                f"PhotoCraft '{method}' failed: {resp['error']}"
            )
        return resp.get("result")

    def execute(self, command_id: str, params: Optional[Dict[str, Any]] = None) -> Any:
        return self.call(
            "engine.execute",
            {"command": command_id, "params": params or {}},
        )

    def close(self) -> None:
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
            self._proc.wait(timeout=10)
        except Exception:
            self._proc.kill()

    def __enter__(self) -> "PhotoCraftSession":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def build_hair_display() -> None:
    backend = check_dependencies()
    import numpy as np

    cli_path = locate_photocraft_cli(PHOTOCRAFT_ROOT)
    print(f"[Pipeline] Using PhotoCraft CLI: {cli_path}")
    discover_commands(cli_path)

    if not OUTPUT_DIR.is_dir():
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Extract EXR channels into memory
    print(f"[Step 1] Reading Albedo (RGB) from {ALBD_EXR.name}...")
    albd_channels, width, height = read_exr_channels(
        ALBD_EXR, ("R", "G", "B"), backend
    )
    albedo_rgb = np.stack(
        [albd_channels["R"], albd_channels["G"], albd_channels["B"]], axis=-1
    )

    print(f"[Step 2-3] Reading Opacity (R) and SSS (A) from {ATOS_EXR.name}...")
    atos_channels, atos_w, atos_h = read_exr_channels(ATOS_EXR, ("R", "A"), backend)
    if (atos_w, atos_h) != (width, height):
        raise ValueError(
            f"Resolution mismatch: ALBD is {width}x{height}, ATOS is {atos_w}x{atos_h}."
        )
    opacity = atos_channels["R"]
    sss = atos_channels["A"]

    # Step 5: Simulate layer stack below COLOR OVERLAY (hardlight) and match ChunLi_Hair.tga
    # Bottom->Top: OPACITY (Normal) -> ALBEDO (Normal) -> SSS (Exclusion)
    sss_rgb = np.stack([sss, sss, sss], axis=-1)
    pre_overlay_rgb = albedo_rgb + sss_rgb - 2.0 * albedo_rgb * sss_rgb
    matched_hex = match_overlay_to_reference(
        pre_overlay_rgb, INITIAL_OVERLAY_HEX, REFERENCE_TGA
    )

    # Write temporary PNGs inside AUTOMATION_ROOT so --automation-read-root allows them
    temp_dir = Path(tempfile.mkdtemp(prefix="_hair_display_tmp_", dir=str(AUTOMATION_ROOT)))
    try:
        opacity_png = temp_dir / "opacity.png"
        albedo_png = temp_dir / "albedo.png"
        sss_png = temp_dir / "sss.png"
        save_grayscale_png(opacity, opacity_png)
        save_rgb_png(albedo_rgb, albedo_png)
        save_grayscale_png(sss, sss_png)

        center = [width / 2.0, height / 2.0]

        with PhotoCraftSession(
            cli_path,
            read_roots=[AUTOMATION_ROOT],
            write_root=AUTOMATION_ROOT,
        ) as pc:
            # Create base document matching source EXR dimensions
            pc.execute(
                "file.new",
                {
                    "width": width,
                    "height": height,
                    "mode": "rgb",
                    "depth": 8,
                    "background": "transparent",
                    "name": DOC_NAME,
                },
            )

            # Bottom layer: OPACITY (Normal)
            pc.call(
                "doc.place",
                {
                    "path": str(opacity_png),
                    "fit": False,
                    "smartObject": False,
                    "center": center,
                },
            )
            pc.execute("layer.setProps", {"name": "OPACITY", "blend": "Normal"})

            # Remove the default empty "Layer 1" created by file.new
            try:
                pc.execute("layer.delete", {"layer": "Layer 1"})
            except RuntimeError:
                pass

            # Copy OPACITY into document Alpha Channel ("Alpha 1")
            pc.execute("layer.select", {"name": "OPACITY"})
            pc.execute("select.all")
            pc.execute("edit.copy")
            pc.execute("channel.new", {"name": "Alpha 1", "fill": "black"})
            pc.execute("channel.target", {"channel": "Alpha 1"})
            pc.execute("edit.pasteSpecial.pasteInPlace")
            try:
                pc.execute("select.deselect")
            except RuntimeError as exc:
                if "no selection" not in str(exc).lower():
                    raise
            pc.execute("channel.target", {"channel": "composite"})
            pc.execute("layer.select", {"name": "OPACITY"})

            # Above OPACITY: ALBEDO (Normal)
            pc.call(
                "doc.place",
                {
                    "path": str(albedo_png),
                    "fit": False,
                    "smartObject": False,
                    "center": center,
                },
            )
            pc.execute("layer.setProps", {"name": "ALBEDO", "blend": "Normal"})

            # Above ALBEDO: SSS (exclusion) (Exclusion)
            pc.call(
                "doc.place",
                {
                    "path": str(sss_png),
                    "fit": False,
                    "smartObject": False,
                    "center": center,
                },
            )
            pc.execute("layer.setProps", {"name": "SSS (exclusion)", "blend": "Exclusion"})

            # Top layer: COLOR OVERLAY (hardlight) full-canvas vector rectangle (no stroke)
            pc.execute(
                "shape.create",
                {
                    "kind": "rect",
                    "rect": [0, 0, width, height],
                    "fill": matched_hex,
                    "stroke": None,
                    "name": "COLOR OVERLAY (hardlight)",
                },
            )
            pc.execute(
                "layer.setProps",
                {"name": "COLOR OVERLAY (hardlight)", "blend": "Hard Light"},
            )

            # Save PSD (overwrites without prompting)
            print(f"[Step 6] Saving PSD: {OUT_PSD}")
            pc.call("doc.save", {"path": str(OUT_PSD), "overwrite": True})

        # Export 32-bit TGA (24-bit RGB + 8-bit Alpha channel), overwriting without prompting
        print(f"[Step 6] Exporting 32-bit TGA: {OUT_TGA}")
        subprocess.run(
            [
                str(cli_path),
                "run",
                str(OUT_PSD),
                "--tga-bits",
                "32",
                "--out",
                str(OUT_TGA),
            ],
            check=True,
            creationflags=_NO_WINDOW,
        )

        print(
            "[Pipeline] Done!\n"
            f"  PSD: {OUT_PSD}\n"
            f"  TGA: {OUT_TGA}\n"
            f"  Overlay: {INITIAL_OVERLAY_HEX.upper()} -> {matched_hex}"
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    build_hair_display()
