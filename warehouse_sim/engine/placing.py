"""Choosing the cell in a zone where a package is put.

Every method gets the cells that are free, the cells of the zone, the cell the
package comes from and a source of chance, and returns one of the free cells.
"""

from collections.abc import Callable
from random import Random

from warehouse_sim.engine.floor import Cell, Mask, beside, cells_of, nearest

Placing = Callable[[Mask, Mask, Cell, Random], Cell | None]


def _anywhere(free: Mask, zone: Mask, start: Cell, draw: Random) -> Cell | None:
    """Any free cell, which spreads packages out."""
    cells = cells_of(free)
    return draw.choice(cells) if cells else None


def _nearest(free: Mask, zone: Mask, start: Cell, draw: Random) -> Cell | None:
    """The free cell closest to the package."""
    return nearest(free, start)


def _zone_edge(free: Mask, zone: Mask, start: Cell, draw: Random) -> Cell | None:
    """The closest free cell on the edge of the zone, or if there is none, the closest one."""
    return nearest(free & beside(~zone), start) or nearest(free, start)


PLACING: dict[str, Placing] = {
    "random": _anywhere,
    "nearest": _nearest,
    "zone_edge": _zone_edge,
}
