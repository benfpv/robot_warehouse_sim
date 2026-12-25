"""The loop that keeps the speed, on a made-up clock and screen."""

import logging
from itertools import pairwise

import pytest

from warehouse_sim import log
from warehouse_sim.dashboard import screen as screen_module
from warehouse_sim.dashboard import speed, window
from warehouse_sim.dashboard.dashboard import Dashboard
from warehouse_sim.dashboard.screen import Screen, ScreenError
from warehouse_sim.settings import Settings


class Computer:
    """A clock that only moves when something takes time, and a screen that closes after a while."""

    def __init__(self, dashboard, closes_after, tick_takes=0.0, draw_takes=0.0):
        self.now, self.closes_after, self.shown = 0.0, closes_after, 0
        self.events = {}  # what happens, by the time it does; what that returns is a key
        self.looks = [0.0]  # the times it looked for a key
        self.moments = []  # what each picture showed, in ticks since the start
        self._tick, self._tick_takes, self._draw_takes = dashboard.tick, tick_takes, draw_takes
        dashboard.tick, dashboard.draw = self.tick, self.draw
        self.dashboard = dashboard

    def tick(self):
        self.now += self._tick_takes
        self._tick()

    def draw(self, since_tick):
        assert 0.0 <= since_tick <= 1.0
        self.moments.append(self.dashboard.warehouse.clock.ticks + since_tick)
        self.now += self._draw_takes

    def timer(self):
        return self.now

    def sleep(self, seconds):
        assert seconds > 0
        self.now += seconds

    @property
    def is_open(self):
        return self.now < self.closes_after

    def show(self, picture):
        self.shown += 1

    def key(self):
        self.looks.append(self.now)
        due = [time for time in self.events if time <= self.now]
        return self.events.pop(due[0])() if due else None

    def run(self):
        window.run(self.dashboard, self, self.timer, self.sleep)
        return self.dashboard.warehouse.clock.ticks


@pytest.fixture
def watch(quiet):
    def make(closes_after=10.0, settings=None, **values):
        return Computer(Dashboard(quiet(**(settings or {}))), closes_after, **values)

    return make


@pytest.mark.parametrize("speed", [0.5, 1.0, 4.0])
def test_the_simulation_keeps_its_speed(watch, speed):
    computer = watch(settings={"simulation": {"speed": speed}})
    assert computer.run() == pytest.approx(400 * speed, abs=3)
    assert computer.shown == pytest.approx(300, abs=3)
    assert computer.dashboard.ticks_per_second == pytest.approx(40 * speed, rel=0.05)


@pytest.mark.parametrize("redraws", [15, 30, 60])
def test_every_picture_is_as_much_later_as_the_one_before(watch, redraws):
    """A robot would move in jerks if some pictures were two ticks apart, and others one."""
    computer = watch(settings={"dashboard": {"redraws": redraws}})
    computer.run()
    later = [b - a for a, b in pairwise(computer.moments[3:])]
    assert later == pytest.approx([40 / redraws] * len(later), abs=0.01)


def test_slow_drawing_does_not_slow_the_simulation(watch):
    computer = watch(draw_takes=0.05, settings={"dashboard": {"redraws": 60}})
    assert computer.run() == pytest.approx(400, abs=5)


def test_a_computer_that_is_too_slow_runs_it_slower_but_still_draws(watch):
    computer = watch(tick_takes=0.1, draw_takes=0.02)
    ticks = computer.run()
    assert 60 < ticks < 100
    assert computer.shown > 60
    assert computer.dashboard.ticks_per_second == pytest.approx(ticks / 10, rel=0.1)


def test_after_a_pause_it_does_not_rush(watch):
    computer = watch()
    computer.events[2.0] = lambda: computer.sleep(5.0)
    assert computer.run() == pytest.approx((10 - 5 + 0.25) * 40, abs=5)


def test_the_redraw_limit_can_change_while_it_runs(watch):
    computer = watch()
    computer.events[5.0] = lambda: setattr(computer.dashboard.view, "redraws", 60)
    assert computer.run() == pytest.approx(400, abs=3)
    assert computer.shown == pytest.approx(5 * 30 + 5 * 60, abs=6)


def test_the_mouse_and_keys_are_looked_at_often_even_when_it_is_too_slow(watch):
    computer = watch(tick_takes=0.05, settings={"dashboard": {"redraws": 1}})
    computer.run()
    assert max(b - a for a, b in pairwise(computer.looks)) < 0.1


def test_escape_ends_it_at_once(watch):
    computer = watch(closes_after=100.0)
    computer.events[3.0] = lambda: 27
    computer.run()
    assert computer.now == pytest.approx(3.0, abs=0.1)


@pytest.mark.parametrize(
    ("draw_takes", "pictures", "gap"),
    [(0.0, 30, 1 / 30), (0.1, 5, 0.2)],  # at most half of the time goes to drawing
)
def test_the_speed_command_sees_how_much_gets_done(monkeypatch, draw_takes, pictures, gap):
    now = [100.0]

    def wait(seconds):
        now[0] += seconds

    monkeypatch.setattr(Dashboard, "draw", lambda *_: wait(draw_takes))
    found = speed.measure(Settings(seed=1), 10.0, timer=lambda: now[0], sleep=wait)
    assert (found.ticks_wanted, found.pictures_wanted) == (40, 30)
    assert found.ticks == pytest.approx(40, rel=0.02)
    assert found.pictures == pytest.approx(pictures, rel=0.05)
    assert found.longest_gap == pytest.approx(gap, abs=0.03)


# ── The screen and the log ──────────────────────────────────────────────


def test_without_a_screen_there_is_a_message(monkeypatch):
    def fail(*_):
        raise screen_module.cv2.error("no window system")

    monkeypatch.setattr(screen_module.cv2, "namedWindow", fail)
    with pytest.raises(ScreenError, match="run command"):
        Screen("name", (10, 10), lambda *_: None)


@pytest.fixture
def logger():
    """The logger of the package, as it was before."""
    logger = logging.getLogger("warehouse_sim")
    handlers, level = list(logger.handlers), logger.level
    yield logger
    for handler in [h for h in logger.handlers if h not in handlers]:
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(level)


def test_the_log_says_what_happened(build, tmp_path, logger):
    path = tmp_path / "run.log"
    warehouse = build(log={"file": str(path)})
    log.start(warehouse.settings)
    warehouse.use("flow", "steady")
    text = path.read_text(encoding="utf-8")
    assert "INFO" in text
    assert "flow: steady" in text


@pytest.mark.parametrize("open_elsewhere", [False, True])
def test_a_full_log_loses_nothing(build, tmp_path, logger, capsys, monkeypatch, open_elsewhere):
    """Also when a second window has it open, and Windows does not let it be renamed."""
    monkeypatch.setattr(log, "_LARGEST", 4000)
    path = tmp_path / "run.log"
    log.start(build(log={"file": str(path)}).settings)
    other = open(path, encoding="utf-8") if open_elsewhere else None  # noqa: SIM115
    try:
        for number in range(100):
            logger.info("line %d", number)
    finally:
        if other:
            other.close()
    text = "".join(file.read_text(encoding="utf-8") for file in tmp_path.iterdir())
    assert all(f"line {number}\n" in text for number in range(100))
    assert "Traceback" not in capsys.readouterr().err


def test_a_log_that_cannot_be_written_does_not_stop_it(build, tmp_path, logger, capsys):
    settings = build(log={"file": str(tmp_path / "missing" / "run.log")}).settings
    log.start(settings)
    assert "no log is kept" in capsys.readouterr().err
