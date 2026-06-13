from __future__ import annotations

import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import Gdk, Gio, GLib, Gtk

from . import APP_ID, APP_NAME, ICON_NAME, VERSION
from .icons import icon_theme_paths, preferred_icon_file
from .inhibitor import InhibitorError, SleepInhibitor
from .indicator import TrayIndicator
from .timers import TIMER_OPTIONS, format_remaining, timer_label


class EspressoWindow(Gtk.ApplicationWindow):
    def __init__(self, app: "EspressoApplication") -> None:
        super().__init__(application=app, title=APP_NAME)
        self.app = app
        self._updating = False

        self.set_default_size(430, 430)
        self.set_icon_name(ICON_NAME)
        self.connect("delete-event", self._on_delete_event)

        header = Gtk.HeaderBar(title=APP_NAME, subtitle="Keep awake, control locking")
        header.set_show_close_button(True)
        self.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        root.set_border_width(24)
        self.add(root)

        title = Gtk.Label(label="Espresso")
        title.get_style_context().add_class("espresso-title")
        title.set_halign(Gtk.Align.START)
        root.pack_start(title, False, False, 0)

        description = Gtk.Label(
            label="Prevents automatic suspend. You can choose whether idle screen blanking and lock stay allowed."
        )
        description.set_line_wrap(True)
        description.set_xalign(0)
        root.pack_start(description, False, False, 0)

        self.status_label = Gtk.Label(label="Inactive")
        self.status_label.get_style_context().add_class("espresso-status")
        self.status_label.set_xalign(0)
        root.pack_start(self.status_label, False, False, 0)

        switch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        switch_row.set_halign(Gtk.Align.FILL)
        root.pack_start(switch_row, False, False, 0)

        switch_label = Gtk.Label(label="Keep this PC awake")
        switch_label.set_xalign(0)
        switch_row.pack_start(switch_label, True, True, 0)

        self.awake_switch = Gtk.Switch()
        self.awake_switch.connect("notify::active", self._on_switch_changed)
        switch_row.pack_end(self.awake_switch, False, False, 0)

        lock_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lock_row.set_halign(Gtk.Align.FILL)
        root.pack_start(lock_row, False, False, 0)

        lock_label = Gtk.Label(label="Allow screen blanking and lock")
        lock_label.set_xalign(0)
        lock_row.pack_start(lock_label, True, True, 0)

        self.lock_switch = Gtk.Switch()
        self.lock_switch.set_active(True)
        self.lock_switch.connect("notify::active", self._on_lock_switch_changed)
        lock_row.pack_end(self.lock_switch, False, False, 0)

        timer_label_widget = Gtk.Label(label="Timer")
        timer_label_widget.set_xalign(0)
        root.pack_start(timer_label_widget, False, False, 0)

        self.timer_combo = Gtk.ComboBoxText()
        for option_id, label, _minutes in TIMER_OPTIONS:
            self.timer_combo.append(option_id, label)
        self.timer_combo.set_active_id("indefinite")
        self.timer_combo.connect("changed", self._on_timer_changed)
        root.pack_start(self.timer_combo, False, False, 0)

        self.custom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        custom_label = Gtk.Label(label="Custom minutes")
        custom_label.set_xalign(0)
        self.custom_row.pack_start(custom_label, True, True, 0)
        self.custom_spin = Gtk.SpinButton.new_with_range(1, 1440, 1)
        self.custom_spin.set_value(45)
        self.custom_spin.connect("value-changed", self._on_custom_minutes_changed)
        self.custom_row.pack_end(self.custom_spin, False, False, 0)
        root.pack_start(self.custom_row, False, False, 0)

        self.countdown_label = Gtk.Label(label="No timer running")
        self.countdown_label.get_style_context().add_class("espresso-countdown")
        self.countdown_label.set_xalign(0)
        root.pack_start(self.countdown_label, False, False, 0)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        root.pack_end(button_row, False, False, 0)

        self.stop_button = Gtk.Button(label="Stop")
        self.stop_button.connect("clicked", self._on_stop_clicked)
        button_row.pack_start(self.stop_button, True, True, 0)

        background_button = Gtk.Button(label="Hide")
        background_button.connect("clicked", self._on_hide_clicked)
        button_row.pack_start(background_button, True, True, 0)

        quit_button = Gtk.Button(label="Quit")
        quit_button.connect("clicked", self._on_quit_clicked)
        button_row.pack_start(quit_button, True, True, 0)

        self.update_state(False, None, True)
        self.show_all()
        self._update_custom_visibility()

    def selected_minutes(self) -> int | None:
        active_id = self.timer_combo.get_active_id()
        if active_id == "custom":
            return int(self.custom_spin.get_value())

        for option_id, _label, minutes in TIMER_OPTIONS:
            if active_id == option_id:
                return minutes if isinstance(minutes, int) else None

        return None

    def update_state(self, active: bool, remaining_seconds: int | None, allow_lock: bool) -> None:
        self._updating = True
        self.awake_switch.set_active(active)
        self.lock_switch.set_active(allow_lock)
        self._updating = False

        if active:
            if allow_lock:
                self.status_label.set_markup("<b>Keeping this PC awake; screen can lock</b>")
            else:
                self.status_label.set_markup("<b>Keeping this PC awake; screen lock blocked</b>")
            if remaining_seconds is None:
                self.countdown_label.set_text("Timer: Indefinite")
            else:
                self.countdown_label.set_text(f"Time remaining: {format_remaining(remaining_seconds)}")
        else:
            self.status_label.set_text("Inactive")
            self.countdown_label.set_text("No timer running")

        self.stop_button.set_sensitive(active)

    def _update_custom_visibility(self) -> None:
        self.custom_row.set_visible(self.timer_combo.get_active_id() == "custom")

    def _on_switch_changed(self, switch: Gtk.Switch, _param) -> None:
        if self._updating:
            return

        if switch.get_active():
            self.app.start_keep_awake(self.selected_minutes())
        else:
            self.app.stop_keep_awake()

    def _on_lock_switch_changed(self, switch: Gtk.Switch, _param) -> None:
        if self._updating:
            return

        self.app.set_allow_lock(switch.get_active())

    def _on_timer_changed(self, _combo: Gtk.ComboBoxText) -> None:
        self._update_custom_visibility()
        if self.timer_combo.get_active_id() == "custom":
            return
        if self.app.active:
            self.app.start_keep_awake(self.selected_minutes())

    def _on_custom_minutes_changed(self, _spin: Gtk.SpinButton) -> None:
        if self.app.active and self.timer_combo.get_active_id() == "custom":
            self.app.start_keep_awake(self.selected_minutes())

    def _on_stop_clicked(self, _button: Gtk.Button) -> None:
        self.app.stop_keep_awake()

    def _on_hide_clicked(self, _button: Gtk.Button) -> None:
        self.app.hide_window()

    def _on_quit_clicked(self, _button: Gtk.Button) -> None:
        self.app.quit_app()

    def _on_delete_event(self, _window: Gtk.Window, _event) -> bool:
        self.app.hide_window()
        return True


