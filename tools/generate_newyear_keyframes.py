#!/usr/bin/env python3
"""Generate 12 clean 1280x720 #0055FF chroma-blue New Year Miyako keyframes
via Google Flow Nano Banana 3 (gflow image i2i, 0 Veo credits), editing each
verified base keyframe to wear the exact red Santa hat + reindeer antlers + bells
from ref_newyear_hat_blue.png.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from extract_video_sequences import key_chroma_blue_mp4  # noqa: E402

BASE_KF_DIR = ROOT / "assets" / "video_loops" / "keyframes"
WORK_DIR = ROOT / "assets" / "video_loops_newyear"
NY_KF_DIR = WORK_DIR / "keyframes"
RAW_KF_DIR = WORK_DIR / "keyframes_raw"
REF_BLUE = WORK_DIR / "ref_newyear_hat_blue.png"
PROJECT_FILE = WORK_DIR / "flow_kf_project.json"
QA_DIR = ROOT / "assets" / "qa"

W, H = 1280, 720
CHROMA_BLUE = (0, 85, 255)  # #0055FF

ANIMS = [
    ("idle",        "ground", 455, 520, 610, "Seated 3/4 view facing right: fit the red Santa hat, fluffy white trim, drooping pom-pom, chestnut-brown reindeer antlers, and tiny golden bells snugly on top of her head between/over her forehead."),
    ("walk",        "ground", 405, 560, 600, "Side-profile standing view facing right: fit the Santa hat, fluffy white brim, drooping pom-pom trailing slightly back, branching reindeer antlers, and golden bells naturally in side-profile perspective on her head."),
    ("run",         "ground", 385, 580, 600, "Side-profile running pose facing right: fit the Santa hat and reindeer antlers in side profile with the drooping red tip and white pom-pom streaming slightly backward."),
    ("sit_look",    "ground", 455, 520, 610, "Seated curious view facing slightly right: fit the Santa hat, fluffy white trim, drooping pom-pom, reindeer antlers, and golden bells naturally on her head."),
    ("sleep",       "ground", 300, 520, 590, "Curled sleeping cat ball facing right: rest the plush Santa hat, white fur trim, drooping pom-pom, small reindeer antlers, and golden bells cozily on her curled sleeping head. Eyes remain peacefully closed."),
    ("groom",       "ground", 450, 520, 610, "Seated grooming pose facing right: fit the Santa hat, white fur trim, drooping pom-pom, reindeer antlers, and golden bells cleanly on her head without blocking her paws."),
    ("stretch",     "ground", 395, 560, 600, "Side-profile standing stretch pose facing right: fit the Santa hat, fluffy white brim, drooping pom-pom, reindeer antlers, and golden bells in side-profile perspective on her head."),
    ("jump",        "center", 390, 540, 415, "Mid-air jump pose facing right: fit the Santa hat and reindeer antlers snugly on her head with the pom-pom slightly lifted by motion."),
    ("play_pounce", "ground", 355, 550, 600, "Playful crouching pounce pose facing right: fit the Santa hat, white fur trim, drooping pom-pom, reindeer antlers, and golden bells snugly on her crouched head."),
    ("pet_happy",   "ground", 450, 520, 610, "Happy seated pose facing right: fit the Santa hat, white fur trim, drooping pom-pom, reindeer antlers, and golden bells snugly on her head."),
    ("celebrate",   "ground", 420, 520, 610, "Joyful celebratory pose facing forward-right: fit the Santa hat, white fur trim, drooping pom-pom, reindeer antlers, and golden bells proudly on top of her head."),
    ("drag_dangle", "top",    470, 410, 125, "Upright dangling pose facing forward: fit the Santa hat, white fur trim, drooping pom-pom, reindeer antlers, and golden bells securely on top of her head with full generous headroom above the antlers."),
]

PROMPT_PREFIX = (
    "Edit the black-and-white tuxedo cat Miyako from reference image 1 to wear the EXACT "
    "festive New Year Santa hat with reindeer antlers from reference image 2: plush bright "
    "crimson-red Santa hat, thick fluffy cream-white fur trim brim curving snugly over her "
    "forehead, soft drooping red hat tip with fluffy cream-white pom-pom, cute branching "
    "warm chestnut-brown reindeer antlers rising symmetrically from the sides of the hat, "
    "and two tiny shiny golden jingle bells at the base of the antlers. "
    "Match the exact 2D hand-painted cel-shaded indie-game art style, dark #1A1A22 ink "
    "outlines, and lighting of reference image 1. "
    "STRICTLY KEEP reference image 1's exact body pose, leg positions, tail shape, face "
    "markings (glossy black fur, narrow white forehead blaze, pink nose, tiny black spot "
    "on lower-left chin, bright golden-yellow-green eyes, white chest bib, four white socks, "
    "solid black tail), framing, and scale. "
    "Background: 100% flat uniform solid #0055FF pure royal-blue chroma-key background with "
    "generous empty blue margin above the tall reindeer antlers so NOTHING is clipped. "
    "NO green colors anywhere, NO holly leaves, NO snow, NO sparkles, NO shadows, NO floor, "
    "NO text, NO props, NO extra objects. "
)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError("Empty stdout")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e != -1 and e > s:
            return json.loads(text[s : e + 1])
        raise


def _load_pid() -> str | None:
    if PROJECT_FILE.exists():
        try:
            return json.loads(PROJECT_FILE.read_text(encoding="utf-8")).get("project_id")
        except Exception:
            return None
    return None


def _save_pid(pid: str) -> None:
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECT_FILE.write_text(json.dumps({"project_id": pid, "title": "Miyako New Year Keyframes"}, indent=2), encoding="utf-8")


def _normalize_to_blue_canvas(raw_img_path: Path, out_path: Path, mode: str, target_h: int, max_w: int, anchor_y: int) -> None:
    rgb = np.array(Image.open(raw_img_path).convert("RGB"))
    rgba, _ = key_chroma_blue_mp4(rgb)
    ys, xs = np.where(rgba[:, :, 3] > 32)
    if len(xs) < 100:
        raise RuntimeError(f"Empty cat after keying {raw_img_path}")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop = rgba[y0:y1, x0:x1]
    ch, cw = crop.shape[:2]
    scale = min(target_h / max(1, ch), max_w / max(1, cw))
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    cat_pil = Image.fromarray(crop, mode="RGBA").resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (W, H), (*CHROMA_BLUE, 255))
    x_com = float(xs.mean() - x0)
    px = int(round(W / 2.0 - x_com * scale))
    if mode == "ground":
        py = int(round(anchor_y - nh))
    elif mode == "top":
        py = int(round(anchor_y))
    else:
        py = int(round(anchor_y - nh / 2.0))

    px = max(48, min(W - nw - 48, px))
    py = max(48, min(H - nh - 40, py))
    canvas.alpha_composite(cat_pil, (px, py))
    canvas.convert("RGB").save(out_path, format="PNG")


def _build_grid() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    tw, th = 360, 202
    cols, rows = 4, 3
    grid = Image.new("RGB", (cols * tw, rows * th), (18, 20, 26))
    draw = ImageDraw.Draw(grid)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for idx, (name, *_rest) in enumerate(ANIMS):
        kp = NY_KF_DIR / f"{name}_key.png"
        if not kp.exists():
            continue
        rr, cc = divmod(idx, cols)
        im = Image.open(kp).convert("RGB").resize((tw - 4, th - 4), Image.Resampling.LANCZOS)
        grid.paste(im, (cc * tw + 2, rr * th + 2))
        draw.rectangle([cc * tw + 6, rr * th + 6, cc * tw + 165, rr * th + 30], fill=(16, 18, 24))
        draw.text((cc * tw + 12, rr * th + 8), name, fill=(242, 184, 75), font=font)
    out_p = QA_DIR / "newyear_keyframes_grid.png"
    grid.save(out_p)
    print(f"[qa] Saved grid -> {out_p}", flush=True)


def generate_one(spec, force: bool = False) -> bool:
    name, mode, target_h, max_w, anchor_y, extra = spec
    out_kf = NY_KF_DIR / f"{name}_key.png"
    raw_kf = RAW_KF_DIR / f"{name}_raw.png"
    if out_kf.exists() and not force:
        print(f"[skip] {name}_key.png already exists", flush=True)
        return True

    base_kf = BASE_KF_DIR / f"{name}_key.png"
    if not base_kf.exists() or not REF_BLUE.exists():
        print(f"[error] Missing {base_kf} or {REF_BLUE}", file=sys.stderr, flush=True)
        return False

    pid = _load_pid()
    prompt = PROMPT_PREFIX + extra
    with tempfile.TemporaryDirectory(prefix=f"nykf_{name}_") as td:
        cmd = [
            "gflow", "image", "i2i", prompt,
            "--ref", str(base_kf),
            "--ref", str(REF_BLUE),
            "--profile", "abunai-it",
            "--model", "nano3",
            "--aspect", "16:9",
            "-n", "1",
            "--browser-visibility", "headed",
            "--out", td,
            "--json",
        ]
        if pid:
            cmd.extend(["--project", pid])
        else:
            cmd.extend(["--project-name", "Miyako New Year Keyframes"])

        env = os.environ.copy()
        env["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"] = "1"
        env["GFLOW_CLI_UPDATE_CHECK"] = "0"
        env["PYTHONUTF8"] = "1"

        print(f"[gflow-kf] Generating New Year keyframe {name} (nano3, 16:9)...", flush=True)
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
        if proc.returncode != 0:
            print(f"[error] {name} failed (exit={proc.returncode}): {proc.stderr[:1200]} {proc.stdout[:1200]}", file=sys.stderr, flush=True)
            return False
        try:
            payload = _extract_json(proc.stdout)
            new_pid = payload.get("project_id")
            if new_pid and not pid:
                _save_pid(new_pid)
        except Exception:
            pass
        imgs = sorted(
            [p for p in Path(td).rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not imgs:
            print(f"[error] No image saved for {name}", file=sys.stderr, flush=True)
            return False
        shutil.copy2(imgs[0], raw_kf)

    _normalize_to_blue_canvas(raw_kf, out_kf, mode, target_h, max_w, anchor_y)
    print(f"[ok] {name}_key.png saved cleanly on #0055FF", flush=True)
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="+", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--pause", type=float, default=2.5)
    args = parser.parse_args()

    NY_KF_DIR.mkdir(parents=True, exist_ok=True)
    RAW_KF_DIR.mkdir(parents=True, exist_ok=True)

    wanted = set(args.only) if args.only else None
    specs = [s for s in ANIMS if s[0] in wanted] if wanted else list(ANIMS)
    failures = []
    for i, sp in enumerate(specs):
        if not generate_one(sp, force=args.force):
            failures.append(sp[0])
        if i < len(specs) - 1 and args.pause > 0:
            time.sleep(args.pause)

    _build_grid()
    if failures:
        print(f"[summary] Failed keyframes: {failures}", file=sys.stderr, flush=True)
        return 1
    print(f"[summary] All {len(specs)} New Year keyframes completed!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
