"""Hızlı Hatırlatıcı — Akıllı Türkçe tarih, saat ve tekrar ayrıştırıcısı."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Any


TR_LOWER_MAP = str.maketrans({"I": "ı", "İ": "i"})


def tr_lower(text: str) -> str:
    return text.translate(TR_LOWER_MAP).lower()


def strip_tr_ascii(text: str) -> str:
    s = tr_lower(text)
    return s.translate(
        str.maketrans(
            {
                "ç": "c",
                "ğ": "g",
                "ı": "i",
                "ö": "o",
                "ş": "s",
                "ü": "u",
            }
        )
    )


WEEKDAYS_TR = [
    "Pazartesi",
    "Salı",
    "Çarşamba",
    "Perşembe",
    "Cuma",
    "Cumartesi",
    "Pazar",
]

WEEKDAYS_SHORT_TR = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]

MONTHS_TR = [
    "",
    "Oca",
    "Şub",
    "Mar",
    "Nis",
    "May",
    "Haz",
    "Tem",
    "Ağu",
    "Eyl",
    "Eki",
    "Kas",
    "Ara",
]

MONTH_ALIASES: dict[str, int] = {
    "oca": 1,
    "ocak": 1,
    "sub": 2,
    "subat": 2,
    "mar": 3,
    "mart": 3,
    "nis": 4,
    "nisan": 4,
    "may": 5,
    "mayis": 5,
    "haz": 6,
    "haziran": 6,
    "tem": 7,
    "temmuz": 7,
    "agu": 8,
    "agustos": 8,
    "eyl": 9,
    "eylul": 9,
    "eki": 10,
    "ekim": 10,
    "kas": 11,
    "kasim": 11,
    "ara": 12,
    "aralik": 12,
}

WEEKDAY_ALIASES: dict[str, int] = {
    "pazartesi": 0,
    "pzt": 0,
    "sali": 1,
    "sal": 1,
    "carsamba": 2,
    "car": 2,
    "persembe": 3,
    "per": 3,
    "cuma": 4,
    "cum": 4,
    "cumartesi": 5,
    "cmt": 5,
    "pazar": 6,
    "paz": 6,
}


@dataclass
class ParseResult:
    title: str
    due_at: datetime
    recurrence: dict[str, Any] | None = None
    is_relative: bool = False
    relative_seconds: int | None = None


def _remove_span(text: str, start: int, end: int) -> str:
    return (text[:start] + " " + text[end:]).strip()


def _clean_title(text: str) -> str:
    s = re.sub(r"\s+", " ", text).strip()
    # Kenarlardaki noktalama/ek artıkları temizle
    s = re.sub(r"^[\-\–\—:,;·]+", "", s).strip()
    s = re.sub(r"[\-\–\—:,;·]+$", "", s).strip()
    return s or "Hatırlatıcı"


def _parse_relative_tokens(text: str) -> tuple[int | None, str]:
    """Göreceli süre ifadelerini (örn. 15dk, +1s30dk, 2 saat 10 dk sonra, yarım saat) ayrıştırır."""
    norm = strip_tr_ascii(text)

    # Özel ifadeler: yarım saat / çeyrek saat
    special_re = re.compile(
        r"(?:^|\s)(\+?\s*(?:yarim|ceyrek)\s+saat(?:\s+sonra)?)(?=\s|$)",
        re.IGNORECASE,
    )
    m_spec = special_re.search(norm)
    if m_spec:
        token = m_spec.group(1)
        secs = 1800 if "yarim" in token else 900
        rest = _remove_span(text, m_spec.start(1), m_spec.end(1))
        return secs, rest

    # Tekil veya birleşik süre parçaları: +1s30dk, 15dk, 2 saat 15 dakika sonra, 45sn, 2g
    unit_pat = (
        r"(?P<val>\d+)\s*"
        r"(?P<unit>saniye|sn|sec|dakika|dak|dk|min|saat|sa|gun|g|s|h|d|m)\b"
    )
    # Birleşik yazım da desteklensin (1s30dk, 2s15d, 1g4s)
    compound_pat = re.compile(
        r"(?:^|\s)(\+?(?:\d+\s*(?:saniye|sn|sec|dakika|dak|dk|min|saat|sa|gun|g|s|h|d|m)(?:\s+ve)?\s*)+(?:\s*sonra)?)(?=\s|$)",
        re.IGNORECASE,
    )

    best_match = None
    for m in compound_pat.finditer(norm):
        chunk = m.group(1).strip()
        # Tek başına "10 m" gibi belirsiz veya saat içindeki sayılarla çakışmasın
        parts = list(
            re.finditer(
                r"(\d+)\s*(saniye|sn|sec|dakika|dak|dk|min|saat|sa|gun|g|s|h|d|m)",
                chunk,
                re.IGNORECASE,
            )
        )
        if not parts:
            continue
        # Parçaların tamamı chunk'ı kapsamalı (+, boşluk, 've', 'sonra' dışında bir şey kalmamalı)
        reconstructed = re.sub(
            r"(\d+)\s*(saniye|sn|sec|dakika|dak|dk|min|saat|sa|gun|g|s|h|d|m)",
            "",
            chunk,
            flags=re.IGNORECASE,
        )
        reconstructed = re.sub(r"[\s\+]|ve|sonra", "", reconstructed, flags=re.IGNORECASE)
        if reconstructed:
            continue
        best_match = (m, parts)
        break

    if not best_match:
        return None, text

    m, parts = best_match
    total_seconds = 0
    for p in parts:
        val = int(p.group(1))
        unit = p.group(2).lower()
        if unit in ("sn", "saniye", "sec"):
            total_seconds += val
        elif unit in ("dk", "dak", "dakika", "d", "m", "min"):
            total_seconds += val * 60
        elif unit in ("s", "sa", "saat", "h"):
            total_seconds += val * 3600
        elif unit in ("g", "gun"):
            total_seconds += val * 86400

    if total_seconds <= 0:
        return None, text

    rest = _remove_span(text, m.start(1), m.end(1))
    return total_seconds, rest


def _extract_recurrence(text: str) -> tuple[dict[str, Any] | None, str]:
    norm = strip_tr_ascii(text)

    patterns: list[tuple[str, dict[str, Any]]] = [
        (r"\bher\s+gun\b", {"type": "daily"}),
        (r"\bhergun\b", {"type": "daily"}),
        (r"\bgunluk\b", {"type": "daily"}),
        (r"\b(?:her\s+)?hafta\s*ici\b", {"type": "weekdays"}),
        (r"\b(?:her\s+)?hafta\s*sonu\b", {"type": "weekends"}),
    ]
    for pat, rec in patterns:
        m = re.search(pat, norm, re.IGNORECASE)
        if m:
            return rec, _remove_span(text, m.start(), m.end())

    # her <gün>
    day_names = "|".join(sorted(WEEKDAY_ALIASES.keys(), key=len, reverse=True))
    m_day = re.search(rf"\bher\s+({day_names})\b", norm, re.IGNORECASE)
    if m_day:
        wd = WEEKDAY_ALIASES[m_day.group(1).lower()]
        return {"type": "weekly", "weekday": wd}, _remove_span(text, m_day.start(), m_day.end())

    return None, text


def _extract_clock(text: str) -> tuple[tuple[int, int] | None, str]:
    norm = strip_tr_ascii(text)

    # 1) HH:MM (isteğe bağlı 'saat' öneki ve 'de/'da/'te/'ta eki)
    m_colon = re.search(
        r"(?:^|\s)((?:saat\s+)?([01]?\d|2[0-3]):([0-5]\d)(?:'?(?:de|da|te|ta))?)(?=\s|$)",
        norm,
        re.IGNORECASE,
    )
    if m_colon:
        h, minute = int(m_colon.group(2)), int(m_colon.group(3))
        return (h, minute), _remove_span(text, m_colon.start(1), m_colon.end(1))

    # 2) 'saat HH.MM' veya 'saat HH'
    m_saat = re.search(
        r"(?:^|\s)(saat\s+([01]?\d|2[0-3])(?:[.:]([0-5]\d))?(?:'?(?:de|da|te|ta))?)(?=\s|$)",
        norm,
        re.IGNORECASE,
    )
    if m_saat:
        h = int(m_saat.group(2))
        minute = int(m_saat.group(3)) if m_saat.group(3) else 0
        return (h, minute), _remove_span(text, m_saat.start(1), m_saat.end(1))

    # 3) HH.MM (tarihle karışmaması için yalnızca geçerli 00-23 saat & 00-59 dakika ve yanında 4 haneli yıl yoksa)
    m_dot = re.search(
        r"(?:^|\s)(([01]?\d|2[0-3])\.([0-5]\d)(?:'?(?:de|da|te|ta))?)(?=\s|$)",
        norm,
        re.IGNORECASE,
    )
    if m_dot:
        h, minute = int(m_dot.group(2)), int(m_dot.group(3))
        # DD.MM tarih olma ihtimalini ayırt et: ay 1-12 aralığında ve saat 1-31 değilse veya dakika > 12 ise kesin saattir.
        # Kullanıcılar genelde 18.30 yazar; dakika > 12 veya dakika == 0 ise saat kabul et.
        if minute == 0 or minute > 12 or h == 0:
            return (h, minute), _remove_span(text, m_dot.start(1), m_dot.end(1))

    return None, text


def _extract_date(
    text: str, now: datetime
) -> tuple[tuple[int, int, int] | None, int | None, str]:
    """Tarih (yıl, ay, gün) veya tek seferlik haftanın günü (0-6) çıkarır."""
    norm = strip_tr_ascii(text)

    # ISO YYYY-MM-DD
    m_iso = re.search(r"(?:^|\s)((\d{4})-(\d{1,2})-(\d{1,2}))(?=\s|$)", norm)
    if m_iso:
        y, mo, d = int(m_iso.group(2)), int(m_iso.group(3)), int(m_iso.group(4))
        try:
            datetime(y, mo, d)
            return (y, mo, d), None, _remove_span(text, m_iso.start(1), m_iso.end(1))
        except ValueError:
            pass

    # DD.MM.YYYY veya DD/MM/YYYY
    m_dmy = re.search(r"(?:^|\s)((\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?)(?=\s|$)", norm)
    if m_dmy:
        d, mo = int(m_dmy.group(2)), int(m_dmy.group(3))
        y_str = m_dmy.group(4)
        if 1 <= mo <= 12 and 1 <= d <= 31:
            y = int(y_str) if y_str else now.year
            try:
                cand = datetime(y, mo, d)
                if not y_str and cand.date() < now.date():
                    cand = datetime(y + 1, mo, d)
                return (
                    (cand.year, cand.month, cand.day),
                    None,
                    _remove_span(text, m_dmy.start(1), m_dmy.end(1)),
                )
            except ValueError:
                pass

    # '25 Ara' / '25 Aralık' / '25 Aralık 2026'
    month_names = "|".join(sorted(MONTH_ALIASES.keys(), key=len, reverse=True))
    m_tr_date = re.search(
        rf"(?:^|\s)((\d{{1,2}})\s+({month_names})(?:\s+(\d{{4}}))?(?:'?(?:de|da|te|ta))?)(?=\s|$)",
        norm,
        re.IGNORECASE,
    )
    if m_tr_date:
        d = int(m_tr_date.group(2))
        mo = MONTH_ALIASES[m_tr_date.group(3).lower()]
        y_str = m_tr_date.group(4)
        y = int(y_str) if y_str else now.year
        try:
            cand = datetime(y, mo, d)
            if not y_str and cand.date() < now.date():
                cand = datetime(y + 1, mo, d)
            return (
                (cand.year, cand.month, cand.day),
                None,
                _remove_span(text, m_tr_date.start(1), m_tr_date.end(1)),
            )
        except ValueError:
            pass

    # öbür gün / yarın / bugün
    m_obur = re.search(r"(?:^|\s)(obur\s+gun|ertesi\s+gun)(?=\s|$)", norm, re.IGNORECASE)
    if m_obur:
        dt = now + timedelta(days=2)
        return (dt.year, dt.month, dt.day), None, _remove_span(text, m_obur.start(1), m_obur.end(1))

    m_yarin = re.search(r"(?:^|\s)(yarin)(?=\s|$)", norm, re.IGNORECASE)
    if m_yarin:
        dt = now + timedelta(days=1)
        return (dt.year, dt.month, dt.day), None, _remove_span(text, m_yarin.start(1), m_yarin.end(1))

    m_bugun = re.search(r"(?:^|\s)(bugun)(?=\s|$)", norm, re.IGNORECASE)
    if m_bugun:
        return (now.year, now.month, now.day), None, _remove_span(text, m_bugun.start(1), m_bugun.end(1))

    # Tek seferlik gün adı: "pazartesi 10:00", "cuma"
    day_names = "|".join(sorted(WEEKDAY_ALIASES.keys(), key=len, reverse=True))
    m_wd = re.search(rf"(?:^|\s)(({day_names})(?:'?(?:ye|ya|e|a|de|da|te|ta))?)(?=\s|$)", norm, re.IGNORECASE)
    if m_wd:
        wd = WEEKDAY_ALIASES[m_wd.group(2).lower()]
        return None, wd, _remove_span(text, m_wd.start(1), m_wd.end(1))

    return None, None, text


def next_occurrence_for_recurrence(
    recurrence: dict[str, Any], hour: int, minute: int, after: datetime
) -> datetime:
    """Verilen tekrar kuralı için `after` anından kesinlikle sonraki ilk tetiklenme zamanını hesaplar."""
    rec_type = recurrence.get("type")
    base = after.replace(hour=hour, minute=minute, second=0, microsecond=0)

    if rec_type == "daily":
        if base <= after:
            base += timedelta(days=1)
        return base

    if rec_type == "weekdays":
        cand = base if base > after else base + timedelta(days=1)
        while cand.weekday() >= 5:
            cand += timedelta(days=1)
        return cand

    if rec_type == "weekends":
        cand = base if base > after else base + timedelta(days=1)
        while cand.weekday() < 5:
            cand += timedelta(days=1)
        return cand

    if rec_type == "weekly":
        target_wd = int(recurrence["weekday"])
        days_ahead = (target_wd - after.weekday()) % 7
        cand = base + timedelta(days=days_ahead)
        if cand <= after:
            cand += timedelta(days=7)
        return cand

    # Fallback: günlük
    return base + timedelta(days=1) if base <= after else base


def parse_reminder_input(raw_text: str, now: datetime | None = None) -> ParseResult | None:
    """Kullanıcının tek satırlık Türkçe hatırlatıcı girişini ayrıştırır."""
    text = raw_text.strip()
    if not text:
        return None

    now = now or datetime.now()
    working = text

    # 1. Tekrar ifadesini çıkar ("her gün", "hafta içi", "her pazartesi")
    recurrence, working = _extract_recurrence(working)

    # 2. Tekrar yoksa göreceli süreyi dene ("15dk çay", "1s20dk fırın", "+30dk toplantı")
    if recurrence is None:
        rel_secs, after_rel = _parse_relative_tokens(working)
        if rel_secs is not None:
            due = now + timedelta(seconds=rel_secs)
            # Saniye hassasiyeti yalnızca saniye belirtildiyse kalsın, dakika+ ise temiz tut
            return ParseResult(
                title=_clean_title(after_rel),
                due_at=due,
                recurrence=None,
                is_relative=True,
                relative_seconds=rel_secs,
            )

    # 3. Saat (HH:MM / saat HH) çıkar
    clock, working = _extract_clock(working)

    # 4. Tarih / gün çıkar (tekrar yoksa)
    explicit_date = None
    explicit_wd = None
    if recurrence is None:
        explicit_date, explicit_wd, working = _extract_date(working, now)

    # Hiçbir zaman bilgisi bulunamadıysa None dön
    if recurrence is None and clock is None and explicit_date is None and explicit_wd is None:
        return None

    # 5. Hedef zamanı oluştur
    if recurrence is not None:
        hour, minute = clock if clock else (9, 0)
        recurrence = {**recurrence, "hour": hour, "minute": minute}
        due = next_occurrence_for_recurrence(recurrence, hour, minute, now)
        return ParseResult(title=_clean_title(working), due_at=due, recurrence=recurrence)

    if explicit_date is not None:
        y, mo, d = explicit_date
        hour, minute = clock if clock else (9, 0)
        due = datetime(y, mo, d, hour, minute, 0)
        # Bugün ama saat geçmişse uyarmak yerine saat belirtilmediyse +1 saat veya yarın değil,
        # kullanıcı "bugün 09:00" yazdıysa olduğu gibi (veya bugünü kastettiyse) kontrol:
        # Eğer tarih "bugün" değilse veya gelecekteyse direkt kullan.
        if due <= now and clock is None:
            # Sadece "bugün" yazıp saat yazmadıysa 1 saat sonraya kur
            due = (now + timedelta(hours=1)).replace(second=0, microsecond=0)
        elif due <= now and (y, mo, d) == (now.year, now.month, now.day):
            # Bugün geçmiş bir saat yazıldıysa yarına al
            due += timedelta(days=1)
        return ParseResult(title=_clean_title(working), due_at=due)

    if explicit_wd is not None:
        hour, minute = clock if clock else (9, 0)
        days_ahead = (explicit_wd - now.weekday()) % 7
        cand = now.replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(
            days=days_ahead
        )
        if cand <= now:
            cand += timedelta(days=7)
        return ParseResult(title=_clean_title(working), due_at=cand)

    # Yalnızca saat belirtildi (örn. "18:30 kargo")
    assert clock is not None
    hour, minute = clock
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if due <= now:
        due += timedelta(days=1)
    return ParseResult(title=_clean_title(working), due_at=due)


def format_remaining(due_ts: float, now_ts: float | None = None, compact: bool = False) -> str:
    """Kalan süreyi kısa Türkçe metin olarak biçimlendirir."""
    now_ts = now_ts if now_ts is not None else datetime.now().timestamp()
    diff = int(round(due_ts - now_ts))

    if diff <= -60:
        mins = abs(diff) // 60
        if mins < 60:
            return f"{mins}dk gecikti" if not compact else f"-{mins}dk"
        hours = mins // 60
        return f"{hours}s gecikti" if not compact else f"-{hours}s"
    if diff <= 0:
        return "Şimdi" if not compact else "0dk"
    if diff < 60:
        return f"{diff}sn" if compact else f"{diff}sn sonra"

    mins = (diff + 29) // 60
    if mins < 60:
        return f"{mins}dk" if compact else f"{mins}dk sonra"

    hours = mins // 60
    rem_mins = mins % 60
    if hours < 24:
        if rem_mins:
            s = f"{hours}s {rem_mins}dk"
        else:
            s = f"{hours}s"
        return s if compact else f"{s} sonra"

    days = hours // 24
    rem_hours = hours % 24
    if days < 7 and rem_hours:
        s = f"{days}g {rem_hours}s"
    else:
        s = f"{days}g"
    return s if compact else f"{s} sonra"


def format_when(due_dt: datetime, now: datetime | None = None) -> str:
    """Hedef tarih ve saati insan dostu Türkçe biçiminde döndürür."""
    now = now or datetime.now()
    hhmm = due_dt.strftime("%H:%M")
    if due_dt.date() == now.date():
        return f"Bugün {hhmm}"
    if due_dt.date() == (now + timedelta(days=1)).date():
        return f"Yarın {hhmm}"
    if due_dt.year == now.year:
        return f"{due_dt.day} {MONTHS_TR[due_dt.month]} {WEEKDAYS_SHORT_TR[due_dt.weekday()]} {hhmm}"
    return f"{due_dt.day} {MONTHS_TR[due_dt.month]} {due_dt.year} {hhmm}"


def format_recurrence(recurrence: dict[str, Any] | None) -> str:
    if not recurrence:
        return ""
    rec_type = recurrence.get("type")
    hhmm = f"{int(recurrence.get('hour', 9)):02d}:{int(recurrence.get('minute', 0)):02d}"
    if rec_type == "daily":
        return f"Her gün {hhmm}"
    if rec_type == "weekdays":
        return f"Hafta içi {hhmm}"
    if rec_type == "weekends":
        return f"Hafta sonu {hhmm}"
    if rec_type == "weekly":
        wd = WEEKDAYS_TR[int(recurrence.get("weekday", 0))]
        return f"Her {wd} {hhmm}"
    return ""


def format_recurrence_short(recurrence: dict[str, Any] | None) -> str:
    if not recurrence:
        return ""
    rec_type = recurrence.get("type")
    if rec_type == "daily":
        return "Her gün"
    if rec_type == "weekdays":
        return "Hafta içi"
    if rec_type == "weekends":
        return "Hafta sonu"
    if rec_type == "weekly":
        return f"Her {WEEKDAYS_TR[int(recurrence.get('weekday', 0))]}"
    return ""
