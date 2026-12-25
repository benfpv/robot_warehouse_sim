"""Running the simulation at its speed, with the dashboard in a window.

The computer's clock decides when a tick or a redraw is due, and nothing else, so a
run is the same however fast the computer is.
"""

import time
from collections.abc import Callable
from typing import Protocol

import numpy as np

from warehouse_sim import log
from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.dashboard.screen import Screen
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import Settings

_NAME = "Robot Warehouse Sim"
_MOST_BEHIND = 0.25  # seconds; a computer that is slower runs the simulation slower
_LONGEST_WAIT = 0.02  # seconds between two looks at the mouse and the keys
_SPEED_OVER = 1.0  # seconds the real speed is measured over


class Display(Protocol):
    """What the loop needs of a ``Screen``."""

    @property
    def is_open(self) -> bool: ...

    def show(self, picture: np.ndarray) -> None: ...

    def key(self) -> int | None: ...


def show(settings: Settings) -> None:
    """Open the window, and run until the person closes it."""
    log.start(settings)
    dashboard = Dashboard(Warehouse(settings))
    screen = Screen(_NAME, dashboard.layout.size, dashboard.controls.on_mouse)
    print(f"seed {dashboard.warehouse.seed}; press ESC in the window to stop")
    try:
        run(dashboard, screen)
    finally:
        screen.close()


def run(
    dashboard: Dashboard,
    screen: Display,
    timer: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Tick and draw, each when it is due, until the person wants to leave."""
    warehouse = dashboard.warehouse
    tick_length = warehouse.clock.tick_length / warehouse.settings.simulation.speed
    next_tick = next_redraw = measured_at = timer()
    ticks_then = warehouse.clock.ticks
    while screen.is_open and not dashboard.controls.closing:
        now = timer()
        next_tick = max(next_tick, now - _MOST_BEHIND)
        pause = min(next_redraw, now + _LONGEST_WAIT)
        while next_tick <= now:
            dashboard.tick()
            next_tick += tick_length
            if timer() >= pause:
                break
        if now - measured_at >= _SPEED_OVER:
            dashboard.ticks_per_second = (warehouse.clock.ticks - ticks_then) / (now - measured_at)
            measured_at, ticks_then = now, warehouse.clock.ticks
        started = timer()
        if started >= next_redraw:
            since_tick = 1.0 - (next_tick - started) / tick_length
            screen.show(dashboard.draw(min(max(since_tick, 0.0), 1.0)))
            ended = timer()
            # At most half of the time goes to drawing, so it never holds up the simulation
            earliest = ended + (ended - started)
            next_redraw = max(next_redraw + 1.0 / dashboard.view.redraws, earliest)
        key = screen.key()
        if key is not None:
            dashboard.controls.on_key(key)
        wait = min(next_tick, next_redraw) - timer()
        if wait > 0:
            sleep(min(wait, _LONGEST_WAIT))
