"""The floors that ways of running the warehouse are compared on.

Each is only a set of settings, and complete: whatever else has been changed, a floor
is always as large, and has as many robots and chargers, as it says here.
"""

from collections.abc import Container

from warehouse_sim.settings import Settings, SettingsError

_SUPPLIED = Settings().floor  # the maps that come with it
_PLAIN = {"zone_map": "none", "charger_map": "none", "robot_map": "none"}  # three bands


def _floor(width: int, height: int, robots: int, chargers: int, plain: bool = False) -> dict:
    maps = _PLAIN if plain else {name: str(getattr(_SUPPLIED, name)) for name in _PLAIN}
    return {
        "floor": {"width": width, "height": height, **maps},
        "robots": {"count": robots},
        "chargers": {"count": chargers},
    }


FLOORS: dict[str, dict] = {
    # As the window opens, unless the settings say otherwise
    "supplied": _floor(80, 70, robots=18, chargers=10),
    # Little room, robots everywhere, and import often full
    "small": _floor(40, 36, robots=30, chargers=10, plain=True),
    # The same, but the zones are in many small pieces: the supplied maps on half the size, where
    # there is no place for more chargers
    "scattered": _floor(40, 36, robots=30, chargers=6),
    # Long trips
    "large": _floor(160, 140, robots=40, chargers=20),
    # More robots than the chargers can keep going
    "overloaded": _floor(80, 70, robots=60, chargers=10, plain=True),
}


def on(settings: Settings, name: str) -> Settings:
    """*settings* on the floor called *name*."""
    if name not in FLOORS:
        raise SettingsError(f"there is no floor {name!r}; there is {', '.join(FLOORS)}")
    return settings.changed(FLOORS[name])


def describe(settings: Settings, varied: Container[str] = ()) -> str:
    """The size of a floor, and what drives on it, without the settings that are *varied*."""
    figures = {
        "floor.width": f"{settings.floor.width} cells wide",
        "floor.height": f"{settings.floor.height} cells high",
        "robots.count": f"{settings.robots.count} robots",
        "chargers.count": f"{settings.chargers.count} chargers",
    }
    return ", ".join(text for name, text in figures.items() if name not in varied)
