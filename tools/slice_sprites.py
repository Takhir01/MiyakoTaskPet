#!/usr/bin/env python3
"""Smart chroma-blue keying, valley-aware 4x2 grid slicer, uniform-scale
normalizer, badge/icon extractor, and QA contact-sheet generator for Miyako sprites.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "assets" / "raw"
SPRITES_DIR = ROOT / "assets" / "sprites"
UI_DIR = ROOT / "assets" / "ui"
QA_DIR = ROOT / "assets" / "qa"

CANVAS = 320
BASELINE_Y = 300

# Area-invariant scaling: keeps Miyako's physical head/body size uniform across all 12 animations!
# (raw_stem, anim_name, mode, target_sqrt_area, max_width, max_height)
ANIM_SPECS: list[tuple[str, str, str, float, int, int]] = [
    ("anim_01_idle",        "idle",        "ground", 115.0, 308, 296),
    ("anim_02_walk",        "walk",        "ground", 115.0, 310, 296),
    ("anim_03_run",         "run",         "ground", 112.0, 312, 296),
    ("anim_04_sit_look",    "sit_look",    "ground", 115.0, 308, 296),
    ("anim_05_sleep",       "sleep",       "ground", 104.0, 308, 296),
    ("anim_06_groom",       "groom",       "ground", 115.0, 308, 296),
    ("anim_07_stretch",     "stretch",     "ground", 112.0, 312, 296),
    ("anim_08_jump",        "jump",        "center", 112.0, 312, 296),
    ("anim_09_play_pounce", "play_pounce", "ground", 112.0, 312, 296),
    ("anim_10_pet_happy",   "pet_happy",   "ground", 115.0, 308, 296),
    ("anim_11_celebrate",   "celebrate",   "ground", 112.0, 312, 302),
    ("anim_12_drag_dangle", "drag_dangle", "top",    104.0, 304, 292),
]


def key_chroma_blue(img_rgb: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Remove flat solid #0055FF chroma-blue background with soft alpha & despill."""
    h, w, _ = img_rgb.shape
    ring = max(6, min(16, min(h, w) // 40))

    top = img_rgb[:ring, :, :].reshape(-1, 3)
    bot = img_rgb[-ring:, :, :].reshape(-1, 3)
    lft = img_rgb[:, :ring, :].reshape(-1, 3)
    rgt = img_rgb[:, -ring:, :].reshape(-1, 3)
    border = np.vstack([top, bot, lft, rgt])
    bg_rgb = np.median(border, axis=0).astype(np.float32)

    bgr_u8 = img_rgb[:, :, ::-1].copy()
    hsv = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2HSV).astype(np.float32)
    bg_hsv = cv2.cvtColor(
        bg_rgb[::-1].reshape(1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2HSV
    )[0, 0].astype(np.float32)

    r = img_rgb[:, :, 0].astype(np.float32)
    g = img_rgb[:, :, 1].astype(np.float32)
    b = img_rgb[:, :, 2].astype(np.float32)
    max_rg = np.maximum(r, g)

    # Hue circular distance in OpenCV [0..179]
    hue_diff = np.abs(hsv[:, :, 0] - bg_hsv[0])
    hue_diff = np.minimum(hue_diff, 180.0 - hue_diff)
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]

    # Blue-screen excess relative to R and G (immune to black, white, golden eyes, pink nose)
    blue_excess = b - max_rg
    rgb_dist = np.linalg.norm(img_rgb.astype(np.float32) - bg_rgb[None, None, :], axis=2)

    # Background score: 0.0 = definite foreground, 1.0 = definite blue background
    is_blue_hue = (hue_diff <= 26.0) & (sat >= 70.0) & (val >= 55.0)
    # Tight core background (catches both solid bg and enclosed blue holes between legs/tail)
    core_bg = (rgb_dist < 85.0) | ((is_blue_hue) & (blue_excess > 55.0) & (hue_diff <= 18.0))

    # Soft feather matte near blue edges
    # Map blue_excess from [18..75] and hue_diff to alpha smoothly
    soft_blue = (hue_diff <= 28.0) & (sat >= 55.0) & (val >= 40.0)
    ramp_excess = np.clip((blue_excess - 16.0) / 56.0, 0.0, 1.0)
    ramp_dist = np.clip((120.0 - rgb_dist) / 70.0, 0.0, 1.0)
    bg_prob = np.where(soft_blue, np.maximum(ramp_excess, ramp_dist * 0.85), 0.0)
    bg_prob = np.where(core_bg, 1.0, bg_prob)

    # Never erase dark fur core or warm colors (eyes/nose/mouth)
    definitely_fg = (val < 52.0) | (b <= max_rg + 8.0) | ((r > b + 5.0) & (g > 30.0))
    bg_prob = np.where(definitely_fg & (~core_bg), 0.0, bg_prob)

    alpha = np.clip((1.0 - bg_prob) * 255.0, 0.0, 255.0).astype(np.uint8)

    # Mild cleanup of isolated 1-2px blue specks outside foreground
    fg_bin = (alpha > 24).astype(np.uint8)
    num_lbl, lbl, stats, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
    min_speck = max(12, int(h * w * 0.000015))
    keep_mask = np.zeros_like(fg_bin, dtype=bool)
    for i in range(1, num_lbl):
        if stats[i, cv2.CC_STAT_AREA] >= min_speck:
            keep_mask |= lbl == i
    alpha = np.where(keep_mask, alpha, 0).astype(np.uint8)

    # Despill blue ONLY in a 3px edge band touching transparency
    near_edge = ndimage.binary_dilation(alpha < 248, iterations=3) & (alpha > 0)
    r_out = r.copy()
    g_out = g.copy()
    b_out = b.copy()
    # Neutralize blue fringe on black/white fur edges without shifting golden eyes or pink nose
    spill_cap = np.maximum(r, g) * 1.02 + 2.0
    b_out = np.where(near_edge & (b_out > spill_cap), spill_cap, b_out)
    # Slightly darken high-chroma leftover blue fringe pixels so they blend cleanly
    fringe_strength = np.where(near_edge & (b > max_rg + 4.0), np.clip((b - max_rg) / 60.0, 0.0, 1.0), 0.0)
    alpha_f = alpha.astype(np.float32) * (1.0 - 0.35 * fringe_strength * (alpha < 220))
    alpha_out = np.clip(alpha_f, 0.0, 255.0).astype(np.uint8)

    rgba = np.dstack([
        np.clip(r_out, 0, 255).astype(np.uint8),
        np.clip(g_out, 0, 255).astype(np.uint8),
        np.clip(b_out, 0, 255).astype(np.uint8),
        alpha_out,
    ])
    info = {
        "bg_rgb": [round(float(x), 1) for x in bg_rgb],
        "bg_hsv": [round(float(x), 1) for x in bg_hsv],
        "fg_ratio": round(float((alpha_out > 24).mean()), 4),
    }
    return rgba, info


def _find_valley(profile: np.ndarray, nominal: int, radius: int) -> int:
    lo = max(0, nominal - radius)
    hi = min(len(profile) - 1, nominal + radius)
    window = profile[lo : hi + 1]
    min_val = window.min()
    # Prefer the center of the widest flat valley near nominal
    near_min = np.where(window <= min_val + max(1.0, window.max() * 0.005))[0]
    if len(near_min) > 0:
        best_idx = near_min[np.argmin(np.abs((lo + near_min) - nominal))]
        return int(lo + best_idx)
    return int(lo + np.argmin(window))


def find_grid_cuts(rgba: np.ndarray, cols: int = 4, rows: int = 2) -> tuple[list[int], list[int]]:
    h, w, _ = rgba.shape
    alpha_bin = (rgba[:, :, 3] > 24).astype(np.float32)
    col_mass = alpha_bin.sum(axis=0)
    row_mass = alpha_bin.sum(axis=1)

    xs = [0]
    for c in range(1, cols):
        nom = int(round(w * c / cols))
        xs.append(_find_valley(col_mass, nom, int(w * 0.09)))
    xs.append(w)

    ys = [0]
    for r in range(1, rows):
        nom = int(round(h * r / rows))
        ys.append(_find_valley(row_mass, nom, int(h * 0.14)))
    ys.append(h)
    return xs, ys


def clean_cell(cell_rgba: np.ndarray) -> tuple[np.ndarray, tuple[int, int, int, int] | None, float]:
    """Keep the main cat component plus nearby small parts (whiskers/ear tips)."""
    h, w, _ = cell_rgba.shape
    fg = (cell_rgba[:, :, 3] > 20).astype(np.uint8)
    num_lbl, lbl, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_lbl <= 1:
        return cell_rgba, None, 0.0

    # Pick largest component
    areas = stats[1:, cv2.CC_STAT_AREA]
    main_idx = int(np.argmax(areas)) + 1
    main_area = int(stats[main_idx, cv2.CC_STAT_AREA])
    mx = int(stats[main_idx, cv2.CC_STAT_LEFT])
    my = int(stats[main_idx, cv2.CC_STAT_TOP])
    mw = int(stats[main_idx, cv2.CC_STAT_WIDTH])
    mh = int(stats[main_idx, cv2.CC_STAT_HEIGHT])

    pad = 36
    min_small = max(8, int(h * w * 0.00005))
    keep = lbl == main_idx
    for i in range(1, num_lbl):
        if i == main_idx:
            continue
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_small:
            continue
        ix = int(stats[i, cv2.CC_STAT_LEFT])
        iy = int(stats[i, cv2.CC_STAT_TOP])
        iw = int(stats[i, cv2.CC_STAT_WIDTH])
        ih = int(stats[i, cv2.CC_STAT_HEIGHT])
        # Keep secondary component if inside expanded main bbox (whiskers/detached tips)
        overlaps = (ix <= mx + mw + pad) and (ix + iw >= mx - pad) and (iy <= my + mh + pad) and (iy + ih >= my - pad)
        touches_border = (ix <= 2) or (iy <= 2) or (ix + iw >= w - 2) or (iy + ih >= h - 2)
        if overlaps and (not touches_border or area > main_area * 0.15):
            keep |= lbl == i

    cleaned = cell_rgba.copy()
    cleaned[:, :, 3] = np.where(keep, cleaned[:, :, 3], 0)
    ys, xs = np.where(cleaned[:, :, 3] > 20)
    if len(xs) == 0:
        return cleaned, None, float(w / 2.0)

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = cleaned[y0:y1, x0:x1]
    # Horizontal center of mass relative to cropped frame
    c_ys, c_xs = np.where(crop[:, :, 3] > 40)
    x_com = float(c_xs.mean()) if len(c_xs) else crop.shape[1] / 2.0
    return crop, (x0, y0, x1, y1), x_com


def place_frame(crop_rgba: np.ndarray, scale: float, x_com: float, mode: str) -> np.ndarray:
    ch, cw, _ = crop_rgba.shape
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = np.array(
        Image.fromarray(crop_rgba, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS)
    )

    canvas = np.zeros((CANVAS, CANVAS, 4), dtype=np.uint8)
    scaled_com = x_com * scale

    if mode == "ground":
        px = int(round(CANVAS / 2.0 - scaled_com))
        py = int(round(BASELINE_Y - nh))
    elif mode == "top":
        px = int(round(CANVAS / 2.0 - scaled_com))
        py = 18
    else:  # center (jump)
        px = int(round((CANVAS - nw) / 2.0))
        py = int(round((CANVAS - nh) / 2.0))

    # Clamp cleanly inside canvas
    px = max(2, min(CANVAS - nw - 2, px))
    py = max(2, min(CANVAS - nh - 2, py))

    # Safety clip if scaled frame exceeds canvas
    sx0 = max(0, -px)
    sy0 = max(0, -py)
    dx0 = max(0, px)
    dy0 = max(0, py)
    copy_w = min(nw - sx0, CANVAS - dx0)
    copy_h = min(nh - sy0, CANVAS - dy0)
    if copy_w > 0 and copy_h > 0:
        canvas[dy0 : dy0 + copy_h, dx0 : dx0 + copy_w] = resized[sy0 : sy0 + copy_h, sx0 : sx0 + copy_w]
    return canvas


def extract_badge() -> dict[str, Any]:
    src = RAW_DIR / "ui_header_badge.png"
    if not src.exists():
        return {"status": "missing"}
    rgb = np.array(Image.open(src).convert("RGB"))
    rgba, info = key_chroma_blue(rgb)
    crop, bbox, _ = clean_cell(rgba)
    if bbox is None:
        return {"status": "empty"}

    # Fit cleanly into 128x128 badge sitting slightly low like peeking paws
    UI_DIR.mkdir(parents=True, exist_ok=True)
    for size, out_name in [(256, "miyako_badge_256.png"), (128, "miyako_badge.png")]:
        ch, cw, _ = crop.shape
        scale = min((size - 12) / cw, (size - 10) / ch)
        nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
        res = Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(res, ((size - nw) // 2, size - nh - 2), res)
        canvas.save(UI_DIR / out_name)

    # Save multi-resolution Windows .ico
    ico_src = Image.open(UI_DIR / "miyako_badge_256.png").convert("RGBA")
    ico_path = UI_DIR / "miyako.ico"
    ico_src.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return {"status": "ok", "bbox": bbox, "key_info": info, "ico": str(ico_path)}


def make_checker(w: int, h: int, tile: int = 16) -> Image.Image:
    ys = np.arange(h)[:, None] // tile
    xs = np.arange(w)[None, :] // tile
    grid = (xs + ys) % 2
    arr = np.where(grid[:, :, None] == 0, 42, 62).astype(np.uint8)
    arr = np.repeat(arr, 3, axis=2)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


def build_qa_sheet(anim_names: list[str], out_path: Path) -> None:
    if not anim_names:
        return
    label_w = 180
    cell = 160
    cols = 8
    header_h = 34
    w = label_w + cols * cell
    h = header_h + len(anim_names) * cell
    sheet = Image.new("RGBA", (w, h), (22, 24, 30, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
        font_sm = ImageFont.truetype("arial.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
        font_sm = font

    for c in range(cols):
        draw.text((label_w + c * cell + cell // 2 - 12, 8), f"F{c}", fill=(242, 184, 75, 255), font=font_sm)

    base_line = int(round(BASELINE_Y * (cell / CANVAS)))
    for r, name in enumerate(anim_names):
        y0 = header_h + r * cell
        draw.rectangle([0, y0, label_w, y0 + cell], fill=(28, 30, 38, 255))
        draw.text((12, y0 + cell // 2 - 10), name, fill=(240, 240, 245, 255), font=font)
        for c in range(cols):
            x0 = label_w + c * cell
            bg = make_checker(cell, cell, 12)
            sheet.paste(bg, (x0, y0))
            fp = SPRITES_DIR / name / f"frame_{c:02d}.png"
            if fp.exists():
                fr = Image.open(fp).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.alpha_composite(fr, (x0, y0))
            draw.line([(x0, y0 + base_line), (x0 + cell, y0 + base_line)], fill=(255, 80, 80, 140), width=1)
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(70, 75, 92, 255), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)


def slice_animation(spec: tuple[str, str, str, float, int, int]) -> dict[str, Any]:
    raw_stem, anim_name, mode, target_sqrt_area, max_w, max_h = spec
    src = RAW_DIR / f"{raw_stem}.png"
    if not src.exists():
        return {"anim": anim_name, "status": "missing_raw", "frames": 0}

    rgb = np.array(Image.open(src).convert("RGB"))
    rgba, key_info = key_chroma_blue(rgb)

    # Save cleaned full sheet for debugging if needed
    xs, ys = find_grid_cuts(rgba, cols=4, rows=2)

    crops: list[tuple[np.ndarray, tuple[int, int, int, int] | None, float]] = []
    for r in range(2):
        for c in range(4):
            cell = rgba[ys[r] : ys[r + 1], xs[c] : xs[c + 1]]
            crops.append(clean_cell(cell))

    valid_shapes = [cr.shape[:2] for cr, bb, _ in crops if bb is not None]
    if not valid_shapes:
        return {"anim": anim_name, "status": "empty_sheet", "frames": 0, "key_info": key_info}

    # Area-invariant uniform scale per animation so Miyako's head/body match across ALL 12 animations!
    max_h_raw = max(sh[0] for sh in valid_shapes)
    max_w_raw = max(sh[1] for sh in valid_shapes)
    raw_areas = [float((cr[:, :, 3] > 28).sum()) for cr, bb, _ in crops if bb is not None]
    med_sqrt_area = float(np.sqrt(np.median(raw_areas)))
    scale = min(target_sqrt_area / max(1.0, med_sqrt_area), max_w / max(1, max_w_raw), max_h / max(1, max_h_raw))

    out_dir = SPRITES_DIR / anim_name
    out_dir.mkdir(parents=True, exist_ok=True)

    # Also save smoothed x_com to avoid micro-jitter on grounded loops
    frame_stats = []
    warnings = []
    for idx, (crop, bb, x_com) in enumerate(crops):
        out_file = out_dir / f"frame_{idx:02d}.png"
        if bb is None:
            warnings.append(f"frame_{idx:02d} is empty")
            Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0)).save(out_file)
            frame_stats.append({"frame": idx, "empty": True})
            continue
        frame_rgba = place_frame(crop, scale, x_com, mode)
        Image.fromarray(frame_rgba, mode="RGBA").save(out_file)

        opaque_px = int((frame_rgba[:, :, 3] > 20).sum())
        # Measure leftover bright saturated blue pixels (potential chroma failure)
        fr_r = frame_rgba[:, :, 0].astype(np.int16)
        fr_g = frame_rgba[:, :, 1].astype(np.int16)
        fr_b = frame_rgba[:, :, 2].astype(np.int16)
        fr_a = frame_rgba[:, :, 3]
        blue_left = int(((fr_a > 120) & (fr_b - np.maximum(fr_r, fr_g) > 65)).sum())
        if blue_left > 120:
            warnings.append(f"frame_{idx:02d} has {blue_left} leftover blue px")
        if opaque_px < 1200:
            warnings.append(f"frame_{idx:02d} unusually small ({opaque_px} px)")

        frame_stats.append({
            "frame": idx,
            "raw_w": int(crop.shape[1]),
            "raw_h": int(crop.shape[0]),
            "scaled_w": int(round(crop.shape[1] * scale)),
            "scaled_h": int(round(crop.shape[0] * scale)),
            "opaque_px": opaque_px,
            "blue_leftover_px": blue_left,
        })

    return {
        "anim": anim_name,
        "status": "ok" if not warnings else "warn",
        "frames": len(crops),
        "scale": round(float(scale), 4),
        "cuts_x": xs,
        "cuts_y": ys,
        "key_info": key_info,
        "warnings": warnings,
        "frame_stats": frame_stats,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+", default=None, help="Raw stem or anim name(s)")
    parser.add_argument("--skip-badge", action="store_true")
    args = parser.parse_args()

    QA_DIR.mkdir(parents=True, exist_ok=True)
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)

    badge_report = {} if args.skip_badge else extract_badge()
    if badge_report:
        print(f"[badge] {badge_report.get('status')}", flush=True)

    if args.only:
        wanted = set(args.only)
        specs = [s for s in ANIM_SPECS if s[0] in wanted or s[1] in wanted]
    else:
        specs = list(ANIM_SPECS)

    reports = []
    done_anims = []
    for spec in specs:
        rep = slice_animation(spec)
        reports.append(rep)
        if rep["status"] in ("ok", "warn"):
            done_anims.append(spec[1])
        warn_str = f" warnings={rep.get('warnings')}" if rep.get("warnings") else ""
        print(f"[slice] {spec[1]:12s} -> {rep['status']:11s} frames={rep['frames']}{warn_str}", flush=True)

    # Build QA contact sheets
    if done_anims:
        build_qa_sheet(done_anims, QA_DIR / "qa_all_animations.png")
        if len(done_anims) > 6:
            build_qa_sheet(done_anims[:6], QA_DIR / "qa_sheet_1_6.png")
            build_qa_sheet(done_anims[6:], QA_DIR / "qa_sheet_7_12.png")

    report_path = QA_DIR / "qa_report.json"
    report_path.write_text(
        json.dumps({"badge": badge_report, "animations": reports}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"[qa] Saved report -> {report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