class EspressoApplication(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window: EspressoWindow | None = None
        self.inhibitor = SleepInhibitor()
        self.tray: TrayIndicator | None = None
        self.active = False
        self.allow_lock = True
        self.remaining_seconds: int | None = None
        self._timer_source_id = 0
        self._background_notice_shown = False

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        self._install_icons()
        Gtk.Window.set_default_icon_name(ICON_NAME)
        self.hold()
        self._install_css()
        self._install_actions()
        self.tray = TrayIndicator(self)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, self._on_unix_signal)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self._on_unix_signal)

    def do_activate(self) -> None:
        self.show_window()

    def do_command_line(self, _command_line: Gio.ApplicationCommandLine) -> int:
        self.activate()
        return 0

    def do_shutdown(self) -> None:
        self.stop_keep_awake(notify=False)
        if self.tray is not None:
            self.tray.shutdown()
        Gtk.Application.do_shutdown(self)

    def start_keep_awake(self, minutes: int | None = None) -> None:
        self._clear_timer()

        if self.inhibitor.active:
            self.inhibitor.release()

        try:
            self.inhibitor.acquire(self.allow_lock)
        except InhibitorError as exc:
            self.active = False
            self.remaining_seconds = None
            self._sync_state()
            self._show_error("Could not keep this PC awake", str(exc))
            return

        self.active = True
        self.remaining_seconds = minutes * 60 if minutes is not None else None

        if self.remaining_seconds is not None:
            self._timer_source_id = GLib.timeout_add_seconds(1, self._tick)

        self._sync_state()
        self._notify("Espresso is active", self._active_message(minutes))

    def set_allow_lock(self, allow_lock: bool) -> None:
        if self.allow_lock == allow_lock:
            return

        self.allow_lock = allow_lock
        if self.active:
            self.inhibitor.release()
            try:
                self.inhibitor.acquire(self.allow_lock)
            except InhibitorError as exc:
                self.active = False
                self.remaining_seconds = None
                self._clear_timer()
                self._sync_state()
                self._show_error("Could not update lock mode", str(exc))
                return

            self._notify("Espresso lock mode changed", self._lock_mode_message())

        self._sync_state()

    def stop_keep_awake(self, notify: bool = True, expired: bool = False) -> None:
        was_active = self.active or self.inhibitor.active
        self._clear_timer()
        self.inhibitor.release()
        self.active = False
        self.remaining_seconds = None
        self._sync_state()

        if notify and was_active:
            if expired:
                self._notify("Espresso timer finished", "This PC can sleep normally again.")
            else:
                self._notify("Espresso stopped", "This PC can sleep normally again.")

    def show_window(self) -> None:
        if self.window is None:
            self.window = EspressoWindow(self)
        self.window.present()

    def hide_window(self) -> None:
        if self.window is not None:
            self.window.hide()

        if not self._background_notice_shown:
            self._background_notice_shown = True
            if self.tray is not None and self.tray.enabled:
                self._notify("Espresso is running", "Use the tray indicator to show or quit Espresso.")
            else:
                self._notify("Espresso is running", "Launch Espresso again to show the window.")

    def quit_app(self) -> None:
        self.stop_keep_awake(notify=False)
        if self.tray is not None:
            self.tray.shutdown()
        self.quit()

    def _tick(self) -> bool:
        if not self.active or self.remaining_seconds is None:
            self._timer_source_id = 0
            return GLib.SOURCE_REMOVE

        self.remaining_seconds -= 1
        if self.remaining_seconds <= 0:
            self._timer_source_id = 0
            self.stop_keep_awake(expired=True)
            return GLib.SOURCE_REMOVE

        self._sync_state()
        return GLib.SOURCE_CONTINUE

    def _sync_state(self) -> None:
        if self.window is not None:
            self.window.update_state(self.active, self.remaining_seconds, self.allow_lock)
        if self.tray is not None:
            self.tray.update(self.active, self.remaining_seconds, self.allow_lock)

    def _clear_timer(self) -> None:
        if self._timer_source_id:
            GLib.source_remove(self._timer_source_id)
            self._timer_source_id = 0

    def _notify(self, title: str, body: str) -> None:
        notification = Gio.Notification.new(title)
        notification.set_body(body)
        notification.set_icon(Gio.ThemedIcon.new(ICON_NAME))
        self.send_notification(None, notification)

    def _active_message(self, minutes: int | None) -> str:
        return f"Keeping this PC awake {timer_label(minutes)}. {self._lock_mode_message()}"

    def _lock_mode_message(self) -> str:
        if self.allow_lock:
            return "Screen blanking and lock are allowed."
        return "Idle screen blanking and lock are blocked."

    def _show_error(self, title: str, body: str) -> None:
        self._notify(title, body)
        if self.window is None:
            return

        dialog = Gtk.MessageDialog(
            transient_for=self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(body)
        dialog.run()
        dialog.destroy()

    def _install_actions(self) -> None:
        actions = {
            "show": self._action_show,
            "quit": self._action_quit,
            "toggle": self._action_toggle,
            "stop": self._action_stop,
            "start-indefinite": self._action_start_indefinite,
            "start-15": self._action_start_15,
            "start-30": self._action_start_30,
            "start-60": self._action_start_60,
            "start-120": self._action_start_120,
        }

        for name, callback in actions.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

    def _install_icons(self) -> None:
        icon_theme = Gtk.IconTheme.get_default()
        if icon_theme is not None:
            for path in icon_theme_paths():
                icon_theme.append_search_path(str(path))

        icon_file = preferred_icon_file()
        if icon_file is not None:
            Gtk.Window.set_default_icon_from_file(str(icon_file))

    def _install_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(
            b"""
            .espresso-title {
              font-size: 30px;
              font-weight: 700;
            }
            .espresso-status {
              font-size: 18px;
            }
            .espresso-countdown {
              font-feature-settings: "tnum";
            }
            """
        )
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def _on_unix_signal(self) -> bool:
        self.quit_app()
        return GLib.SOURCE_REMOVE

    def _action_show(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.show_window()

    def _action_quit(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.quit_app()

    def _action_toggle(self, _action: Gio.SimpleAction, _parameter) -> None:
        if self.active:
            self.stop_keep_awake()
        else:
            self.start_keep_awake(None)

    def _action_stop(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.stop_keep_awake()

    def _action_start_indefinite(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.start_keep_awake(None)

    def _action_start_15(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.start_keep_awake(15)

    def _action_start_30(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.start_keep_awake(30)

    def _action_start_60(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.start_keep_awake(60)

    def _action_start_120(self, _action: Gio.SimpleAction, _parameter) -> None:
        self.start_keep_awake(120)


def main() -> int:
    app = EspressoApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
