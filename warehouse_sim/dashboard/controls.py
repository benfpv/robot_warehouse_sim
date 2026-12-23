"""The buttons, painting zones, and the keys.

Apart from letting time pass, this is the only part of the dashboard that changes the
simulation, and it does so through the controls of ``Warehouse``.
"""

import logging
from collections.abc import Callable
from typing import NamedTuple

import cv2

from warehouse_sim.dashboard import theme
from warehouse_sim.dashboard.layout import Layout, Rect
from warehouse_sim.dashboard.scene import View
from warehouse_sim.dashboard.theme import Look
from warehouse_sim.engine.floor import Cell, Zone, line
from warehouse_sim.engine.warehouse import Warehouse, methods
from warehouse_sim.settings import SettingsError

_log = logging.getLogger(__name__)

_ESCAPE = 27
_REDRAWS = (15, 30, 60)
_BRUSHES = (1, 3, 5)

_PRESSED = {cv2.EVENT_LBUTTONDOWN, cv2.EVENT_LBUTTONDBLCLK}  # a fast second click is the latter
_RIGHT_PRESSED = {cv2.EVENT_RBUTTONDOWN, cv2.EVENT_RBUTTONDBLCLK}
_RELEASED = {
    cv2.EVENT_LBUTTONUP: cv2.EVENT_FLAG_LBUTTON,
    cv2.EVENT_RBUTTONUP: cv2.EVENT_FLAG_RBUTTON,
}


class Button(NamedTuple):
    place: Rect
    label: str
    on: bool
    look: Look  # while it is on
    press: Callable[[], None]
    upright: bool = False  # letter below letter


class _Stroke(NamedTuple):
    """Painting with a mouse button held down, begun on the zone map."""

    zone: Zone
    flag: int  # of the mouse button
    last: Cell | None  # None while the mouse is outside the map


