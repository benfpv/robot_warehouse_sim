"""The dashboard without its window: it draws pictures, and takes clicks and keys."""

import numpy as np

from warehouse_sim.dashboard import frame, theme
from warehouse_sim.dashboard.controls import Controls
from warehouse_sim.dashboard.glide import Glides
from warehouse_sim.dashboard.history import History
from warehouse_sim.dashboard.layout import Layout
from warehouse_sim.dashboard.panels import PANELS
from warehouse_sim.dashboard.scene import Scene, View
from warehouse_sim.dashboard.widgets import button, outline, write
from warehouse_sim.engine.warehouse import Warehouse


class Dashboard:
    def __init__(self, warehouse: Warehouse):
        settings = warehouse.settings.dashboard
        self.warehouse = warehouse
        self.view = View(redraws=settings.redraws)
        self.layout = Layout(settings.main_view)
        self.controls = Controls(warehouse, self.view, self.layout)
        self.history = History()
        self._glides = Glides()
        self.ticks_per_second = 0.0  # as measured by whoever runs it

    def tick(self) -> None:
        """Move the simulation on by one tick, and keep its figures once a simulated second."""
        self.warehouse.tick()
        self._glides.update(self.warehouse.fleet, self.warehouse.clock.tick_length)
        if self.warehouse.clock.every(1.0):
            self.history.add(frame.figures(self.warehouse))

    def draw(self, since_tick: float = 1.0) -> np.ndarray:
        """A picture of this moment, *since_tick* of a tick after the last one.

        Only where robots are drawn depends on that.  Drawing changes nothing.
        """
        width, height = self.layout.size
        picture = np.zeros((height, width, 3), dtype=np.uint8)
        scene = Scene(
            frame.take(self.warehouse),
            self._glides.spots(self.warehouse.fleet, since_tick),
            self.history,
            self.view,
            self.ticks_per_second,
        )
        for name, place in self.layout.panels.items():
            panel, part = PANELS[name], place.of(picture)
            panel.draw(part, scene)
            if panel.title:
                write(part, panel.title, 4, 11, theme.TITLE, 0.28)
            outline(picture, place, theme.OUTLINE)
        for b in self.controls.buttons():
            button(picture, b.place, b.label, b.look if b.on else theme.OFF, b.upright)
        return picture
