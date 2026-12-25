"""Every setting, its default, and how it is read from a settings file.

A settings file only has to hold what differs from the defaults below.  Kinds
of robot, charger and package, and the charging and flow policies, are tables of
numbers: adding one to the file adds a new kind, with no change to the code.
"""

import math
import tomllib
import types
import typing
from dataclasses import dataclass, field, fields, is_dataclass, replace
from pathlib import Path

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
DEFAULT_FILE = PROJECT_FOLDER / "settings.toml"
_RESOURCES = PROJECT_FOLDER / "resources"


class SettingsError(ValueError):
    """A setting that does not exist, or a value it cannot have."""


# ── Kinds: each is only a set of numbers ────────────────────────────────


@dataclass(frozen=True)
class RobotType:
    """What one type of robot can do.  Battery figures are in percent of a full battery."""

    max_speed: float = 20.0  # cells per second
    min_speed: float = 4.0  # slowest it moves, for the last cell before a stop
    acceleration: float = 80.0  # cells per second, gained each second
    braking: float = 80.0  # cells per second, lost each second
    cornering: float = 80.0  # the same, but to the side: it limits the speed in a curve
    loaded_speed: float = 0.92  # share of its speed that is left when carrying
    start_battery: tuple[float, float] = (80.0, 100.0)  # drawn between these for each robot
    charge_rate: tuple[float, float] = (40.0, 60.0)  # % gained per second at a charger
    drain_rate: tuple[float, float] = (4.0, 6.0)  # % used per second of driving empty
    loaded_drain: float = 1.5  # times the drain rate when carrying
    idle_drain: float = 0.1  # times the drain rate when standing still
    handling_time: float = 1.0  # seconds to pick up, put down, dock or undock


@dataclass(frozen=True)
class ChargerType:
    """What one type of charger can do."""

    power: float = 1.0  # times the robot's own charging rate


@dataclass(frozen=True)
class PackageType:
    """How long packages of one type have."""

    deadline: tuple[float, float] = (10.0, 90.0)  # seconds from arrival, drawn between these


@dataclass(frozen=True)
class ChargingPolicy:
    """When robots charge.  Levels are battery percentages, times are in seconds."""

    slow_level: float  # below this a robot drives slower, and takes no new work
    critical_level: float  # at this a robot puts down what it carries
    threshold: float  # charge below this when no charger is in use ...
    threshold_rise: float  # ... and this much sooner when all of them are
    pressure_time: float  # how quickly the measured use of the chargers follows
    threshold_time: float  # how quickly the threshold follows
    saving_time: float  # how quickly power saving follows
    saving: float  # share of power saved when every charger is in use


@dataclass(frozen=True)
class FlowPolicy:
    """How many packages are let in."""

    per_robot: float  # packages in the building, per robot, if so many can be handled
    memory: float  # packages over which delivery times, lateness and work are averaged


# ── The sections of the settings file ───────────────────────────────────


@dataclass(frozen=True)
class Methods:
    """Which way of doing each job is used.

    Where a comparison showed a clear difference in packages on time a minute, the default is the
    one that did best.  The README gives the exceptions, with the reasons, under Methods.
    """

    arrivals: str = "on_demand"
    assigning: str = "weighed"
    charging: str = "balanced"
    driving: str = "curves"
    flow: str = "throughput"
    placing: str = "nearest"
    roads: str = "grow"
    routes: str = "fastest"
    zones: str = "rebalance"


@dataclass(frozen=True)
class Simulation:
    tick_rate: int = 40
    speed: float = 1.0


@dataclass(frozen=True)
class FloorPlan:
    width: int = 80
    height: int = 70
    zone_map: Path = _RESOURCES / "zone_map.png"
    charger_map: Path = _RESOURCES / "charger_map.png"
    robot_map: Path = _RESOURCES / "robot_map.png"


@dataclass(frozen=True)
class Arrivals:
    per_minute: float = 60.0
    most_waiting: int = 200


@dataclass(frozen=True)
class Packages:
    items: Path = _RESOURCES / "list_items.csv"
    addresses: Path = _RESOURCES / "list_addresses.csv"
    mix: dict[str, float] = field(default_factory=lambda: {"standard": 1.0})
    settle_time: float = 2.0
    urgent_time: float = 30.0
    longest_row: int = 3


