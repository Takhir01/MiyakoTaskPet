#!/usr/bin/env python3
"""Build Miyako New Year skin assets (Santa hat + reindeer antlers, festive badge)
and compute smoothed per-frame head crown anchors across all 12 animations.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
RAW_HAT = ROOT / "assets" / "raw" / "newyear_hat_antlers_raw.png"
RAW_BADGE = ROOT / "assets" / "raw" / "miyako_badge_newyear_raw.png"
OUT_DIR = ROOT / "assets" / "skins" / "new_year"
QA_DIR = ROOT / "assets" / "qa"

CANVAS = 320
SIDE_PROFILE = {"walk", "run", "stretch", "jump"}

# Fine-tuned per-animation offsets (canvas pixels on 320x320) & width multiplier
ANIM_TUNING: dict[str, dict[str, float]] = {
    "idle":        {"dx": 0.0, "dy": 4.0, "scale_mul": 1.18, "tilt": 0.0},
    "sit_look":    {"dx": 0.0, "dy": 4.0, "scale_mul": 1.18, "tilt": 0.0},
    "pet_happy":   {"dx": 0.0, "dy": 4.0, "scale_mul": 1.18, "tilt": 0.0},
    "groom":       {"dx": -2.0, "dy": 4.0, "scale_mul": 1.15, "tilt": -3.0},
    "celebrate":   {"dx": 0.0, "dy": 5.0, "scale_mul": 1.16, "tilt": 0.0},
    "drag_dangle": {"dx": 0.0, "dy": 3.0, "scale_mul": 1.18, "tilt": 0.0},
    "play_pounce": {"dx": 2.0, "dy": 5.0, "scale_mul": 1.15, "tilt": 5.0},
    "sleep":       {"dx": -1.0, "dy": 4.0, "scale_mul": 1.06, "tilt": -6.0},
    "walk":        {"dx": -3.0, "dy": 6.0, "scale_mul": 1.08, "tilt": 4.0},
    "run":         {"dx": -3.0, "dy": 6.0, "scale_mul": 1.06, "tilt": 7.0},
    "stretch":     {"dx": -3.0, "dy": 6.0, "scale_mul": 1.06, "tilt": 5.0},
    "jump":        {"dx": -3.0, "dy": 6.0, "scale_mul": 1.08, "tilt": -5.0},
}


def chroma_key_green(src_path: Path) -> Image.Image:
    im = Image.open(src_path).convert("RGBA")
    arr = np.array(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    max_rb = np.maximum(r, b)
    g_excess = g - max_rb

    # Strong pure neon green background -> transparent; soft ramp on antialiased edges
    alpha = np.ones_like(g, dtype=np.float32)
    full_bg = (g_excess > 68.0) & (g > 105.0)
    edge_bg = (g_excess > 20.0) & (g > 60.0) & (~full_bg)
    alpha[full_bg] = 0.0
    alpha[edge_bg] = np.clip((68.0 - g_excess[edge_bg]) / (68.0 - 20.0), 0.0, 1.0)

    # Despill green fringe cleanly without hurting golden eyes (where r ~ g)
    spill = g_excess > 8.0
    arr[:, :, 1] = np.where(spill, max_rb + np.minimum(g_excess, 8.0) * 0.2, g)
    arr[:, :, 3] = np.clip(alpha * 255.0, 0.0, 255.0)

    out = arr.astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def build_hat_asset() -> tuple[Image.Image, float, float]:
    rgba = chroma_key_green(RAW_HAT)
    arr = np.array(rgba)
    a = arr[:, :, 3]
    ys, xs = np.where(a > 40)
    if len(xs) == 0:
        raise RuntimeError("No opaque pixels left after chroma-keying hat!")

    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    crop = rgba.crop((x0, y0, x1 + 1, y1 + 1))

    # Locate the white fur trim headband (ignore left drooping pom-pom!) to center X accurately
    carr = np.array(crop)
    ch, cw = carr.shape[:2]
    r, g, b, ca = carr[:, :, 0], carr[:, :, 1], carr[:, :, 2], carr[:, :, 3]
    white_fur = (ca > 180) & (r > 210) & (g > 200) & (b > 185)
    # Only lower-middle band where the curved fur brim sits, skipping the far-left pom-pom
    wy, wx = np.where(white_fur[int(ch * 0.45):int(ch * 0.90), int(cw * 0.20):int(cw * 0.92)])
    if len(wx) > 100:
        brim_cx = float(int(cw * 0.20) + np.median(wx))
        # Find the underside arch center right at brim_cx (the highest transparent gap under the brim arch!)
        bx_lo = max(0, int(brim_cx - cw * 0.06))
        bx_hi = min(cw, int(brim_cx + cw * 0.06))
        col_slice = ca[int(ch * 0.50):, bx_lo:bx_hi]
        opaque_rows = np.where(col_slice.max(axis=1) > 180)[0]
        if len(opaque_rows) > 0:
            brim_arch_y = float(int(ch * 0.50) + int(opaque_rows.max()))
        else:
            brim_arch_y = float(ch * 0.80)
    else:
        brim_cx = cw * 0.54
        brim_arch_y = ch * 0.80

    # Place cropped hat on a 256x256 RGBA canvas with brim center at (0.50, 0.82)
    out_sz = 256
    target_ax = out_sz * 0.50
    target_ay = out_sz * 0.82
    # Scale so largest horizontal span fits cleanly inside 240 px (left/right margin >= 8 px)
    left_dist = brim_cx
    right_dist = cw - brim_cx
    max_half = max(left_dist, right_dist)
    scale = min((out_sz * 0.46) / max(1.0, max_half), (out_sz * 0.78) / max(1.0, brim_arch_y))
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (out_sz, out_sz), (0, 0, 0, 0))
    px = int(round(target_ax - brim_cx * scale))
    py = int(round(target_ay - brim_arch_y * scale))
    canvas.alpha_composite(resized, (px, py))

    out_path = OUT_DIR / "hat_antlers.png"
    canvas.save(out_path)
    print(f"Saved {out_path} (brim_cx_norm={brim_cx/cw:.3f}, arch_y_norm={brim_arch_y/ch:.3f}, anchor=(0.50, 0.82))")
    return canvas, 0.50, 0.82


def build_badge_assets() -> None:
    rgba = chroma_key_green(RAW_BADGE)
    arr = np.array(rgba)
    ys, xs = np.where(arr[:, :, 3] > 35)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    crop = rgba.crop((x0, y0, x1 + 1, y1 + 1))

    for fname, sz in (("badge.png", 160), ("badge_256.png", 256)):
        cw, ch = crop.size
        pad = int(sz * 0.03)
        scale = min((sz - pad * 2) / max(1, cw), (sz - pad * 2) / max(1, ch))
        nw = max(1, int(round(cw * scale)))
        nh = max(1, int(round(ch * scale)))
        res = crop.resize((nw, nh), Image.Resampling.LANCZOS)
        out = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        px = (sz - nw) // 2
        py = sz - nh - max(1, int(sz * 0.015))
        out.alpha_composite(res, (px, py))
        out.save(OUT_DIR / fname)
        print(f"Saved {OUT_DIR / fname} ({sz}x{sz})")


def find_head_raw(arr: np.ndarray, anim: str) -> tuple[float, float, float]:
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    a = arr[:, :, 3]
    alpha_mask = a > 80
    ys, xs = np.where(alpha_mask)
    if len(xs) == 0:
        return 160.0, 120.0, 56.0
    x0, x1 = int(xs.min()), int(xs.max())
    bw = max(1, x1 - x0)

    if anim in SIDE_PROFILE:
        hx0 = int(x0 + 0.62 * bw)
        sub = alpha_mask[:, hx0:x1 + 1]
        sy, sx = np.where(sub)
        if len(sx) == 0:
            return float(x1 - 24), float(ys.min() + 18), 52.0
        top_y = int(sy.min())
        band = sy <= top_y + 24
        cx = float(hx0 + np.median(sx[band])) - 4.0
        wband = (sy >= top_y + 12) & (sy <= top_y + 38)
        hw = float(sx[wband].max() - sx[wband].min()) if wband.any() else 48.0
        return cx, float(top_y + 18), max(40.0, min(62.0, hw))

    # Front / 3-4 poses: restrict celebrate pink search horizontally to reject raised paw pads
    pink = (a > 160) & (r > 160) & ((r - g) > 20) & ((r - b) > 12) & (g > 70) & (g < 200)
    eyes = (a > 160) & (r > 125) & (g > 110) & (b < 95) & ((r - b) > 40) & ((g - b) > 30)
    if anim == "celebrate":
        inner = np.zeros_like(pink)
        lx = int(x0 + 0.25 * bw)
        rx = int(x0 + 0.75 * bw)
        inner[:, lx:rx] = True
        pink &= inner
        eyes &= inner

    py, px = np.where(pink)
    ey, ex = np.where(eyes)
    if len(px) >= 3:
        # Take central/lower nose cluster (below inner ears)
        ny = float(np.percentile(py, 75))
        nx = float(np.median(px[py >= ny - 16]))
    elif len(ex) >= 3:
        ny = float(np.median(ey)) + 10.0
        nx = float(np.median(ex))
    else:
        nx = float(x0 + 0.64 * bw)
        ny = float(ys.min() + 44)

    # Crown search tightly above the detected nose so raised paws in celebrate don't pull Y upward
    half_l = 24 if anim == "celebrate" else 34
    half_r = 22 if anim == "celebrate" else 24
    lx = max(0, int(nx - half_l))
    rx = min(arr.shape[1] - 1, int(nx + half_r))
    ty = max(0, int(ny - 58))
    by = max(ty + 1, int(ny - 8))
    sub = alpha_mask[ty:by, lx:rx + 1]
    sy, sx = np.where(sub)
    if len(sx) > 10:
        top_y = ty + int(sy.min())
        band = sy <= sy.min() + 24
        cx = float(lx + np.median(sx[band]))
        wband = (sy >= sy.min() + 14) & (sy <= sy.min() + 36)
        hw = float(sx[wband].max() - sx[wband].min()) if wband.any() else 50.0
        return cx, float(top_y + 15), max(40.0, min(62.0, hw))
    return nx - 3.0, ny - 32.0, 50.0


def circular_smooth(vals: list[float]) -> list[float]:
    n = len(vals)
    if n < 3:
        return list(vals)
    med = [
        float(np.median([vals[(i - 1) % n], vals[i], vals[(i + 1) % n]]))
        for i in range(n)
    ]
    return [
        0.25 * med[(i - 1) % n] + 0.50 * med[i] + 0.25 * med[(i + 1) % n]
        for i in range(n)
    ]


def track_pack(pack_dir: Path) -> dict[str, list[dict[str, float]]]:
    pack_data: dict[str, list[dict[str, float]]] = {}
    for d in sorted(pack_dir.iterdir()):
        if not d.is_dir():
            continue
        anim = d.name
        frames = sorted(d.glob("frame_*.png"))
        if not frames:
            continue
        raw_pts = [find_head_raw(np.array(Image.open(fp).convert("RGBA")), anim) for fp in frames]
        cxs = circular_smooth([p[0] for p in raw_pts])
        cys = circular_smooth([p[1] for p in raw_pts])
        hws = circular_smooth([p[2] for p in raw_pts])

        tune = ANIM_TUNING.get(anim, {"dx": 0.0, "dy": 4.0, "scale_mul": 1.15, "tilt": 0.0})
        med_hw = float(np.median(hws))
        # Clamp per-frame width tightly so hat doesn't breathe weirdly
        items: list[dict[str, float]] = []
        for cx, cy, hw in zip(cxs, cys, hws):
            eff_hw = 0.7 * med_hw + 0.3 * hw
            hat_w = eff_hw * tune["scale_mul"] * 1.48  # wider because antlers flare outside brim
            items.append({
                "cx": round((cx + tune["dx"]) / CANVAS, 4),
                "cy": round((cy + tune["dy"]) / CANVAS, 4),
                "scale": round(hat_w / CANVAS, 4),
                "tilt": round(tune["tilt"], 2),
            })
        pack_data[anim] = items
    return pack_data


def make_checker(w: int, h: int, cell: int = 12) -> Image.Image:
    im = Image.new("RGBA", (w, h), (32, 35, 44, 255))
    dr = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if ((x // cell) + (y // cell)) % 2 == 1:
                dr.rectangle([x, y, x + cell - 1, y + cell - 1], fill=(44, 48, 60, 255))
    return im


def composite_hat(base: Image.Image, hat: Image.Image, anc: dict[str, float], ax_norm: float, ay_norm: float) -> Image.Image:
    out = base.copy()
    w, h = out.size
    hat_w = max(8, int(round(anc["scale"] * w)))
    hat_h = max(8, int(round(hat_w * (hat.height / max(1, hat.width)))))
    hs = hat.resize((hat_w, hat_h), Image.Resampling.LANCZOS)
    tilt = float(anc.get("tilt", 0.0))
    if abs(tilt) > 0.2:
        # Rotate around anchor point by placing into padded canvas first
        ox = int(round(hat_w * ax_norm))
        oy = int(round(hat_h * ay_norm))
        pad = max(hat_w, hat_h)
        tmp = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
        tmp.alpha_composite(hs, (pad - ox, pad - oy))
        rot = tmp.rotate(-tilt, resample=Image.Resampling.BICUBIC, center=(pad, pad))
        px = int(round(anc["cx"] * w)) - pad
        py = int(round(anc["cy"] * h)) - pad
        out.alpha_composite(rot, (px, py))
    else:
        px = int(round(anc["cx"] * w - hat_w * ax_norm))
        py = int(round(anc["cy"] * h - hat_h * ay_norm))
        out.alpha_composite(hs, (px, py))
    return out


def render_qa_sheets(hat: Image.Image, ax_norm: float, ay_norm: float, anchors: dict[str, Any]) -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    vbase = ROOT / "assets" / "sprites_video"
    anims = sorted(anchors["video"].keys())
    cell = 160
    cols = 6
    rows = 2
    sheet = make_checker(cols * cell, rows * cell)
    dr = ImageDraw.Draw(sheet)
    # Two contact sheets: Start/Mid/End -> 12 cols x 3 rows at 128px!
    c2 = 144
    big = make_checker(len(anims) * c2, 3 * c2 + 26)
    bdr = ImageDraw.Draw(big)
    for col, anim in enumerate(anims):
        frames = sorted((vbase / anim).glob("frame_*.png"))
        ancs = anchors["video"][anim]
        picks = [0, len(frames) // 2, len(frames) - 1]
        bdr.text((col * c2 + 8, 6), anim, fill=(242, 184, 75, 255))
        for r_idx, fi in enumerate(picks):
            im = Image.open(frames[fi]).convert("RGBA")
            comp = composite_hat(im, hat, ancs[fi], ax_norm, ay_norm)
            comp_sm = comp.resize((c2, c2), Image.Resampling.LANCZOS)
            big.alpha_composite(comp_sm, (col * c2, 24 + r_idx * c2))
    out_qa = QA_DIR / "newyear_skin_all12_qa.png"
    big.save(out_qa)
    print(f"Saved {out_qa}")

    # Badge QA preview on dark background
    b_im = Image.open(OUT_DIR / "badge_256.png").convert("RGBA")
    bg = make_checker(280, 280)
    bg.alpha_composite(b_im, (12, 12))
    bg.save(QA_DIR / "newyear_badge_qa.png")
    print(f"Saved {QA_DIR / 'newyear_badge_qa.png'}")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hat, ax_norm, ay_norm = build_hat_asset()
    build_badge_assets()

    anchors = {
        "video": track_pack(ROOT / "assets" / "sprites_video"),
        "sheet": track_pack(ROOT / "assets" / "sprites"),
    }
    (OUT_DIR / "head_anchors.json").write_text(json.dumps(anchors, indent=2), encoding="utf-8")
    skin_meta = {
        "id": "miyako_newyear",
        "name": "Мияко • Новый год",
        "emoji": "🎅",
        "hat_file": "hat_antlers.png",
        "anchor_x": ax_norm,
        "anchor_y": ay_norm,
        "snow_particles": True,
        "bubble_lift_ratio": 0.24,
    }
    (OUT_DIR / "skin.json").write_text(json.dumps(skin_meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved head_anchors.json (video anims={len(anchors['video'])}, sheet anims={len(anchors['sheet'])})")
    render_qa_sheets(hat, ax_norm, ay_norm, anchors)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
