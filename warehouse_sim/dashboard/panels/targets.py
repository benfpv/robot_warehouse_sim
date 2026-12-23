"""Where packages are going: an arrow from each one to the cell promised to it."""

import cv2
import numpy as np

from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import FloorPicture

_ARROW = (70, 70, 70)
_PACKAGE = (160, 160, 160)
_TARGET = (255, 255, 255)


def draw(picture: np.ndarray, scene: Scene) -> None:
    floor = FloorPicture(picture, *scene.frame.size)
    moves = [
        (floor.middle(package.cell), floor.middle(package.target))
        for package in scene.frame.packages
        if package.target is not None
    ]
    for start, end in moves:
        if start != end:
            cv2.arrowedLine(picture, start, end, _ARROW, 1, tipLength=0.05)
    for start, end in moves:  # on top of all arrows
        _dot(picture, start, _PACKAGE)
        _dot(picture, end, _TARGET)


def _dot(picture: np.ndarray, middle: tuple[int, int], colour: tuple[int, int, int]) -> None:
    x, y = middle
    picture[max(y - 1, 0) : y + 1, max(x - 1, 0) : x + 1] = colour