class Controls:
    def __init__(self, warehouse: Warehouse, view: View, layout: Layout):
        self._warehouse, self._view, self._layout = warehouse, view, layout
        self._stroke: _Stroke | None = None
        self.closing = False  # true once the person wants to leave

    # ── Buttons ─────────────────────────────────────────────────────────

    def buttons(self) -> list[Button]:
        """Every button as it is now."""
        return [
            *self._redraw_buttons(),
            *self._zone_map_buttons(),
            *self._overlay_buttons(),
            *self._robot_buttons(),
            *self._method_buttons("charging", "charger list"),
            *self._method_buttons("flow", "statistics"),
            *self._method_buttons("placing", "package list"),
        ]

    def _redraw_buttons(self) -> list[Button]:
        view = self._view
        limits = sorted({*_REDRAWS, self._warehouse.settings.dashboard.redraws})
        places = self._layout.redraw_buttons(len(limits))
        return [
            Button(place, str(n), view.redraws == n, theme.GREEN, self._set("redraws", n))
            for place, n in zip(places, limits, strict=True)
        ]

    def _zone_map_buttons(self) -> list[Button]:
        view, layout = self._view, self._layout
        zones = [
            Button(
                place,
                theme.ZONE_SHORT[zone],
                view.painting is zone,
                theme.ZONE_LOOK[zone],
                self._set("painting", zone),
            )
            for place, zone in zip(layout.zone_choices.split_across(len(Zone)), Zone, strict=True)
        ]
        *places, last = layout.brushes.split_down(len(_BRUSHES) + 1)
        brushes = [
            Button(place, str(cells), view.brush == cells, theme.GREY, self._set("brush", cells))
            for place, cells in zip(places, _BRUSHES, strict=True)
        ]
        rebalancing = self._warehouse.chosen["zones"] != "fixed"
        other = "fixed" if rebalancing else "rebalance"
        auto = Button(last, "AUTO", rebalancing, theme.AMBER, self._use("zones", other), True)
        return [*zones, *brushes, auto]

    def _overlay_buttons(self) -> list[Button]:
        overlays = (("HM", "show_heat"), ("RD", "show_roads"), ("PLZ", "show_plazas"))
        places = self._layout.footer_buttons("traffic", len(overlays))
        return [
            Button(place, label, on, theme.GREEN, self._set(name, not on))
            for place, (label, name) in zip(places, overlays, strict=True)
            for on in [getattr(self._view, name)]
        ]

    def _robot_buttons(self) -> list[Button]:
        fleet = self._warehouse.fleet
        wanted, there = fleet.wanted, len(fleet) == fleet.wanted
        number = theme.PLAIN_GREEN if there else theme.PLAIN_BLUE
        less, middle, more = self._layout.header_buttons("robot list", 3, 16)
        return [
            Button(less, "-", True, theme.NEUTRAL, lambda: self._warehouse.set_robots(wanted - 1)),
            Button(middle, str(wanted), True, number, lambda: None),
            Button(more, "+", True, theme.NEUTRAL, lambda: self._warehouse.set_robots(wanted + 1)),
        ]

    def _method_buttons(self, job: str, panel: str) -> list[Button]:
        """A button for each method for *job*, those added in the settings included."""
        names = list(methods(self._warehouse.settings)[job])
        styles = [theme.method_style(job, name) for name in names]
        places = self._layout.header_buttons(panel, len(names), 36)
        chosen = self._warehouse.chosen[job]
        return [
            Button(place, style.label, name == chosen, style.look, self._use(job, name))
            for place, name, style in zip(places, names, styles, strict=True)
        ]

    def _set(self, name: str, value: object) -> Callable[[], None]:
        return lambda: setattr(self._view, name, value)

    def _use(self, job: str, name: str) -> Callable[[], None]:
        return lambda: self._warehouse.use(job, name)

    # ── Mouse and keys ──────────────────────────────────────────────────

    def on_mouse(self, event: int, x: int, y: int, flags: int) -> None:
        if event in _PRESSED:
            button = next((b for b in self.buttons() if (x, y) in b.place), None)
            if button is not None:
                button.press()
            else:
                self._begin_stroke(self._view.painting, cv2.EVENT_FLAG_LBUTTON, x, y)
        elif event in _RIGHT_PRESSED:
            self._begin_stroke(Zone.NONE, cv2.EVENT_FLAG_RBUTTON, x, y)
        elif event == cv2.EVENT_MOUSEMOVE and self._stroke is not None:
            if flags & self._stroke.flag:
                self._paint_to(x, y)
            else:
                self._stroke = None  # let go of outside the window
        elif self._stroke is not None and _RELEASED.get(event) == self._stroke.flag:
            self._stroke = None

    def on_key(self, key: int) -> None:
        if key == _ESCAPE:
            self.closing = True
        elif key in (ord("l"), ord("L")):
            try:
                self._warehouse.reload_maps()
            except SettingsError as error:  # a map that is being edited may be unusable
                _log.warning("the maps stay as they were: %s", error)

    # ── Painting ────────────────────────────────────────────────────────

    def _begin_stroke(self, zone: Zone, flag: int, x: int, y: int) -> None:
        if (x, y) in self._layout.panels["zone map"]:
            self._stroke = _Stroke(zone, flag, None)
            self._paint_to(x, y)

    def _paint_to(self, x: int, y: int) -> None:
        """Paint from where the mouse was to where it is, so that a fast one leaves no gaps."""
        area, floor = self._layout.panels["zone map"], self._warehouse.settings.floor
        if (x, y) not in area:
            self._stroke = self._stroke._replace(last=None)
            return
        cell = (
            (x - area.x) * floor.width // area.width,
            (y - area.y) * floor.height // area.height,
        )
        last = self._stroke.last
        reach = range(-(self._view.brush // 2), self._view.brush // 2 + 1)
        middles = [cell] if last is None else [last, *line(last, cell)]
        cells = {(mx + dx, my + dy) for mx, my in middles for dx in reach for dy in reach}
        self._warehouse.paint(sorted(cells), self._stroke.zone)
        self._stroke = self._stroke._replace(last=cell)
