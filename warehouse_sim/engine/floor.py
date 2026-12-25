"""The floor: what each cell is for.

Three layers are kept apart: the zones as painted, the roads and plazas, and the
chargers.  What a cell can be used for (its *area*) follows from them, so a cell
under a road is an ordinary part of its zone again as soon as the road is gone.
"""

from collections.abc import Iterable
from enum import IntEnum

import cv2
import numpy as np

Cell = tuple[int, int]  # (x, y), from the top left
Spot = tuple[float, float]  # the same, but anywhere; whole numbers are the middle of a cell
Mask = np.ndarray  # one True or False per cell, indexed [y, x]


class Zone(IntEnum):
    NONE = 0
    IMPORT = 1
    STORAGE = 2
    EXPORT = 3


STORING_ZONES = (Zone.IMPORT, Zone.STORAGE, Zone.EXPORT)


class Surface(IntEnum):
    """What a robot drives on."""

    ZONE = 0  # between the packages of a zone
    OPEN = 1  # neutral floor
    BRANCH = 2  # the three tiers of road
    COLLECTOR = 3
    ARTERIAL = 4


# The ways from a cell to the eight around it, one after the other
WAYS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


class Floor:
    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        self.zones = np.zeros((height, width), dtype=np.uint8)
        self.roads = np.zeros((height, width), dtype=np.uint8)  # tier: 0 none, 1 branch, 2, 3
        self.plazas = np.zeros((height, width), dtype=bool)
        self.chargers = np.zeros((height, width), dtype=bool)
        self.areas = self.zones.copy()  # what each cell can be used for now
        self.surfaces = np.full_like(self.zones, Surface.OPEN)
        self.version = 0  # goes up with every change, so others know when to look again
        self._sizes = dict.fromkeys(STORING_ZONES, 0)

    def __contains__(self, cell: Cell) -> bool:
        return 0 <= cell[0] < self.width and 0 <= cell[1] < self.height

    # ── Asking ──────────────────────────────────────────────────────────

    @property
    def fixtures(self) -> Mask:
        """Cells with something built on them, so that nothing else can be put there: chargers."""
        return self.chargers

    def area(self, cell: Cell) -> Zone:
        """The zone a package at *cell* is in.  Under a road or a fixture that is none."""
        return Zone(self.areas[cell[1], cell[0]])

    def size(self, zone: Zone) -> int:
        """How many cells *zone* has, without those under a road or a fixture."""
        return self._sizes[zone]

    def open_floor(self) -> Mask:
        """Neutral cells with no road, plaza or fixture on them."""
        return (self.areas == Zone.NONE) & (self.roads == 0) & ~self.plazas & ~self.fixtures

    # ── Changing ────────────────────────────────────────────────────────

    def paint(self, cells: Iterable[Cell], zone: Zone) -> None:
        """Make *cells* part of *zone*.  Cells outside the floor are ignored."""
        for cell in cells:
            if cell in self:
                self.zones[cell[1], cell[0]] = zone
        self._changed()

    def replace_zones(self, zones: np.ndarray) -> None:
        """Use a whole new zone map."""
        if zones.shape != self.zones.shape:
            raise ValueError(f"a zone map of {zones.shape} does not fit a {self.zones.shape} floor")
        self.zones = zones.astype(np.uint8)
        self._changed()

    def set_roads(self, roads: np.ndarray, plazas: Mask) -> None:
        self.roads, self.plazas = roads, plazas
        self._changed()

    def set_chargers(self, cells: Iterable[Cell]) -> None:
        self.chargers = mask_of(cells, self.chargers.shape)
        self._changed()

    def _changed(self) -> None:
        covered = (self.roads > 0) | self.plazas | self.fixtures
        self.areas = np.where(covered, Zone.NONE, self.zones).astype(np.uint8)
        off_road = np.where(self.areas == Zone.NONE, Surface.OPEN, Surface.ZONE)
        self.surfaces = np.where(self.roads > 0, self.roads + 1, off_road).astype(np.uint8)
        self._sizes = {z: int(np.count_nonzero(self.areas == z)) for z in STORING_ZONES}
        self.version += 1


# ── Working with masks ──────────────────────────────────────────────────


def mask_of(cells: Iterable[Cell], shape: tuple[int, int]) -> Mask:
    """A mask that is True at *cells*."""
    mask = np.zeros(shape, dtype=bool)
    for x, y in cells:
        mask[y, x] = True
    return mask


def cells_of(mask: Mask) -> list[Cell]:
    """The cells where *mask* is True, row by row."""
    ys, xs = np.nonzero(mask)
    return list(zip(xs.tolist(), ys.tolist(), strict=True))


def nearest(mask: Mask, cell: Cell) -> Cell | None:
    """The True cell closest to *cell* in a straight line, or None if there is none."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    best = int(np.argmin((xs - cell[0]) ** 2 + (ys - cell[1]) ** 2))
    return int(xs[best]), int(ys[best])


def beside(mask: Mask) -> Mask:
    """Cells with a True cell directly above, below, left or right of them."""
    near = np.zeros_like(mask)
    near[1:, :] |= mask[:-1, :]
    near[:-1, :] |= mask[1:, :]
    near[:, 1:] |= mask[:, :-1]
    near[:, :-1] |= mask[:, 1:]
    return near


def line(start: Cell, end: Cell) -> list[Cell]:
    """The cells on a straight line from *start*, left out, to *end*."""
    length = steps(start, end)
    return [
        (
            start[0] + round((end[0] - start[0]) * i / length),
            start[1] + round((end[1] - start[1]) * i / length),
        )
        for i in range(1, length + 1)
    ]


def steps(a: Cell, b: Cell) -> int:
    """How many moves it takes from *a* to *b* on an empty floor, diagonal moves included."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def steps_to(mask: Mask) -> np.ndarray:
    """The same from every cell to the True one nearest to it, or 0 if there is none."""
    if not mask.any():
        return np.zeros(mask.shape, dtype=int)
    return cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_C, 3).astype(int)
