# Espresso

Espresso is a small Linux desktop app that keeps your PC awake. By default it allows screen blanking and lock, and it can optionally block idle locking too.

It uses `systemd-logind`'s sleep inhibitor API, so the inhibitor is released automatically when the app exits.

## Features

- Keep the PC awake by blocking automatic sleep/suspend.
- Allow the screen to turn off and the session to lock normally by default.
- Optional toggle to block idle screen blanking and lock.
- Timer presets for 15 minutes, 30 minutes, 1 hour, and 2 hours.
- Custom minute timer.
- Background mode when the window is closed.
- Ubuntu/GNOME tray-style indicator through the StatusNotifierItem protocol.

## System Dependencies

On Ubuntu, install the runtime pieces with:

```bash
sudo apt install uv python3-gi gir1.2-gtk-3.0 gnome-shell-extension-appindicator
```

The Python GTK bindings are provided by Ubuntu packages, so create the `uv` virtual environment with system site packages enabled:

```bash
uv venv --system-site-packages
uv sync
uv run espresso
```

If the tray indicator is unavailable, Espresso still runs and closes to the background. Launching Espresso again shows the existing window.

## Build A Wheel

```bash
uv build
```

## Build A Debian Package

```bash
scripts/build-deb
sudo apt install ./dist/espresso-awake_0.1.0_all.deb
```

The package installs:

- `/usr/bin/espresso`
- `/usr/lib/espresso/espresso`
- `/usr/share/applications/io.github.misbahulard.espresso.desktop`
- `/usr/share/metainfo/io.github.misbahulard.espresso.metainfo.xml`
- `/usr/share/icons/hicolor/scalable/apps/io.github.misbahulard.espresso.svg`

## Development Notes

Espresso inhibits `sleep` when screen blanking and lock are allowed. If `Allow screen blanking and lock` is disabled, Espresso inhibits `sleep:idle` so idle-driven blanking and lock are blocked too.
