#!/usr/bin/env python3
"""Extract smooth, seamlessly looped 256x256 RGBA PNG sequences from Omni 1.2 Flash
chroma-blue MP4 loops with YUV 4:2:0-tuned chroma keying, strong 4px blue despill,
loop-seam duplicate trimming, temporally locked alignment, and QA contact sheets.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
FFMPEG = Path(r"F:\antigravity\tools\ffmpeg\ffmpeg.exe")
RAW_VID_DIR = ROOT / "assets" / "video_loops" / "raw"
OUT_DIR = ROOT / "assets" / "sprites_video"
QA_DIR = ROOT / "assets" / "qa"

CANVAS = 320
BASELINE_Y = 300

# Area-invariant scaling: keeps Miyako's physical head/body size uniform across all 12 animations!
# (anim_name, extract_fps, align_mode, target_sqrt_area, max_w, max_h)
VIDEO_SPECS: list[tuple[str, int, str, float, int, int]] = [
    ("idle",        8,  "union_ground", 115.0, 308, 296),
    ("walk",        12, "track_ground", 115.0, 310, 296),
    ("run",         12, "track_ground", 112.0, 312, 296),
    ("sit_look",    8,  "union_ground", 115.0, 308, 296),
    ("sleep",       8,  "union_ground", 104.0, 308, 296),
    ("groom",       10, "union_ground", 115.0, 308, 296),
    ("stretch",     10, "union_ground", 112.0, 312, 296),
    ("jump",        12, "union_center", 112.0, 312, 296),
    ("play_pounce", 12, "union_ground", 112.0, 312, 296),
    ("pet_happy",   10, "union_ground", 115.0, 308, 296),
    ("celebrate",   12, "union_ground", 112.0, 312, 302),
    ("drag_dangle", 10, "union_top",    104.0, 304, 292),
]


def key_chroma_blue_mp4(img_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """MP4-tuned chroma-blue removal handling YUV 4:2:0 ringing + strong 4px despill."""
    h, w, _ = img_rgb.shape
    ring = max(8, min(18, min(h, w) // 36))
    border = np.vstack([
        img_rgb[:ring, :, :].reshape(-1, 3),
        img_rgb[-ring:, :, :].reshape(-1, 3),
        img_rgb[:, :ring, :].reshape(-1, 3),
        img_rgb[:, -ring:, :].reshape(-1, 3),
    ])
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

    hue_diff = np.abs(hsv[:, :, 0] - bg_hsv[0])
    hue_diff = np.minimum(hue_diff, 180.0 - hue_diff)
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]

    blue_excess = b - max_rg
    rgb_dist = np.linalg.norm(img_rgb.astype(np.float32) - bg_rgb[None, None, :], axis=2)

    # Core chroma blue background (catches outer bg + interior holes between legs/tail)
    is_blue_hue = (hue_diff <= 28.0) & (sat >= 65.0) & (val >= 48.0)
    core_bg = (rgb_dist < 92.0) | (is_blue_hue & (blue_excess > 48.0) & (hue_diff <= 22.0))

    # Soft feather ramp tailored for YUV 4:2:0 edges
    soft_blue = (hue_diff <= 30.0) & (sat >= 50.0) & (val >= 35.0)
    ramp_excess = np.clip((blue_excess - 12.0) / 48.0, 0.0, 1.0)
    ramp_dist = np.clip((132.0 - rgb_dist) / 76.0, 0.0, 1.0)
    bg_prob = np.where(soft_blue, np.maximum(ramp_excess, ramp_dist * 0.88), 0.0)
    bg_prob = np.where(core_bg, 1.0, bg_prob)

    # Protect black fur core, white fur core, golden eyes, pink nose
    definitely_fg = (val < 46.0) | (b <= max_rg + 6.0) | ((r > b + 4.0) & (g > 28.0))
    bg_prob = np.where(definitely_fg & (~core_bg), 0.0, bg_prob)

    alpha = np.clip((1.0 - bg_prob) * 255.0, 0.0, 255.0).astype(np.uint8)

    # Mild 0.5px gaussian feather ONLY on semi-transparent boundary to soften MPEG stair-stepping
    boundary = ndimage.binary_dilation((alpha > 5) & (alpha < 250), iterations=1)
    if boundary.any():
        blurred = cv2.GaussianBlur(alpha, (3, 3), 0.55)
        alpha = np.where(boundary, blurred, alpha).astype(np.uint8)

    # Remove tiny isolated specks (< 0.08% of frame)
    fg_bin = (alpha > 24).astype(np.uint8)
    num_lbl, lbl, stats, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
    min_keep = max(20, int(h * w * 0.0008))
    if num_lbl > 1:
        main_idx = int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) + 1
        mx = int(stats[main_idx, cv2.CC_STAT_LEFT])
        my = int(stats[main_idx, cv2.CC_STAT_TOP])
        mw = int(stats[main_idx, cv2.CC_STAT_WIDTH])
        mh = int(stats[main_idx, cv2.CC_STAT_HEIGHT])
        pad = 48
        keep = lbl == main_idx
        for i in range(1, num_lbl):
            if i == main_idx:
                continue
            area = int(stats[i, cv2.CC_STAT_AREA])
            ix, iy, iw, ih = (
                int(stats[i, cv2.CC_STAT_LEFT]),
                int(stats[i, cv2.CC_STAT_TOP]),
                int(stats[i, cv2.CC_STAT_WIDTH]),
                int(stats[i, cv2.CC_STAT_HEIGHT]),
            )
            near_main = (ix <= mx + mw + pad) and (ix + iw >= mx - pad) and (iy <= my + mh + pad) and (iy + ih >= my - pad)
            if area >= min_keep or (near_main and area >= 12):
                keep |= lbl == i
        alpha = np.where(keep, alpha, 0).astype(np.uint8)

    # Aggressive 4px edge-band blue despill
    near_edge = ndimage.binary_dilation(alpha < 250, iterations=4) & (alpha > 0)
    r_out = r.copy()
    g_out = g.copy()
    b_out = b.copy()
    spill_cap = np.maximum(r, g) * 1.00 + 1.0
    b_out = np.where(near_edge & (b_out > spill_cap), spill_cap, b_out)

    # Suppress remaining faint cyan/blue outer edge haze
    edge_haze = near_edge & (b > max_rg + 8.0) & (alpha < 235)
    alpha_f = alpha.astype(np.float32) * np.where(edge_haze, 0.55, 1.0)
    alpha_out = np.clip(alpha_f, 0.0, 255.0).astype(np.uint8)

    rgba = np.dstack([
        np.clip(r_out, 0, 255).astype(np.uint8),
        np.clip(g_out, 0, 255).astype(np.uint8),
        np.clip(b_out, 0, 255).astype(np.uint8),
        alpha_out,
    ])
    return rgba, bg_rgb


def _frame_bbox_and_com(rgba: np.ndarray) -> tuple[tuple[int, int, int, int] | None, float]:
    ys, xs = np.where(rgba[:, :, 3] > 28)
    if len(xs) < 100:
        return None, rgba.shape[1] / 2.0
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), float(xs.mean())


def _trim_loop_seam(frames_rgb: list[np.ndarray]) -> tuple[list[np.ndarray], float]:
    """Compare last 3 frames to frame 0 and drop duplicate tail frame(s)."""
    if len(frames_rgb) < 8:
        return frames_rgb, 0.0
    f0 = frames_rgb[0].astype(np.float32)
    tail_scores = [
        (i, float(np.mean((frames_rgb[i].astype(np.float32) - f0) ** 2)))
        for i in range(len(frames_rgb) - 3, len(frames_rgb))
    ]
    # Find closest match to frame 0 inside last 3 frames; slice right before it if nearly identical
    best_i, best_mse = min(tail_scores, key=lambda x: x[1])
    if best_i >= len(frames_rgb) - 2 and best_mse < 450.0:
        trimmed = frames_rgb[:best_i]
    else:
        trimmed = frames_rgb[:-1]  # always drop final duplicate end-frame
    seam_mse = float(np.mean((trimmed[-1].astype(np.float32) - f0) ** 2))
    return trimmed, round(seam_mse, 2)


def make_checker(w: int, h: int, tile: int = 12) -> Image.Image:
    ys = np.arange(h)[:, None] // tile
    xs = np.arange(w)[None, :] // tile
    arr = np.where(((xs + ys) % 2)[:, :, None] == 0, 42, 62).astype(np.uint8)
    return Image.fromarray(np.repeat(arr, 3, axis=2), mode="RGB").convert("RGBA")


def build_qa_sheet(anim_names: list[str], out_path: Path) -> None:
    if not anim_names:
        return
    label_w = 175
    cell = 160
    cols = 8
    header_h = 34
    w = label_w + cols * cell
    h = header_h + len(anim_names) * cell
    sheet = Image.new("RGBA", (w, h), (22, 24, 30, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 17)
        font_sm = ImageFont.truetype("arial.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
        font_sm = font

    for c in range(cols):
        draw.text((label_w + c * cell + cell // 2 - 14, 9), f"S{c + 1}/8", fill=(242, 184, 75, 255), font=font_sm)

    base_line = int(round(BASELINE_Y * (cell / CANVAS)))
    for r, name in enumerate(anim_names):
        y0 = header_h + r * cell
        draw.rectangle([0, y0, label_w, y0 + cell], fill=(28, 30, 38, 255))
        folder = OUT_DIR / name
        fps_str = ""
        files = sorted(folder.glob("frame_*.png")) if folder.exists() else []
        meta_p = folder / "meta.json"
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            fps_str = f"\n{meta.get('frame_count', len(files))}f @ {meta.get('fps', '?')}fps"
        draw.text((10, y0 + cell // 2 - 18), name + fps_str, fill=(240, 240, 245, 255), font=font)

        if files:
            indices = np.linspace(0, len(files) - 1, cols).round().astype(int)
        else:
            indices = []
        for c in range(cols):
            x0 = label_w + c * cell
            sheet.paste(make_checker(cell, cell, 12), (x0, y0))
            if len(indices) > 0:
                fp = files[int(indices[c])]
                fr = Image.open(fp).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.alpha_composite(fr, (x0, y0))
            draw.line([(x0, y0 + base_line), (x0 + cell, y0 + base_line)], fill=(255, 80, 80, 140), width=1)
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(70, 75, 92, 255), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)


def build_size_comparison(out_path: Path) -> None:
    """Render all 12 video animations side-by-side (canonical + mid-action) on ONE red baseline."""
    names = [s[0] for s in VIDEO_SPECS if (OUT_DIR / s[0]).exists()]
    if not names:
        return
    cell = 180
    header_h = 34
    label_w = 96
    rows = 2
    w = label_w + len(names) * cell
    h = header_h + rows * cell
    sheet = Image.new("RGBA", (w, h), (22, 24, 30, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 14)
        font_b = ImageFont.truetype("arial.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
        font_b = font

    row_labels = ["Start (F0)", "Mid-Action"]
    base_line = int(round(BASELINE_Y * (cell / CANVAS)))

    for r in range(rows):
        y0 = header_h + r * cell
        draw.rectangle([0, y0, label_w, y0 + cell], fill=(28, 30, 38, 255))
        draw.text((8, y0 + cell // 2 - 8), row_labels[r], fill=(242, 184, 75, 255), font=font)
        for c, name in enumerate(names):
            x0 = label_w + c * cell
            if r == 0:
                draw.text((x0 + 8, 9), name, fill=(245, 241, 232, 255), font=font_b)
            sheet.paste(make_checker(cell, cell, 12), (x0, y0))
            files = sorted((OUT_DIR / name).glob("frame_*.png"))
            if files:
                idx = 0 if r == 0 else len(files) // 2
                fr = Image.open(files[idx]).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.alpha_composite(fr, (x0, y0))
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(62, 68, 84, 255), width=1)
        # ONE continuous red ground baseline across all 12 animations
        draw.line([(label_w, y0 + base_line), (w, y0 + base_line)], fill=(255, 78, 78, 220), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)


def extract_one(spec: tuple[str, int, str, float, int, int]) -> dict[str, Any]:
    anim_name, extract_fps, mode, target_sqrt_area, max_w, max_h = spec
    mp4 = RAW_VID_DIR / f"{anim_name}.mp4"
    if not mp4.exists():
        return {"anim": anim_name, "status": "missing_mp4", "frames": 0}

    with tempfile.TemporaryDirectory(prefix=f"miyako_{anim_name}_") as td:
        pattern = str(Path(td) / "raw_%04d.png")
        cmd = [
            str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mp4),
            "-vf", f"fps={extract_fps}",
            pattern,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            return {"anim": anim_name, "status": "ffmpeg_error", "error": res.stderr[:500]}

        raw_files = sorted(Path(td).glob("raw_*.png"))
        if len(raw_files) < 6:
            return {"anim": anim_name, "status": "too_few_frames", "frames": len(raw_files)}
        frames_rgb = [np.array(Image.open(fp).convert("RGB")) for fp in raw_files]

    frames_rgb, seam_mse = _trim_loop_seam(frames_rgb)
    keyed: list[np.ndarray] = []
    bboxes: list[tuple[int, int, int, int]] = []
    coms: list[float] = []
    for rgb in frames_rgb:
        rgba, _ = key_chroma_blue_mp4(rgb)
        bb, x_com = _frame_bbox_and_com(rgba)
        if bb is not None:
            keyed.append(rgba)
            bboxes.append(bb)
            coms.append(x_com)

    if len(keyed) < 6:
        return {"anim": anim_name, "status": "empty_after_key", "frames": len(keyed)}

    # Robust union bounding box across all frames (ignores 2% stray outlier spikes)
    x0s = np.array([b[0] for b in bboxes])
    y0s = np.array([b[1] for b in bboxes])
    x1s = np.array([b[2] for b in bboxes])
    y1s = np.array([b[3] for b in bboxes])

    ux0 = int(np.percentile(x0s, 2))
    uy0 = int(np.percentile(y0s, 2))
    ux1 = int(np.percentile(x1s, 98))
    uy1 = int(np.percentile(y1s, 98))
    # Clamp slightly outward so whiskers never get clipped
    full_h, full_w = keyed[0].shape[:2]
    ux0 = max(0, min(ux0, int(x0s.min())))
    uy0 = max(0, min(uy0, int(y0s.min())))
    ux1 = min(full_w, max(ux1, int(x1s.max())))
    uy1 = min(full_h, max(uy1, int(y1s.max())))
    uw = max(1, ux1 - ux0)
    uh = max(1, uy1 - uy0)

    out_dir = OUT_DIR / anim_name
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Smooth horizontal centroid for walk/run drift cancellation
    com_arr = np.array(coms, dtype=np.float32)
    win = min(5, len(com_arr) if len(com_arr) % 2 == 1 else len(com_arr) - 1)
    if win >= 3:
        pad = win // 2
        smooth_com = np.convolve(np.pad(com_arr, pad, mode="edge"), np.ones(win) / win, mode="valid")
    else:
        smooth_com = com_arr

    if mode == "track_ground":
        max_fw = max(b[2] - b[0] for b in bboxes)
        max_fh = max(b[3] - b[1] for b in bboxes)
        raw_areas = [float((rgba[:, :, 3] > 28).sum()) for rgba in keyed]
        med_sqrt_area = float(np.sqrt(np.median(raw_areas)))
        scale = min(target_sqrt_area / max(1.0, med_sqrt_area), max_w / max(1, max_fw), max_h / max(1, max_fh))
    else:
        raw_areas = [float((rgba[:, :, 3] > 28).sum()) for rgba in keyed]
        med_sqrt_area = float(np.sqrt(np.median(raw_areas)))
        scale = min(target_sqrt_area / max(1.0, med_sqrt_area), max_w / uw, max_h / uh)

    blue_left_list = []
    opaque_list = []
    top_ys = []
    warnings = []

    for i, rgba in enumerate(keyed):
        canvas = np.zeros((CANVAS, CANVAS, 4), dtype=np.uint8)
        if mode == "track_ground":
            bx0, by0, bx1, by1 = bboxes[i]
            crop = rgba[by0:by1, bx0:bx1]
            cw, ch = bx1 - bx0, by1 - by0
            nw = max(1, int(round(cw * scale)))
            nh = max(1, int(round(ch * scale)))
            res_im = np.array(Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS))
            local_com = (smooth_com[i] - bx0) * scale
            px = int(round(CANVAS / 2.0 - local_com))
            py = int(round(BASELINE_Y - nh))
        else:
            crop = rgba[uy0:uy1, ux0:ux1]
            nw = max(1, int(round(uw * scale)))
            nh = max(1, int(round(uh * scale)))
            res_im = np.array(Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS))
            if mode == "union_ground":
                # Keep frame 0's feet aligned near BASELINE_Y even if a tail tip dips lower
                px = int(round((CANVAS - nw) / 2.0))
                f0_bottom_in_union = (bboxes[0][3] - uy0) * scale
                py = int(round(BASELINE_Y - f0_bottom_in_union))
                # Clamp softly if extreme downward dip would clip outside bottom of canvas
                if py + nh > CANVAS - 2:
                    py = CANVAS - nh - 2
            elif mode == "union_top":
                px = int(round((CANVAS - nw) / 2.0))
                py = 22
            else:  # union_center
                px = int(round((CANVAS - nw) / 2.0))
                py = int(round((CANVAS - nh) / 2.0))

        px = max(2, min(CANVAS - nw - 2, px))
        py = max(2, min(CANVAS - nh - 2, py))
        sx0, sy0 = max(0, -px), max(0, -py)
        dx0, dy0 = max(0, px), max(0, py)
        cw_cp = min(nw - sx0, CANVAS - dx0)
        ch_cp = min(nh - sy0, CANVAS - dy0)
        if cw_cp > 0 and ch_cp > 0:
            canvas[dy0 : dy0 + ch_cp, dx0 : dx0 + cw_cp] = res_im[sy0 : sy0 + ch_cp, sx0 : sx0 + cw_cp]

        Image.fromarray(canvas, mode="RGBA").save(out_dir / f"frame_{i:03d}.png")

        a = canvas[:, :, 3]
        r_c = canvas[:, :, 0].astype(np.int16)
        g_c = canvas[:, :, 1].astype(np.int16)
        b_c = canvas[:, :, 2].astype(np.int16)
        opaque = int((a > 20).sum())
        ys_op = np.where(a > 28)[0]
        if len(ys_op):
            top_ys.append(int(ys_op.min()))
        blue_left = int(((a > 120) & (b_c - np.maximum(r_c, g_c) > 65)).sum())
        opaque_list.append(opaque)
        blue_left_list.append(blue_left)
        if blue_left > 180:
            warnings.append(f"frame_{i:03d} blue_left={blue_left}")
        if opaque < 1200:
            warnings.append(f"frame_{i:03d} small={opaque}")

    head_top_ratio = round(float(np.median(top_ys) / CANVAS), 4) if top_ys else 0.25
    med_sqrt_out = round(float(np.sqrt(np.median(opaque_list))), 1) if opaque_list else 0.0

    meta = {
        "anim": anim_name,
        "fps": extract_fps,
        "frame_count": len(keyed),
        "canvas": CANVAS,
        "baseline_y": BASELINE_Y,
        "head_top_ratio": head_top_ratio,
        "med_sqrt_area": med_sqrt_out,
        "source": "omni-1.2-flash-720p-loop",
        "align_mode": mode,
        "seam_mse": seam_mse,
        "scale": round(float(scale), 4),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return {
        **meta,
        "status": "ok" if not warnings else "warn",
        "max_blue_left": max(blue_left_list) if blue_left_list else 0,
        "min_opaque": min(opaque_list) if opaque_list else 0,
        "max_opaque": max(opaque_list) if opaque_list else 0,
        "warnings": warnings[:10],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+", default=None)
    parser.add_argument("--qa-name", default=None)
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    if args.only:
        wanted = set(args.only)
        specs = [s for s in VIDEO_SPECS if s[0] in wanted]
    else:
        specs = list(VIDEO_SPECS)

    reports = []
    done = []
    for spec in specs:
        rep = extract_one(spec)
        reports.append(rep)
        if rep["status"] in ("ok", "warn"):
            done.append(spec[0])
        print(
            f"[extract] {spec[0]:12s} -> {rep['status']:10s} "
            f"frames={rep.get('frame_count', 0):2d} fps={rep.get('fps', 0):2d} "
            f"seam_mse={rep.get('seam_mse', '-')} blue_max={rep.get('max_blue_left', '-')}",
            flush=True,
        )

    if done:
        if args.qa_name:
            build_qa_sheet(done, QA_DIR / args.qa_name)
        elif len(done) <= 4:
            build_qa_sheet(done, QA_DIR / "video_qa_pilot.png")
        else:
            build_qa_sheet(done[:6], QA_DIR / "video_qa_1_6.png")
            build_qa_sheet(done[6:], QA_DIR / "video_qa_7_12.png")
        if len(done) >= 12 or not args.only:
            build_size_comparison(QA_DIR / "size_comparison_all_12.png")

    report_path = QA_DIR / "video_qa_report.json"
    report_path.write_text(json.dumps({"animations": reports}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[qa] Saved report -> {report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
