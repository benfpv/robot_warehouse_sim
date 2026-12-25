"""It can run for months: memory levels off, and one processor is enough."""

import gc
import tracemalloc
from statistics import fmean

import cv2
import pytest

from warehouse_sim.dashboard import widgets
from warehouse_sim.dashboard.dashboard import Dashboard


def test_small_pictures_do_not_wake_every_processor():
    assert cv2.getNumThreads() == 1


@pytest.mark.slow
def test_memory_levels_off(build):
    """After a while everything has been made that is kept, and nothing more is added.

    The paths that robots are on take more memory at some moments than at others, so this goes by
    the average of a minute and a half, looked at every second.
    """
    dashboard = Dashboard(build())

    def after_a_second():
        for _ in range(2):
            for _ in range(20):
                dashboard.tick()
            dashboard.draw()
        widgets.size.cache_clear()  # it has a limit of its own, but takes longer to reach it
        gc.collect()
        return tracemalloc.get_traced_memory()[0]

    tracemalloc.start()
    try:
        memory = [after_a_second() for _ in range(6 * 60)]
    finally:
        tracemalloc.stop()
    assert dashboard.warehouse.tally.collected > 500
    growth = fmean(memory[-90:]) - fmean(memory[120:210])
    assert growth < 60_000  # bytes, which is about ten for each tick between the two
