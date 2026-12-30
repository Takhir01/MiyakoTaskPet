#!/usr/bin/env python3
"""Resumable Google Flow Omni 1.2 Flash looped-video generator for New Year Miyako.
Uses identical --initial-frame and --end-frame from assets/video_loops_newyear/keyframes/
at 720p, 3s, 16:9 (#0055FF chroma-blue) with --max-credits 80 safety cap. Strictly sequential!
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
WORK_DIR = ROOT / "assets" / "video_loops_newyear"
KF_DIR = WORK_DIR / "keyframes"
RAW_DIR = WORK_DIR / "raw"
PROJECT_FILE = WORK_DIR / "flow_video_project.json"

LOCK_PREFIX = (
    "Strictly locked static 2D orthographic animation camera with ZERO camera movement, "
    "ZERO pan, ZERO zoom, ZERO tilt. 100% flat uniform solid #0055FF pure royal-blue "
    "chroma-key background with ZERO shadows, ZERO floor, ZERO ground plane, ZERO lighting "
    "shift, ZERO props, ZERO text, ZERO particles, ZERO snow, ZERO green colors. Preserve "
    "the exact 2D hand-painted cel-shaded indie-game art style, crisp dark ink outlines, "
    "proportions, real tuxedo markings, AND the exact plush crimson-red Santa hat (white "
    "fur trim, drooping tip with fluffy white pom-pom), branching warm chestnut-brown "
    "reindeer antlers, and tiny shiny golden jingle bells from the first and last frames! "
    "Animate natural soft bounce on the drooping pom-pom and golden bells matching her "
    "motion while keeping the antlers firmly seated on the hat. Silent video, no audio. "
    "Seamless continuous cyclic loop returning smoothly to the exact end frame: "
)

ANIMS: list[dict[str, str]] = [
    {"name": "idle",        "stage": "pilot", "motion": "Calm seated breathing cycle in place; chest gently rises and falls, solid black tail sways smoothly in a slow graceful S-curve behind her, slow cozy blink mid-cycle, Santa pom-pom gently bobs, returning identically to the start pose."},
    {"name": "walk",        "stage": "pilot", "motion": "Smooth treadmill walk cycle IN PLACE (cat stays centered in the exact middle of the frame without translating forward or backward!): natural 4-beat feline walk with alternating white-socked paws stepping cleanly along an invisible flat line, raised black tail swaying, Santa pom-pom and golden bells bobbing gently with each step, looping seamlessly."},
    {"name": "run",         "stage": "rest",  "motion": "Energetic feline gallop/trot run cycle IN PLACE (centered in frame!): springy athletic stretch and gathered tuck of all four white-socked paws, black tail streaming behind, red hat tip and white pom-pom bouncing playfully with the gallop, looping seamlessly."},
    {"name": "sit_look",    "stage": "rest",  "motion": "Seated attentively in place; curious head turn and cute head tilt left then right, golden eyes glancing slightly upward and blinking gently, hat and reindeer antlers turning naturally in 3D perspective before settling back to start pose."},
    {"name": "sleep",       "stage": "rest",  "motion": "Curled tightly asleep in place; eyes stay peacefully closed, slow rhythmic breathing gently raises and lowers her back twice with the Santa hat and small reindeer antlers resting cozily on her head, tiny relaxed tail curl. No floating Z letters."},
    {"name": "groom",       "stage": "rest",  "motion": "Seated cleanly in place; raises her right white-socked front paw, licks it once with a tiny pink tongue, sweeps gently across her cheek while the Santa hat and antlers tilt slightly naturally, then sets the paw neatly back down returning to start pose."},
    {"name": "stretch",     "stage": "rest",  "motion": "Standing in place; dips chest low stretching both white-socked front paws forward in a big luxurious cat-yoga bow lifting hindquarters and curling her black tail high, then arches spine upward smoothly with natural pom-pom swing before relaxing back to neutral pose."},
    {"name": "jump",        "stage": "rest",  "motion": "Athletic feline jump cycle centered in frame; compresses into a coiled anticipation crouch, springs gracefully upward into a mid-air arched leap with tucked paws and streaming tail, lands softly back to start pose; hat and antlers stay tightly seated with dynamic pom-pom bounce."},
    {"name": "play_pounce", "stage": "rest",  "motion": "Playful feline hunt and bat cycle in place; drops into a sneaky wiggle-butt crouch, springs playfully batting in the air left-then-right with both white front paws, wide excited golden eyes, hat and antlers wiggling playfully, landing cleanly back to start pose."},
    {"name": "pet_happy",   "stage": "rest",  "motion": "Seated blissfully in place reacting to invisible petting (NO hand, NO hearts!); eyes squint into happy curved arcs, head tilts and nuzzles affectionately upward side-to-side with subtle happy bounce, pom-pom gently bobbing, returning smoothly to start pose."},
    {"name": "celebrate",   "stage": "rest",  "motion": "Joyful victory dance in place (NO confetti, NO stars!); rears happily upright onto both hind white paws, waves both white-socked front mittens cheerfully in the air with sparkling eyes and happy grin, tiny joyous bounce with proud wagging tail and bouncy Santa hat/pom-pom, settling neatly back to start pose."},
    {"name": "drag_dangle", "stage": "rest",  "motion": "Gently suspended upright in mid-air as if lifted under shoulders (NO human hand!); elongated body sways gently side-to-side like a soft pendulum, front white paws paddle alternatingly, hind white paws dangle loosely, eyes blink once, hat and antlers sway naturally with the pendulum returning to start pose."},
]


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ValueError("Empty JSON stdout from gflow")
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
    PROJECT_FILE.write_text(json.dumps({"project_id": pid, "title": "Miyako New Year Video Loops"}, indent=2), encoding="utf-8")


def _run_gflow(anim: dict[str, str], pid: str | None, max_credits: int) -> tuple[int, dict[str, Any] | None, str, str]:
    name = anim["name"]
    kf = KF_DIR / f"{name}_key.png"
    out_mp4 = RAW_DIR / f"{name}.mp4"
    prompt = LOCK_PREFIX + anim["motion"]

    cmd = [
        "gflow", "video", "i2v",
        "--initial-frame", str(kf),
        "--end-frame", str(kf),
        prompt,
        "--profile", "abunai-it",
        "--model", "omni-1.2-flash",
        "--aspect", "16:9",
        "--duration", "3",
        "--resolution", "720p",
        "--max-credits", str(max_credits),
        "--browser-visibility", "headed",
        "--out-file", str(out_mp4),
        "--json",
    ]
    if pid:
        cmd.extend(["--project", pid])
    else:
        cmd.extend(["--project-name", "Miyako New Year Video Loops"])

    env = os.environ.copy()
    env["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"] = "1"
    env["GFLOW_CLI_UPDATE_CHECK"] = "0"
    env["PYTHONUTF8"] = "1"

    print(f"[gflow-ny-video] Generating {name}.mp4 (omni-1.2-flash, 720p, 3s, loop, cap={max_credits})...", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=480)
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
        print(f"[error] Missing New Year keyframe: {kf}", file=sys.stderr, flush=True)
        return False, 2

    pid = _load_pid()
    rc, payload, stdout, stderr = _run_gflow(anim, pid, max_credits)
    if rc == 9:
        print(f"[warn] {name} transient exit 9; retrying once after 5s...", flush=True)
        time.sleep(5.0)
        rc, payload, stdout, stderr = _run_gflow(anim, pid, max_credits)

    if rc != 0 or not payload or not out_mp4.exists():
        print(f"[error] {name} failed (exit={rc})", file=sys.stderr, flush=True)
        if stderr.strip():
            print(stderr.strip()[:2500], file=sys.stderr, flush=True)
        if stdout.strip():
            print(stdout.strip()[:2500], file=sys.stderr, flush=True)
        meta_json.write_text(json.dumps({"status": "error", "exit_code": rc, "payload": payload, "stderr": stderr[-2000:]}, indent=2, ensure_ascii=False), encoding="utf-8")
        return False, rc

    new_pid = payload.get("project_id")
    if new_pid and not pid:
        _save_pid(new_pid)
        print(f"[info] Saved Flow project_id: {new_pid}", flush=True)

    meta_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ok] {name}.mp4 ({out_mp4.stat().st_size // 1024} KB, credits={payload.get('quoted_credits')})", flush=True)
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
    elif args.stage == "all":
        selected = list(ANIMS)
    else:
        selected = [a for a in ANIMS if a["stage"] == args.stage]

    print(f"[plan] Processing {len(selected)} New Year looped video(s) sequentially...", flush=True)
    failures: list[str] = []
    for idx, anim in enumerate(selected):
        ok, rc = generate_one(anim, force=args.force, max_credits=args.max_credits)
        if not ok:
            failures.append(anim["name"])
            if rc in (3, 4, 25, 36, 37, 45, 46, 47):
                print(f"[stop] Halting batch cleanly on exit={rc}.", file=sys.stderr, flush=True)
                break
            mf = RAW_DIR / f"{anim['name']}.json"
            if mf.exists() and "UNUSUAL_ACTIVITY" in mf.read_text(encoding="utf-8", errors="ignore"):
                print("[stop] Halting batch on UNUSUAL_ACTIVITY.", file=sys.stderr, flush=True)
                break
        if idx < len(selected) - 1 and args.pause > 0:
            time.sleep(args.pause)

    if failures:
        print(f"[summary] Failed: {failures}", file=sys.stderr, flush=True)
        return 1
    print(f"[summary] All {len(selected)} New Year video(s) completed!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
