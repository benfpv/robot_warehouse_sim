"""How many packages stand in each zone, how large the zones are, and how much is road."""

import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.scene import Scene
from warehouse_sim.dashboard.widgets import LARGE, SMALL, bar, write, write_right
from warehouse_sim.dashboard.words import number, rate
from warehouse_sim.engine.floor import STORING_ZONES

_LEFT, _RIGHT = 30, 52  # room beside the bars
_ROW = 26


def draw(picture: np.ndarray, scene: Scene) -> None:
    frame = scene.frame
    picture[:] = theme.CHART
    width = picture.shape[1]
    write(picture, "Zone Capacity", 4, 11, theme.CHART_TITLE, LARGE)
    for row, zone in enumerate(STORING_ZONES):
        there = frame.zone[zone]
        place = Rect(_LEFT, 17 + row * _ROW, width - _LEFT - _RIGHT, 14)
        bar(picture, place, there.share, theme.fullness_colour(there.share), f"{there.share:.0%}")
        colour, name = theme.ZONE_TEXT[zone], theme.ZONE_SHORT[zone].capitalize()
        write(picture, name, 4, place.bottom - 4, colour, LARGE)
        count = f"{number(there.packages)}/{number(there.capacity)}"
        write_right(picture, count, width - 3, place.y + 6, theme.PLAIN, 0.25)
        change = rate(scene.history.rate(zone.name))
        write_right(picture, change, width - 3, place.y + 17, theme.FAINT, 0.25)

    standing = sum(there.packages for there in frame.zone.values())
    place = Rect(_LEFT, 17 + _ROW * len(STORING_ZONES) + 2, width - _LEFT - _RIGHT, 10)
    share = standing / max(frame.capacity, 1)
    bar(picture, place, share, theme.fullness_colour(share), f"{share:.0%}")
    write(picture, "Tot", 4, place.bottom - 2, theme.PLAIN, LARGE)
    count = f"{number(standing)}/{number(frame.capacity)}"
    write_right(picture, count, width - 3, place.bottom - 2, theme.PLAIN, 0.25)

    y, cells = place.bottom + 12, sum(there.cells for there in frame.zone.values())
    for column, zone in zip(Rect(0, 0, width, 1).split_across(3), STORING_ZONES, strict=True):
        there = frame.zone[zone]
        robots = f"{theme.ZONE_SHORT[zone].capitalize()} R:{there.robots}"
        write(picture, robots, column.x + 4, y, theme.ZONE_TEXT[zone], 0.25)
        size = f"{there.cells}c {there.cells / max(cells, 1):.0%}"
        write(picture, size, column.x + 4, y + 10, theme.DIM, SMALL)
    road = int(np.count_nonzero(frame.roads))
    text = f"Roads: {road} cells ({road / frame.roads.size:.0%} of the floor)"
    write(picture, text, 4, y + 20, theme.DIM, SMALL)
