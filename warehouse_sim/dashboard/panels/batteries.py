"""The battery of every robot, the lowest first, and the state of the charging."""

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.frame import Frame, RobotView
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import SMALL, Line, fill, outline, write, write_on_dark
from warehouse_sim.engine.robots import Group

_TOP = 24  # below the title and the line of figures
_MARKS = 22  # room on the right
_SHADE = (18, 10, 24)  # left of the threshold
_THRESHOLD = (60, 60, 180)

_CHARGING = theme.GROUP_COLOUR[Group.CHARGING]
_SLOW = (0, 140, 255)
_CARRYING = (180, 180, 180)


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    height, width = picture.shape[:2]
    bars = Rect(0, _TOP, width - _MARKS, height - _TOP)
    threshold = round(frame.threshold / 100.0 * bars.width)
    fill(picture, Rect(0, _TOP, threshold, bars.height), _SHADE)

    robots = sorted(frame.robots, key=lambda r: (r.battery, r.number))
    shown = robots[: bars.height]  # a row of pixels each, at least
    for robot, row in zip(shown, bars.split_down(max(len(shown), 1)), strict=False):
        length = max(round(robot.battery / 100.0 * bars.width), 2)  # the frame covers the first
        colour = theme.battery_colour(robot.battery, frame.slow_level)
        fill(picture, Rect(0, row.y, length, row.height), colour)
        mark = Rect(width - 18, row.y, 7, max(row.height - 1, 1))
        _mark(picture, mark, robot, frame.slow_level)

    for y in range(_TOP, height, 3):
        picture[y, min(threshold, width - 1)] = _THRESHOLD
    if len(shown) < len(robots):
        left_out = f"and {len(robots) - len(shown)} with more"
        write_on_dark(picture, left_out, 4, height - 4, theme.BRIGHT, SMALL)
    _figures(picture, frame)
    _legend(picture)


def _mark(picture: np.ndarray, place: Rect, robot: RobotView, slow_level: float) -> None:
    if robot.group is Group.CHARGING:
        fill(picture, place, _CHARGING)
    elif robot.group is Group.TO_CHARGER:
        outline(picture, place, _CHARGING)
    elif robot.battery < slow_level:
        fill(picture, place, _SLOW)
    elif robot.carrying:
        fill(picture, place, _CARRYING)


def _figures(picture: np.ndarray, frame: Frame) -> None:
    below = sum(robot.battery <= frame.threshold for robot in frame.robots)
    in_use = sum(charger.robot is not None for charger in frame.chargers)
    line = Line(picture, 3, _TOP - 3, SMALL)
    line.add(f"T{frame.threshold:.0f}/{frame.threshold_target:.0f}", (90, 110, 220))
    line.add(f"P{frame.pressure:.0%}/{frame.pressure_now:.0%}", (60, 190, 190))
    line.add(f"E-{frame.saving:.0%}", theme.GOOD if frame.saving >= 0.005 else theme.DIM)
    line.add(f"N{below}", theme.HIGH if below else theme.DIM)
    line.add(f"C{in_use}", _CHARGING if in_use else theme.DIM)


def _legend(picture: np.ndarray) -> None:
    x = picture.shape[1] - 62
    for letter, colour, filled in (
        ("C", _CHARGING, -1),
        ("E", _CHARGING, 1),
        ("S", _SLOW, -1),
        ("P", _CARRYING, -1),
    ):
        cv2.rectangle(picture, (x, 5), (x + 4, 10), colour, filled)
        write(picture, letter, x + 7, 10, theme.PLAIN, 0.2)
        x += 15
