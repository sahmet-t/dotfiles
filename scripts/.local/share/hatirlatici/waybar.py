"""Hızlı Hatırlatıcı — Waybar JSON çıktısı (aktif yoksa gizlenir)."""

from __future__ import annotations

from datetime import datetime
import html
import json
import time

from parser import format_recurrence_short, format_remaining, format_when
from store import list_active


def _truncate(text: str, max_len: int = 18) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def build_waybar_payload(now_ts: float | None = None) -> dict[str, str]:
    active = list_active()
    if not active:
        # Boş text -> Waybar modülü tamamen gizler, saat kapsülü sade kalır
        return {"text": "", "tooltip": "", "class": "empty"}

    now_ts = now_ts if now_ts is not None else time.time()
    now_dt = datetime.fromtimestamp(now_ts)

    first = active[0]
    first_due = float(first.get("due_ts", now_ts))
    rem = format_remaining(first_due, now_ts=now_ts, compact=True)
    title_short = _truncate(str(first.get("title") or "Hatırlatıcı"), 18)

    extra = f" +{len(active) - 1}" if len(active) > 1 else ""
    text = f"󰂞  {rem} · {html.escape(title_short)}{extra}"

    tooltip_lines = [f"<b>Aktif Hatırlatıcılar ({len(active)})</b>"]
    for item in active[:8]:
        due_ts = float(item.get("due_ts", now_ts))
        due_dt = datetime.fromtimestamp(due_ts)
        t_rem = format_remaining(due_ts, now_ts=now_ts, compact=True)
        t_when = format_when(due_dt, now=now_dt)
        t_title = html.escape(str(item.get("title") or "Hatırlatıcı"))
        rec_short = format_recurrence_short(item.get("recurrence"))
        rec_badge = f" ({rec_short})" if rec_short else ""
        tooltip_lines.append(f"• {t_title}{rec_badge} — {t_rem} ({t_when})")

    if len(active) > 8:
        tooltip_lines.append(f"… ve {len(active) - 8} hatırlatıcı daha")

    tooltip_lines.append("\n<i>Açmak için tıkla (Super+R)</i>")

    diff = first_due - now_ts
    if diff <= 0:
        css_class = "overdue"
    elif diff <= 300:
        css_class = "soon"
    else:
        css_class = "active"

    return {
        "text": text,
        "tooltip": "\n".join(tooltip_lines),
        "class": css_class,
    }


def print_waybar_json() -> None:
    print(json.dumps(build_waybar_payload(), ensure_ascii=False))
