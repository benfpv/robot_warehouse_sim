"""What robots do when they are where they were going, and where they wait for work."""

from warehouse_sim.engine.clock import Clock
from warehouse_sim.engine.floor import Cell, Floor, Mask, nearest
from warehouse_sim.engine.obstacles import Obstacles
from warehouse_sim.engine.packages import Stock
from warehouse_sim.engine.power import Power
from warehouse_sim.engine.robots import Activity, Fleet, Robot


class Handling:
    """Picking up, putting down, docking and leaving."""

    def __init__(self, stock: Stock, fleet: Fleet, power: Power, clock: Clock):
        self._stock, self._fleet, self._power, self._clock = stock, fleet, power, clock

    def update(self) -> None:
        for robot in self._fleet:
            if robot.pause > 0:
                continue
            if robot.handling is not None:
                self._finish(robot)
            elif robot.docked:
                if self._power.is_full(robot):
                    robot.halt(self._ticks(robot), Activity.UNDOCKING)
            elif robot.arrived:
                self._begin(robot)
            elif robot.leaving:
                self._fleet.leave_if_home(robot)

    def _begin(self, robot: Robot) -> None:
        """*robot* is where it was going."""
        self._power.learn(robot)
        if robot.carrying:
            robot.halt(self._ticks(robot), Activity.UNLOADING)
        elif robot.charger is not None:
            self._power.dock(robot)
            robot.halt(self._ticks(robot))
        elif robot.package is not None:
            robot.halt(self._ticks(robot), Activity.LOADING)
        elif robot.leaving:
            self._fleet.leave_if_home(robot)
        else:
            robot.parking = None

    def _finish(self, robot: Robot) -> None:
        """The pause is over.  Do what it was for, if that has not been called off since."""
        handling, robot.handling = robot.handling, None
        if handling is Activity.UNDOCKING:
            self._power.undock(robot)
            return
        if robot.package is None or not robot.arrived:
            return
        if handling is Activity.LOADING and not robot.carrying:
            self._stock.pick_up(robot.package)
            robot.has_carried = True
            robot.begin_trip()
        elif handling is Activity.UNLOADING and robot.carrying:
            self._stock.put_down(robot.package, robot.cell)

    def _ticks(self, robot: Robot) -> int:
        return self._clock.ticks_in(robot.type.handling_time)


class Parking:
    """Keeps idle robots out of the zones, off the roads and out of the way of others."""

    def __init__(self, floor: Floor, stock: Stock, fleet: Fleet, obstacles: Obstacles):
        self._floor, self._stock, self._fleet = floor, stock, fleet
        self._obstacles = obstacles

    def update(self) -> None:
        waiting = [r for r in self._fleet if r.unoccupied and r.pause == 0 and r.parking is None]
        if not waiting:
            return
        clear = ~self._obstacles.cells
        places = self._floor.open_floor() & clear
        for robot in waiting:
            asked, robot.asked_to_move = robot.asked_to_move, False
            x, y = robot.cell
            if asked or not places[y, x]:
                robot.parking = self._place_for(robot, places)
            if robot.parking is None and (asked or not clear[y, x]):
                robot.parking = self._place_for(robot, clear)  # no neutral floor is left

    def _place_for(self, robot: Robot, places: Mask) -> Cell | None:
        """The nearest of *places* where it is in nobody's way: no robot is there, is going there
        or comes by there, and no package needs it."""
        free = places & self._stock.untaken() & ~self._fleet.where()
        for other in self._fleet:
            for x, y in other.way:
                if (x, y) in self._floor:
                    free[y, x] = False
            if other.parking is not None:
                free[other.parking[1], other.parking[0]] = False
        return nearest(free, robot.cell)
