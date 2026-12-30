#!/usr/bin/env python3
"""Resumable Google Flow Nano Banana 3 (gflow --model nano3) asset generator
for the Miyako Task Manager Widget & Frame-by-Frame Desktop Pet.

Usage:
  python tools/generate_assets.py --stage pilot
  python tools/generate_assets.py --stage anims
  python tools/generate_assets.py --only anim_02_walk anim_05_sleep --force
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "assets" / "raw"
PROJECT_FILE = RAW_DIR / "flow_project.json"

REF_SHEET = Path(r"F:\antigravity\Miyako_Instagram\brand\miyako_character_sheet.jpg")
REF_FACE = Path(r"F:\antigravity\Miyako_Instagram\avatar\miyako_avatar_real.jpg")
MASTER_STYLE = RAW_DIR / "miyako_master_style.png"

SHEET_PREFIX = (
    "Clean 2D game animation sprite sheet arranged in an exact 4 columns by 2 rows grid "
    "(8 completely separate frames total: top row left-to-right frames 1, 2, 3, 4; "
    "bottom row left-to-right frames 5, 6, 7, 8) on a 100% flat uniform solid #0055FF "
    "pure chroma-blue background. Strict wide empty blue padding around every single cat "
    "so neighboring poses NEVER touch or overlap and NO tail or paw crosses near cell edges. "
    "NO grid lines, NO boxes, NO borders, NO numbers, NO text, NO labels, NO shadows, "
    "NO ground plane, NO gradients. Exact same black-and-white tuxedo cat Miyako from the "
    "reference image: glossy jet-black fur with subtle cool slate highlights and crisp dark "
    "#1A1A22 outlines, very narrow tapering white blaze between bright golden-yellow-green "
    "eyes widening onto white muzzle, soft pink nose, tiny asymmetric black spot on the "
    "lower-left edge of chin, crisp white triangular chest bib, small white belly patch, "
    "four neat white-socked paws, solid black tail, white whiskers. Identical character "
    "scale, line weight, cel-shading style, and proportions across all 8 frames. "
)

ASSETS: list[dict[str, Any]] = [
    {
        "name": "ui_design_concept",
        "stage": "pilot",
        "mode": "t2i",
        "aspect": "4:3",
        "refs": [],
        "prompt": (
            "Sleek studio UI design mockup concept for a cozy floating Windows desktop task "
            "manager widget themed around a black-and-white tuxedo cat ('Miyako Tasks'). "
            "Translucent dark charcoal obsidian frosted-glass card (#14161D) with soft rounded "
            "corners, subtle golden-amber border glow (#F2B84B) inspired by cat eyes, crisp warm "
            "ivory typography, minimal cute cat-ear accent on the header with a small tuxedo cat "
            "emblem peeking over the top edge, clean task rows with rounded amber checkboxes and "
            "tiny colored priority pills (coral, gold, mint), compact filter tabs, slim progress "
            "bar, subtle appearance drawer showing glass opacity and size sliders, and a mini "
            "pomodoro focus timer in the footer. Floating cleanly above a softly blurred cozy "
            "dark night desktop wallpaper. Ultra crisp modern product design presentation, "
            "no clutter, no watermark."
        ),
    },
    {
        "name": "miyako_master_style",
        "stage": "pilot",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [REF_SHEET, REF_FACE],
        "prompt": (
            "2D hand-painted indie-game cel-shaded character model sheet of this exact "
            "black-and-white tuxedo cat Miyako on a 100% flat uniform solid #0055FF pure "
            "chroma-blue background. Show 3 completely separate full-body poses side-by-side "
            "with wide empty blue space between them: (Left) full side-profile standing facing "
            "right, (Center) 3/4 sitting view facing slightly right, (Right) front sitting view. "
            "Preserve exact real markings from the reference photos: glossy jet-black fur with "
            "subtle cool slate cel highlights and crisp dark #1A1A22 ink outlines, very narrow "
            "delicate white stripe tapering up between bright golden-yellow-green eyes and "
            "widening onto a white muzzle and chin, soft pink nose, tiny asymmetric black spot "
            "on the lower-left edge of chin (viewer's left), crisp white triangular chest bib, "
            "small white lower belly patch, four neat white-socked paws, solid black tail, "
            "clean white whiskers. Charming slightly stylized game-pet proportions with slightly "
            "larger expressive eyes and paws so she reads cleanly at 128px-200px desktop size. "
            "Bare natural fur, NO collar, NO clothes, NO floor shadow, NO ground plane, NO text, "
            "NO borders, NO grid lines, NO gradients."
        ),
    },
    {
        "name": "ui_header_badge",
        "stage": "pilot",
        "mode": "i2i",
        "aspect": "1:1",
        "refs": [MASTER_STYLE],
        "prompt": (
            "Single centered adorable 2D game-icon bust of this exact black-and-white tuxedo cat "
            "Miyako from the reference sheet, happily peeking forward with both neat white-socked "
            "front paws tucked gently in front of her white triangular chest bib, matching the "
            "exact 2D cel-shaded art style, crisp dark #1A1A22 ink outlines, glossy black fur, "
            "narrow tapering white nose blaze, soft pink nose, tiny asymmetric black spot on the "
            "lower-left chin, bright golden-yellow-green eyes with warm catchlights, and white "
            "whiskers. Centered on a 100% flat uniform solid #0055FF pure chroma-blue background "
            "with generous empty blue margin on all four sides. NO circle frame, NO badge border, "
            "NO text, NO sparkles, NO shadows, NO gradients."
        ),
    },
    {
        "name": "anim_01_idle",
        "stage": "pilot",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: IDLE (seated 3/4 view facing right, calm seamless breathing loop). "
            "All 8 frames keep paws planted in the exact same position on an invisible horizontal "
            "baseline: "
            "Frame 1: neutral alert seated pose, tail curved gently left, eyes open. "
            "Frame 2: chest gently inhaling slightly higher, tail beginning to sway softly right. "
            "Frame 3: peak soft inhale, ears subtly tilted forward, tail curved up in an S-shape. "
            "Frame 4: gentle exhale lowering slightly, right ear twitches playfully slightly back. "
            "Frame 5: eyes half-closing into soft blink, tail sweeping softly toward left. "
            "Frame 6: eyes fully gently closed in a peaceful blink, ears relaxed, tail left. "
            "Frame 7: eyes opening warmly again, slight head micro-lift, tail starting to curve back. "
            "Frame 8: returning smoothly to neutral pose matching Frame 1."
        ),
    },
    {
        "name": "anim_02_walk",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: WALK (strict full side-profile facing right, seamless 8-frame feline "
            "quadrupedal walk cycle, tail held confidently upright with gentle tip curve). "
            "Keep body at consistent horizontal level across cells: "
            "Frame 1: contact — near front white paw forward reaching down, far hind paw back. "
            "Frame 2: down — front leg absorbs weight, torso dips slightly, hind leg pushes off. "
            "Frame 3: passing — near front leg vertical under chest, far front paw lifting forward. "
            "Frame 4: high-point — torso rises slightly, far front paw extending forward, near hind forward. "
            "Frame 5: opposite contact — far front white paw forward reaching down, near hind back. "
            "Frame 6: opposite down — body dips slightly absorbing step, tail sways gently. "
            "Frame 7: opposite passing — far front leg vertical, near front paw lifting forward. "
            "Frame 8: opposite high-point — smooth transition back into Frame 1 stride."
        ),
    },
    {
        "name": "anim_03_run",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: RUN (strict full side-profile facing right, energetic seamless 8-frame "
            "feline gallop/run cycle, ears angled slightly back playfully, tail streaming back "
            "horizontally with subtle whip). Keep every pose compact inside its cell: "
            "Frame 1: front extension leaping forward, both hind legs pushing back. "
            "Frame 2: full stretched airborne suspension, body elongated, all four white paws clear. "
            "Frame 3: front paws reaching downward to touch ground, hind paws tucking under. "
            "Frame 4: front paws planted absorbing impact, spine curving upward. "
            "Frame 5: tightly gathered tuck, hind paws sweeping past front paws under belly. "
            "Frame 6: hind paws planted preparing to push, chest lifting upward. "
            "Frame 7: powerful hind-leg launch extending forward and slightly up. "
            "Frame 8: soaring into next stretched stride connecting seamlessly to Frame 1."
        ),
    },
    {
        "name": "anim_04_sit_look",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: SIT & LOOK AROUND (seated 3/4 view facing right, curious attentive "
            "head-tilt and ear-perk loop). Keep body and white paws anchored identically: "
            "Frame 1: seated calmly looking straight right, alert eyes. "
            "Frame 2: turning head toward viewer slightly, ears perked upright. "
            "Frame 3: cute curious head tilt to the left, wide bright golden eyes. "
            "Frame 4: deeper inquisitive head tilt holding gaze upward-right, tail tip curls. "
            "Frame 5: glancing sharply upward as if tracking a butterfly, ears angled forward. "
            "Frame 6: looking straight forward with a soft calm slow blink. "
            "Frame 7: glancing back to the right, slight smile on white muzzle. "
            "Frame 8: settling smoothly back into Frame 1 posture."
        ),
    },
    {
        "name": "anim_05_sleep",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: SLEEP (curled tightly into a cozy sleeping cat ball facing right, "
            "eyes peacefully shut in soft dark curved lines, solid black tail tucked snugly "
            "around white-socked paws and muzzle, NO floating Z letters or symbols anywhere). "
            "Slow gentle breathing loop: "
            "Frame 1: relaxed curled sleeping ball, steady resting back contour. "
            "Frame 2: subtle inhale beginning, ribcage rises slightly. "
            "Frame 3: fuller inhale, rounded fluffy back rises softly higher. "
            "Frame 4: peak cozy inhale hold, serene sleeping smile. "
            "Frame 5: slow exhale beginning, body softens down slightly. "
            "Frame 6: tiny adorable ear twitch during a cat dream, body settling lower. "
            "Frame 7: soft tail-tip curl tug, deep relaxed exhale. "
            "Frame 8: resting curled pose matching Frame 1 seamlessly."
        ),
    },
    {
        "name": "anim_06_groom",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: GROOM (seated 3/4 view facing right, classic cute cat paw-licking and "
            "face-washing cycle). Keep torso and planted paws steady: "
            "Frame 1: seated calmly, eyes glancing down at right white-socked front paw. "
            "Frame 2: lifting right white paw halfway up toward muzzle. "
            "Frame 3: licking the raised right white paw with a tiny cute pink tongue. "
            "Frame 4: raising the damp white paw up behind her right ear, eyes squinting happily. "
            "Frame 5: sweeping paw smoothly forward across her black cheek and ear. "
            "Frame 6: gently wiping across her white muzzle and whiskers, eyes closed. "
            "Frame 7: bringing paw back near mouth for one quick dainty lick. "
            "Frame 8: neatly lowering right white paw back down beside left paw, calm eyes open."
        ),
    },
    {
        "name": "anim_07_stretch",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: BIG CAT STRETCH (strict full side-profile facing right, classic cozy "
            "yoga play-bow stretch and back arch cycle). Keep all poses comfortably inside cells: "
            "Frame 1: neutral standing side-profile facing right, tail relaxed. "
            "Frame 2: beginning to step both white front paws forward, chest lowering. "
            "Frame 3: front paws planted far forward, chest dipping low, rump rising, tail up. "
            "Frame 4: peak long glorious stretch — chest nearly touching ground, front paws stretched "
            "forward, hind legs tall, tail curled proudly high, happy squinting eyes. "
            "Frame 5: holding long stretch deeply, ears pulled softly back in satisfaction. "
            "Frame 6: pulling chest back up and beginning to round spine upward. "
            "Frame 7: tall cute Halloween-cat arched back stretch, tail tip curled. "
            "Frame 8: relaxing spine back to neutral standing pose matching Frame 1."
        ),
    },
    {
        "name": "anim_08_jump",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: JUMP (strict full side-profile facing right, expressive 8-frame feline "
            "jump arc centered inside each cell with clear blue margin all around): "
            "Frame 1: low anticipation crouch, eyes locked forward-up, tail pulled back. "
            "Frame 2: tighter coiled crouch ready to spring, ears flat-alert, hind legs compressed. "
            "Frame 3: explosive upward takeoff, body angled sharply upward, hind paws extending. "
            "Frame 4: ascending graceful leap, front white paws tucked up reaching forward. "
            "Frame 5: peak mid-air glide, horizontal arched athletic silhouette, tail balanced. "
            "Frame 6: descending downward reach, body angled down, both front white paws extended. "
            "Frame 7: cushioned four-paw landing squash, knees bent softly absorbing impact. "
            "Frame 8: smooth rebound upright into balanced standing landing pose."
        ),
    },
    {
        "name": "anim_09_play_pounce",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: PLAY POUNCE (side-profile facing right, playful stalking wiggle and "
            "double-paw batting cycle, bright excited wide golden eyes, playful ears): "
            "Frame 1: low sneaky hunting crouch facing right, chest low, tail tip twitching. "
            "Frame 2: cute wiggle-butt crouch shifted slightly back, eyes wide and focused. "
            "Frame 3: springing playfully forward with ears perked, front paws lifting off. "
            "Frame 4: mid-pounce joyful hop with both white front paws reaching playfully ahead. "
            "Frame 5: batting excitedly in the air with left white paw high and right paw lower. "
            "Frame 6: batting in reverse with right white paw raised high swatting playfully. "
            "Frame 7: playful bounce landing on front paws with fluffy tail curled excitedly. "
            "Frame 8: cute springy recovery into alert playful stance."
        ),
    },
    {
        "name": "anim_10_pet_happy",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: PET HAPPY / PURRING (seated 3/4 view facing right, blissful reaction to "
            "being petted; NO human hand, NO floating hearts or text — engine draws hearts). "
            "Keep paws anchored neatly on baseline: "
            "Frame 1: seated contently, eyes squinting gently into happy smiles, slight blush. "
            "Frame 2: tilting chin happily upward as if leaning into a soft invisible hand, rosy cheeks. "
            "Frame 3: peak blissful purr — curved ^ ^ happy shut eyes, ears softly lowered slightly, "
            "tail standing tall upright with happy tip curl. "
            "Frame 4: nuzzling head slightly forward-left with joyful grin, soft pink blush on cheeks. "
            "Frame 5: gentle cozy body bounce upward with tall quivering tail, ^ ^ closed eyes. "
            "Frame 6: settling cheek slightly right in pure contentment, whiskers perked happily. "
            "Frame 7: slow loving blink opening halfway, warm soft expression, rosy cheeks. "
            "Frame 8: happy calm purring seat connecting seamlessly back to Frame 1."
        ),
    },
    {
        "name": "anim_11_celebrate",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: CELEBRATE (front 3/4 view facing slightly right, joyful task-complete "
            "victory dance! NO floating stars, NO confetti, NO text — engine draws stars). "
            "Charming tuxedo cat rearing happily upright on hind white paws like a little cheerleader: "
            "Frame 1: excited little crouch looking joyfully forward, sparkling wide golden eyes. "
            "Frame 2: popping upright onto both hind white paws, chest white bib proud, paws tucked. "
            "Frame 3: raising right white-socked front paw high waving cheerfully, happy open grin. "
            "Frame 4: both white front paws thrown happily up high in the air, little triumphant hop! "
            "Frame 5: waving left white front paw enthusiastically with tilted cheerful head. "
            "Frame 6: waving both paws mid-cheer, fluffy black tail swishing happily right. "
            "Frame 7: landing softly on hind paws with a big proud smile, tail swishing left. "
            "Frame 8: joyful settling pose ready to loop seamlessly to Frame 1."
        ),
    },
    {
        "name": "anim_12_drag_dangle",
        "stage": "anims",
        "mode": "i2i",
        "aspect": "16:9",
        "refs": [MASTER_STYLE],
        "prompt": SHEET_PREFIX + (
            "Animation: DRAG DANGLE (front view, adorable classic gently-picked-up dangling cat "
            "suspended as if held carefully under the shoulders — NO human hand visible!). "
            "Body elongated vertically showing white triangular chest bib and small white belly "
            "patch, hind white-socked legs dangling limply downward, wide mildly surprised golden "
            "eyes, cute little 'o' mouth, black tail swaying like a pendulum underneath: "
            "Frame 1: hanging straight center, tail gently left, front paws slightly down. "
            "Frame 2: slight gentle sway right, left front paw paddled slightly out. "
            "Frame 3: swinging slightly right, right front paw paddling up, tail curved right. "
            "Frame 4: right sway peak, hind paws slightly tucked left, tail swept far right. "
            "Frame 5: passing back through center, eyes blinking briefly, front paws wide. "
            "Frame 6: swaying gently left, right front paw paddling out, tail curving left. "
            "Frame 7: left sway peak, left front paw lifted paddling, tail swept far left. "
            "Frame 8: swinging gently back toward center matching Frame 1 seamlessly."
        ),
    },
]


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError("Empty JSON stdout from gflow")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _load_project_id() -> str | None:
    if PROJECT_FILE.exists():
        data = json.loads(PROJECT_FILE.read_text(encoding="utf-8"))
        return data.get("project_id")
    return None


def _save_project_id(project_id: str) -> None:
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECT_FILE.write_text(
        json.dumps({"project_id": project_id, "title": "Miyako Task Pet Sprites"}, indent=2),
        encoding="utf-8",
    )


def _ensure_png(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() == dst.resolve():
        return
    with Image.open(src) as im:
        im.save(dst, format="PNG")
    try:
        if src.suffix.lower() != ".png" and src.exists():
            src.unlink()
    except OSError:
        pass


def _run_gflow(
    asset: dict[str, Any],
    project_id: str | None,
    resolution: str | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    out_png = RAW_DIR / f"{asset['name']}.png"
    mode = asset["mode"]
    cmd = [
        "gflow",
        "image",
        mode,
        asset["prompt"],
        "--profile",
        "abunai-it",
        "--model",
        "nano3",
        "--aspect",
        asset["aspect"],
        "--browser-visibility",
        "headed",
    ]
    for ref in asset["refs"]:
        cmd.extend(["--ref", str(ref)])
    if project_id:
        cmd.extend(["--project", project_id])
    else:
        cmd.extend(["--project-name", "Miyako Task Pet Sprites"])
    if resolution:
        cmd.extend(["--resolution", resolution])
    cmd.extend(["--out-file", str(out_png), "--json"])

    env = os.environ.copy()
    env["GFLOW_CLI_UPDATE_CHECK"] = "0"
    env["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"] = "1"
    env["PYTHONUTF8"] = "1"

    print(
        f"[gflow] Generating {asset['name']} (mode={mode}, aspect={asset['aspect']}, "
        f"res={resolution or 'default-2k'}, refs={len(asset['refs'])})...",
        flush=True,
    )
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=420,
    )
    payload = None
    try:
        payload = _extract_json(proc.stdout)
    except Exception:
        pass
    return proc.returncode, payload, proc.stdout, proc.stderr


def generate_asset(asset: dict[str, Any], force: bool = False) -> bool:
    name = asset["name"]
    out_png = RAW_DIR / f"{name}.png"
    meta_json = RAW_DIR / f"{name}.json"

    if out_png.exists() and not force:
        print(f"[skip] {name} already exists ({out_png.stat().st_size // 1024} KB)", flush=True)
        return True

    for ref in asset["refs"]:
        if not Path(ref).exists():
            print(f"[error] Missing reference for {name}: {ref}", file=sys.stderr, flush=True)
            return False

    project_id = _load_project_id()
    rc, payload, stdout, stderr = _run_gflow(asset, project_id, resolution=None)

    # Transient exit 9 retry (matches existing Miyako scripts)
    if rc == 9:
        print(f"[warn] {name} hit transient exit 9; waiting 5s and retrying once...", flush=True)
        time.sleep(5.0)
        rc, payload, stdout, stderr = _run_gflow(asset, project_id, resolution=None)

    # Quota fallback: exit 47 means 2K pool hit daily cap -> retry once on separate 1K pool
    if rc == 47:
        print(f"[warn] {name} hit quota (exit 47) on default/2K pool; retrying once with --resolution 1k...", flush=True)
        time.sleep(2.0)
        rc, payload, stdout, stderr = _run_gflow(asset, project_id, resolution="1k")

    if rc != 0 or not payload:
        print(f"[error] {name} failed (exit={rc})", file=sys.stderr, flush=True)
        if stderr.strip():
            print(stderr.strip()[:2000], file=sys.stderr, flush=True)
        if stdout.strip():
            print(stdout.strip()[:2000], file=sys.stderr, flush=True)
        meta_json.write_text(
            json.dumps(
                {"status": "error", "exit_code": rc, "payload": payload, "stderr": stderr[-2000:]},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return False

    new_pid = payload.get("project_id")
    if new_pid and not project_id:
        _save_project_id(new_pid)
        print(f"[info] Saved Flow project_id: {new_pid}", flush=True)

    images = payload.get("images") or []
    if not images:
        print(f"[error] {name} returned no images in JSON", file=sys.stderr, flush=True)
        return False

    saved_path = Path(images[0].get("local_path") or out_png)
    if saved_path.exists():
        _ensure_png(saved_path, out_png)
    elif out_png.exists():
        pass
    else:
        print(f"[error] {name} reported local_path missing: {saved_path}", file=sys.stderr, flush=True)
        return False

    # Copy normalized metadata
    payload["normalized_png"] = str(out_png)
    meta_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with Image.open(out_png) as im:
        w, h = im.size
    print(f"[ok] {name} -> {out_png.name} ({w}x{h}, {out_png.stat().st_size // 1024} KB)", flush=True)
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["pilot", "anims", "all"], default="pilot")
    parser.add_argument("--only", nargs="+", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--pause", type=float, default=2.0)
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if args.only:
        wanted = set(args.only)
        selected = [a for a in ASSETS if a["name"] in wanted]
        missing = wanted - {a["name"] for a in selected}
        if missing:
            print(f"[error] Unknown asset names: {sorted(missing)}", file=sys.stderr)
            return 2
    elif args.stage == "all":
        selected = list(ASSETS)
    else:
        selected = [a for a in ASSETS if a["stage"] == args.stage]

    print(f"[plan] Processing {len(selected)} asset(s) sequentially with Nano Banana 3 (nano3)...", flush=True)
    failures: list[str] = []
    for idx, asset in enumerate(selected):
        ok = generate_asset(asset, force=args.force)
        if not ok:
            failures.append(asset["name"])
            # Stop immediately on auth / unusual activity / quota failures so we don't spam Flow
            meta_file = RAW_DIR / f"{asset['name']}.json"
            if meta_file.exists():
                err_txt = meta_file.read_text(encoding="utf-8", errors="ignore")
                if any(k in err_txt for k in ["UNUSUAL_ACTIVITY", "model-quota-reached", "exit_code\": 47", "exit_code\": 3", "exit_code\": 4"]):
                    print("[stop] Stopping batch cleanly to protect account/quota.", file=sys.stderr, flush=True)
                    break
        if idx < len(selected) - 1 and args.pause > 0:
            time.sleep(args.pause)

    if failures:
        print(f"[summary] Failed: {failures}", file=sys.stderr, flush=True)
        return 1
    print(f"[summary] All {len(selected)} asset(s) completed successfully!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