@dataclass(frozen=True)
class Planning:
    moves_per_robot: float = 3.0
    least_moves: int = 6
    detour_per_second: float = 2.0


@dataclass(frozen=True)
class Robots:
    count: int = 18
    most: int = 60
    mix: dict[str, float] = field(default_factory=lambda: {"standard": 1.0})


@dataclass(frozen=True)
class Chargers:
    count: int = 10
    mix: dict[str, float] = field(default_factory=lambda: {"standard": 1.0})
    full_level: float = 98.0
    top_up_below: float = 70.0
    top_up_pressure: float = 0.3


@dataclass(frozen=True)
class Roads:
    first_interval: float = 60.0
    longest_interval: float = 300.0
    recent_traffic: float = 60.0
    most_of_zone: float = 0.25


@dataclass(frozen=True)
class Zones:
    check_every: float = 0.5
    full_above: float = 0.80
    empty_below: float = 0.40
    smallest: int = 50


@dataclass(frozen=True)
class Dashboard:
    main_view: tuple[int, int] = (320, 280)
    redraws: int = 30


@dataclass(frozen=True)
class Log:
    file: Path = PROJECT_FOLDER / "warehouse.log"
    level: str = "DEBUG"


def _charging_policies() -> dict[str, ChargingPolicy]:
    return {
        "eco": ChargingPolicy(25.0, 10.0, 40.0, 15.0, 1.25, 1.65, 1.0, 0.22),
        "balanced": ChargingPolicy(20.0, 8.0, 35.0, 20.0, 1.0, 1.25, 0.8, 0.16),
        "performance": ChargingPolicy(15.0, 6.0, 32.0, 13.0, 0.8, 1.0, 0.7, 0.12),
    }


def _flow_policies() -> dict[str, FlowPolicy]:
    return {
        "steady": FlowPolicy(per_robot=3.0, memory=33.0),
        "balanced": FlowPolicy(per_robot=4.0, memory=50.0),
        "throughput": FlowPolicy(per_robot=6.0, memory=67.0),
    }


@dataclass(frozen=True)
class Settings:
    seed: int | None = None
    methods: Methods = field(default_factory=Methods)
    simulation: Simulation = field(default_factory=Simulation)
    floor: FloorPlan = field(default_factory=FloorPlan)
    arrivals: Arrivals = field(default_factory=Arrivals)
    packages: Packages = field(default_factory=Packages)
    planning: Planning = field(default_factory=Planning)
    robots: Robots = field(default_factory=Robots)
    chargers: Chargers = field(default_factory=Chargers)
    roads: Roads = field(default_factory=Roads)
    zones: Zones = field(default_factory=Zones)
    dashboard: Dashboard = field(default_factory=Dashboard)
    log: Log = field(default_factory=Log)
    robot_types: dict[str, RobotType] = field(default_factory=lambda: {"standard": RobotType()})
    charger_types: dict[str, ChargerType] = field(
        default_factory=lambda: {"standard": ChargerType()}
    )
    package_types: dict[str, PackageType] = field(
        default_factory=lambda: {"standard": PackageType()}
    )
    charging_policies: dict[str, ChargingPolicy] = field(default_factory=_charging_policies)
    flow_policies: dict[str, FlowPolicy] = field(default_factory=_flow_policies)

    def changed(self, values: dict, folder: Path = Path()) -> "Settings":
        """These settings with *values*, a nested dictionary shaped like the settings file.

        Paths in it start from *folder*, or else from the folder the program is run in.
        """
        return checked(_merged(self, values, "", folder))

    def with_values(self, values: dict[str, object]) -> "Settings":
        """These settings with some changed, by names like ``robots.count``."""
        nested: dict = {}
        for name, value in values.items():
            *groups, last = name.split(".")
            place = nested
            for group in groups:
                place = place.setdefault(group, {})
                if not isinstance(place, dict):
                    raise SettingsError(f"{group} is a group of settings, not a single value")
            place[last] = value
        return self.changed(nested)


# ── Reading ─────────────────────────────────────────────────────────────


