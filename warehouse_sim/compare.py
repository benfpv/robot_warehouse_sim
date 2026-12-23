"""Running without a window, and comparing methods on the same packages."""

import itertools
import math
import os
from collections.abc import Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from statistics import fmean, stdev

from warehouse_sim.engine.tally import Score
from warehouse_sim.engine.warehouse import Warehouse, methods
from warehouse_sim.settings import Settings, SettingsError

_MOST_BY_CHANCE = 0.05  # share of comparisons of equal methods in which one is called clear
_MOST_WORKERS = 61  # Windows cannot wait for more


@dataclass(frozen=True)
class Variant:
    """One combination of methods, and its score for each seed."""

    methods: dict[str, str]
    scores: list[Score]

    @property
    def name(self) -> str:
        return ", ".join(f"{job} {method}" for job, method in self.methods.items())

    def mean(self, figure: str) -> float:
        return fmean(getattr(score, figure) for score in self.scores)

    def ahead_of(self, other: "Variant") -> tuple[float, float]:
        """How much larger the share on time is than for *other*, and the standard error of that.

        The difference is taken seed by seed, so that a hard seed does not count
        against either of them.
        """
        pairs = zip(self.scores, other.scores, strict=True)
        differences = [mine.on_time - theirs.on_time for mine, theirs in pairs]
        if len(differences) < 2:
            return fmean(differences), math.inf
        return fmean(differences), stdev(differences) / math.sqrt(len(differences))


def combinations(settings: Settings, choices: Iterable[str]) -> list[dict[str, str]]:
    """Every combination of *choices*, written like ``assigning`` or ``flow=steady,balanced``.

    A job without names stands for all of its methods.
    """
    known = methods(settings)
    options: dict[str, list[str]] = {}
    for choice in choices:
        job, _, names = choice.partition("=")
        if job not in known or job == "arrivals":
            jobs = ", ".join(name for name in known if name != "arrivals")
            raise SettingsError(f"{job!r} cannot be compared; there is {jobs}")
        options[job] = names.split(",") if names else list(known[job])
        for name in options[job]:
            if name not in known[job]:
                there = ", ".join(known[job])
                raise SettingsError(f"there is no method {name!r} for {job}; there is {there}")
    picks = itertools.product(*options.values())
    return [dict(zip(options, pick, strict=True)) for pick in picks]


def score(settings: Settings, minutes: float) -> Score:
    """Run a warehouse for so many simulated minutes, and say how well it went."""
    warehouse = Warehouse(settings)
    warehouse.run(minutes * 60)
    return warehouse.score()


def compare(
    settings: Settings, choices: Iterable[str], seeds: int, minutes: float, workers: int | None
) -> list[Variant]:
    """Score each combination on the same packages, over *seeds* seeds.  The best comes first."""
    settings = settings.changed({"methods": {"arrivals": "steady"}})
    first = 1 if settings.seed is None else settings.seed
    picks = combinations(settings, choices)
    runs = [
        settings.changed({"seed": seed, "methods": pick})
        for pick in picks
        for seed in range(first, first + seeds)
    ]
    if workers is None:
        workers = max((os.cpu_count() or 2) // 2, 1)  # leaves the computer usable
    with ProcessPoolExecutor(min(workers, len(runs), _MOST_WORKERS)) as pool:
        scores = list(pool.map(score, runs, itertools.repeat(minutes)))
    variants = [Variant(pick, scores[i * seeds : (i + 1) * seeds]) for i, pick in enumerate(picks)]
    return sorted(variants, key=lambda v: (-v.mean("on_time"), v.mean("lateness")))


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
        f"on time            {score.on_time:.1%}\n"
        f"others late by     {score.lateness:.1f} s on average\n"
        f"packages collected {score.collected}\n"
        f"distance           {score.distance:.1f} cells for each package\n"
        f"energy             {score.energy:.1f} % of a battery for each package"
    )


def table(variants: list[Variant]) -> Iterator[str]:
    """The comparison, line by line."""
    best = variants[0]
    width = max(len(v.name) for v in variants)
    yield f"{'':{width}}  on time  late by  distance  energy  behind the best"
    for variant in variants:
        behind, error = best.ahead_of(variant)
        if variant is best:
            note = ""
        elif error == math.inf:
            note = f"{behind:.1%}"
        else:
            certain = clear(behind, error, len(best.scores), len(variants))
            note = f"{behind:.1%} ± {error:.1%}{'' if certain else ', not clear'}"
        yield (
            f"{variant.name:{width}}  {variant.mean('on_time'):7.1%}"
            f"  {variant.mean('lateness'):5.1f} s  {variant.mean('distance'):8.1f}"
            f"  {variant.mean('energy'):6.1f}  {note}"
        )
