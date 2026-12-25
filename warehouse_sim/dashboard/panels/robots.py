"""The robots and their routes, coloured by how fast they can go there."""

from itertools import groupby

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import RobotView
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.theme import Colour
from warehouse_sim.dashboard.widgets import FloorPicture, write
from warehouse_sim.engine.floor import Spot

_ROAD_LIGHT = 30
_SLOW: Colour = (60, 80, 220)
_MIDDLE: Colour = (50, 200, 220)
_FAST: Colour = (230, 210, 70)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    width, height = frame.size
    cells = np.zeros((height, width, 3), dtype=np.uint8)
    cells[frame.roads > 0] = _ROAD_LIGHT
    floor = FloorPicture(picture, width, height)
    floor.show(cells)
    for robot in frame.robots:
        _route(picture, floor, robot, scene.spots[robot.number])
    for robot in frame.robots:
        floor.robot(scene.spots[robot.number])
    _legend(picture)


def _route(picture: np.ndarray, floor: FloorPicture, robot: RobotView, spot: Spot) -> None:
    """A line for each stretch of the route that is driven at the same speed, from *spot* on."""
    points = [floor.middle(place) for place in (spot, *robot.way[1:])]
    done = 0
    for speed, stretch in groupby(robot.speeds):
        steps = len(list(stretch))
        line = np.array(points[done : done + steps + 1], dtype=np.int32)
        cv2.polylines(picture, [line], False, _colour(speed), 1, cv2.LINE_AA)
        done += steps


def _colour(share: float) -> Colour:
    """From red for the slowest, over yellow, to cyan for full speed."""
    if share <= 0.5:
        return theme.mixed(_SLOW, _MIDDLE, share * 2.0)
    return theme.mixed(_MIDDLE, _FAST, share * 2.0 - 1.0)


def _legend(picture: np.ndarray) -> None:
    height, width = picture.shape[:2]
    left, top, length = width - 54, height - 10, 36
    picture[top - 1 : top + 6, left - 1 : left + length + 1] = 18
    for i in range(length):
        picture[top : top + 5, left + i] = _colour(i / (length - 1))
    write(picture, "spd", left + length + 3, top + 5, theme.PLAIN, 0.2)
