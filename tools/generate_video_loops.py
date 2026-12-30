#!/usr/bin/env python3
"""Resumable Google Flow Omni 1.2 Flash looped-video generator for Miyako.
Uses identical --initial-frame and --end-frame on #0055FF pure chroma-blue
at 720p, 3s, 16:9 with --max-credits 80 safety cap. Strictly sequential!
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
KF_DIR = ROOT / "assets" / "video_loops" / "keyframes"
RAW_DIR = ROOT / "assets" / "video_loops" / "raw"
PROJECT_FILE = ROOT / "assets" / "video_loops" / "flow_video_project.json"

LOCK_PREFIX = (
    "Strictly locked static 2D orthographic animation camera with ZERO camera movement, "
    "ZERO pan, ZERO zoom, ZERO tilt. 100% flat uniform solid #0055FF pure royal-blue "
    "chroma-key background with ZERO shadows, ZERO floor, ZERO ground plane, ZERO lighting "
    "shift, ZERO props, ZERO text, ZERO particles. Preserve the exact 2D hand-painted "
    "cel-shaded indie-game art style, crisp dark ink outlines, proportions, and markings "
    "of this black-and-white tuxedo cat Miyako from the first and last frames (glossy black "
    "fur, narrow white nose blaze, pink nose, tiny black spot on lower-left chin, bright "
    "golden-yellow-green eyes, white chest bib, four white socks, solid black tail). "
    "Silent video, no audio, no music. Seamless continuous cyclic loop returning smoothly "
    "to the exact end frame: "
)

ANIMS: list[dict[str, str]] = [
    {
        "name": "idle",
        "stage": "pilot",
        "motion": (
            "Calm seated breathing cycle in place; chest gently rises and falls, solid black "
            "tail sways smoothly in a slow graceful S-curve behind her, right ear gives one "
            "delicate twitch, eyes perform one slow cozy blink mid-cycle, returning identically "
            "to the resting pose."
        ),
    },
    {
        "name": "walk",
        "stage": "pilot",
        "motion": (
            "Smooth treadmill walk cycle IN PLACE (cat stays centered in the exact middle of "
            "the frame without translating forward or backward across the screen!); natural "
            "4-beat feline walking gait with alternating white-socked fore and hind paws "
            "lifting and stepping cleanly along an invisible flat line, confident raised black "
            "tail gently swaying, returning smoothly to the exact starting stride."
        ),
    },
    {
        "name": "run",
        "stage": "rest",
        "motion": (
            "Energetic feline gallop/trot run cycle IN PLACE (treadmill run staying centered "
            "in frame without leaving center!); springy athletic stretch and gathered tuck of "
            "all four white-socked paws, ears tilted playfully, black tail streaming behind "
            "with fluid wave motion, looping seamlessly back to the start frame."
        ),
    },
    {
        "name": "sit_look",
        "stage": "rest",
        "motion": (
            "Seated attentively in place; curious expressive head turn and cute head tilt to "
            "the left then right, ears perking forward inquisitively, wide bright golden eyes "
            "glancing slightly upward and blinking gently before settling smoothly back to "
            "start pose."
        ),
    },
    {
        "name": "sleep",
        "stage": "rest",
        "motion": (
            "Curled tightly asleep in place; eyes stay peacefully closed, slow rhythmic cozy "
            "breathing rises and lowers her fluffy black back gently twice, tiny cute ear "
            "twitch mid-nap, black tail tip gives a tiny relaxed curl before settling "
            "seamlessly back to start pose. No floating Z letters."
        ),
    },
    {
        "name": "groom",
        "stage": "rest",
        "motion": (
            "Seated cleanly in place; raises her right white-socked front paw, delicately "
            "licks it once with a tiny pink tongue, sweeps the paw gently behind her right ear "
            "and across her cheek and white muzzle with squinting happy eyes, then neatly sets "
            "her white paw back down on the invisible baseline returning to start pose."
        ),
    },
    {
        "name": "stretch",
        "stage": "rest",
        "motion": (
            "Standing in place; dips chest low stretching both white-socked front paws far "
            "forward in a big luxurious cat-yoga bow while lifting hindquarters and curving "
            "her black tail proudly high, then smoothly rounds her spine upward into a cute "
            "arched-back stretch before relaxing evenly back into the exact neutral standing pose."
        ),
    },
    {
        "name": "jump",
        "stage": "rest",
        "motion": (
            "Athletic feline jump cycle centered in frame; compresses into a coiled anticipation "
            "crouch, springs gracefully upward into a mid-air arched leap with tucked front "
            "white paws and streaming tail, reaches downward with extended front paws, and "
            "lands with a soft cushioned four-paw squash rebounding cleanly back to the start pose."
        ),
    },
    {
        "name": "play_pounce",
        "stage": "rest",
        "motion": (
            "Playful feline hunt and bat cycle in place; drops into a sneaky wiggle-butt crouch, "
            "springs playfully upward batting joyfully in the air left-then-right with both "
            "white-socked front paws showing tiny pink toe beans, wide excited golden eyes, "
            "then lands with a bouncy recovery back to the start pose."
        ),
    },
    {
        "name": "pet_happy",
        "stage": "rest",
        "motion": (
            "Seated blissfully in place reacting to invisible petting (NO human hand, NO hearts!); "
            "eyes squint into happy curved arcs, head tilts and nuzzles affectionately upward "
            "and side-to-side in pure purring contentment with subtle happy body bounce and tall "
            "quivering black tail, returning smoothly to start pose."
        ),
    },
    {
        "name": "celebrate",
        "stage": "rest",
        "motion": (
            "Joyful victory dance in place (NO confetti, NO stars!); rears happily upright onto "
            "both hind white paws, waves both white-socked front mittens cheerfully in the air "
            "with sparkling eyes and a happy feline grin, does a tiny joyous bounce with a "
            "proud wagging tail, and settles neatly back to start pose."
        ),
    },
    {
        "name": "drag_dangle",
        "stage": "rest",
        "motion": (
            "Gently suspended upright in mid-air as if lifted under shoulders (NO human hand!); "
            "elongated body sways gently side-to-side like a soft pendulum, front white-socked "
            "paws paddle alternatingly in cute mild surprise, hind white paws dangle loosely, "
            "eyes blink once, black tail swings smoothly left-right returning to start pose."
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
        try:
            return json.loads(PROJECT_FILE.read_text(encoding="utf-8")).get("project_id")
        except Exception:
            return None
    return None


def _save_project_id(project_id: str) -> None:
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECT_FILE.write_text(
        json.dumps({"project_id": project_id, "title": "Miyako Video Loops"}, indent=2),
        encoding="utf-8",
    )


def _run_gflow(
    anim: dict[str, str], project_id: str | None, max_credits: int
) -> tuple[int, dict[str, Any] | None, str, str]:
    name = anim["name"]
    kf = KF_DIR / f"{name}_key.png"
    out_mp4 = RAW_DIR / f"{name}.mp4"
    prompt = LOCK_PREFIX + anim["motion"]

    cmd = [
        "gflow",
        "video",
        "i2v",
        "--initial-frame",
        str(kf),
        "--end-frame",
        str(kf),
        prompt,
        "--profile",
        "abunai-it",
        "--model",
        "omni-1.2-flash",
        "--aspect",
        "16:9",
        "--duration",
        "3",
        "--resolution",
        "720p",
        "--max-credits",
        str(max_credits),
        "--browser-visibility",
        "headed",
        "--out-file",
        str(out_mp4),
        "--json",
    ]
    if project_id:
        cmd.extend(["--project", project_id])
    else:
        cmd.extend(["--project-name", "Miyako Video Loops"])

    env = os.environ.copy()
    env["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"] = "1"
    env["GFLOW_CLI_UPDATE_CHECK"] = "0"
    env["PYTHONUTF8"] = "1"

    print(f"[gflow-video] Generating {name}.mp4 (omni-1.2-flash, 720p, 3s, 16:9, loop, cap={max_credits})...", flush=True)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=480,
    )
    payload = None
    try:
        payload = _extract_json(proc.stdout)
    except Exception:
        pass
    return proc.returncode, payload, proc.stdout, proc.stderr


def generate_one(anim: dict[str, str], force: bool = False, max_credits: int = 80) -> tuple[bool, int]:
    name = anim["name"]
    kf = KF_DIR / f"{name}_key.png"
    out_mp4 = RAW_DIR / f"{name}.mp4"
    meta_json = RAW_DIR / f"{name}.json"

    if out_mp4.exists() and out_mp4.stat().st_size > 10_000 and not force:
        print(f"[skip] {name}.mp4 already exists ({out_mp4.stat().st_size // 1024} KB)", flush=True)
        return True, 0

    if not kf.exists():
        print(f"[error] Missing keyframe: {kf}", file=sys.stderr, flush=True)
        return False, 2

    pid = _load_project_id()
    rc, payload, stdout, stderr = _run_gflow(anim, pid, max_credits)

    if rc == 9:
        print(f"[warn] {name} transient exit 9; waiting 5s and retrying once...", flush=True)
        time.sleep(5.0)
        rc, payload, stdout, stderr = _run_gflow(anim, pid, max_credits)

    if rc != 0 or not payload or not out_mp4.exists():
        print(f"[error] {name} failed (exit={rc})", file=sys.stderr, flush=True)
        if stderr.strip():
            print(stderr.strip()[:2500], file=sys.stderr, flush=True)
        if stdout.strip():
            print(stdout.strip()[:2500], file=sys.stderr, flush=True)
        meta_json.write_text(
            json.dumps(
                {"status": "error", "exit_code": rc, "payload": payload, "stderr": stderr[-2000:]},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return False, rc

    new_pid = payload.get("project_id")
    if new_pid and not pid:
        _save_project_id(new_pid)
        print(f"[info] Saved Flow video project_id: {new_pid}", flush=True)

    meta_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ok] {name}.mp4 ({out_mp4.stat().st_size // 1024} KB)", flush=True)
    return True, 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["pilot", "rest", "all"], default="pilot")
    parser.add_argument("--only", nargs="+", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--max-credits", type=int, default=80)
    parser.add_argument("--pause", type=float, default=4.0)
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if args.only:
        wanted = set(args.only)
        selected = [a for a in ANIMS if a["name"] in wanted]
        missing = wanted - {a["name"] for a in selected}
        if missing:
            print(f"[error] Unknown animations: {sorted(missing)}", file=sys.stderr)
            return 2
    elif args.stage == "all":
        selected = list(ANIMS)
    else:
        selected = [a for a in ANIMS if a["stage"] == args.stage]

    print(f"[plan] Processing {len(selected)} looped video(s) sequentially...", flush=True)
    failures: list[str] = []
    for idx, anim in enumerate(selected):
        ok, rc = generate_one(anim, force=args.force, max_credits=args.max_credits)
        if not ok:
            failures.append(anim["name"])
            if rc in (3, 4, 25, 36, 37, 45, 47):
                print(f"[stop] Halting batch cleanly on exit={rc} to protect credits/account.", file=sys.stderr, flush=True)
                break
            meta_file = RAW_DIR / f"{anim['name']}.json"
            if meta_file.exists() and "UNUSUAL_ACTIVITY" in meta_file.read_text(encoding="utf-8", errors="ignore"):
                print("[stop] Halting batch on UNUSUAL_ACTIVITY.", file=sys.stderr, flush=True)
                break
        if idx < len(selected) - 1 and args.pause > 0:
            time.sleep(args.pause)

    if failures:
        print(f"[summary] Failed: {failures}", file=sys.stderr, flush=True)
        return 1
    print(f"[summary] All {len(selected)} video(s) completed successfully!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
