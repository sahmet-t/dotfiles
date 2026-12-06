"""Hızlı Hatırlatıcı — GTK4 + Libadwaita dinamik temalı yüzen pencere."""

from __future__ import annotations

from datetime import datetime, timedelta
import time
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from parser import (  # noqa: E402
    ParseResult,
    format_recurrence,
    format_recurrence_short,
    format_remaining,
    format_when,
    next_occurrence_for_recurrence,
    parse_reminder_input,
)
from store import (  # noqa: E402
    add_reminder,
    clear_history,
    complete_reminder,
    delete_reminder,
    list_active,
    list_history,
    snooze_reminder,
    update_reminder,
)

APP_ID = "dev.sahmet.Hatirlatici"

QUICK_CHIPS: list[tuple[str, str]] = [
    ("+5dk", "5dk"),
    ("+15dk", "15dk"),
    ("+30dk", "30dk"),
    ("+1s", "1s"),
    ("Yarın 09:00", "yarın 09:00"),
]

RECURRENCE_LABELS = [
    "Tek seferlik",
    "Her gün",
    "Hafta içi",
    "Hafta sonu",
    "Her hafta",
]

CUSTOM_CSS = """
.quick-entry {
    min-height: 44px;
    padding: 4px 12px;
    font-size: 1.05em;
    border-radius: 12px;
}

.preview-ok {
    color: var(--accent-color);
    font-size: 0.88em;
    font-weight: 500;
}

.preview-hint {
    opacity: 0.68;
    font-size: 0.85em;
}

.preview-warn {
    color: var(--error-color, #e06c75);
    font-size: 0.86em;
    font-weight: 500;
}

.preview-flash {
    color: var(--accent-color);
    font-size: 0.88em;
    font-weight: 600;
}

.chip-btn {
    min-height: 26px;
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 0.82em;
    font-weight: 500;
}

.custom-picker-card {
    padding: 10px 12px;
    border-radius: 12px;
}

.picker-calendar {
    background: transparent;
    border: none;
    padding: 0;
}

.picker-label {
    opacity: 0.74;
    font-size: 0.83em;
    font-weight: 600;
}

.rec-badge {
    background: color-mix(in srgb, var(--accent-bg-color) 20%, transparent);
    color: var(--accent-color);
    border-radius: 999px;
    padding: 1px 8px;
    font-size: 0.76em;
    font-weight: 600;
}

.edit-banner {
    background: color-mix(in srgb, var(--accent-bg-color) 16%, transparent);
    border-radius: 10px;
    padding: 6px 10px;
}

.row-box {
    padding: 8px 12px;
}

.row-title {
    font-weight: 600;
    font-size: 0.96em;
}

.row-meta {
    opacity: 0.72;
    font-size: 0.84em;
}

.row-meta-soon {
    color: var(--accent-color);
    font-weight: 600;
    font-size: 0.84em;
}

.row-meta-overdue {
    color: var(--error-color, #e06c75);
    font-weight: 600;
    font-size: 0.84em;
}

.row-action-btn {
    min-width: 28px;
    min-height: 28px;
    padding: 2px 6px;
    border-radius: 8px;
}

.snooze-btn {
    font-size: 0.78em;
    font-weight: 600;
    padding: 2px 7px;
}

.empty-state {
    opacity: 0.55;
    padding: 22px 12px;
    font-size: 0.92em;
}

.history-row {
    padding: 6px 12px;
}

.history-title {
    opacity: 0.82;
    font-size: 0.9em;
}

.section-heading {
    opacity: 0.72;
    font-size: 0.82em;
    font-weight: 700;
    letter-spacing: 0.03em;
}
"""


def _format_two_digits(spin: Gtk.SpinButton) -> bool:
    spin.set_text(f"{spin.get_value_as_int():02d}")
    return True


class ReminderWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app, title="Hatırlatıcı")
        self.set_default_size(510, 520)
        self.set_size_request(440, 360)

        self._editing_id: str | None = None
        self._last_parse: ParseResult | None = None
        self._flash_timer_id: int | None = None
        self._refresh_timer_id: int | None = None
        self._syncing_picker: bool = False

        self._build_ui()
        self._bind_keys()
        self._reset_picker_defaults()
        self._refresh_lists()
        self._refresh_timer_id = GLib.timeout_add_seconds(15, self._on_periodic_refresh)
        self.connect("close-request", self._on_close_request)

    def _build_ui(self) -> None:
        toolbar_view = Adw.ToolbarView()

        header = Adw.HeaderBar()
        header.add_css_class("flat")
        title_widget = Adw.WindowTitle(title="Hatırlatıcı", subtitle="")
        header.set_title_widget(title_widget)
        toolbar_view.add_top_bar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_start(16)
        root.set_margin_end(16)
        root.set_margin_top(4)
        root.set_margin_bottom(14)

        # Düzenleme bandı (varsayılan gizli)
        self._edit_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._edit_banner.add_css_class("edit-banner")
        self._edit_banner.set_visible(False)

        self._edit_label = Gtk.Label(xalign=0, hexpand=True)
        self._edit_label.set_ellipsize(Pango.EllipsizeMode.END)
        cancel_edit_btn = Gtk.Button(label="İptal")
        cancel_edit_btn.add_css_class("flat")
        cancel_edit_btn.connect("clicked", lambda *_: self._cancel_edit())
        self._edit_banner.append(self._edit_label)
        self._edit_banner.append(cancel_edit_btn)
        root.append(self._edit_banner)

        # Tek satır hızlı giriş kutusu + Kur butonu
        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self._entry = Gtk.Entry()
        self._entry.set_hexpand(True)
        self._entry.set_placeholder_text("15dk çay · 18:30 kargo · her gün 21:00 ilaç")
        self._entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "alarm-symbolic")
        self._entry.add_css_class("quick-entry")
        self._entry.connect("changed", self._on_entry_changed)
        input_row.append(self._entry)

        self._submit_btn = Gtk.Button(label="Kur")
        self._submit_btn.add_css_class("suggested-action")
        self._submit_btn.add_css_class("pill")
        self._submit_btn.set_sensitive(False)
        self._submit_btn.set_tooltip_text("Enter: kur ve kapat · Shift+Enter: açık tut")
        self._submit_btn.connect("clicked", lambda *_: self._submit(keep_open=False))
        input_row.append(self._submit_btn)

        root.append(input_row)

        # Canlı önizleme / ipucu satırı
        self._preview_label = Gtk.Label(xalign=0)
        self._preview_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._preview_label.add_css_class("preview-hint")
        self._preview_label.set_text("Enter: kur ve kapat · Shift+Enter: pencereyi açık tut")
        root.append(self._preview_label)

        # Hızlı zaman çipleri + Özel zaman seçici butonu
        chips_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        for label, token in QUICK_CHIPS:
            chip = Gtk.Button(label=label)
            chip.add_css_class("chip-btn")
            chip.connect("clicked", self._on_chip_clicked, token)
            chips_box.append(chip)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        chips_box.append(spacer)

        self._custom_toggle = Gtk.ToggleButton()
        self._custom_toggle.add_css_class("chip-btn")
        self._custom_toggle.set_tooltip_text("Özel tarih, saat, süre veya tekrar seç")
        custom_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        custom_btn_box.append(Gtk.Image.new_from_icon_name("x-office-calendar-symbolic"))
        custom_btn_box.append(Gtk.Label(label="Özel"))
        self._custom_toggle.set_child(custom_btn_box)
        self._custom_toggle.connect("toggled", self._on_custom_toggled)
        chips_box.append(self._custom_toggle)

        root.append(chips_box)

        # Kaydırılabilir alan: Özel zaman seçici + Aktif liste + Son Tamamlananlar
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        list_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        # Özel Tarih / Saat / Süre Seçici Paneli (varsayılan kapalı)
        self._picker_revealer = Gtk.Revealer()
        self._picker_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._picker_revealer.set_transition_duration(180)
        self._picker_revealer.set_reveal_child(False)
        self._picker_revealer.set_child(self._build_custom_picker())
        list_container.append(self._picker_revealer)

        # Aktif hatırlatıcılar başlığı
        self._active_header = Gtk.Label(xalign=0)
        self._active_header.add_css_class("section-heading")
        self._active_header.set_margin_top(2)
        list_container.append(self._active_header)

        self._active_list = Gtk.ListBox()
        self._active_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._active_list.add_css_class("boxed-list")
        list_container.append(self._active_list)

        self._empty_label = Gtk.Label(label="Aktif hatırlatıcı yok")
        self._empty_label.add_css_class("empty-state")
        list_container.append(self._empty_label)

        # Açılır-kapanır "Son 5 Tamamlanan"
        self._history_expander = Gtk.Expander(label="Son Tamamlananlar")
        self._history_expander.set_expanded(False)
        self._history_expander.set_margin_top(4)

        history_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        history_box.set_margin_top(6)

        self._history_list = Gtk.ListBox()
        self._history_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._history_list.add_css_class("boxed-list")
        history_box.append(self._history_list)

        clear_hist_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        clear_hist_row.set_halign(Gtk.Align.END)
        clear_hist_btn = Gtk.Button(label="Geçmişi temizle")
        clear_hist_btn.add_css_class("flat")
        clear_hist_btn.add_css_class("caption")
        clear_hist_btn.connect("clicked", self._on_clear_history)
        clear_hist_row.append(clear_hist_btn)
        history_box.append(clear_hist_row)

        self._history_expander.set_child(history_box)
        list_container.append(self._history_expander)

        scroller.set_child(list_container)
        root.append(scroller)

        toolbar_view.set_content(root)
        self.set_content(toolbar_view)

    def _build_custom_picker(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("card")
        card.add_css_class("custom-picker-card")

        # Üst mod seçici: Tarih & Saat | Süre
        mode_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mode_group = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        mode_group.add_css_class("linked")

        self._mode_datetime_btn = Gtk.ToggleButton(label="Tarih & Saat")
        self._mode_datetime_btn.set_active(True)
        self._mode_duration_btn = Gtk.ToggleButton(label="Süre")
        self._mode_duration_btn.set_group(self._mode_datetime_btn)

        self._mode_datetime_btn.connect("toggled", self._on_picker_mode_changed)
        self._mode_duration_btn.connect("toggled", self._on_picker_mode_changed)

        mode_group.append(self._mode_datetime_btn)
        mode_group.append(self._mode_duration_btn)
        mode_row.append(mode_group)

        mode_spacer = Gtk.Box(hexpand=True)
        mode_row.append(mode_spacer)

        now_reset_btn = Gtk.Button(label="Şimdi +15dk")
        now_reset_btn.add_css_class("flat")
        now_reset_btn.add_css_class("caption")
        now_reset_btn.connect("clicked", lambda *_: self._reset_picker_defaults(notify=True))
        mode_row.append(now_reset_btn)

        card.append(mode_row)

        self._picker_stack = Gtk.Stack()
        self._picker_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._picker_stack.set_transition_duration(120)
        self._picker_stack.set_vhomogeneous(False)

        # Sayfa 1: Tarih & Saat + Tekrar
        dt_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        self._calendar = Gtk.Calendar()
        self._calendar.add_css_class("picker-calendar")
        self._calendar.set_show_heading(True)
        self._calendar.set_show_day_names(True)
        self._calendar.connect("day-selected", self._on_picker_changed)
        dt_page.append(self._calendar)

        time_rec_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        time_rec_row.set_valign(Gtk.Align.CENTER)

        saat_lbl = Gtk.Label(label="Saat")
        saat_lbl.add_css_class("picker-label")
        time_rec_row.append(saat_lbl)

        self._hour_spin = Gtk.SpinButton.new_with_range(0, 23, 1)
        self._hour_spin.set_wrap(True)
        self._hour_spin.set_numeric(True)
        self._hour_spin.set_width_chars(2)
        self._hour_spin.connect("output", _format_two_digits)
        self._hour_spin.connect("value-changed", self._on_picker_changed)
        time_rec_row.append(self._hour_spin)

        colon_lbl = Gtk.Label(label=":")
        colon_lbl.add_css_class("picker-label")
        time_rec_row.append(colon_lbl)

        self._min_spin = Gtk.SpinButton.new_with_range(0, 59, 1)
        self._min_spin.set_wrap(True)
        self._min_spin.set_numeric(True)
        self._min_spin.set_width_chars(2)
        self._min_spin.connect("output", _format_two_digits)
        self._min_spin.connect("value-changed", self._on_picker_changed)
        time_rec_row.append(self._min_spin)

        self._rec_dropdown = Gtk.DropDown.new_from_strings(RECURRENCE_LABELS)
        self._rec_dropdown.set_hexpand(True)
        self._rec_dropdown.set_tooltip_text("Tekrar sıklığı")
        self._rec_dropdown.connect("notify::selected", self._on_picker_changed)
        time_rec_row.append(self._rec_dropdown)

        dt_page.append(time_rec_row)
        self._picker_stack.add_named(dt_page, "datetime")

        # Sayfa 2: Özel Geri Sayım Süresi (Saat / Dakika / Saniye)
        dur_page = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        dur_page.set_margin_top(4)
        dur_page.set_margin_bottom(4)

        self._dur_hours = self._make_duration_col(dur_page, "Saat", 0, 99, 0)
        self._dur_mins = self._make_duration_col(dur_page, "Dakika", 0, 59, 25)
        self._dur_secs = self._make_duration_col(dur_page, "Saniye", 0, 59, 0)

        self._picker_stack.add_named(dur_page, "duration")
        card.append(self._picker_stack)

        return card

    def _make_duration_col(
        self, parent: Gtk.Box, label: str, low: int, high: int, initial: int
    ) -> Gtk.SpinButton:
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        col.set_hexpand(True)
        lbl = Gtk.Label(label=label, xalign=0)
        lbl.add_css_class("picker-label")
        spin = Gtk.SpinButton.new_with_range(low, high, 1)
        spin.set_numeric(True)
        spin.set_wrap(True)
        spin.set_value(initial)
        spin.connect("value-changed", self._on_picker_changed)
        col.append(lbl)
        col.append(spin)
        parent.append(col)
        return spin

    def _reset_picker_defaults(self, notify: bool = False) -> None:
        self._syncing_picker = True
        try:
            target = datetime.now() + timedelta(minutes=15)
            self._set_calendar_date(target)
            self._hour_spin.set_value(target.hour)
            self._min_spin.set_value(target.minute)
            self._rec_dropdown.set_selected(0)
            self._dur_hours.set_value(0)
            self._dur_mins.set_value(25)
            self._dur_secs.set_value(0)
        finally:
            self._syncing_picker = False
        if notify:
            self._update_preview()

    def _set_calendar_date(self, dt: datetime) -> None:
        gdt = GLib.DateTime.new_local(dt.year, dt.month, dt.day, 0, 0, 0)
        if gdt is None:
            return
        if hasattr(self._calendar, "set_date"):
            self._calendar.set_date(gdt)
        else:
            self._calendar.select_day(gdt)

    def _on_custom_toggled(self, btn: Gtk.ToggleButton) -> None:
        active = btn.get_active()
        if active and self._editing_id is None:
            # Açıldığında varsayılan tarih/saati güncel zamana (+15dk) tazele
            self._reset_picker_defaults(notify=False)
        self._picker_revealer.set_reveal_child(active)
        self._update_preview()

    def _on_picker_mode_changed(self, _btn: Gtk.ToggleButton) -> None:
        if self._mode_duration_btn.get_active():
            self._picker_stack.set_visible_child_name("duration")
        else:
            self._picker_stack.set_visible_child_name("datetime")
        self._update_preview()

    def _on_picker_changed(self, *_args: Any) -> None:
        if self._syncing_picker:
            return
        self._update_preview()

    def _bind_keys(self) -> None:
        win_key = Gtk.EventControllerKey()
        win_key.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        win_key.connect("key-pressed", self._on_window_key_pressed)
        self.add_controller(win_key)

    def _on_window_key_pressed(
        self,
        _controller: Gtk.EventControllerKey,
        keyval: int,
        _keycode: int,
        state: Gdk.ModifierType,
    ) -> bool:
        if keyval == Gdk.KEY_Escape:
            if self._editing_id is not None:
                self._cancel_edit()
            elif self._custom_toggle.get_active():
                self._custom_toggle.set_active(False)
                self.focus_entry()
            else:
                self.close()
            return True

        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self._entry.has_focus():
            keep_open = bool(state & Gdk.ModifierType.SHIFT_MASK)
            self._submit(keep_open=keep_open)
            return True

        return False

    def focus_entry(self) -> None:
        self._entry.grab_focus()
        self._entry.set_position(-1)

    def _on_close_request(self, *_args: Any) -> bool:
        if self._refresh_timer_id is not None:
            GLib.source_remove(self._refresh_timer_id)
            self._refresh_timer_id = None
        if self._flash_timer_id is not None:
            GLib.source_remove(self._flash_timer_id)
            self._flash_timer_id = None
        return False

    def _on_periodic_refresh(self) -> bool:
        if self.get_visible():
            self._refresh_lists()
            self._update_preview()
        return True

    def _on_entry_changed(self, _entry: Gtk.Entry) -> None:
        if self._flash_timer_id is not None:
            GLib.source_remove(self._flash_timer_id)
            self._flash_timer_id = None
        self._update_preview()

    def _resolve_custom_picker(self) -> tuple[ParseResult | None, str]:
        """Özel seçici açıkken hedef tarih/saat ve başlığı birleştirir."""
        for spin in (
            self._hour_spin,
            self._min_spin,
            self._dur_hours,
            self._dur_mins,
            self._dur_secs,
        ):
            spin.update()

        raw = self._entry.get_text().strip()
        if raw:
            parsed_text = parse_reminder_input(raw)
            title = (
                parsed_text.title
                if (parsed_text is not None and parsed_text.title != "Hatırlatıcı")
                else raw
            )
        else:
            title = "Hatırlatıcı"

        now = datetime.now()

        if self._mode_duration_btn.get_active():
            h = self._dur_hours.get_value_as_int()
            m = self._dur_mins.get_value_as_int()
            s = self._dur_secs.get_value_as_int()
            total_secs = h * 3600 + m * 60 + s
            if total_secs <= 0:
                return None, "En az 1 saniye veya dakika seç"
            due = now + timedelta(seconds=total_secs)
            return (
                ParseResult(
                    title=title,
                    due_at=due,
                    recurrence=None,
                    is_relative=True,
                    relative_seconds=total_secs,
                ),
                "",
            )

        # Tarih & Saat modu
        gdt = self._calendar.get_date()
        year = gdt.get_year()
        month = gdt.get_month()
        day = gdt.get_day_of_month()
        hour = self._hour_spin.get_value_as_int()
        minute = self._min_spin.get_value_as_int()

        rec_idx = self._rec_dropdown.get_selected()
        if rec_idx == 0:
            due = datetime(year, month, day, hour, minute, 0)
            if due <= now:
                return None, "Seçilen tarih/saat geçmişte — ileri bir zaman seç"
            return ParseResult(title=title, due_at=due, recurrence=None), ""

        if rec_idx == 1:
            rec: dict[str, Any] = {"type": "daily", "hour": hour, "minute": minute}
        elif rec_idx == 2:
            rec = {"type": "weekdays", "hour": hour, "minute": minute}
        elif rec_idx == 3:
            rec = {"type": "weekends", "hour": hour, "minute": minute}
        else:
            wd = datetime(year, month, day).weekday()
            rec = {"type": "weekly", "weekday": wd, "hour": hour, "minute": minute}

        due = next_occurrence_for_recurrence(rec, hour, minute, now)
        return ParseResult(title=title, due_at=due, recurrence=rec), ""

    def _resolve_input(self) -> tuple[ParseResult | None, str]:
        if self._custom_toggle.get_active():
            return self._resolve_custom_picker()

        raw = self._entry.get_text().strip()
        if not raw:
            return None, ""
        parsed = parse_reminder_input(raw)
        if parsed is None:
            return (
                None,
                "Zaman ekle (15dk, 18:30, yarın 09:00) veya sağdaki Özel butonundan seç",
            )
        return parsed, ""

    def _update_preview(self) -> None:
        self._preview_label.remove_css_class("preview-ok")
        self._preview_label.remove_css_class("preview-hint")
        self._preview_label.remove_css_class("preview-warn")
        self._preview_label.remove_css_class("preview-flash")

        parsed, err = self._resolve_input()
        self._last_parse = parsed

        if parsed is None:
            self._submit_btn.set_sensitive(False)
            if err:
                is_warn = self._custom_toggle.get_active()
                self._preview_label.add_css_class("preview-warn" if is_warn else "preview-hint")
                self._preview_label.set_text(err)
            else:
                self._preview_label.add_css_class("preview-hint")
                self._preview_label.set_text(
                    "Enter: kur ve kapat · Shift+Enter: pencereyi açık tut"
                )
            return

        self._submit_btn.set_sensitive(True)
        self._preview_label.add_css_class("preview-ok")

        when_str = format_when(parsed.due_at)
        rem_str = format_remaining(parsed.due_at.timestamp())
        if parsed.recurrence:
            rec_str = format_recurrence(parsed.recurrence)
            self._preview_label.set_text(
                f"󰑖 {rec_str} · sonraki: {when_str}  —  {parsed.title}"
            )
        else:
            self._preview_label.set_text(f"󰃭 {when_str} ({rem_str})  —  {parsed.title}")

    def _on_chip_clicked(self, _btn: Gtk.Button, token: str) -> None:
        # Hızlı çipe basıldığında özel seçici açıksa kapatıp akışı hızlı tut
        if self._custom_toggle.get_active():
            self._custom_toggle.set_active(False)

        raw = self._entry.get_text().strip()
        if not raw:
            self._entry.set_text(f"{token} ")
        else:
            parsed = parse_reminder_input(raw)
            if parsed is not None and parsed.title and parsed.title != "Hatırlatıcı":
                self._entry.set_text(f"{token} {parsed.title}")
            elif parsed is not None:
                self._entry.set_text(f"{token} ")
            else:
                self._entry.set_text(f"{token} {raw}")
        self.focus_entry()

    def _show_flash(self, message: str) -> None:
        if self._flash_timer_id is not None:
            GLib.source_remove(self._flash_timer_id)
        self._preview_label.remove_css_class("preview-ok")
        self._preview_label.remove_css_class("preview-hint")
        self._preview_label.remove_css_class("preview-warn")
        self._preview_label.add_css_class("preview-flash")
        self._preview_label.set_text(message)
        self._flash_timer_id = GLib.timeout_add_seconds(3, self._clear_flash)

    def _clear_flash(self) -> bool:
        self._flash_timer_id = None
        self._update_preview()
        return False

    def _build_canonical_raw(self, parsed: ParseResult, raw_entry: str) -> str:
        if not self._custom_toggle.get_active() and raw_entry:
            return raw_entry
        if parsed.recurrence:
            return f"{format_recurrence(parsed.recurrence).lower()} {parsed.title}"
        if parsed.is_relative and parsed.relative_seconds:
            secs = parsed.relative_seconds
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            parts = []
            if h:
                parts.append(f"{h}s")
            if m:
                parts.append(f"{m}dk")
            if s:
                parts.append(f"{s}sn")
            return f"{''.join(parts)} {parsed.title}"
        return f"{parsed.due_at.strftime('%d.%m.%Y %H:%M')} {parsed.title}"

    def _submit(self, keep_open: bool = False) -> None:
        parsed, _ = self._resolve_input()
        if parsed is None:
            return

        raw = self._build_canonical_raw(parsed, self._entry.get_text().strip())

        if self._editing_id is not None:
            update_reminder(
                self._editing_id,
                title=parsed.title,
                due_at=parsed.due_at,
                recurrence=parsed.recurrence,
                raw_input=raw,
            )
            self._cancel_edit(clear_entry=True)
            self._refresh_lists()
            self._show_flash(f"✓ Güncellendi: {parsed.title}")
            self.focus_entry()
            return

        add_reminder(
            title=parsed.title,
            due_at=parsed.due_at,
            recurrence=parsed.recurrence,
            raw_input=raw,
        )

        if keep_open:
            self._entry.set_text("")
            if self._custom_toggle.get_active():
                self._custom_toggle.set_active(False)
            self._refresh_lists()
            self._show_flash(f"✓ Kuruldu: {parsed.title} ({format_when(parsed.due_at)})")
            self.focus_entry()
        else:
            self.close()

    def _start_edit(self, item: dict[str, Any]) -> None:
        self._editing_id = str(item.get("id"))
        title = str(item.get("title") or "Hatırlatıcı")
        self._edit_label.set_text(f"Düzenleniyor: {title}")
        self._edit_banner.set_visible(True)
        self._submit_btn.set_label("Kaydet")

        # Özel seçiciyi de mevcut hatırlatıcının tarih/saat/tekrarıyla doldur
        due_dt = datetime.fromtimestamp(float(item.get("due_ts", time.time())))
        rec = item.get("recurrence")
        self._syncing_picker = True
        try:
            self._mode_datetime_btn.set_active(True)
            self._picker_stack.set_visible_child_name("datetime")
            self._set_calendar_date(due_dt)
            self._hour_spin.set_value(due_dt.hour)
            self._min_spin.set_value(due_dt.minute)
            if not rec:
                self._rec_dropdown.set_selected(0)
            elif rec.get("type") == "daily":
                self._rec_dropdown.set_selected(1)
            elif rec.get("type") == "weekdays":
                self._rec_dropdown.set_selected(2)
            elif rec.get("type") == "weekends":
                self._rec_dropdown.set_selected(3)
            else:
                self._rec_dropdown.set_selected(4)
        finally:
            self._syncing_picker = False

        if self._custom_toggle.get_active():
            self._entry.set_text(title)
        elif rec:
            rec_str = format_recurrence(rec).lower()
            self._entry.set_text(f"{rec_str} {title}")
        else:
            now = datetime.now()
            if due_dt.date() == now.date():
                self._entry.set_text(f"{due_dt.strftime('%H:%M')} {title}")
            else:
                self._entry.set_text(f"{due_dt.strftime('%d.%m.%Y %H:%M')} {title}")

        self._update_preview()
        self.focus_entry()

    def _cancel_edit(self, clear_entry: bool = True) -> None:
        self._editing_id = None
        self._edit_banner.set_visible(False)
        self._submit_btn.set_label("Kur")
        if self._custom_toggle.get_active():
            self._custom_toggle.set_active(False)
        if clear_entry:
            self._entry.set_text("")
        self._update_preview()
        self.focus_entry()

    def _on_snooze(self, _btn: Gtk.Button, reminder_id: str) -> None:
        snooze_reminder(reminder_id, 10)
        self._refresh_lists()
        self._show_flash("✓ +10dk ertelendi")

    def _on_complete(self, _btn: Gtk.Button, reminder_id: str) -> None:
        if self._editing_id == reminder_id:
            self._cancel_edit()
        complete_reminder(reminder_id)
        self._refresh_lists()

    def _on_delete(self, _btn: Gtk.Button, reminder_id: str) -> None:
        if self._editing_id == reminder_id:
            self._cancel_edit()
        delete_reminder(reminder_id)
        self._refresh_lists()

    def _on_recreate_from_history(self, _btn: Gtk.Button, entry: dict[str, Any]) -> None:
        if self._custom_toggle.get_active():
            self._custom_toggle.set_active(False)
        raw_input = str(entry.get("raw_input") or "").strip()
        title = str(entry.get("title") or "Hatırlatıcı").strip()
        if raw_input and parse_reminder_input(raw_input) is not None:
            self._entry.set_text(raw_input)
        else:
            self._entry.set_text(f"15dk {title}")
        self.focus_entry()

    def _on_clear_history(self, _btn: Gtk.Button) -> None:
        clear_history()
        self._refresh_lists()

    def _clear_listbox(self, lb: Gtk.ListBox) -> None:
        while True:
            child = lb.get_first_child()
            if child is None:
                break
            lb.remove(child)

    def _refresh_lists(self) -> None:
        now_ts = time.time()
        now_dt = datetime.fromtimestamp(now_ts)

        active = list_active()
        self._clear_listbox(self._active_list)

        if active:
            self._active_header.set_text(f"AKTİF ({len(active)})")
            self._active_header.set_visible(True)
            self._active_list.set_visible(True)
            self._empty_label.set_visible(False)
            for item in active:
                self._active_list.append(self._build_active_row(item, now_ts, now_dt))
        else:
            self._active_header.set_visible(False)
            self._active_list.set_visible(False)
            self._empty_label.set_visible(True)

        history = list_history()
        self._clear_listbox(self._history_list)
        if history:
            self._history_expander.set_label(f"Son Tamamlananlar ({len(history)})")
            self._history_expander.set_visible(True)
            for entry in history:
                self._history_list.append(self._build_history_row(entry, now_dt))
        else:
            self._history_expander.set_visible(False)

    def _build_active_row(
        self, item: dict[str, Any], now_ts: float, now_dt: datetime
    ) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.add_css_class("row-box")

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)

        top_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title_lbl = Gtk.Label(label=str(item.get("title") or "Hatırlatıcı"), xalign=0)
        title_lbl.add_css_class("row-title")
        title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        title_lbl.set_hexpand(True)
        top_line.append(title_lbl)

        rec_short = format_recurrence_short(item.get("recurrence"))
        if rec_short:
            badge = Gtk.Label(label=rec_short)
            badge.add_css_class("rec-badge")
            top_line.append(badge)

        info.append(top_line)

        due_ts = float(item.get("due_ts", now_ts))
        due_dt = datetime.fromtimestamp(due_ts)
        rem_str = format_remaining(due_ts, now_ts=now_ts)
        when_str = format_when(due_dt, now=now_dt)

        meta_lbl = Gtk.Label(label=f"{rem_str} · {when_str}", xalign=0)
        diff = due_ts - now_ts
        if diff <= 0:
            meta_lbl.add_css_class("row-meta-overdue")
        elif diff <= 300:
            meta_lbl.add_css_class("row-meta-soon")
        else:
            meta_lbl.add_css_class("row-meta")
        info.append(meta_lbl)

        box.append(info)

        # Aksiyon butonları
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        actions.set_valign(Gtk.Align.CENTER)

        rid = str(item.get("id"))

        snooze_btn = Gtk.Button(label="+10d")
        snooze_btn.add_css_class("flat")
        snooze_btn.add_css_class("row-action-btn")
        snooze_btn.add_css_class("snooze-btn")
        snooze_btn.set_tooltip_text("10 dakika ertele")
        snooze_btn.connect("clicked", self._on_snooze, rid)
        actions.append(snooze_btn)

        edit_btn = Gtk.Button(icon_name="document-edit-symbolic")
        edit_btn.add_css_class("flat")
        edit_btn.add_css_class("row-action-btn")
        edit_btn.set_tooltip_text("Düzenle")
        edit_btn.connect("clicked", lambda *_, it=item: self._start_edit(it))
        actions.append(edit_btn)

        done_btn = Gtk.Button(icon_name="object-select-symbolic")
        done_btn.add_css_class("flat")
        done_btn.add_css_class("row-action-btn")
        done_btn.set_tooltip_text("Tamamlandı olarak işaretle")
        done_btn.connect("clicked", self._on_complete, rid)
        actions.append(done_btn)

        del_btn = Gtk.Button(icon_name="user-trash-symbolic")
        del_btn.add_css_class("flat")
        del_btn.add_css_class("row-action-btn")
        del_btn.set_tooltip_text("Sil")
        del_btn.connect("clicked", self._on_delete, rid)
        actions.append(del_btn)

        box.append(actions)
        row.set_child(box)
        return row

    def _build_history_row(self, entry: dict[str, Any], now_dt: datetime) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.add_css_class("history-row")

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_hexpand(True)

        title_lbl = Gtk.Label(label=str(entry.get("title") or "Hatırlatıcı"), xalign=0)
        title_lbl.add_css_class("history-title")
        title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(title_lbl)

        comp_ts = float(entry.get("completed_ts", 0))
        if comp_ts:
            when_str = format_when(datetime.fromtimestamp(comp_ts), now=now_dt)
            meta_lbl = Gtk.Label(label=when_str, xalign=0)
            meta_lbl.add_css_class("row-meta")
            info.append(meta_lbl)

        box.append(info)

        redo_btn = Gtk.Button(icon_name="view-refresh-symbolic")
        redo_btn.add_css_class("flat")
        redo_btn.add_css_class("row-action-btn")
        redo_btn.set_tooltip_text("Tekrar kur")
        redo_btn.set_valign(Gtk.Align.CENTER)
        redo_btn.connect("clicked", self._on_recreate_from_history, entry)
        box.append(redo_btn)

        row.set_child(box)
        return row


class ReminderApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self._win: ReminderWindow | None = None
        self._css_loaded = False

    def _ensure_css(self) -> None:
        if self._css_loaded:
            return
        provider = Gtk.CssProvider()
        provider.load_from_string(CUSTOM_CSS)
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self._css_loaded = True

    def _open_window(self) -> None:
        self._ensure_css()
        if self._win is None:
            self._win = ReminderWindow(self)
            self._win.connect("destroy", self._on_win_destroy)
        self._win._refresh_lists()
        self._win.present()
        self._win.focus_entry()

    def _on_win_destroy(self, *_args: Any) -> None:
        self._win = None

    def do_activate(self) -> None:
        self._open_window()

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        args = command_line.get_arguments()[1:]
        mode = args[0] if args else "toggle"

        if mode == "toggle" and self._win is not None and self._win.get_visible():
            self._win.close()
            return 0

        self._open_window()
        return 0


def run_ui(mode: str = "toggle") -> int:
    app = ReminderApp()
    return app.run(["hatirlatici", mode])
