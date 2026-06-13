from __future__ import annotations

TIMER_OPTIONS = [
    ("indefinite", "Indefinite", None),
    ("15", "15 minutes", 15),
    ("30", "30 minutes", 30),
    ("60", "1 hour", 60),
    ("120", "2 hours", 120),
    ("custom", "Custom minutes", "custom"),
]

TRAY_TIMER_OPTIONS = [
    ("Start Indefinitely", None),
    ("Start 15 Minutes", 15),
    ("Start 30 Minutes", 30),
    ("Start 1 Hour", 60),
    ("Start 2 Hours", 120),
]


def format_remaining(seconds: int | None) -> str:
    if seconds is None:
        return "Indefinite"

    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"

    return f"{minutes:02d}:{seconds:02d}"


def timer_label(minutes: int | None) -> str:
    if minutes is None:
        return "indefinitely"
    if minutes == 1:
        return "1 minute"
    if minutes % 60 == 0:
        hours = minutes // 60
        if hours == 1:
            return "1 hour"
        return f"{hours} hours"
    return f"{minutes} minutes"
