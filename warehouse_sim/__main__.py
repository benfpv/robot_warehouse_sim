"""The command line: the dashboard, a run without a window, or a comparison of methods."""

import argparse
import math
import sys
import time
from pathlib import Path

from warehouse_sim import compare
from warehouse_sim.dashboard import window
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
        "compare", parents=[options], help="compare methods on the same packages"
    )
    versus.add_argument(
        "jobs",
        nargs="+",
        metavar="JOB[=METHOD,...]",
        help="what to compare: a job for all its methods, or a job and some of them",
    )
    versus.add_argument("--minutes", type=float, default=10.0, help="simulated minutes (10)")
    versus.add_argument("--seeds", type=int, default=5, help="how many seeds each gets (5)")
    versus.add_argument("--workers", type=int, help="runs at the same time (half the processors)")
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


def _run(settings: Settings, minutes: float) -> None:
    started = time.perf_counter()
    warehouse = Warehouse(settings)
    warehouse.run(minutes * 60)
    took = time.perf_counter() - started
    print(f"seed {warehouse.seed}, {minutes:g} simulated minutes in {took:.1f} s\n")
    print(compare.describe(warehouse.score()))


def _compare(settings: Settings, arguments: argparse.Namespace) -> None:
    if arguments.seeds < 1:
        raise SettingsError("--seeds must be at least 1")
    if arguments.workers is not None and arguments.workers < 1:
        raise SettingsError("--workers must be at least 1")
    variants = compare.compare(
        settings, arguments.jobs, arguments.seeds, arguments.minutes, arguments.workers
    )
    print(
        f"{arguments.seeds} seeds, {arguments.minutes:g} simulated minutes each, "
        f"{settings.arrivals.per_minute:g} packages a minute\n"
    )
    for line in compare.table(variants):
        print(line)


def main() -> int:
    """Do what the command line asks.  Returns the exit code."""
    arguments = _arguments().parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # so that ± also works in a pipe
    try:
        settings = _settings(arguments)
        if arguments.command is None:
            window.show(settings)
            return 0
        if not 0 < arguments.minutes < math.inf:
            raise SettingsError("--minutes must be a number above 0")
        if arguments.command == "run":
            _run(settings, arguments.minutes)
        else:
            _compare(settings, arguments)
    except (SettingsError, CatalogueError, ScreenError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
