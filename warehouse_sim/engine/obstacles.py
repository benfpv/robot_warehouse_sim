"""What is in the way of robots: the cells they have to drive around.

That is what is built on the floor, and every package that stands on it.  Finding a route, driving
along it and stepping aside all ask here, so what blocks a robot is decided in one place.  Other
robots are not obstacles: they move, and take turns.
"""

from collections.abc import Iterable

from warehouse_sim.engine.floor import Cell, Floor, Mask
from warehouse_sim.engine.packages import Stock
from warehouse_sim.engine.paths import Place, cells_touched
from warehouse_sim.engine.robots import Robot


class Obstacles:
    def __init__(self, floor: Floor, stock: Stock):
        self._floor, self._stock = floor, stock

    @property
    def cells(self) -> Mask:
        """The cells with something in the way on them, as they are now."""
        return self._floor.fixtures | self._stock.standing()

    def at(self, cell: Cell) -> bool:
        """True if there is something in the way on *cell*, or if it is outside the floor."""
        if cell not in self._floor or self._floor.fixtures[cell[1], cell[0]]:
            return True
        return self._stock.standing_at(cell) is not None

    def block(self, robot: Robot, cell: Cell) -> bool:
        """True if *robot* cannot go to *cell*.  What it is on its way to does not block it, nor
        what is where it can stop: it may have been sent elsewhere on its way there."""
        return self.at(cell) and cell not in (robot.goal, robot.stop)

    def block_way(self, robot: Robot, places: Iterable[Place]) -> bool:
        """True if something is in the way of *robot* along *places*, or too near."""
        return any(self.block(robot, cell) for cell in cells_touched(places))