def load(path: Path | None = None) -> Settings:
    """Read a settings file.  Without *path*, the project's own, if it is there."""
    if path is None:
        if not DEFAULT_FILE.exists():
            return Settings()
        path = DEFAULT_FILE
    try:
        values = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        raise SettingsError(f"cannot read {path}: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise SettingsError(f"{path} is not a valid settings file: {error}") from error
    return Settings().changed(values, folder=Path(path).resolve().parent)


def parsed(text: str) -> object:
    """The value *text* stands for on the command line: a number, a list, or else plain text."""
    try:
        return tomllib.loads(f"value = {text}")["value"]
    except tomllib.TOMLDecodeError:
        return text


def _merged(current, values: dict, where: str, folder: Path):
    """*current*, a dataclass, with *values* put over it.  Paths in them start from *folder*."""
    if not isinstance(values, dict):
        raise SettingsError(f"{where} is a group of settings, not a single value")
    hints = typing.get_type_hints(type(current))
    names = [f.name for f in fields(current)]
    changes = {}
    for name, value in values.items():
        full = f"{where}.{name}" if where else name
        if name not in names:
            raise SettingsError(f"there is no setting {full}; there is {', '.join(names)}")
        changes[name] = _converted(getattr(current, name), hints[name], value, full, folder)
    return replace(current, **changes)


def _converted(current, hint, value, where: str, folder: Path):
    """*value* as the type *hint* asks for."""
    if is_dataclass(hint):
        return _merged(current, value, where, folder)
    origin, arguments = typing.get_origin(hint), typing.get_args(hint)
    if origin is dict:
        return _converted_table(current, arguments[1], value, where, folder)
    if origin is tuple:
        if not isinstance(value, list) or len(value) != len(arguments):
            raise SettingsError(f"{where} must be a list of {len(arguments)} numbers")
        return tuple(
            _single(kind, part, where) for kind, part in zip(arguments, value, strict=True)
        )
    if origin is types.UnionType:
        hint = next(kind for kind in arguments if kind is not type(None))
    if hint is Path:
        return folder / _single(str, value, where)
    return _single(hint, value, where)


def _single(kind: type, value, where: str):
    """*value* as a number or a text."""
    if kind is float and type(value) is int:
        return float(value)
    if type(value) is not kind:
        wanted = {int: "a whole number", float: "a number", str: "text"}[kind]
        raise SettingsError(f"{where} must be {wanted}, not {value!r}")
    if kind is float and not math.isfinite(value):
        raise SettingsError(f"{where} must be a finite number, not {value}")
    return value


def _converted_table(current: dict, kind, value, where: str, folder: Path) -> dict:
    """A table of named numbers replaces the old one; a table of kinds is added to it."""
    if not isinstance(value, dict):
        raise SettingsError(f"{where} must be a table")
    if not is_dataclass(kind):
        return {name: _single(kind, number, f"{where}.{name}") for name, number in value.items()}
    table = dict(current)
    for name, numbers in value.items():
        # A new kind starts from the first one there is, so it only needs what differs.
        base = table.get(name, next(iter(table.values())))
        table[name] = _merged(base, numbers, f"{where}.{name}", folder)
    return table


# ── Checking ────────────────────────────────────────────────────────────


def checked(settings: Settings) -> Settings:
    """*settings*, or a ``SettingsError`` that says what is wrong with them."""
    s = settings

    def need(good: bool, message: str) -> None:
        if not good:
            raise SettingsError(message)

    need(1 <= s.simulation.tick_rate <= 1000, "simulation.tick_rate must be from 1 to 1000")
    need(s.simulation.speed > 0, "simulation.speed must be above 0")
    need(s.floor.width >= 10 and s.floor.height >= 10, "the floor must be at least 10 by 10 cells")
    need(s.arrivals.per_minute > 0, "arrivals.per_minute must be above 0")
    need(s.arrivals.most_waiting >= 1, "arrivals.most_waiting must be at least 1")
    need(s.packages.settle_time >= 0, "packages.settle_time cannot be below 0")
    need(s.packages.urgent_time >= 0, "packages.urgent_time cannot be below 0")
    need(s.packages.longest_row >= 1, "packages.longest_row must be at least 1")
    need(s.planning.moves_per_robot >= 0, "planning.moves_per_robot cannot be below 0")
    need(s.planning.least_moves >= 1, "planning.least_moves must be at least 1")
    need(s.planning.detour_per_second >= 0, "planning.detour_per_second cannot be below 0")
    need(1 <= s.robots.count <= s.robots.most, "robots.count must be from 1 to robots.most")
    need(s.chargers.count >= 1, "chargers.count must be at least 1")
    need(0 < s.chargers.full_level <= 100, "chargers.full_level must be above 0, up to 100")
    need(
        0 <= s.chargers.top_up_below < s.chargers.full_level,
        "chargers.top_up_below must be from 0 to below chargers.full_level",
    )
    need(0 <= s.chargers.top_up_pressure <= 1, "chargers.top_up_pressure must be from 0 to 1")
    need(
        0 < s.roads.first_interval <= s.roads.longest_interval,
        "roads.first_interval must be above 0, up to roads.longest_interval",
    )
    need(s.roads.recent_traffic > 0, "roads.recent_traffic must be above 0")
    need(0 <= s.roads.most_of_zone <= 1, "roads.most_of_zone must be from 0 to 1")
    need(s.zones.check_every > 0, "zones.check_every must be above 0")
    need(
        0 <= s.zones.empty_below < s.zones.full_above <= 1,
        "zones.empty_below must be from 0 to below zones.full_above, and that up to 1",
    )
    need(s.zones.smallest >= 0, "zones.smallest cannot be below 0")
    width, height = s.dashboard.main_view
    need(width >= 320 and height >= 280, "dashboard.main_view must be at least 320 by 280")
    need(s.dashboard.redraws >= 1, "dashboard.redraws must be at least 1")
    levels = ("DEBUG", "INFO", "WARNING", "ERROR")
    need(s.log.level in levels, f"log.level must be one of {', '.join(levels)}")

    for section, table in (
        ("robots", s.robot_types),
        ("chargers", s.charger_types),
        ("packages", s.package_types),
    ):
        mix = getattr(s, section).mix
        for name, share in mix.items():
            need(name in table, f"{section}.mix names {name!r}; there is {', '.join(table)}")
            need(share >= 0, f"{section}.mix.{name} cannot be below 0")
        need(sum(mix.values()) > 0, f"{section}.mix needs at least one share above 0")

    for name, robot in s.robot_types.items():
        where = f"robot_types.{name}"
        need(
            0 < robot.min_speed <= robot.max_speed,
            f"{where}: min_speed must be above 0, up to max_speed",
        )
        need(
            robot.max_speed <= s.simulation.tick_rate,
            f"{where}: max_speed cannot be more than one cell a tick ({s.simulation.tick_rate})",
        )
        need(robot.acceleration > 0, f"{where}: acceleration must be above 0")
        need(robot.braking > 0, f"{where}: braking must be above 0")
        need(robot.cornering > 0, f"{where}: cornering must be above 0")
        need(0 < robot.loaded_speed <= 1, f"{where}: loaded_speed must be above 0, up to 1")
        for pair in ("start_battery", "charge_rate", "drain_rate"):
            low, high = getattr(robot, pair)
            need(0 <= low <= high, f"{where}: {pair} must be two numbers, the lower one first")
        need(robot.start_battery[1] <= 100, f"{where}: start_battery cannot be above 100")
        need(robot.charge_rate[0] > 0, f"{where}: charge_rate must be above 0")
        for figure in ("loaded_drain", "idle_drain", "handling_time"):
            need(getattr(robot, figure) >= 0, f"{where}: {figure} cannot be below 0")
    for name, charger in s.charger_types.items():
        need(charger.power > 0, f"charger_types.{name}: power must be above 0")
    for name, package in s.package_types.items():
        low, high = package.deadline
        need(0 < low <= high, f"package_types.{name}: deadline must be two times, shorter first")
    for name, policy in s.charging_policies.items():
        where = f"charging_policies.{name}"
        need(
            0 < policy.critical_level < policy.slow_level <= policy.threshold,
            f"{where}: critical_level, slow_level and threshold must rise in that order",
        )
        need(policy.threshold_rise >= 0, f"{where}: threshold_rise cannot be below 0")
        need(
            policy.threshold + policy.threshold_rise < s.chargers.full_level,
            f"{where}: threshold and threshold_rise together must stay below chargers.full_level",
        )
        times = (policy.pressure_time, policy.threshold_time, policy.saving_time)
        need(min(times) > 0, f"{where}: the times must be above 0")
        need(0 <= policy.saving < 1, f"{where}: saving must be from 0 to below 1")
    for name, flow in s.flow_policies.items():
        need(flow.per_robot >= 1, f"flow_policies.{name}: per_robot must be at least 1")
        need(flow.memory >= 1, f"flow_policies.{name}: memory must be at least 1")
    return settings
