"""The command line: the dashboard, a run without a window, comparisons, and measurements."""

import argparse
import math
import sys
import time
from pathlib import Path

from warehouse_sim import compare, floors, measure
from warehouse_sim.dashboard import speed, window
from warehouse_sim.dashboard.screen import ScreenError
from warehouse_sim.engine.catalogue import CatalogueError
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import Settings, SettingsError, load, parsed


def _choice_of_settings(changes: str) -> argparse.ArgumentParser:
    """The options that can stand before the command and after it; --set adds to *changes*."""
    # An option that is not there leaves no trace, or it would undo one before the command
    options = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    options.add_argument("--settings", type=Path, metavar="FILE", help="use this settings file")
    options.add_argument(
        "--set",
        action="append",
        dest=changes,
        metavar="NAME=VALUE",
        help="change one setting, for example --set robots.count=30",
    )
    options.add_argument("--seed", type=int, help="the same seed gives the same run")
    return options


def _arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m warehouse_sim",
        description="A warehouse run by robots. Without a command, it opens the dashboard.",
        parents=[_choice_of_settings("changes")],
    )
    parser.set_defaults(settings=None, changes=[], later_changes=[], seed=None)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    options = _choice_of_settings("later_changes")

    run = commands.add_parser(
        "run", parents=[options], help="run without a window, and print the score"
    )
    run.add_argument("--minutes", type=float, default=10.0, help="simulated minutes (10)")

    versus = commands.add_parser(
        "compare", parents=[options], help="compare methods or settings over the same seeds"
    )
    versus.add_argument(
        "choices",
        nargs="+",
        metavar="NAME[=VALUE,...]",
        help="what to compare: a job for all its methods, a job and some of them, "
        "or a setting and some values",
    )
    versus.add_argument("--minutes", type=float, default=10.0, help="simulated minutes (10)")
    versus.add_argument("--seeds", type=int, default=5, help="how many seeds each gets (5)")
    versus.add_argument(
        "--floors",
        metavar="NAME,...",
        help=f"compare on these floors, or on all: {', '.join(floors.FLOORS)}; each has its own "
        "number of robots and chargers (the floor of the settings)",
    )

    table = commands.add_parser(
        "measure", parents=[options], help="measure everything in the README's table again"
    )
    for command in (versus, table):
        command.add_argument(
            "--workers", type=int, help="runs at the same time (half the processors)"
        )

    pace = commands.add_parser(
        "speed", parents=[options], help="see how well this computer keeps up with the window"
    )
    pace.add_argument("--seconds", type=float, default=15.0, help="real seconds (15)")
    return parser


def _settings(arguments: argparse.Namespace) -> Settings:
    values: dict[str, object] = {}
    for change in (*arguments.changes, *arguments.later_changes):
        name, equals, value = change.partition("=")
        if not equals:
            raise SettingsError(f"--set needs NAME=VALUE, not {change!r}")
        values[name.strip()] = parsed(value.strip())
    if arguments.seed is not None:
        values["seed"] = arguments.seed
    return load(arguments.settings).with_values(values)  # together, as one may need another


def _check(arguments: argparse.Namespace) -> None:
    """Every number that a command can be given, wherever it is used."""
    for name in ("minutes", "seconds"):
        if not 0 < getattr(arguments, name, 1.0) < math.inf:
            raise SettingsError(f"--{name} must be a number above 0")
    for name in ("seeds", "workers"):
        number = getattr(arguments, name, None)
        if number is not None and number < 1:
            raise SettingsError(f"--{name} must be at least 1")


def _run(settings: Settings, arguments: argparse.Namespace) -> None:
    started = time.perf_counter()
    warehouse = Warehouse(settings)
    warehouse.run(arguments.minutes * 60)
    took = time.perf_counter() - started
    print(f"seed {warehouse.seed}, {arguments.minutes:g} simulated minutes in {took:.1f} s\n")
    print(compare.describe(warehouse.score()))


def _compare(settings: Settings, arguments: argparse.Namespace) -> None:
    places = {"": settings}
    if arguments.floors is not None:
        names = list(floors.FLOORS) if arguments.floors == "all" else arguments.floors.split(",")
        places = {name: floors.on(settings, name) for name in names}
    picks = compare.combinations(settings, arguments.choices)
    comparisons = [
        compare.Comparison(place, picks, arguments.seeds, arguments.minutes)
        for place in places.values()
    ]
    results = compare.play(comparisons, arguments.workers)
    varied = picks[0]
    print(
        f"seeds: {arguments.seeds}, with {arguments.minutes:g} simulated minutes each; "
        f"packages arrive {compare.arriving(settings, varied)}"
    )
    for (name, place), variants in zip(places.items(), results, strict=True):
        print(f"\n{name + ': ' if name else ''}{floors.describe(place, varied)}\n")
        for line in compare.lined_up(variants):
            print(line, flush=True)


def _measure(settings: Settings, arguments: argparse.Namespace) -> None:
    for line in measure.table(settings, arguments.workers):
        print(line, flush=True)


def _speed(settings: Settings, arguments: argparse.Namespace) -> None:
    print(f"{floors.describe(settings)}, for {arguments.seconds:g} s\n", flush=True)
    print(speed.measure(settings, arguments.seconds))


_COMMANDS = {
    None: lambda settings, _: window.show(settings),
    "run": _run,
    "compare": _compare,
    "measure": _measure,
    "speed": _speed,
}


def main() -> int:
    """Do what the command line asks.  Returns the exit code."""
    arguments = _arguments().parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # so that ± also works in a pipe
    try:
        settings = _settings(arguments)
        _check(arguments)
        _COMMANDS[arguments.command](settings, arguments)
    except (SettingsError, CatalogueError, ScreenError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
