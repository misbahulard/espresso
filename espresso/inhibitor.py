from __future__ import annotations

import os

from gi.repository import Gio, GLib

from . import APP_NAME


class InhibitorError(RuntimeError):
    pass


class SleepInhibitor:
    """Holds a systemd-logind sleep inhibitor while its fd remains open."""

    def __init__(self) -> None:
        self._fd: int | None = None
        self._fd_list: Gio.UnixFDList | None = None

    @property
    def active(self) -> bool:
        return self._fd is not None

    def acquire(self, allow_lock: bool = True) -> None:
        if self.active:
            return

        what = "sleep" if allow_lock else "sleep:idle"
        why = "Keeping this PC awake while allowing screen lock and blanking"
        if not allow_lock:
            why = "Keeping this PC awake and preventing idle screen lock"

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            result, fd_list = bus.call_with_unix_fd_list_sync(
                "org.freedesktop.login1",
                "/org/freedesktop/login1",
                "org.freedesktop.login1.Manager",
                "Inhibit",
                GLib.Variant(
                    "(ssss)",
                    (
                        what,
                        APP_NAME,
                        why,
                        "block",
                    ),
                ),
                GLib.VariantType.new("(h)"),
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                None,
            )
        except GLib.Error as exc:
            raise InhibitorError(str(exc)) from exc

        handle = result.unpack()[0]
        fd = fd_list.get(handle)
        if fd < 0:
            raise InhibitorError("logind did not return a valid inhibitor file descriptor")

        self._fd = fd
        self._fd_list = fd_list

    def release(self) -> None:
        if self._fd is None:
            return

        try:
            os.close(self._fd)
        except OSError:
            pass
        finally:
            self._fd = None
            self._fd_list = None

    def __del__(self) -> None:
        self.release()
