#!/usr/bin/env python3
"""Build 12 clean 1280x720 (16:9) #0055FF pure chroma-blue start/end loop
keyframes from the verified 2K Nano Banana 3 4x2 sprite sheets.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from slice_sprites import clean_cell, find_grid_cuts, key_chroma_blue  # noqa: E402

RAW_DIR = ROOT / "assets" / "raw"
KF_DIR = ROOT / "assets" / "video_loops" / "keyframes"
QA_DIR = ROOT / "assets" / "qa"

W, H = 1280, 720
CHROMA_BLUE = (0, 85, 255)  # #0055FF

# (raw_stem, anim_name, frame_idx, anchor_mode, target_h, max_w, anchor_y)
KEYFRAME_SPECS = [
    ("anim_01_idle",        "idle",        0, "ground", 400, 480, 595),
    ("anim_02_walk",        "walk",        0, "ground", 345, 520, 585),
    ("anim_03_run",         "run",         0, "ground", 325, 540, 585),
    ("anim_04_sit_look",    "sit_look",    0, "ground", 400, 480, 595),
    ("anim_05_sleep",       "sleep",       0, "ground", 250, 470, 575),
    ("anim_06_groom",       "groom",       0, "ground", 395, 480, 595),
    ("anim_07_stretch",     "stretch",     0, "ground", 335, 520, 585),
    ("anim_08_jump",        "jump",        0, "center", 325, 480, 410),
    ("anim_09_play_pounce", "play_pounce", 0, "ground", 300, 500, 585),
    ("anim_10_pet_happy",   "pet_happy",   0, "ground", 395, 480, 595),
    ("anim_11_celebrate",   "celebrate",   0, "ground", 350, 460, 595),
    ("anim_12_drag_dangle", "drag_dangle", 0, "top",    420, 360, 140),
]


def main() -> int:
    KF_DIR.mkdir(parents=True, exist_ok=True)
    QA_DIR.mkdir(parents=True, exist_ok=True)

    thumbs: list[tuple[str, Image.Image]] = []
    for raw_stem, anim_name, f_idx, mode, target_h, max_w, anchor_y in KEYFRAME_SPECS:
        src = RAW_DIR / f"{raw_stem}.png"
        if not src.exists():
            print(f"[error] Missing raw sheet: {src}", file=sys.stderr)
            return 1

        rgb = np.array(Image.open(src).convert("RGB"))
        rgba, _ = key_chroma_blue(rgb)
        xs, ys = find_grid_cuts(rgba, cols=4, rows=2)
        r = f_idx // 4
        c = f_idx % 4
        cell = rgba[ys[r] : ys[r + 1], xs[c] : xs[c + 1]]
        crop, bbox, x_com = clean_cell(cell)
        if bbox is None:
            print(f"[error] Empty cell for {anim_name} F{f_idx}", file=sys.stderr)
            return 1

        ch, cw, _ = crop.shape
        scale = min(target_h / max(1, ch), max_w / max(1, cw))
        nw = max(1, int(round(cw * scale)))
        nh = max(1, int(round(ch * scale)))
        cat_pil = Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (W, H), (*CHROMA_BLUE, 255))
        px = int(round(W / 2.0 - x_com * scale))
        if mode == "ground":
            py = int(round(anchor_y - nh))
        elif mode == "top":
            py = int(round(anchor_y))
        else:
            py = int(round(anchor_y - nh / 2.0))

        px = max(40, min(W - nw - 40, px))
        py = max(40, min(H - nh - 40, py))
        canvas.alpha_composite(cat_pil, (px, py))

        out_path = KF_DIR / f"{anim_name}_key.png"
        canvas.convert("RGB").save(out_path, format="PNG")
        print(f"[ok] {anim_name:12s} -> {out_path.name} (cat {nw}x{nh} at ({px},{py}))")
        thumbs.append((anim_name, canvas.convert("RGB")))

    # Build 4x3 overview contact sheet
    tw, th = 360, 202
    cols, rows = 4, 3
    grid = Image.new("RGB", (cols * tw, rows * th), (18, 20, 26))
    draw = ImageDraw.Draw(grid)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()

    for idx, (name, im) in enumerate(thumbs):
        rr = idx // cols
        cc = idx % cols
        t_im = im.resize((tw - 4, th - 4), Image.Resampling.LANCZOS)
        grid.paste(t_im, (cc * tw + 2, rr * th + 2))
        draw.rectangle([cc * tw + 6, rr * th + 6, cc * tw + 160, rr * th + 30], fill=(16, 18, 24))
        draw.text((cc * tw + 12, rr * th + 8), name, fill=(242, 184, 75), font=font)

    grid_path = QA_DIR / "loop_keyframes_grid.png"
    grid.save(grid_path)
    print(f"[qa] Saved grid -> {grid_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
