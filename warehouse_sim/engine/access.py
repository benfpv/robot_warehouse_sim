"""Keeping everything within reach, and by a short way: where something can be put.

Robots go from a cell to any of the eight around it.  So what stands on the floor cuts it in two
only where it forms a closed ring, or a line from one wall to another, in which each touches the
next side by side.  Two that only touch at a corner leave a way between them.
"""

from itertools import combinations

import cv2
import numpy as np

from warehouse_sim.engine.floor import WAYS, Mask

_SIDES = range(0, len(WAYS), 2)  # of the eight cells around one, those beside it, not at a corner
_PAIRS = tuple(combinations(_SIDES, 2))
_AROUND = np.ones((3, 3), dtype=np.uint8)


def _joined(taken: int, one: int, other: int) -> bool:
    """True if the cells *one* and *other* around a cell are joined by others around it, when
    those whose bit is set in *taken* are."""

    def all_taken(first: int, last: int) -> bool:
        between = range(first, last + 1)
        return all(taken >> (way % len(WAYS)) & 1 for way in between)

    return all_taken(one, other) or all_taken(other, one + len(WAYS))


# For each way in which the cells around one can be taken, and each pair of its sides
_JOINED = np.array([[_joined(taken, *pair) for pair in _PAIRS] for taken in range(1 << len(WAYS))])


def still_free(taken: Mask) -> Mask:
    """The cells that can be taken as well, so that robots still get from each cell that is left
    to every other one, and to every one that is taken."""
    free = (~taken).astype(np.uint8)
    ways_out = cv2.boxFilter(free, -1, (3, 3), normalize=False, borderType=cv2.BORDER_CONSTANT)
    ways_out -= free
    # The last way to something has to stay
    last_way = cv2.dilate((taken & (ways_out == 1)).astype(np.uint8), _AROUND).astype(bool)
    allowed = ~taken & ~last_way

    # No two sides of it may belong to the same row of taken cells already, or it closes a ring
    walls = cv2.copyMakeBorder(1 - free, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    sides = walls[:-2, 1:-1] + walls[2:, 1:-1] + walls[1:-1, :-2] + walls[1:-1, 2:]
    ys, xs = np.nonzero(allowed & (sides >= 2))
    if len(ys) == 0:
        return allowed
    _, rows = cv2.connectedComponents(walls, connectivity=4)
    around = [rows[ys + 1 + dy, xs + 1 + dx] for dx, dy in WAYS]
    pattern = sum((row > 0).astype(np.int64) << way for way, row in enumerate(around))
    closes = np.zeros(len(ys), dtype=bool)
    for number, (one, other) in enumerate(_PAIRS):
        same = (around[one] > 0) & (around[one] == around[other])
        closes |= same & ~_JOINED[pattern, number]
    allowed[ys[closes], xs[closes]] = False
    return allowed


def in_short_rows(taken: Mask, longest: int) -> Mask:
    """The cells that can be taken without joining taken ones, side by side, to a row of more than
    *longest* cells across or down.

    What is still in reach can be a long way around.  Past short rows it never is.
    """
    _, rows, boxes, _ = cv2.connectedComponentsWithStats(taken.astype(np.uint8), connectivity=4)
    left, top = boxes[:, cv2.CC_STAT_LEFT], boxes[:, cv2.CC_STAT_TOP]
    right, bottom = left + boxes[:, cv2.CC_STAT_WIDTH], top + boxes[:, cv2.CC_STAT_HEIGHT]
    rows = np.pad(rows, 1)
    ys, xs = np.indices(taken.shape)
    # The box around each cell and the rows it would join, one for each of its sides
    box = [xs, ys, -xs - 1, -ys - 1]
    for way in _SIDES:
        dx, dy = WAYS[way]
        row = rows[1 + dy : 1 + dy + taken.shape[0], 1 + dx : 1 + dx + taken.shape[1]]
        for i, edge in enumerate((left, top, -right, -bottom)):
            box[i] = np.where(row > 0, np.minimum(box[i], edge[row]), box[i])
    x_from, y_from, x_to, y_to = box
    return ~taken & (np.maximum(-x_to - x_from, -y_to - y_from) <= longest)
