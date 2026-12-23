"""Where everything is in the window, worked out from the size of the main view."""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

_LISTS_HEIGHT = 255
_CHARTS_HEIGHT = 145
_COLUMNS = 4

_DEADLINES_SHARE = 0.5  # of the height of a small view; the batteries have the rest
_ZONE_CHOICES_HEIGHT = 16
_BRUSHES_WIDTH = 20

_BUTTON_HEIGHT = 11
_BUTTON_GAP = 3


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def __contains__(self, point: tuple[int, int]) -> bool:
        return self.x <= point[0] < self.right and self.y <= point[1] < self.bottom

    def of(self, picture: np.ndarray) -> np.ndarray:
        """This part of *picture*.  Drawing on it draws on the picture."""
        return picture[self.y : self.bottom, self.x : self.right]

    def split_across(self, count: int) -> list["Rect"]:
        """*count* equal parts, from left to right."""
        edges = [self.x + i * self.width // count for i in range(count + 1)]
        return [Rect(a, self.y, b - a, self.height) for a, b in pairwise(edges)]

    def split_down(self, count: int) -> list["Rect"]:
        """*count* equal parts, from top to bottom."""
        edges = [self.y + i * self.height // count for i in range(count + 1)]
        return [Rect(self.x, a, self.width, b - a) for a, b in pairwise(edges)]


class Layout:
    """The place of each panel, by name, and of the controls."""

    def __init__(self, main_view: tuple[int, int]):
        width, height = main_view
        small_width, small_height = width // 2, height // 2

        def small(column: int, row: int) -> Rect:
            return Rect(width + column * small_width, row * small_height, small_width, small_height)

        self.size = width + 4 * small_width, height + _LISTS_HEIGHT + _CHARTS_HEIGHT
        total = self.size[0]

        # The zone map leaves room for its controls: zones along the bottom, brushes on the right
        zone_map = small(2, 0)
        map_width = zone_map.width - _BRUSHES_WIDTH
        map_height = zone_map.height - _ZONE_CHOICES_HEIGHT
        self.zone_choices = Rect(
            zone_map.x, zone_map.y + map_height, zone_map.width, _ZONE_CHOICES_HEIGHT
        )
        self.brushes = Rect(zone_map.x + map_width, zone_map.y, _BRUSHES_WIDTH, map_height)

        lists = Rect(0, height, total, _LISTS_HEIGHT).split_across(_COLUMNS)
        charts = Rect(0, height + _LISTS_HEIGHT, total, _CHARTS_HEIGHT).split_across(_COLUMNS)

        corner = small(3, 0)
        upper = int(corner.height * _DEADLINES_SHARE)
        self.panels: dict[str, Rect] = {
            "warehouse": Rect(0, 0, width, height),
            "chargers": small(0, 0),
            "packages": small(1, 0),
            "zone map": Rect(zone_map.x, zone_map.y, map_width, map_height),
            "deadlines": Rect(corner.x, corner.y, corner.width, upper),
            "batteries": Rect(corner.x, corner.y + upper, corner.width, corner.height - upper),
            "robots": small(0, 1),
            "targets": small(1, 1),
            "traffic": small(2, 1),
            "flow": small(3, 1),
            "robot list": lists[0],
            "charger list": lists[1],
            "statistics": lists[2],
            "package list": lists[3],
            "packages chart": charts[0],
            "flow chart": charts[1],
            "zones chart": charts[2],
            "fleet chart": charts[3],
        }

    def header_buttons(self, panel: str, count: int, widest: int) -> list[Rect]:
        """Room for *count* buttons at the top right of *panel*, from left to right."""
        place = self.panels[panel]
        width = min(widest, (place.width * 2 // 3 + _BUTTON_GAP) // count - _BUTTON_GAP)
        left = place.right - 4 + _BUTTON_GAP - count * (width + _BUTTON_GAP)
        return _row(left, place.y + 3, count, width)

    def footer_buttons(self, panel: str, count: int) -> list[Rect]:
        """Room for *count* buttons that fill the bottom of *panel*, side by side."""
        place = self.panels[panel]
        width = (place.width - 8 + _BUTTON_GAP) // count - _BUTTON_GAP
        return _row(place.x + 4, place.bottom - 3 - _BUTTON_HEIGHT, count, width)

    def redraw_buttons(self, count: int) -> list[Rect]:
        """Room for the redraw limits, beside the title of the main view."""
        main = self.panels["warehouse"]
        return _row(main.x + 84, main.y + 4, count, 22)


def _row(x: int, y: int, count: int, width: int) -> list[Rect]:
    return [Rect(x + i * (width + _BUTTON_GAP), y, width, _BUTTON_HEIGHT) for i in range(count)]
