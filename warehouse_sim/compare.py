"""Running without a window, and comparing methods and settings over the same seeds."""

import itertools
import math
import os
from collections.abc import Container, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from statistics import fmean, stdev

from warehouse_sim.engine.tally import Score
from warehouse_sim.engine.warehouse import Warehouse, methods
from warehouse_sim.settings import Settings, SettingsError, parsed

_MOST_BY_CHANCE = 0.05  # share of comparisons of equal methods in which one is called clear
_MOST_WORKERS = 61  # Windows cannot wait for more
_METHOD = "methods."  # what the name of a setting that chooses a method begins with

Pick = dict[str, object]  # settings by name, like ``methods.flow``, and what each one is


@dataclass(frozen=True)
class Variant:
    """One combination of what is compared, and its score for each seed."""

    pick: Pick
    scores: list[Score]

    @property
    def name(self) -> str:
        return ", ".join(
            f"{name.removeprefix(_METHOD)} {value}" for name, value in self.pick.items()
        )

    def mean(self, figure: str) -> float:
        return fmean(getattr(score, figure) for score in self.scores)

    def ahead_of(self, other: "Variant") -> tuple[float, float]:
        """How many more packages a minute are on time than with *other*, and the standard error.

        The difference is taken seed by seed, so that a hard seed does not count
        against either of them.
        """
        pairs = zip(self.scores, other.scores, strict=True)
        differences = [
            mine.on_time_per_minute - theirs.on_time_per_minute for mine, theirs in pairs
        ]
        if len(differences) < 2:
            return fmean(differences), math.inf
        return fmean(differences), stdev(differences) / math.sqrt(len(differences))


def combinations(settings: Settings, choices: Iterable[str]) -> list[Pick]:
    """Every combination of *choices*, each written in one of three ways.

    ``assigning`` is a job with all of its methods, ``flow=steady,balanced`` a job with some of
    them, and ``packages.longest_row=2,3`` any other setting with the values to try.
    """
    options: dict[str, list] = {}
    for choice in choices:
        name, _, values = choice.partition("=")
        name = name.removeprefix(_METHOD)
        if "." in name:
            if not values:
                raise SettingsError(f"{name} needs the values to compare, like {name}=1,2")
            options[name] = [parsed(value) for value in values.split(",")]
        else:
            options[_METHOD + name] = _methods_named(settings, name, values)
    return [dict(zip(options, pick, strict=True)) for pick in itertools.product(*options.values())]


def _methods_named(settings: Settings, job: str, names: str) -> list[str]:
    """The methods for *job* in *names*, or all of them without any."""
    known = methods(settings)
    if job not in known or job == "arrivals":
        jobs = ", ".join(name for name in known if name != "arrivals")
        raise SettingsError(f"{job!r} cannot be compared; there is {jobs}")
    chosen = names.split(",") if names else list(known[job])
    for name in chosen:
        if name not in known[job]:
            there = ", ".join(known[job])
            raise SettingsError(f"there is no method {name!r} for {job}; there is {there}")
    return chosen


@dataclass(frozen=True)
class Comparison:
    """What is compared, on which floor and with which arrivals, and for how long."""

    settings: Settings  # the floor and the arrivals, and all that is the same for every pick
    picks: list[Pick]
    seeds: int
    minutes: float

    def runs(self) -> list[Settings]:
        """The settings of every run: all seeds of the first pick, then those of the next."""
        first = 1 if self.settings.seed is None else self.settings.seed
        seeds = range(first, first + self.seeds)
        return [
            self.settings.with_values(pick | {"seed": seed})
            for pick in self.picks
            for seed in seeds
        ]

    def variants(self, scores: list[Score]) -> list[Variant]:
        """*scores*, one for each run, put with what they are for.  The best comes first."""
        found = [
            Variant(pick, scores[i * self.seeds : (i + 1) * self.seeds])
            for i, pick in enumerate(self.picks)
        ]
        return sorted(found, key=lambda v: (-v.mean("on_time_per_minute"), v.mean("lateness")))


def score(settings: Settings, minutes: float) -> Score:
    """Run a warehouse for so many simulated minutes, and say how well it went."""
    warehouse = Warehouse(settings)
    warehouse.run(minutes * 60)
    return warehouse.score()


