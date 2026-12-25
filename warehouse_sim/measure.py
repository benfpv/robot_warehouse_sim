"""Everything the README says was measured, and the table of it that stands there."""

from collections.abc import Iterator
from dataclasses import dataclass

from warehouse_sim import compare, floors
from warehouse_sim.settings import Settings


@dataclass(frozen=True)
class Measurement:
    """One comparison, done on each of some floors."""

    choices: tuple[str, ...]  # as on the command line
    floors: tuple[str, ...]
    seeds: int
    minutes: float
    per_minute: float | None = None  # packages arriving steadily, or None for as in the window

    @property
    def length(self) -> str:
        return f"{self.seeds}, {self.minutes:g}"

    def comparisons(self, settings: Settings) -> list[compare.Comparison]:
        """What to run for it, one for each floor."""
        if self.per_minute is not None:
            steady = {"methods.arrivals": "steady", "arrivals.per_minute": self.per_minute}
            settings = settings.with_values(steady)
        picks = compare.combinations(settings, self.choices)
        return [
            compare.Comparison(floors.on(settings, name), picks, self.seeds, self.minutes)
            for name in self.floors
        ]


_EASY_AND_HARD = ("supplied", "small")

MEASUREMENTS = (
    # Every job, so that each default can be seen beside what else there is
    *(
        Measurement((job,), _EASY_AND_HARD, seeds=8, minutes=2)
        for job in ("charging", "placing", "routes", "zones")
    ),
    *(
        Measurement((job,), tuple(floors.FLOORS), seeds=8, minutes=2)
        for job in ("flow", "assigning", "driving")
    ),
    # Long trips ask for more of it, and short ones for less
    Measurement(("planning.detour_per_second=1,2,4",), ("scattered", "large"), seeds=8, minutes=2),
    Measurement(("driving", "placing=random"), ("small",), seeds=8, minutes=2),
    Measurement(("driving",), ("small",), seeds=8, minutes=2, per_minute=200),
    # Longer, because roads take time to grow
    Measurement(("roads",), ("supplied", "large"), seeds=6, minutes=10),
    Measurement(("roads",), ("supplied",), seeds=6, minutes=10, per_minute=60),
    # The last of these is no limit: that many do not fit
    Measurement(("packages.longest_row=2,3,5,99",), ("small",), seeds=8, minutes=2),
)

HEADINGS = ("compared", "floor", "packages arrive", "seeds, minutes", *compare.COLUMNS)


def table(settings: Settings, workers: int | None) -> Iterator[str]:
    """The README's table, line by line, as each comparison is complete."""
    yield _row([heading.capitalize() for heading in HEADINGS])
    yield "|" + "---|" * len(HEADINGS)
    plan = [
        (name, each, comparison)
        for each in MEASUREMENTS
        for name, comparison in zip(each.floors, each.comparisons(settings), strict=True)
    ]
    results = compare.play([comparison for _, _, comparison in plan], workers)
    for (name, each, comparison), variants in zip(plan, results, strict=True):
        arriving = compare.arriving(comparison.settings)
        for variant, *figures in compare.table(variants):
            yield _row([variant, name, arriving, each.length, *figures])


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"
