"""The colours and short names that panels share.  Colours are (blue, green, red), as in OpenCV."""

from dataclasses import dataclass

from warehouse_sim.dashboard.frame import PackageView
from warehouse_sim.dashboard.words import plain
from warehouse_sim.engine.floor import Zone
from warehouse_sim.engine.packages import State
from warehouse_sim.engine.robots import Activity, Group

Colour = tuple[int, int, int]

# ── Text and lines ──────────────────────────────────────────────────────

BRIGHT: Colour = (220, 220, 220)
PLAIN: Colour = (150, 150, 150)
DIM: Colour = (95, 95, 95)
FAINT: Colour = (75, 75, 75)
TITLE: Colour = (145, 145, 145)
CHART_TITLE: Colour = (185, 185, 185)

GOOD: Colour = (80, 190, 80)
FAIR: Colour = (50, 200, 200)
HIGH: Colour = (50, 120, 230)
BAD: Colour = (80, 80, 210)

OUTPUT: Colour = (200, 180, 60)  # packages collected each minute
DELIVERY_TIME: Colour = (50, 160, 220)

FLOOR: Colour = (20, 20, 20)
CHART: Colour = (8, 8, 8)
TRACK: Colour = (25, 25, 25)  # behind a bar
OUTLINE: Colour = (45, 45, 45)

# ── Zones: green is import, blue is storage, red is export ──────────────

ZONE_FLOOR: dict[Zone, Colour] = {  # dark, so that packages and robots stand out
    Zone.IMPORT: (10, 30, 10),
    Zone.STORAGE: (30, 10, 10),
    Zone.EXPORT: (10, 10, 30),
}
ZONE_MAP: dict[Zone, Colour] = {
    Zone.IMPORT: (50, 150, 50),
    Zone.STORAGE: (150, 50, 50),
    Zone.EXPORT: (50, 50, 150),
}
ZONE_TEXT: dict[Zone, Colour] = {
    Zone.NONE: DIM,
    Zone.IMPORT: (90, 200, 90),
    Zone.STORAGE: (220, 150, 100),
    Zone.EXPORT: (100, 110, 225),
}
ZONE_SHORT: dict[Zone, str] = {
    Zone.NONE: "CLR",
    Zone.IMPORT: "IMP",
    Zone.STORAGE: "STO",
    Zone.EXPORT: "EXP",
}

# ── What is on the floor ────────────────────────────────────────────────

ROBOT: Colour = (220, 220, 220)
CHARGER: Colour = (50, 190, 230)
ROAD: Colour = (200, 200, 200)
PLAZA: Colour = (140, 120, 60)

PACKAGE_WAITING: Colour = (160, 140, 110)
PACKAGE_PLANNED: Colour = (60, 210, 60)
PACKAGE_CARRIED: Colour = (220, 180, 50)
PACKAGE_LATE: Colour = (130, 40, 210)
PACKAGE_LATE_PLANNED: Colour = (130, 100, 220)
PACKAGE_READY: Colour = (190, 130, 170)
PACKAGE_LEAVING: Colour = (210, 100, 200)

_LEAVING_SOON = 10.0  # seconds
_PUT_DOWN_FADE = 1.0  # seconds a package in storage still shows that it was just put down


def package_colour(package: PackageView) -> Colour:
    """What a package looks like on the floor, and its number in the list."""
    if package.state is State.CARRIED:
        return PACKAGE_CARRIED
    if package.state is not State.WAITING:
        return PACKAGE_LATE_PLANNED if package.late else PACKAGE_PLANNED
    if package.zone is Zone.EXPORT:
        return PACKAGE_LEAVING if package.time_left < _LEAVING_SOON else PACKAGE_READY
    colour = PACKAGE_LATE if package.late else PACKAGE_WAITING
    if package.zone is Zone.STORAGE and package.standing_for < _PUT_DOWN_FADE:
        share = max(package.standing_for, 0.0) / _PUT_DOWN_FADE
        return mixed(PACKAGE_CARRIED, colour, share)
    return colour


def mixed(first: Colour, second: Colour, share: float) -> Colour:
    """A colour between two others: *share* is how much there is of the second."""
    blue, green, red = (round(a + (b - a) * share) for a, b in zip(first, second, strict=True))
    return blue, green, red


def battery_colour(level: float, slow_level: float) -> Colour:
    if level < slow_level:
        return BAD
    return GOOD if level >= 50.0 else FAIR


