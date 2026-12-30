"""Monthly and yearly productivity summaries & Markdown export for Miyako Task Pet."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import storage

MONTH_NAMES_NOM = [
    "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]
MONTH_NAMES_GEN = [
    "", "янв", "фев", "мар", "апр", "мая", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
]
MONTH_NAMES_SHORT = [
    "", "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
]
MONTH_LETTERS = [
    "", "Я", "Ф", "М", "А", "М", "И",
    "И", "А", "С", "О", "Н", "Д",
]


def _parse_dt(val: Any) -> datetime | None:
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt
    except ValueError:
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d")
        except ValueError:
            return None


def _item_key(item: dict[str, Any]) -> str:
    tid = str(item.get("id") or "").strip()
    if tid:
        return tid
    return f"{item.get('title', '')}|{item.get('completed_at') or item.get('created_at') or ''}"


def _merged_completed(
    tasks: list[dict[str, Any]],
    history: dict[str, Any],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for entry in history.get("completed_tasks") or []:
        if isinstance(entry, dict):
            key = _item_key(entry)
            by_id[key] = dict(entry)
    for task in tasks or []:
        if isinstance(task, dict) and task.get("done"):
            key = _item_key(task)
            if key not in by_id:
                by_id[key] = {
                    "id": str(task.get("id") or ""),
                    "title": str(task.get("title") or "").strip(),
                    "priority": str(task.get("priority") or "medium"),
                    "category": str(task.get("category") or "Работа"),
                    "created_at": str(task.get("created_at") or ""),
                    "completed_at": str(task.get("completed_at") or task.get("created_at") or ""),
                }
    return list(by_id.values())


def _best_streak(dates: set[date]) -> int:
    if not dates:
        return 0
    ordered = sorted(dates)
    best = 1
    cur = 1
    for i in range(1, len(ordered)):
        if ordered[i] == ordered[i - 1] + timedelta(days=1):
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 1
    return best


def plural_tasks(n: int) -> str:
    n = abs(int(n))
    if 11 <= (n % 100) <= 14:
        return f"{n} задач"
    rem = n % 10
    if rem == 1:
        return f"{n} задача"
    if rem in (2, 3, 4):
        return f"{n} задачи"
    return f"{n} задач"


def format_focus_duration(minutes: int) -> str:
    m_total = max(0, int(minutes))
    if m_total < 60:
        return f"{m_total}м"
    h, m = divmod(m_total, 60)
    return f"{h}ч {m}м" if m else f"{h}ч"


def _make_verdict(
    completed_count: int,
    prev_completed: int,
    focus_minutes: int,
    period_kind: str,
) -> str:
    is_year = period_kind == "year"
    if completed_count == 0 and focus_minutes == 0:
        return (
            "Год только начинается — Мияко готова к победам! 🐾"
            if is_year
            else "Тихий период — добавим пару маленьких шагов! 🐾"
        )
    if completed_count == 0 and focus_minutes > 0:
        return f"Было {format_focus_duration(focus_minutes)} фокуса — осталось закрыть задачи! ✨"

    delta = completed_count - prev_completed
    if is_year:
        if completed_count >= 50:
            return f"Легендарный год! Закрыто {plural_tasks(completed_count)} — Мияко мурчит от гордости! 🏆"
        if delta > 0 and prev_completed > 0:
            return f"Мощный рост: на {plural_tasks(delta)} больше, чем в прошлом году! ✨"
        return f"Хороший год: {plural_tasks(completed_count)} шаг за шагом! 💛"

    if delta >= 5 and prev_completed > 0:
        return f"Отличный темп! +{delta} к прошлому месяцу — так держать! 🔥"
    if completed_count >= 15:
        return "Суперпродуктивный месяц! Погладь Мияко — заслужил! ✨"
    if completed_count >= 5:
        return "Ровный, уверенный ход — шаг за шагом к цели! 💛"
    return "Каждая закрытая задача считается — хорошее начало! 🐾"


def _aggregate_categories_priorities(
    items: list[dict[str, Any]],
) -> tuple[dict[str, int], dict[str, int]]:
    by_cat: dict[str, int] = {cat: 0 for cat in storage.CATEGORIES}
    by_prio: dict[str, int] = {"high": 0, "medium": 0, "low": 0}
    for item in items:
        cat = str(item.get("category") or "Работа")
        by_cat[cat] = by_cat.get(cat, 0) + 1
        prio = str(item.get("priority") or "medium")
        if prio not in by_prio:
            prio = "medium"
        by_prio[prio] += 1
    return by_cat, by_prio


def compute_monthly_summary(
    tasks: list[dict[str, Any]],
    history: dict[str, Any],
    year: int,
    month: int,
) -> dict[str, Any]:
    month = max(1, min(12, int(month)))
    year = int(year)
    if month == 1:
        prev_year, prev_month = year - 1, 12
    else:
        prev_year, prev_month = year, month - 1

    all_completed = _merged_completed(tasks, history)
    completed_items: list[dict[str, Any]] = []
    prev_completed_count = 0
    day_counts: Counter[int] = Counter()
    active_dates: set[date] = set()

    for item in all_completed:
        dt = _parse_dt(item.get("completed_at") or item.get("created_at"))
        if dt is None:
            continue
        if dt.year == year and dt.month == month:
            completed_items.append(item)
            day_counts[dt.day] += 1
            active_dates.add(dt.date())
        elif dt.year == prev_year and dt.month == prev_month:
            prev_completed_count += 1

    completed_items.sort(
        key=lambda e: str(e.get("completed_at") or e.get("created_at") or ""),
        reverse=True,
    )

    created_keys: set[str] = set()
    for t in tasks or []:
        if not isinstance(t, dict):
            continue
        cdt = _parse_dt(t.get("created_at"))
        if cdt and cdt.year == year and cdt.month == month:
            created_keys.add(_item_key(t))
    for item in all_completed:
        cdt = _parse_dt(item.get("created_at"))
        if cdt and cdt.year == year and cdt.month == month:
            created_keys.add(_item_key(item))

    focus_minutes = 0
    focus_sessions_count = 0
    for sess in history.get("focus_sessions") or []:
        if not isinstance(sess, dict):
            continue
        sdt = _parse_dt(sess.get("completed_at"))
        if sdt and sdt.year == year and sdt.month == month:
            focus_minutes += max(0, int(sess.get("minutes") or 0))
            focus_sessions_count += 1
            active_dates.add(sdt.date())

    completed_count = len(completed_items)
    created_count = len(created_keys)
    active_now = sum(1 for t in (tasks or []) if isinstance(t, dict) and not t.get("done"))
    if created_count > 0:
        completion_rate = min(100, int(round(completed_count * 100 / created_count)))
    elif completed_count > 0:
        completion_rate = 100
    else:
        completion_rate = 0

    best_day = None
    if day_counts:
        top_day, top_cnt = sorted(day_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        best_day = {
            "day": top_day,
            "label": f"{top_day} {MONTH_NAMES_GEN[month]}",
            "count": top_cnt,
        }

    by_category, by_priority = _aggregate_categories_priorities(completed_items)
    return {
        "year": year,
        "month": month,
        "period_label": f"{MONTH_NAMES_NOM[month]} {year}",
        "completed_count": completed_count,
        "created_count": created_count,
        "active_now": active_now,
        "completion_rate": completion_rate,
        "prev_completed_count": prev_completed_count,
        "delta_vs_prev": completed_count - prev_completed_count,
        "by_category": by_category,
        "by_priority": by_priority,
        "focus_minutes": focus_minutes,
        "focus_sessions_count": focus_sessions_count,
        "active_days": len(active_dates),
        "best_day": best_day,
        "best_streak": _best_streak(active_dates),
        "completed_items": completed_items,
        "verdict": _make_verdict(completed_count, prev_completed_count, focus_minutes, "month"),
    }


def compute_yearly_summary(
    tasks: list[dict[str, Any]],
    history: dict[str, Any],
    year: int,
) -> dict[str, Any]:
    year = int(year)
    prev_year = year - 1

    all_completed = _merged_completed(tasks, history)
    completed_items: list[dict[str, Any]] = []
    prev_completed_count = 0
    month_comp = [0] * 13
    month_focus = [0] * 13
    active_dates: set[date] = set()

    for item in all_completed:
        dt = _parse_dt(item.get("completed_at") or item.get("created_at"))
        if dt is None:
            continue
        if dt.year == year:
            completed_items.append(item)
            month_comp[dt.month] += 1
            active_dates.add(dt.date())
        elif dt.year == prev_year:
            prev_completed_count += 1

    completed_items.sort(
        key=lambda e: str(e.get("completed_at") or e.get("created_at") or ""),
        reverse=True,
    )

    created_keys: set[str] = set()
    for t in tasks or []:
        if not isinstance(t, dict):
            continue
        cdt = _parse_dt(t.get("created_at"))
        if cdt and cdt.year == year:
            created_keys.add(_item_key(t))
    for item in all_completed:
        cdt = _parse_dt(item.get("created_at"))
        if cdt and cdt.year == year:
            created_keys.add(_item_key(item))

    focus_minutes = 0
    focus_sessions_count = 0
    for sess in history.get("focus_sessions") or []:
        if not isinstance(sess, dict):
            continue
        sdt = _parse_dt(sess.get("completed_at"))
        if sdt and sdt.year == year:
            mins = max(0, int(sess.get("minutes") or 0))
            focus_minutes += mins
            month_focus[sdt.month] += mins
            focus_sessions_count += 1
            active_dates.add(sdt.date())

    by_month = [
        {
            "month": m,
            "short": MONTH_NAMES_SHORT[m],
            "letter": MONTH_LETTERS[m],
            "completed": month_comp[m],
            "focus_min": month_focus[m],
        }
        for m in range(1, 13)
    ]
    best_month = None
    max_m = max((m for m in range(1, 13)), key=lambda m: (month_comp[m], -m))
    if month_comp[max_m] > 0:
        best_month = {
            "month": max_m,
            "name": MONTH_NAMES_NOM[max_m],
            "completed": month_comp[max_m],
        }

    completed_count = len(completed_items)
    created_count = len(created_keys)
    active_now = sum(1 for t in (tasks or []) if isinstance(t, dict) and not t.get("done"))
    if created_count > 0:
        completion_rate = min(100, int(round(completed_count * 100 / created_count)))
    elif completed_count > 0:
        completion_rate = 100
    else:
        completion_rate = 0

    by_category, by_priority = _aggregate_categories_priorities(completed_items)
    return {
        "year": year,
        "period_label": f"{year} год",
        "completed_count": completed_count,
        "created_count": created_count,
        "active_now": active_now,
        "completion_rate": completion_rate,
        "prev_completed_count": prev_completed_count,
        "delta_vs_prev": completed_count - prev_completed_count,
        "by_category": by_category,
        "by_priority": by_priority,
        "focus_minutes": focus_minutes,
        "focus_sessions_count": focus_sessions_count,
        "active_days": len(active_dates),
        "best_streak": _best_streak(active_dates),
        "by_month": by_month,
        "best_month": best_month,
        "completed_items": completed_items,
        "verdict": _make_verdict(completed_count, prev_completed_count, focus_minutes, "year"),
    }


def export_summary_markdown(
    summary: dict[str, Any],
    period_kind: str,
    reports_dir: Path | None = None,
) -> Path:
    out_dir = Path(reports_dir) if reports_dir is not None else storage.REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    year = int(summary["year"])
    if period_kind == "month":
        month = int(summary["month"])
        fname = f"Итоги_{year}-{month:02d}.md"
        title = f"Итоги за {summary['period_label']}"
    else:
        fname = f"Итоги_{year}.md"
        title = f"Годовые итоги — {year}"

    delta = int(summary.get("delta_vs_prev", 0))
    delta_str = f"+{delta}" if delta > 0 else str(delta)
    lines = [
        f"# 📊 {title}",
        "",
        f"> {summary.get('verdict', '')}",
        "",
        "## Ключевые показатели",
        f"- **Выполнено задач:** {summary['completed_count']} (к прошлому периоду: {delta_str})",
        f"- **Создано в периоде:** {summary['created_count']} ({summary['completion_rate']}% закрыто)",
        f"- **Активных дней:** {summary['active_days']} (лучшая серия: {summary['best_streak']} дн.)",
        f"- **Фокус-сессий:** {summary['focus_sessions_count']} ({format_focus_duration(summary['focus_minutes'])})",
    ]
    if period_kind == "month" and summary.get("best_day"):
        bd = summary["best_day"]
        lines.append(f"- **Лучший день:** {bd['label']} ({plural_tasks(bd['count'])})")
    if period_kind == "year" and summary.get("best_month"):
        bm = summary["best_month"]
        lines.append(f"- **Лучший месяц:** {bm['name']} ({plural_tasks(bm['completed'])})")

    lines.extend(["", "## По категориям"])
    for cat, cnt in (summary.get("by_category") or {}).items():
        lines.append(f"- {cat}: {cnt}")

    bp = summary.get("by_priority") or {}
    lines.extend([
        "",
        "## По приоритетам",
        f"- Высокий: {bp.get('high', 0)}",
        f"- Средний: {bp.get('medium', 0)}",
        f"- Низкий: {bp.get('low', 0)}",
    ])

    if period_kind == "year":
        lines.extend(["", "## По месяцам", "| Месяц | Выполнено | Фокус |", "| --- | ---: | ---: |"])
        for row in summary.get("by_month") or []:
            lines.append(f"| {row['short']} | {row['completed']} | {format_focus_duration(row['focus_min'])} |")

    items = summary.get("completed_items") or []
    lines.extend(["", "## Выполненные задачи"])
    if not items:
        lines.append("_Пока нет завершённых задач за этот период._")
    else:
        for item in items:
            dt = _parse_dt(item.get("completed_at") or item.get("created_at"))
            ds = dt.strftime("%d.%m.%Y") if dt else ""
            cat = item.get("category") or "Работа"
            lines.append(f"- [{ds}] **{cat}** — {item.get('title', '')}")

    out_path = out_dir / fname
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
