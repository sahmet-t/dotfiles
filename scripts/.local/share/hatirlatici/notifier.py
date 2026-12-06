"""Hızlı Hatırlatıcı — SwayNC bildirim, ses, DND kontrolü ve erteleme aksiyonları."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from parser import format_recurrence_short, format_when
from store import add_snoozed_reminder, pop_due_reminders

SOUND_CANDIDATES = (
    "/usr/share/sounds/freedesktop/stereo/complete.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
)


def is_dnd_enabled() -> bool:
    """SwayNC Rahatsız Etme (DND) durumunu kontrol eder."""
    if not shutil.which("swaync-client"):
        return False
    try:
        res = subprocess.run(
            ["swaync-client", "-D"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return res.stdout.strip().lower() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


def play_gentle_sound() -> None:
    """Rahatsız Etme kapalıysa yumuşak bir bildirim sesi çalar."""
    if is_dnd_enabled():
        return

    sound_file = next((p for p in SOUND_CANDIDATES if Path(p).is_file()), None)
    if not sound_file:
        return

    if shutil.which("pw-play"):
        cmd = ["pw-play", "--volume", "0.55", sound_file]
    elif shutil.which("paplay"):
        cmd = ["paplay", "--volume=36000", sound_file]
    elif shutil.which("canberra-gtk-play"):
        cmd = ["canberra-gtk-play", "-i", "complete"]
    else:
        return

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def notify_single_item(item: dict[str, Any], play_sound: bool = True) -> None:
    """Tek bir hatırlatıcı için kalıcı SwayNC bildirimi gösterir ve erteleme aksiyonunu dinler."""
    title = str(item.get("title") or "Hatırlatıcı")
    raw_input = str(item.get("raw_input") or "")
    missed = bool(item.get("missed", False))
    due_ts = float(item.get("due_ts", 0))
    recurrence = item.get("recurrence")

    summary = "Hatırlatıcı (Kaçırıldı)" if missed else "Hatırlatıcı"
    body_lines = [title]
    meta_parts: list[str] = []
    if missed and due_ts:
        meta_parts.append(f"Planlanan: {format_when(datetime.fromtimestamp(due_ts))}")
    if recurrence:
        meta_parts.append(f"Tekrar: {format_recurrence_short(recurrence)}")
    if meta_parts:
        body_lines.append(" · ".join(meta_parts))
    body = "\n".join(body_lines)

    if play_sound:
        play_gentle_sound()

    if not shutil.which("notify-send"):
        return

    cmd = [
        "notify-send",
        "--app-name=Hatırlatıcı",
        "--icon=alarm-symbolic",
        "--urgency=critical",
        "--category=reminder",
        "--wait",
        "--action=snooze5=+5dk Ertele",
        "--action=snooze15=+15dk Ertele",
        "--action=done=Tamam",
        summary,
        body,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        action = res.stdout.strip()
        if action == "snooze5":
            add_snoozed_reminder(title, 5, raw_input=raw_input)
        elif action == "snooze15":
            add_snoozed_reminder(title, 15, raw_input=raw_input)
    except OSError:
        pass


def dispatch_due_reminders(cli_path: str | None = None) -> int:
    """Zamanı gelmiş tüm hatırlatıcıları tetikler (her biri bağımsız arka plan işçisinde)."""
    due_items = pop_due_reminders()
    if not due_items:
        return 0

    executable = cli_path or str(Path.home() / ".local" / "bin" / "hatirlatici")
    # Aynı anda birden fazla hatırlatıcı tetiklendiyse ses yalnızca bir kez çalsın
    for idx, item in enumerate(due_items):
        payload = json.dumps(item, ensure_ascii=False)
        args = [executable, "_notify-worker", payload]
        if idx > 0:
            args.append("--silent")
        try:
            subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=os.environ.copy(),
            )
        except OSError:
            notify_single_item(item, play_sound=(idx == 0))

    return len(due_items)


def run_notify_worker(payload_json: str, silent: bool = False) -> int:
    try:
        item = json.loads(payload_json)
    except json.JSONDecodeError:
        return 1
    notify_single_item(item, play_sound=not silent)
    return 0
