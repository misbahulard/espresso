# AGENTS.md

## Project

Espresso is a small Linux desktop app for keeping a desktop PC awake, with a user toggle for whether idle screen blanking and lock remain allowed.

## Development Commands

- Create the virtual environment with system GI bindings: `uv venv --system-site-packages`
- Sync dependencies: `uv sync`
- Run the app: `uv run espresso`
- Build Python artifacts: `uv build`
- Build a Debian package: `scripts/build-deb`

## Runtime Dependencies

- Python 3.11+
- PyGObject from the OS package manager
- GTK 3 GI bindings
- GNOME AppIndicator/StatusNotifierItem extension for tray hosting
- systemd-logind D-Bus API for sleep inhibitors

## Implementation Notes

- Espresso should inhibit `sleep` by default so screen blanking and lock continue to work.
- If the user disables `Allow screen blanking and lock`, Espresso should inhibit `sleep:idle`.
- The sleep inhibitor is held by an open file descriptor from `org.freedesktop.login1.Manager.Inhibit`.
- Releasing the FD must be the single source of truth for stopping keep-awake mode.
- Tray/background support should avoid deprecated AppIndicator GTK bindings. Prefer direct StatusNotifierItem D-Bus integration.
- Keep changes small and avoid adding compatibility paths unless a concrete runtime need exists.

## Validation

Run these checks after code changes:

- `python3 -m compileall -q espresso`
- `desktop-file-validate data/io.github.misbahulard.espresso.desktop`
- `appstreamcli validate --no-net data/io.github.misbahulard.espresso.metainfo.xml`
- `uv run python -c "import espresso.app; print('imports-ok')"`
- `scripts/build-deb`
