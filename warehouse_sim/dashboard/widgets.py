"""The pieces panels are drawn with.  All of them draw on the picture they are given."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Rect
from warehouse_sim.dashboard.theme import Colour, Look
from warehouse_sim.engine.floor import Cell, Spot
from warehouse_sim.engine.paths import REACH

_FONT = cv2.FONT_HERSHEY_SIMPLEX
TEXT = 0.26  # sizes of the font
SMALL = 0.22
LARGE = 0.30

_CUT = ".."

_FRACTION_BITS = 4  # how OpenCV is told of places between pixels
_PARTS = 1 << _FRACTION_BITS  # of a pixel
_SOFT = 0.5  # pixels that OpenCV adds around a disc with a soft edge
_EDGE = 0.5  # pixels around a robot

# ── Text ────────────────────────────────────────────────────────────────


@lru_cache(maxsize=4096)
def size(text: str, scale: float = TEXT) -> tuple[int, int]:
    """Width and height of *text* in pixels."""
    (width, height), _ = cv2.getTextSize(text, _FONT, scale, 1)
    return width, height


def fitted(text: str, room: int, scale: float = TEXT) -> str:
    """*text*, cut to fit in *room* pixels."""
    if size(text, scale)[0] <= room:
        return text
    while text and size(text + _CUT, scale)[0] > room:
        text = text[:-1]
    return text + _CUT if text else ""


def write(
    picture: np.ndarray, text: str, x: int, y: int, colour: Colour, scale: float = TEXT
) -> int:
    """Write *text* with its foot at *y*.  Returns where it ends."""
    cv2.putText(picture, text, (x, y), _FONT, scale, colour, 1)
    return x + size(text, scale)[0]


def write_centred(
    picture: np.ndarray, text: str, place: Rect, colour: Colour, scale: float = TEXT
) -> None:
    width, height = size(text, scale)
    x = place.x + max((place.width - width) // 2, 1)
    write(picture, text, x, place.y + (place.height + height) // 2, colour, scale)


def write_right(
    picture: np.ndarray, text: str, right: int, y: int, colour: Colour, scale: float = TEXT
) -> None:
    write(picture, text, right - size(text, scale)[0], y, colour, scale)


class Line:
    """A line of text in several colours, which ends where there is no more room."""

    def __init__(self, picture: np.ndarray, x: int, y: int, scale: float = TEXT):
        self._picture, self._x, self._y, self._scale = picture, x, y, scale
        self._right = picture.shape[1] - 3

    def add(self, text: str, colour: Colour) -> "Line":
        room = self._right - self._x
        shown = fitted(text, room, self._scale)
        if shown:
            write(self._picture, shown, self._x, self._y, colour, self._scale)
        self._x += size(text + " ", self._scale)[0] if shown == text else room + 1
        return self


def write_on_dark(
    picture: np.ndarray, text: str, x: int, y: int, colour: Colour, scale: float = TEXT
) -> None:
    """Write *text* over a chart, with what is behind it darkened."""
    text = fitted(text, picture.shape[1] - x - 3, scale)
    width, height = size(text, scale)
    darken(picture, Rect(x - 2, y - height - 1, width + 4, height + 4))
    write(picture, text, x, y, colour, scale)


# ── Shapes ──────────────────────────────────────────────────────────────


def fill(picture: np.ndarray, place: Rect, colour: Colour) -> None:
    place.of(picture)[:] = colour


def outline(picture: np.ndarray, place: Rect, colour: Colour) -> None:
    cv2.rectangle(picture, (place.x, place.y), (place.right - 1, place.bottom - 1), colour, 1)


def darken(picture: np.ndarray, place: Rect, left: float = 0.3) -> None:
    """Leave only a share of the light in *place*."""
    left_edge, top = max(place.x, 0), max(place.y, 0)
    part = picture[top : max(place.bottom, 0), left_edge : max(place.right, 0)]
    part[:] = (part * left).astype(np.uint8)


def bar(picture: np.ndarray, place: Rect, share: float, colour: Colour, text: str = "") -> None:
    """A bar filled for *share* of its width."""
    fill(picture, place, theme.TRACK)
    filled = round(min(max(share, 0.0), 1.0) * place.width)
    fill(picture, Rect(place.x, place.y, filled, place.height), colour)
    if text:
        write_centred(picture, text, place, theme.BRIGHT)


def button(picture: np.ndarray, place: Rect, label: str, look: Look, upright: bool) -> None:
    """A box with *label* in it, letter below letter if it is *upright*."""
    fill(picture, place, look.back)
    outline(picture, place, look.edge)
    if upright:
        inside = Rect(place.x, place.y + 2, place.width, place.height - 4)
        for letter, part in zip(label, inside.split_down(len(label)), strict=True):
            write_centred(picture, letter, part, look.text, SMALL)
    else:
        write_centred(picture, fitted(label, place.width - 2, SMALL), place, look.text, SMALL)


# ── The floor, cell by cell ─────────────────────────────────────────────


class FloorPicture:
    """Draws cells of the floor on a picture of any size."""

    def __init__(self, picture: np.ndarray, width: int, height: int):
        self._picture, self._cells = picture, (width, height)
        self._across, self._down = picture.shape[1] / width, picture.shape[0] / height
        self.cell_size = min(self._across, self._down)

    def show(self, cells: np.ndarray) -> None:
        """Fill the picture with *cells*, a small picture with one pixel for each cell."""
        height, width = self._picture.shape[:2]
        shrinks = max(self._across, self._down) < 1
        how = cv2.INTER_AREA if shrinks else cv2.INTER_NEAREST
        self._picture[:] = cv2.resize(cells, (width, height), interpolation=how)

    def dot(self, cell: tuple[int, int], colour: Colour) -> None:
        """Fill *cell*, with a pixel at least, so that on a large floor nothing is lost."""
        height, width = self._picture.shape[:2]
        across, down = self._cells
        self._picture[_pixels(cell[1], down, height), _pixels(cell[0], across, width)] = colour

    def middle(self, cell: tuple[float, float]) -> tuple[int, int]:
        """The middle of *cell* in the picture.  It can also be a spot between cells."""
        return int((cell[0] + 0.5) * self._across), int((cell[1] + 0.5) * self._down)

    def robot(self, spot: Spot) -> None:
        """A robot at *spot*, as large as it is, with a thin dark edge."""
        radius = max(REACH * self.cell_size, 1.0)
        self._round(spot, radius + _EDGE, (0, 0, 0))
        self._round(spot, radius, theme.ROBOT)

    def thing(self, cell: Cell, colour: Colour) -> None:
        """What stands on *cell*, as large as it is to a robot: one that drives past without
        touching it is drawn beside it.  Where that is less than a pixel, it gets the cell."""
        radius = REACH * self.cell_size
        if radius < 1.0:
            self.dot(cell, colour)
        else:
            self._round(cell, radius, colour)

    def _round(self, spot: Spot, radius: float, colour: Colour) -> None:
        """A disc, placed to a fraction of a pixel, or what moves would do so in jerks."""
        x = round(((spot[0] + 0.5) * self._across - 0.5) * _PARTS)
        y = round(((spot[1] + 0.5) * self._down - 0.5) * _PARTS)
        size = round((radius - _SOFT) * _PARTS)
        cv2.circle(self._picture, (x, y), size, colour, -1, cv2.LINE_AA, _FRACTION_BITS)


def _pixels(cell: int, cells: int, length: int) -> slice:
    """Which pixels *cell* gets when *cells* of them share *length* pixels."""
    first = min(-(-cell * length // cells), length - 1)  # rounded up, as when enlarging
    return slice(first, max(-(-(cell + 1) * length // cells), first + 1))


def blend(cells: np.ndarray, shares: np.ndarray, colour: Colour) -> None:
    """Mix *colour* into each cell of a small picture, for the share given for that cell."""
    where = shares > 0
    share = shares[where][:, np.newaxis]
    cells[where] = (cells[where] * (1.0 - share) + np.array(colour) * share).astype(np.uint8)


# ── Charts ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Series:
    """A line in a chart.  Those in the same *scale* are drawn to the same one."""

    values: np.ndarray
    colour: Colour
    label: str
    scale: str
    limits: tuple[float, float] | None = None  # else as far as the values go


def line_chart(picture: np.ndarray, title: str, series: Sequence[Series], span: int) -> None:
    """Lines over the last *span* samples, the latest on the right, with their labels on top."""
    picture[:] = theme.CHART
    height, width = picture.shape[:2]
    for line in series:
        if len(line.values) < 2:
            continue
        low, high = line.limits or _limits(s.values for s in series if s.scale == line.scale)
        ages = np.arange(len(line.values) - 1, -1, -1)
        xs = (width - 2) - ages * (width - 3) / max(span - 1, 1)
        ys = (height - 3) - (line.values - low) / max(high - low, 1.0) * (height - 8)
        points = np.stack([xs, np.clip(ys, 1, height - 2)], axis=1).round().astype(np.int32)
        cv2.polylines(picture, [points], False, line.colour, 1)
    write_on_dark(picture, title, 4, 11, theme.CHART_TITLE, LARGE)
    for row, line in enumerate(series):
        write_on_dark(picture, line.label, 4, 25 + 10 * row, line.colour, LARGE)


def _limits(all_values: Iterable[np.ndarray]) -> tuple[float, float]:
    ranges = [(float(v.min()), float(v.max())) for v in all_values if len(v)]
    return min(low for low, _ in ranges), max(high for _, high in ranges)
