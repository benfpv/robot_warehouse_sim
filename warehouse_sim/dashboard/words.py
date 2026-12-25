"""Numbers and times in few characters."""

import unicodedata
from functools import lru_cache

_UNITS = (  # seconds, one, several
    (31_557_600, "yr", "yrs"),
    (86_400, "d", "d"),
    (3_600, "hr", "hrs"),
    (60, "min", "mins"),
    (1, "s", "s"),
)


def duration(seconds: float) -> str:
    """The two largest units, such as ``2mins 5s``."""
    left, parts = max(int(seconds), 0), []
    for length, one, several in _UNITS:
        count, rest = divmod(left, length)
        if count and len(parts) < 2:
            parts.append(f"{count}{one if count == 1 else several}")
        elif parts:
            break  # 1hr 5s would leave the reader looking for the minutes
        left = rest
    return " ".join(parts) or "0s"


def age(seconds: float) -> str:
    """Shorter still, such as ``2m5s``."""
    whole = max(int(seconds), 0)
    if whole < 60:
        return f"{whole}s"
    if whole < 3_600:
        return f"{whole // 60}m{whole % 60}s"
    if whole < 86_400:
        return f"{whole // 3_600}h{whole % 3_600 // 60}m"
    return f"{whole // 86_400}d{whole % 86_400 // 3_600}h"


def number(value: float) -> str:
    """A count, such as ``950``, ``12.3K`` or ``1.5M``."""
    if value >= 999_950:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value / 1_000:.1f}K"
    return f"{value:.0f}"


@lru_cache(maxsize=1024)  # the same few names come back in every picture
def plain(text: str) -> str:
    """*text* in the letters that the font of the window has: without accents, and else a ``?``."""
    letters = (c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return "".join(c if c.isascii() else "?" for c in letters)


def rate(per_second: float) -> str:
    """A change, such as ``+1.5/s``."""
    size = abs(per_second)
    if size < 0.05:
        return "0/s"
    if size >= 10_000:
        return f"{per_second / 1_000:+.1f}K/s"
    return f"{per_second:+.0f}/s" if size >= 10 else f"{per_second:+.1f}/s"
