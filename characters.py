"""Multi-character registry for MiyakoTaskPet.

Drop new characters under assets/characters/<id>/ with character.json and
sprites_video/<anim>/frame_*.png (plus optional sprites/<anim>/ and badge.png)
to ship them automatically in the next release with zero code changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from paths import ASSETS_DIR

CHARACTERS_DIR = ASSETS_DIR / "characters"


def _builtin_miyako() -> dict[str, Any]:
    return {
        "id": "miyako",
        "name": "Мияко",
        "emoji": "🐈‍⬛",
        "sprites_video": ASSETS_DIR / "sprites_video",
        "sprites_sheet": ASSETS_DIR / "sprites",
        "badge": ASSETS_DIR / "ui" / "miyako_badge.png",
        "badge_256": ASSETS_DIR / "ui" / "miyako_badge_256.png",
        "base_sprite_px": 200,
        "baseline_ratio": 300.0 / 320.0,
        "overlay_image": None,
        "overlay_anchors": None,
        "overlay_anchor_xy": (0.50, 0.82),
        "festive_snow": False,
        "bubble_lift_ratio": 0.0,
        "greeting": "Мяу! Я Мияко 🐾",
    }


def _builtin_miyako_newyear() -> dict[str, Any] | None:
    skin_dir = ASSETS_DIR / "skins" / "new_year"
    hat_path = skin_dir / "hat_antlers.png"
    anchors_path = skin_dir / "head_anchors.json"
    if not hat_path.exists() or not anchors_path.exists():
        return None
    skin_meta: dict[str, Any] = {}
    meta_path = skin_dir / "skin.json"
    if meta_path.exists():
        try:
            skin_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    badge = skin_dir / "badge.png"
    badge_256 = skin_dir / "badge_256.png"
    return {
        "id": "miyako_newyear",
        "name": str(skin_meta.get("name") or "Мияко • Новый год"),
        "emoji": str(skin_meta.get("emoji") or "🎅"),
        "sprites_video": ASSETS_DIR / "sprites_video",
        "sprites_sheet": ASSETS_DIR / "sprites",
        "badge": badge if badge.exists() else ASSETS_DIR / "ui" / "miyako_badge.png",
        "badge_256": badge_256 if badge_256.exists() else ASSETS_DIR / "ui" / "miyako_badge_256.png",
        "base_sprite_px": 200,
        "baseline_ratio": 300.0 / 320.0,
        "overlay_image": hat_path,
        "overlay_anchors": anchors_path,
        "overlay_anchor_xy": (
            float(skin_meta.get("anchor_x", 0.50)),
            float(skin_meta.get("anchor_y", 0.82)),
        ),
        "festive_snow": bool(skin_meta.get("snow_particles", True)),
        "bubble_lift_ratio": float(skin_meta.get("bubble_lift_ratio", 0.24)),
        "greeting": "С Новым годом! Шапка и рожки готовы 🎅🦌✨",
    }


def list_characters() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = [_builtin_miyako()]
    ny = _builtin_miyako_newyear()
    if ny is not None:
        result.append(ny)
    if not CHARACTERS_DIR.exists():
        return result
    for meta_file in sorted(CHARACTERS_DIR.glob("*/character.json")):
        folder = meta_file.parent
        try:
            raw = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        cid = str(raw.get("id") or folder.name).strip()
        if not cid or cid in ("miyako", "miyako_newyear"):
            continue
        badge = folder / "badge.png"
        badge_256 = folder / "badge_256.png"
        result.append(
            {
                "id": cid,
                "name": str(raw.get("name") or cid),
                "emoji": str(raw.get("emoji") or "🐾"),
                "sprites_video": folder / "sprites_video",
                "sprites_sheet": folder / "sprites",
                "badge": badge if badge.exists() else ASSETS_DIR / "ui" / "miyako_badge.png",
                "badge_256": badge_256 if badge_256.exists() else (badge if badge.exists() else ASSETS_DIR / "ui" / "miyako_badge_256.png"),
                "base_sprite_px": int(raw.get("base_sprite_px", 200)),
                "baseline_ratio": float(raw.get("baseline_ratio", 300.0 / 320.0)),
                "overlay_image": None,
                "overlay_anchors": None,
                "overlay_anchor_xy": (0.50, 0.82),
                "festive_snow": False,
                "bubble_lift_ratio": 0.0,
                "greeting": f"Привет! Я {raw.get('name') or cid}",
            }
        )
    return result


def get_character(char_id: str | None) -> dict[str, Any]:
    cid = (char_id or "miyako").strip()
    for ch in list_characters():
        if ch["id"] == cid:
            return ch
    return _builtin_miyako()