def play(comparisons: list[Comparison], workers: int | None) -> Iterator[list[Variant]]:
    """Do all *comparisons*, *workers* runs at a time, and give each one when it is complete.

    A value that a setting cannot have is found before the first run.
    """
    runs = [(run, each.minutes) for each in comparisons for run in each.runs()]
    if workers is None:
        workers = max((os.cpu_count() or 2) // 2, 1)  # leaves the computer usable

    def results() -> Iterator[list[Variant]]:
        with ProcessPoolExecutor(min(workers, len(runs), _MOST_WORKERS)) as pool:
            scores = pool.map(score, *zip(*runs, strict=True))
            for each in comparisons:
                yield each.variants(list(itertools.islice(scores, len(each.picks) * each.seeds)))

    return results()


# ── Chance ──────────────────────────────────────────────────────────────


def clear(ahead: float, error: float, seeds: int, variants: int) -> bool:
    """True if a difference is too large to be chance.

    The more variants there are, the more likely it is that the best of them only
    was lucky, so the chance is counted once for every two that could differ.
    """
    pairs = variants * (variants - 1) // 2
    return _by_chance(ahead, error, seeds - 1) * pairs < _MOST_BY_CHANCE


def _by_chance(ahead: float, error: float, freedom: int) -> float:
    """How often equal methods differ by *ahead* or more, for this standard *error*.

    This is Student's t distribution for a whole number of degrees of *freedom*:
    the fewer seeds there are, the less certain the standard error is as well.
    """
    angle = math.atan2(abs(ahead), error * math.sqrt(freedom))
    odd = freedom % 2
    term, total = math.cos(angle) if odd else 1.0, 0.0
    for i in range(1 + odd, freedom, 2):
        total += term
        term *= math.cos(angle) ** 2 * i / (i + 1)
    within = math.sin(angle) * total
    return 1.0 - ((angle + within) * 2.0 / math.pi if odd else within)


# ── In words ────────────────────────────────────────────────────────────


def describe(score: Score) -> str:
    return (
        f"packages due       {score.due}\n"
        f"on time            {_share(score.on_time, score.due)}, "
        f"{score.on_time_per_minute:.1f} a minute\n"
        f"others late by     {score.lateness:.1f} s on average\n"
        f"packages collected {score.collected}, {score.collected_per_minute:.1f} a minute\n"
        f"distance           {score.distance:.1f} cells for each package\n"
        f"turns              {score.turns:.1f} for each package\n"
        f"energy             {score.energy:.1f} % of a battery for each package"
    )


def _share(on_time: float, due: float) -> str:
    """The share on time, which says nothing about a run too short for any deadline to come."""
    return f"{on_time:.1%}" if due else "none due"


def arriving(settings: Settings, varied: Container[str] = ()) -> str:
    """How packages arrive, without the number of them if that is *varied*."""
    if settings.methods.arrivals != "steady":
        return "when there is room"
    if "arrivals.per_minute" in varied:
        return "steadily"
    return f"steadily, {settings.arrivals.per_minute:g} a minute"


COLUMNS = (
    "on time a minute",
    "on time",
    "late by",
    "collected a minute",
    "distance",
    "turns",
    "energy",
    "behind the best",
)


def table(variants: list[Variant]) -> Iterator[tuple[str, ...]]:
    """For each variant its name, and what is in each of the ``COLUMNS``."""
    best = variants[0]
    for variant in variants:
        yield (
            variant.name,
            f"{variant.mean('on_time_per_minute'):.1f}",
            _share(variant.mean("on_time"), variant.mean("due")),
            f"{variant.mean('lateness'):.1f} s",
            f"{variant.mean('collected_per_minute'):.0f}",
            f"{variant.mean('distance'):.1f}",
            f"{variant.mean('turns'):.1f}",
            f"{variant.mean('energy'):.1f}",
            "" if variant is best else _behind(variant, best, len(variants)),
        )


def _behind(variant: Variant, best: Variant, variants: int) -> str:
    """How many fewer packages a minute are on time than with *best*, and whether that may be
    chance."""
    behind, error = best.ahead_of(variant)
    if error == math.inf:
        return f"{behind:.1f}"
    certain = clear(behind, error, len(best.scores), variants)
    return f"{behind:.1f} ± {error:.1f}{'' if certain else ', not clear'}"


def lined_up(variants: list[Variant]) -> Iterator[str]:
    """The table with its columns under each other, line by line."""
    rows = [("", *COLUMNS), *table(variants)]
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    for name, *figures, note in rows:
        middle = (f"{f:>{w}}" for f, w in zip(figures, widths[1:-1], strict=True))
        yield "  ".join((f"{name:{widths[0]}}", *middle, note)).rstrip()
