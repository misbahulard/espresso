from __future__ import annotations

from pathlib import Path

from . import ICON_NAME


def icon_theme_paths() -> list[Path]:
    paths = [
        Path.cwd() / "data" / "icons",
        Path(__file__).resolve().parents[1] / "data" / "icons",
        Path("/usr/share/icons"),
    ]

    seen: set[Path] = set()
    existing: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved in seen or not resolved.exists():
            continue
        seen.add(resolved)
        existing.append(resolved)

    return existing


def preferred_icon_file() -> Path | None:
    for base_path in icon_theme_paths():
        for relative_path in (
            Path("hicolor/scalable/apps") / f"{ICON_NAME}.svg",
        ):
            icon_path = base_path / relative_path
            if icon_path.exists():
                return icon_path

    return None
