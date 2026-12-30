# Как добавить нового персонажа

Создайте папку `assets/characters/<id>/` со следующей структурой:

```text
assets/characters/
└── barsik/
    ├── character.json
    ├── badge.png                 # необязательно (иконка над виджетом, 128×128 RGBA)
    ├── badge_256.png             # необязательно
    ├── sprites_video/            # плавные зацикленные PNG-секвенции (320×320 RGBA)
    │   ├── idle/
    │   │   ├── meta.json         # {"fps": 8, "frame_count": 23, "head_top_ratio": 0.35}
    │   │   ├── frame_000.png
    │   │   └── ...
    │   ├── walk/
    │   └── ... (12 анимаций)
    └── sprites/                  # необязательно (классические 8-кадровые листы)
```

Пример `character.json`:

```json
{
  "id": "barsik",
  "name": "Барсик",
  "emoji": "🐱",
  "base_sprite_px": 200,
  "baseline_ratio": 0.9375
}
```

После добавления папки выполните `installer\publish_release.ps1 -Version "1.1.0" -Notes "Добавлен Барсик!"` — все пользователи получат нового персонажа автоматически.
