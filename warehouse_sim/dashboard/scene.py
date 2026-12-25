"""What a panel gets to draw from."""

from dataclasses import dataclass

from warehouse_sim.dashboard.frame import Frame
from warehouse_sim.dashboard.history import History
from warehouse_sim.engine.floor import Spot, Zone


@dataclass
class View:
    """What the person watching has chosen.  The simulation does not depend on any of it."""

    redraws: int  # most redraws per second
    show_heat: bool = True
    show_roads: bool = True
    show_plazas: bool = True
    painting: Zone = Zone.IMPORT  # what a drag on the zone map paints
    brush: int = 1  # cells across


@dataclass(frozen=True)
class Scene:
    frame: Frame
    spots: dict[int, Spot]  # where to draw each robot, by its number
    history: History
    view: View
    ticks_per_second: float  # how fast the simulation really runs
