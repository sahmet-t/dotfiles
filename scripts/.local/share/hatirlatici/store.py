"""Hızlı Hatırlatıcı — Kalıcı JSON depolama, systemd --user zamanlayıcı ve Waybar sinyali."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any, Iterator
import uuid

from parser import next_occurrence_for_recurrence

STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "hatirlatici"
DATA_FILE = STATE_DIR / "reminders.json"
LOCK_FILE = STATE_DIR / "reminders.lock"
HISTORY_LIMIT = 5
WAYBAR_SIGNAL = 10
TIMER_UNIT = "hatirlatici-next.timer"
SERVICE_UNIT = "hatirlatici-check.service"


def _ensure_state_dir() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def _locked() -> Iterator[None]:
    _ensure_state_dir()
    with open(LOCK_FILE, "a+", encoding="utf-8") as lock_fp:
        fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_UN)


def _read_unlocked() -> dict[str, Any]:
    if not DATA_FILE.exists():
        return {"reminders": [], "history": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if not isinstance(data, dict):
            return {"reminders": [], "history": []}
        data.setdefault("reminders", [])
        data.setdefault("history", [])
        return data
    except (OSError, json.JSONDecodeError):
        return {"reminders": [], "history": []}


def _write_unlocked(data: dict[str, Any]) -> None:
    _ensure_state_dir()
    # Aktif hatırlatıcıları her zaman zamana göre sıralı tut
    data["reminders"] = sorted(
        data.get("reminders", []), key=lambda r: float(r.get("due_ts", 0))
    )
    data["history"] = data.get("history", [])[:HISTORY_LIMIT]

    fd, tmp_name = tempfile.mkstemp(dir=STATE_DIR, prefix=".reminders-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
            fp.write("\n")
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_name, DATA_FILE)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def load_data() -> dict[str, Any]:
    if not DATA_FILE.exists():
        return {"reminders": [], "history": []}
    return _read_unlocked()


def list_active() -> list[dict[str, Any]]:
    return load_data().get("reminders", [])


def list_history() -> list[dict[str, Any]]:
    return load_data().get("history", [])


def add_reminder(
    title: str,
    due_at: datetime,
    recurrence: dict[str, Any] | None = None,
    raw_input: str = "",
) -> dict[str, Any]:
    now_ts = time.time()
    item: dict[str, Any] = {
        "id": uuid.uuid4().hex[:10],
        "title": title.strip() or "Hatırlatıcı",
        "due_ts": due_at.timestamp(),
        "recurrence": recurrence,
        "raw_input": raw_input.strip(),
        "created_ts": now_ts,
    }
    with _locked():
        data = _read_unlocked()
        data["reminders"].append(item)
        _write_unlocked(data)
    sync_all()
    return item


def update_reminder(
    reminder_id: str,
    title: str,
    due_at: datetime,
    recurrence: dict[str, Any] | None = None,
    raw_input: str = "",
) -> dict[str, Any] | None:
    updated = None
    with _locked():
        data = _read_unlocked()
        for item in data["reminders"]:
            if item.get("id") == reminder_id:
                item["title"] = title.strip() or "Hatırlatıcı"
                item["due_ts"] = due_at.timestamp()
                item["recurrence"] = recurrence
                if raw_input:
                    item["raw_input"] = raw_input.strip()
                updated = dict(item)
                break
        if updated:
            _write_unlocked(data)
    if updated:
        sync_all()
    return updated


def add_snoozed_reminder(title: str, minutes: int, raw_input: str = "") -> dict[str, Any]:
    """Bildirimden gelen erteleme için mevcut tekrar kuralını bozmadan tek seferlik hatırlatıcı ekler."""
    due_at = datetime.fromtimestamp(time.time() + minutes * 60)
    return add_reminder(
        title=title or "Hatırlatıcı",
        due_at=due_at,
        recurrence=None,
        raw_input=raw_input,
    )


def snooze_reminder(reminder_id: str, minutes: int, fallback_title: str = "") -> dict[str, Any]:
    """Var olan hatırlatıcıyı erteler; zaten tetiklenip listeden çıktıysa yeni bir ertelenmiş kayıt ekler."""
    new_due = datetime.now().timestamp() + minutes * 60
    result: dict[str, Any] | None = None
    with _locked():
        data = _read_unlocked()
        for item in data["reminders"]:
            if item.get("id") == reminder_id:
                base = max(time.time(), float(item.get("due_ts", 0)))
                # Erteleme butonu kullanıcı "şimdiden +N dk" bekler; mevcut listede aktifse de en az şimdiden +N dk olsun
                item["due_ts"] = max(new_due, base + minutes * 60) if float(item.get("due_ts", 0)) > time.time() else new_due
                result = dict(item)
                break
        if result is None:
            # Bildirimden erteleme geldi (tek seferlik hatırlatıcı tetiklenince history'ye alınmış olabilir)
            title = fallback_title
            raw_input = ""
            if not title:
                for h in data["history"]:
                    if h.get("id") == reminder_id:
                        title = h.get("title", "Hatırlatıcı")
                        raw_input = h.get("raw_input", "")
                        break
            result = {
                "id": uuid.uuid4().hex[:10],
                "title": title or "Hatırlatıcı",
                "due_ts": new_due,
                "recurrence": None,
                "raw_input": raw_input,
                "created_ts": time.time(),
            }
            data["reminders"].append(result)
        _write_unlocked(data)
    sync_all()
    return result


def complete_reminder(reminder_id: str) -> dict[str, Any] | None:
    """Hatırlatıcıyı tamamlar; tekrarlıysa sonraki tekrara ilerletir, değilse geçmişe taşır."""
    completed: dict[str, Any] | None = None
    now = datetime.now()
    with _locked():
        data = _read_unlocked()
        remaining = []
        for item in data["reminders"]:
            if item.get("id") == reminder_id:
                completed = dict(item)
                _push_history_unlocked(data, item, now.timestamp())
                rec = item.get("recurrence")
                if rec:
                    next_dt = next_occurrence_for_recurrence(
                        rec,
                        int(rec.get("hour", 9)),
                        int(rec.get("minute", 0)),
                        now,
                    )
                    next_item = dict(item)
                    next_item["due_ts"] = next_dt.timestamp()
                    remaining.append(next_item)
            else:
                remaining.append(item)
        if completed:
            data["reminders"] = remaining
            _write_unlocked(data)
    if completed:
        sync_all()
    return completed


def delete_reminder(reminder_id: str) -> bool:
    removed = False
    with _locked():
        data = _read_unlocked()
        new_list = [r for r in data["reminders"] if r.get("id") != reminder_id]
        if len(new_list) != len(data["reminders"]):
            data["reminders"] = new_list
            _write_unlocked(data)
            removed = True
    if removed:
        sync_all()
    return removed


def clear_history() -> None:
    with _locked():
        data = _read_unlocked()
        if data["history"]:
            data["history"] = []
            _write_unlocked(data)


def _push_history_unlocked(data: dict[str, Any], item: dict[str, Any], done_ts: float) -> None:
    entry = {
        "id": item.get("id", uuid.uuid4().hex[:10]),
        "title": item.get("title", "Hatırlatıcı"),
        "raw_input": item.get("raw_input", ""),
        "recurrence": item.get("recurrence"),
        "due_ts": item.get("due_ts", done_ts),
        "completed_ts": done_ts,
    }
    # Aynı başlık+kural geçmişte en üstteyse tekrar etmesin
    history = [h for h in data.get("history", []) if h.get("id") != entry["id"]]
    history.insert(0, entry)
    data["history"] = history[:HISTORY_LIMIT]


def pop_due_reminders(now_ts: float | None = None, grace_seconds: float = 2.0) -> list[dict[str, Any]]:
    """Zamanı gelmiş (veya geçmiş) tüm hatırlatıcıları atomik olarak alır.

    Tekrarlayanlar bir sonraki tetiklenme zamanına otomatik ilerletilir;
    tek seferlikler geçmişe (Son 5 Tamamlanan) taşınır.
    """
    now_ts = now_ts if now_ts is not None else time.time()
    now_dt = datetime.fromtimestamp(now_ts)
    due_items: list[dict[str, Any]] = []

    with _locked():
        data = _read_unlocked()
        remaining = []
        for item in data["reminders"]:
            due_ts = float(item.get("due_ts", 0))
            if due_ts <= now_ts + grace_seconds:
                fired = dict(item)
                # 90 saniyeden fazla gecikmişse uyku/kapalıyken kaçırılmış kabul et
                fired["missed"] = (now_ts - due_ts) >= 90
                due_items.append(fired)
                _push_history_unlocked(data, item, now_ts)

                rec = item.get("recurrence")
                if rec:
                    next_dt = next_occurrence_for_recurrence(
                        rec,
                        int(rec.get("hour", 9)),
                        int(rec.get("minute", 0)),
                        now_dt,
                    )
                    next_item = dict(item)
                    next_item["due_ts"] = next_dt.timestamp()
                    remaining.append(next_item)
            else:
                remaining.append(item)

        if due_items:
            data["reminders"] = remaining
            _write_unlocked(data)

    sync_all()
    return due_items


def signal_waybar() -> None:
    try:
        subprocess.run(
            ["pkill", f"-RTMIN+{WAYBAR_SIGNAL}", "waybar"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        pass


def sync_systemd_timer() -> None:
    """Sıradaki en yakın hatırlatıcı için $XDG_RUNTIME_DIR/systemd/user altında tek seferlik timer kurar.

    Boşta 0 CPU / 0 RAM tüketir; uykudan uyanınca geçmiş zamanı anında tetikler.
    """
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_dir:
        return

    unit_dir = Path(runtime_dir) / "systemd" / "user"
    timer_path = unit_dir / TIMER_UNIT

    active = list_active()
    if not active:
        # Aktif hatırlatıcı yok: varsa zamanlayıcıyı durdur ve kaldır
        subprocess.run(
            ["systemctl", "--user", "stop", TIMER_UNIT],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if timer_path.exists():
            try:
                timer_path.unlink()
            except OSError:
                pass
            subprocess.run(
                ["systemctl", "--user", "daemon-reload"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        return

    next_ts = float(active[0]["due_ts"])
    # Eğer geçmişte kaldıysa 2 saniye sonraya planla
    target_ts = max(next_ts, time.time() + 1.0)
    target_dt = datetime.fromtimestamp(target_ts)
    on_calendar = target_dt.strftime("%Y-%m-%d %H:%M:%S")

    unit_content = (
        "[Unit]\n"
        "Description=Hatirlatici siradaki zamanlayici\n\n"
        "[Timer]\n"
        f"OnCalendar={on_calendar}\n"
        "AccuracySec=1s\n"
        f"Unit={SERVICE_UNIT}\n"
    )

    try:
        unit_dir.mkdir(parents=True, exist_ok=True)
        timer_path.write_text(unit_content, encoding="utf-8")
        subprocess.run(
            ["systemctl", "--user", "daemon-reload"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        subprocess.run(
            ["systemctl", "--user", "restart", TIMER_UNIT],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        pass


def sync_all() -> None:
    sync_systemd_timer()
    signal_waybar()
