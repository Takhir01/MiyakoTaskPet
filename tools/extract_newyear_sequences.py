#!/usr/bin/env python3
"""Extract native AI-generated New Year Miyako RGBA PNG sequences (video + 8-frame classic)
from Google Flow V2V omni-1.2-flash chroma-blue MP4 loops into assets/characters/miyako_newyear/.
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

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from extract_video_sequences import (  # noqa: E402
    BASELINE_Y,
    CANVAS,
    FFMPEG,
    _frame_bbox_and_com,
    _trim_loop_seam,
    key_chroma_blue_mp4,
    make_checker,
)

RAW_VID_DIR = ROOT / "assets" / "video_loops_newyear" / "raw"
CHAR_DIR = ROOT / "assets" / "characters" / "miyako_newyear"
OUT_VID_DIR = CHAR_DIR / "sprites_video"
OUT_SHEET_DIR = CHAR_DIR / "sprites"
SKIN_LEGACY_DIR = ROOT / "assets" / "skins" / "new_year"
QA_DIR = ROOT / "assets" / "qa"

# Area-invariant targets ~1.08x classic Miyako to account for the plush Santa hat + antlers area
VIDEO_SPECS: list[tuple[str, int, str, float, int, int]] = [
    ("idle",        8,  "union_ground", 124.0, 308, 298),
    ("walk",        12, "track_ground", 124.0, 310, 298),
    ("run",         12, "track_ground", 120.0, 312, 298),
    ("sit_look",    8,  "union_ground", 124.0, 308, 298),
    ("sleep",       8,  "union_ground", 113.0, 308, 298),
    ("groom",       10, "union_ground", 124.0, 308, 298),
    ("stretch",     10, "union_ground", 120.0, 312, 298),
    ("jump",        12, "union_center", 120.0, 312, 298),
    ("play_pounce", 12, "union_ground", 120.0, 312, 298),
    ("pet_happy",   10, "union_ground", 124.0, 308, 298),
    ("celebrate",   12, "union_ground", 120.0, 312, 302),
    ("drag_dangle", 10, "union_top",    113.0, 304, 294),
]


def _ensure_character_meta() -> None:
    CHAR_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ("badge.png", "badge_256.png"):
        dst = CHAR_DIR / fname
        src = SKIN_LEGACY_DIR / fname
        if not dst.exists() and src.exists():
            shutil.copy2(src, dst)
    meta = {
        "id": "miyako_newyear",
        "name": "Мияко • Новый год",
        "emoji": "🎅",
        "base_sprite_px": 200,
        "baseline_ratio": round(BASELINE_Y / CANVAS, 6),
        "festive_snow": True,
        "greeting": "С Новым годом! Шапка и рожки готовы 🎅🦌✨",
    }
    (CHAR_DIR / "character.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def build_qa_sheet(anim_names: list[str], out_path: Path) -> None:
    if not anim_names:
        return
    label_w = 175
    cell = 160
    cols = 8
    header_h = 34
    sheet = Image.new("RGBA", (label_w + cols * cell, header_h + len(anim_names) * cell), (22, 24, 30, 255))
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
        folder = OUT_VID_DIR / name
        fps_str = ""
        files = sorted(folder.glob("frame_*.png")) if folder.exists() else []
        meta_p = folder / "meta.json"
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            fps_str = f"\n{meta.get('frame_count', len(files))}f @ {meta.get('fps', '?')}fps"
        draw.text((10, y0 + cell // 2 - 18), name + fps_str, fill=(240, 240, 245, 255), font=font)

        indices = np.linspace(0, len(files) - 1, cols).round().astype(int) if files else []
        for c in range(cols):
            x0 = label_w + c * cell
            sheet.paste(make_checker(cell, cell, 12), (x0, y0))
            if len(indices) > 0:
                fr = Image.open(files[int(indices[c])]).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.alpha_composite(fr, (x0, y0))
            draw.line([(x0, y0 + base_line), (x0 + cell, y0 + base_line)], fill=(255, 80, 80, 140), width=1)
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(70, 75, 92, 255), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)


def build_size_comparison(out_path: Path) -> None:
    names = [s[0] for s in VIDEO_SPECS if (OUT_VID_DIR / s[0]).exists()]
    if not names:
        return
    cell = 180
    header_h = 34
    label_w = 96
    rows = 2
    sheet = Image.new("RGBA", (label_w + len(names) * cell, header_h + rows * cell), (22, 24, 30, 255))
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
            files = sorted((OUT_VID_DIR / name).glob("frame_*.png"))
            if files:
                idx = 0 if r == 0 else len(files) // 2
                fr = Image.open(files[idx]).convert("RGBA").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.alpha_composite(fr, (x0, y0))
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(62, 68, 84, 255), width=1)
        draw.line([(label_w, y0 + base_line), (label_w + len(names) * cell, y0 + base_line)], fill=(255, 78, 78, 220), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_path)


def extract_one(spec: tuple[str, int, str, float, int, int]) -> dict[str, Any]:
    anim_name, extract_fps, mode, target_sqrt_area, max_w, max_h = spec
    mp4 = RAW_VID_DIR / f"{anim_name}.mp4"
    if not mp4.exists():
        return {"anim": anim_name, "status": "missing_mp4", "frames": 0}

    with tempfile.TemporaryDirectory(prefix=f"miyako_ny_{anim_name}_") as td:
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

    x0s = np.array([b[0] for b in bboxes])
    y0s = np.array([b[1] for b in bboxes])
    x1s = np.array([b[2] for b in bboxes])
    y1s = np.array([b[3] for b in bboxes])
    full_h, full_w = keyed[0].shape[:2]
    ux0 = max(0, min(int(np.percentile(x0s, 2)), int(x0s.min())))
    uy0 = max(0, min(int(np.percentile(y0s, 2)), int(y0s.min())))
    ux1 = min(full_w, max(int(np.percentile(x1s, 98)), int(x1s.max())))
    uy1 = min(full_h, max(int(np.percentile(y1s, 98)), int(y1s.max())))
    uw = max(1, ux1 - ux0)
    uh = max(1, uy1 - uy0)

    out_dir = OUT_VID_DIR / anim_name
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    com_arr = np.array(coms, dtype=np.float32)
    win = min(5, len(com_arr) if len(com_arr) % 2 == 1 else len(com_arr) - 1)
    if win >= 3:
        pad = win // 2
        smooth_com = np.convolve(np.pad(com_arr, pad, mode="edge"), np.ones(win) / win, mode="valid")
    else:
        smooth_com = com_arr

    raw_areas = [float((rgba[:, :, 3] > 28).sum()) for rgba in keyed]
    med_sqrt_area = float(np.sqrt(np.median(raw_areas)))
    if mode == "track_ground":
        max_fw = max(b[2] - b[0] for b in bboxes)
        max_fh = max(b[3] - b[1] for b in bboxes)
        scale = min(target_sqrt_area / max(1.0, med_sqrt_area), max_w / max(1, max_fw), max_h / max(1, max_fh))
    else:
        scale = min(target_sqrt_area / max(1.0, med_sqrt_area), max_w / uw, max_h / uh)

    blue_left_list, opaque_list, top_ys, warnings = [], [], [], []
    saved_canvases: list[Image.Image] = []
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
                px = int(round((CANVAS - nw) / 2.0))
                f0_bottom_in_union = (bboxes[0][3] - uy0) * scale
                py = int(round(BASELINE_Y - f0_bottom_in_union))
                if py + nh > CANVAS - 2:
                    py = CANVAS - nh - 2
            elif mode == "union_top":
                px = int(round((CANVAS - nw) / 2.0))
                py = 14
            else:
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

        pil_out = Image.fromarray(canvas, mode="RGBA")
        pil_out.save(out_dir / f"frame_{i:03d}.png")
        saved_canvases.append(pil_out)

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

    # Also sample 8 evenly spaced classic frames into sprites/<anim>/frame_00..07.png
    sh_dir = OUT_SHEET_DIR / anim_name
    if sh_dir.exists():
        shutil.rmtree(sh_dir)
    sh_dir.mkdir(parents=True, exist_ok=True)
    idxs = np.linspace(0, len(saved_canvases) - 1, 8).round().astype(int)
    for k, fi in enumerate(idxs):
        saved_canvases[int(fi)].save(sh_dir / f"frame_{k:02d}.png")

    head_top_ratio = round(float(np.median(top_ys) / CANVAS), 4) if top_ys else 0.20
    med_sqrt_out = round(float(np.sqrt(np.median(opaque_list))), 1) if opaque_list else 0.0
    meta = {
        "anim": anim_name,
        "fps": extract_fps,
        "frame_count": len(keyed),
        "canvas": CANVAS,
        "baseline_y": BASELINE_Y,
        "head_top_ratio": head_top_ratio,
        "med_sqrt_area": med_sqrt_out,
        "source": "omni-1.2-flash-720p-v2v-newyear",
        "align_mode": mode,
        "seam_mse": seam_mse,
        "scale": round(float(scale), 4),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {
        **meta,
        "status": "ok" if not warnings else "warn",
        "max_blue_left": max(blue_left_list) if blue_left_list else 0,
        "warnings": warnings[:10],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+", default=None)
    parser.add_argument("--qa-name", default=None)
    args = parser.parse_args()

    _ensure_character_meta()
    OUT_VID_DIR.mkdir(parents=True, exist_ok=True)
    OUT_SHEET_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    specs = [s for s in VIDEO_SPECS if s[0] in set(args.only)] if args.only else list(VIDEO_SPECS)
    reports, done = [], []
    for spec in specs:
        rep = extract_one(spec)
        reports.append(rep)
        if rep["status"] in ("ok", "warn"):
            done.append(spec[0])
        print(
            f"[extract-ny] {spec[0]:12s} -> {rep['status']:10s} "
            f"frames={rep.get('frame_count', 0):2d} fps={rep.get('fps', 0):2d} "
            f"seam_mse={rep.get('seam_mse', '-')} blue_max={rep.get('max_blue_left', '-')} "
            f"med_sqrtA={rep.get('med_sqrt_area', '-')}",
            flush=True,
        )

    if done:
        if args.qa_name:
            build_qa_sheet(done, QA_DIR / args.qa_name)
        elif len(done) <= 4:
            build_qa_sheet(done, QA_DIR / "newyear_v2v_pilot.png")
        else:
            build_qa_sheet(done[:6], QA_DIR / "newyear_v2v_1_6.png")
            build_qa_sheet(done[6:], QA_DIR / "newyear_v2v_7_12.png")
        if len(done) >= 12 or not args.only:
            build_size_comparison(QA_DIR / "newyear_size_comparison_all_12.png")

    report_path = QA_DIR / "newyear_v2v_report.json"
    report_path.write_text(json.dumps({"animations": reports}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[qa] Saved report -> {report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