def fullness_colour(share: float) -> Colour:
    if share < 0.6:
        return GOOD
    return FAIR if share < 0.85 else BAD


def place_name(zone: Zone, on_road: bool = False) -> str:
    """Where something is, in four letters."""
    if zone is Zone.NONE:
        return "road" if on_road else "open"
    return zone.name[:4].lower()


# ── What robots do ──────────────────────────────────────────────────────

ACTIVITY_SHORT: dict[Activity, str] = {
    Activity.UNLOADING: "DROPOFF",
    Activity.LOADING: "PICKUP",
    Activity.TO_TARGET: ">>DROP",
    Activity.TO_PACKAGE: ">>PICK",
    Activity.TO_CHARGER: ">>CHRG",
    Activity.CHARGING: "CHARGING",
    Activity.UNDOCKING: "UNDOCK",
    Activity.LEAVING: "LEAVING",
    Activity.PARKING: ">>PARK",
    Activity.IDLE: "IDLE",
}
_HANDLING: Colour = (60, 180, 255)
GROUP_COLOUR: dict[Group, Colour] = {
    Group.WORKING: (80, 220, 150),
    Group.TO_CHARGER: (50, 200, 200),
    Group.CHARGING: (200, 200, 50),
    Group.IDLE: (110, 110, 110),
    Group.LEAVING: (130, 130, 170),
}


def activity_colour(activity: Activity, group: Group) -> Colour:
    if activity in (Activity.LOADING, Activity.UNLOADING):
        return _HANDLING
    return GROUP_COLOUR[group]


# ── Buttons ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Look:
    """How a button looks while it is on."""

    back: Colour
    edge: Colour
    text: Colour


OFF = Look((18, 18, 18), (42, 42, 42), (85, 85, 85))
NEUTRAL = Look((28, 28, 28), (55, 55, 55), (180, 180, 180))
GREEN = Look((20, 30, 24), (80, 180, 120), (140, 220, 170))
VIOLET = Look((22, 24, 30), (120, 140, 220), (180, 190, 250))
ORANGE = Look((30, 24, 22), (220, 140, 100), (255, 210, 170))
AMBER = Look((20, 30, 40), (40, 160, 220), (100, 210, 255))
TEAL = Look((22, 30, 25), (80, 180, 180), (170, 230, 230))
GREY = Look((36, 36, 44), (130, 130, 170), (190, 190, 215))
PLAIN_GREEN = Look((0, 0, 0), (0, 0, 0), (140, 200, 140))
PLAIN_BLUE = Look((0, 0, 0), (0, 0, 0), (100, 180, 230))

ZONE_LOOK: dict[Zone, Look] = {
    zone: Look(tuple(c // 5 for c in colour), colour, tuple(min(c * 7 // 5, 255) for c in colour))
    for zone, colour in ZONE_TEXT.items()
}


@dataclass(frozen=True)
class MethodStyle:
    """How a method is shown: a short label, a few words on what it does, and its look."""

    label: str
    hint: str
    look: Look


_METHODS: dict[str, dict[str, MethodStyle]] = {
    "charging": {
        "eco": MethodStyle("ECO", "charges early", GREEN),
        "balanced": MethodStyle("BAL", "in between", VIOLET),
        "performance": MethodStyle("PERF", "charges late", ORANGE),
    },
    "flow": {
        "steady": MethodStyle("STDY", "few packages", GREEN),
        "balanced": MethodStyle("BAL", "in between", VIOLET),
        "throughput": MethodStyle("THRU", "many packages", ORANGE),
    },
    "placing": {
        "random": MethodStyle("RND", "any free cell", GREY),
        "nearest": MethodStyle("NEAR", "nearest cell", AMBER),
        "zone_edge": MethodStyle("EDGE", "edge of the zone", TEAL),
    },
}


def method_style(job: str, name: str) -> MethodStyle:
    """How the method *name* for *job* is shown.  One that was added in the settings also works."""
    known = _METHODS.get(job, {}).get(name)
    return known or MethodStyle(_four_letters(plain(name)), "from the settings", GREY)


def _four_letters(name: str) -> str:
    """The first letters of *name*, or of each of its first two parts: ``night_eco`` is NIEC."""
    first, _, second = name.partition("_")
    return (first[:2] + second[:2] if second else first[:4]).upper()
