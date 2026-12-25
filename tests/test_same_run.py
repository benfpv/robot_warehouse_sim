"""The same seed gives the same run, and one thing can change without changing the others."""

import re
from pathlib import Path

import pytest
from consistency import fingerprint

import warehouse_sim.engine
from warehouse_sim.settings import Settings


def test_same_seed_same_run(build, driving):
    first, second, other = (build(seed=seed, driving=driving) for seed in (5, 5, 6))
    for warehouse in (first, second, other):
        warehouse.run(90)
    assert first.tally.collected > 50
    assert fingerprint(first) == fingerprint(second)
    assert fingerprint(first) != fingerprint(other)


def test_a_run_without_a_seed_says_which_one_it_got(build):
    first = build(seed=None)
    second = build(seed=first.seed)
    first.run(20)
    second.run(20)
    assert fingerprint(first) == fingerprint(second)


def test_the_engine_never_asks_the_computer_for_the_time_or_for_chance():
    for path in Path(warehouse_sim.engine.__file__).parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        found = re.findall(r"^\s*(?:import|from) (time|datetime|numpy\.random)\b", text, re.M)
        assert not found, path.name
        assert "np.random" not in text, path.name
        assert not re.search(r"^import random\b", text, re.M), path.name


ARRIVING = {"arrivals": "steady"}


def arrivals(warehouse, seconds):
    """Every package that comes within *seconds*, with all there is to know about it."""
    seen = {}
    for _ in range(warehouse.clock.ticks_in(seconds)):
        warehouse.tick()
        for p in (*warehouse.stock, *warehouse.receiving.waiting):
            seen[p.number] = p.arrived_at, p.deadline, p.item, p.origin, p.destination
    return seen


@pytest.mark.parametrize(
    "change",
    [
        {"robots": {"count": 5}},
        {"methods": ARRIVING | {"placing": "random"}},
        {"methods": ARRIVING | {"assigning": "any", "charging": "eco", "roads": "none"}},
    ],
)
def test_the_same_packages_come_whatever_else_changes(build, change):
    usual = arrivals(build(seed=3, methods=ARRIVING), 40)
    changed = arrivals(build(seed=3, **({"methods": ARRIVING} | change)), 40)
    assert len(usual) > 25
    assert usual == changed


@pytest.mark.parametrize(
    "change",
    [
        {"packages": {"settle_time": 5.0}},
        {"floor": {"robot_map": str(Settings().floor.charger_map)}},  # other ways in, and fewer
        {"chargers": {"count": 40}},
        {"robots": {"count": 30}},
    ],
)
def test_robots_are_the_same_whatever_else_changes(build, run, change):
    """Only where they come in, and how soon, depends on the floor."""

    def robots(**values):
        warehouse = build(seed=3, **values)
        run(warehouse, 30, lambda: len(warehouse.fleet) >= 18)
        return [(r.drain_rate, r.charge_rate) for r in warehouse.fleet]

    assert robots() == robots(**change)[:18]


def test_time_does_not_depend_on_the_tick_rate(quiet, run, driving):
    """A robot takes as long for the same way at 40 ticks a second as at 160."""
    times = []
    for rate in (40, 160):
        warehouse = quiet(
            driving=driving, simulation={"tick_rate": rate}, chargers={"top_up_pressure": 0.0}
        )
        run(warehouse, 0.5)
        (robot,) = warehouse.fleet
        robot.battery, robot.parking = 100.0, (40, 35)
        start = warehouse.clock.now
        run(warehouse, 60, lambda robot=robot: robot.cell == (40, 35))
        times.append(warehouse.clock.now - start)
    assert times[0] == pytest.approx(times[1], rel=0.08)
