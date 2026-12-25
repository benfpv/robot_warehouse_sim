"""The commands, and the comparison of methods."""

import math
import re
import subprocess
import sys
from random import Random

import pytest

from warehouse_sim import __main__, compare, floors, measure
from warehouse_sim.engine.tally import Score
from warehouse_sim.engine.warehouse import Warehouse
from warehouse_sim.settings import PROJECT_FOLDER, Settings, SettingsError


@pytest.fixture
def command(monkeypatch, capsys):
    """Runs a command, and gives its exit code, what it printed, and its messages."""

    def run(*arguments):
        monkeypatch.setattr(sys, "argv", ["warehouse_sim", *arguments])
        code = __main__.main()
        printed = capsys.readouterr()
        return code, printed.out, printed.err

    return run


def test_a_run_prints_the_same_score_for_the_same_seed(command):
    results = [command("run", "--minutes", "0.5", "--seed", "4") for _ in range(2)]
    assert [code for code, _, _ in results] == [0, 0]
    first, second = (out.split("\n", 1) for _, out, _ in results)
    assert first[0].startswith("seed 4, 0.5 simulated minutes")
    assert "on time" in first[1]
    assert first[1] == second[1]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["run", "--set", "robots.cuont=3"], "robots.cuont"),
        (["run", "--set", "robots.count"], "NAME=VALUE"),
        (["run", "--minutes", "0"], "--minutes"),
        (["run", "--settings", "nowhere.toml"], "nowhere.toml"),
        (["run", "--set", "packages.items=nowhere.csv"], "nowhere.csv"),
        (["run", "--set", "methods.flow=magic"], "magic"),
        (["compare", "magic"], "magic"),
        (["compare", "flow=magic"], "magic"),
        (["compare", "flow", "--seeds", "0"], "--seeds"),
        (["compare", "flow", "--workers", "0"], "--workers"),
        (["compare", "flow", "--floors", "moon"], "moon"),
        (["compare", "packages.longest_row"], "packages.longest_row=1,2"),
        (["compare", "packages.longest_row=3,0"], "packages.longest_row"),
        (["compare", "packages.longest=3"], "packages.longest"),
        (["measure", "--workers", "0"], "--workers"),
        (["speed", "--seconds", "0"], "--seconds"),
        (["run", "--minutes", "nan"], "--minutes"),
        (["run", "--minutes", "inf"], "--minutes"),
        (["--settings", "nowhere.toml", "run"], "nowhere.toml"),
    ],
)
def test_a_mistake_gives_a_message_and_no_traceback(command, arguments, message):
    code, out, errors = command(*arguments)
    assert (code, out) == (2, "")
    assert errors.startswith("error: ")
    assert message in errors


def test_options_can_stand_before_the_command_and_after_it():
    def read(*arguments):
        settings = __main__._settings(__main__._arguments().parse_args(arguments))
        return settings.seed, settings.robots.count, settings.chargers.count

    first, second = ("--set", "robots.count=7"), ("--set", "chargers.count=3")
    for command in ("run", "compare"):
        job = ("flow",) if command == "compare" else ()
        assert read("--seed", "4", *first, command, *job, *second) == (4, 7, 3)
        assert read(*first, *second, command, *job, "--seed", "4") == (4, 7, 3)
        assert read(command, *job, *first, *second) == (None, 7, 3)
        assert read(*first, command, *job, "--set", "robots.count=9")[1] == 9
    assert read(*first, "--seed", "4") == (4, 7, 10)


def test_a_settings_file_can_be_anywhere(command, tmp_path):
    file = tmp_path / "mine.toml"
    file.write_text("seed = 9\n[robots]\ncount = 5\n", encoding="utf-8")
    code, out, errors = command("run", "--minutes", "0.1", "--settings", str(file))
    assert (code, errors) == (0, "")
    assert out.startswith("seed 9,")


def test_a_comparison_from_the_command_line(command):
    arguments = ("compare", "flow=steady,throughput", "roads=none", "--minutes", "0.3")
    code, out, _ = command(*arguments, "--seeds", "2", "--workers", "2")
    assert code == 0
    assert "seeds: 2, with 0.3 simulated minutes each" in out
    assert "packages arrive when there is room" in out
    assert "18 robots" in out
    assert "flow steady, roads none" in out
    assert "flow throughput, roads none" in out


def test_a_comparison_on_several_floors(command):
    """Each has a heading, which leaves out what is different in every line below it."""
    arguments = ("compare", "robots.count=3,5", "--floors", "supplied,small", "--minutes", "0.1")
    code, out, _ = command(*arguments, "--seeds", "1", "--workers", "2")
    assert code == 0
    assert "supplied: 80 cells wide, 70 cells high, 10 chargers\n" in out
    assert "small: 40 cells wide, 36 cells high, 10 chargers\n" in out
    assert len(re.findall(r"^robots\.count [35] +0\.0 +none due ", out, re.M)) == 4


def test_the_measure_command(command, monkeypatch):
    """It prints the README's table: the same headings, and a line for each variant."""
    one = measure.Measurement(("roads",), ("supplied", "small"), seeds=1, minutes=0.1)
    monkeypatch.setattr(measure, "MEASUREMENTS", (one,))
    code, out, _ = command("measure", "--workers", "2")
    heading, line, *rows = out.splitlines()
    assert code == 0
    assert f"{heading}\n{line}\n" in (PROJECT_FOLDER / "README.md").read_text(encoding="utf-8")
    starts = [f"| roads {name} | {floor} |" for floor in one.floors for name in ("grow", "none")]
    assert [row[: len(start)] for row, start in zip(rows, starts, strict=True)] == starts


def test_the_speed_command(command):
    code, out, _ = command("speed", "--seconds", "0.5", "--set", "robots.count=2")
    assert code == 0
    assert "2 robots" in out
    assert "of 40 ticks a second" in out


@pytest.mark.parametrize("program", [["-m", "warehouse_sim"], ["main.py"]])
def test_both_ways_to_start_it(program):
    arguments = [sys.executable, "-B", *program, "run", "--minutes", "0.1", "--seed", "1"]
    done = subprocess.run(arguments, cwd=PROJECT_FOLDER, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "packages due" in done.stdout


# ── Comparing ───────────────────────────────────────────────────────────


def test_every_combination_is_compared():
    choices = ["flow=steady,balanced", "methods.roads", "packages.longest_row=2,3"]
    picks = compare.combinations(Settings(), choices)
    assert len(picks) == 8
    pick = {"methods.flow": "balanced", "methods.roads": "none", "packages.longest_row": 2}
    assert pick in picks


def test_a_comparison_runs_what_it_says():
    """As in the window unless told otherwise, on its floor, with the same seeds for everything."""
    settings = floors.on(Settings(seed=7), "small")
    picks = compare.combinations(settings, ["driving", "robots.count=4"])
    runs = compare.Comparison(settings, picks, seeds=2, minutes=1).runs()
    said = [(run.methods.driving, run.seed) for run in runs]
    assert said == [("cells", 7), ("cells", 8), ("curves", 7), ("curves", 8)]
    for run in runs:
        assert run.methods.arrivals == Settings().methods.arrivals
        assert (run.floor.width, run.robots.count) == (40, 4)


def test_a_floor_is_the_same_whatever_else_is_set():
    changed = Settings().changed({"floor": {"width": 99, "zone_map": "none"}, "seed": 3})
    for name in floors.FLOORS:
        usual, other = floors.on(Settings(), name), floors.on(changed, name)
        assert (usual.floor, usual.robots, usual.chargers) == (
            other.floor,
            other.robots,
            other.chargers,
        )
    assert floors.on(Settings(), "supplied") == Settings()


@pytest.mark.parametrize("name", floors.FLOORS)
def test_a_floor_has_as_much_on_it_as_it_says(name):
    """A map can have too few places for all chargers."""
    settings = floors.on(Settings(seed=1), name)
    warehouse = Warehouse(settings)
    warehouse.run(5)
    counts = settings.chargers.count, settings.robots.count
    assert (len(warehouse.chargers), len(warehouse.fleet)) == counts


def test_the_way_packages_arrive_cannot_be_compared():
    with pytest.raises(SettingsError, match="'arrivals' cannot be compared"):
        compare.combinations(Settings(), ["arrivals"])


def score_of(on_time, turns=4.0, collected=100):
    """The score of a run of a minute, in which every package due was collected."""
    return Score(
        on_time_per_minute=on_time * collected,
        due=collected,
        on_time=on_time,
        lateness=1.0,
        collected=collected,
        collected_per_minute=collected,
        distance=10.0,
        turns=turns,
        energy=5.0,
    )


def variant(name, *shares):
    return compare.Variant({"methods.flow": name}, [score_of(share) for share in shares])


def test_a_difference_is_taken_seed_by_seed():
    """Both do worse with the second seed, but one is always the same bit ahead."""
    best, other = variant("a", 0.95, 0.60, 0.90), variant("b", 0.93, 0.58, 0.88)
    ahead, error = best.ahead_of(other)
    assert ahead == pytest.approx(2)
    assert error == pytest.approx(0, abs=1e-9)


def test_the_best_gets_the_most_packages_out_on_time():
    """Neither the most of all, nor the largest share of a few."""
    comparison = compare.Comparison(Settings(), [{"methods.flow": n} for n in "abc"], 1, 1)
    few, most_on_time, late = score_of(1.0, collected=60), score_of(0.9), score_of(0.4, 4.0, 140)
    variants = comparison.variants([few, late, most_on_time])
    assert [v.name for v in variants] == ["flow c", "flow a", "flow b"]
    rows = list(compare.table(variants))
    assert [row[1] for row in rows] == ["90.0", "60.0", "56.0"]
    assert [row[-1] for row in rows] == ["", "30.0", "34.0"]


def test_every_figure_is_under_its_name():
    """So what a method does worse can be seen beside what it does better."""
    variants = [
        compare.Variant({"methods.routes": name}, [score_of(0.9, turns), score_of(0.9, turns + 1)])
        for name, turns in (("smooth", 6.0), ("fastest", 13.0))
    ]
    header, *lines = compare.lined_up(variants)
    assert lines[0].startswith("routes smooth ")
    end = header.index("turns") + len("turns")
    assert [line[:end].split()[-1] for line in lines] == ["6.5", "13.5"]
    assert "turns              6.0 for each package" in compare.describe(score_of(0.9, 6.0))


def test_only_clear_differences_are_called_clear():
    best = variant("a", 0.95, 0.90, 0.93)
    rows = list(compare.table([best, variant("b", 0.96, 0.88, 0.93), variant("c", 0.5, 0.4, 0.5)]))
    assert "not clear" in rows[1][-1]
    assert "not clear" not in rows[2][-1]
    assert math.isinf(variant("a", 0.9).ahead_of(variant("b", 0.8))[1])  # one seed says nothing


@pytest.mark.parametrize("seeds", [2, 3, 5, 10])
@pytest.mark.parametrize("methods", [2, 4])
def test_methods_that_are_equal_are_seldom_called_different(seeds, methods):
    """However few seeds there are, and however many methods."""
    chance, rounds, called = Random(1), 1000, 0
    for _ in range(rounds):
        hard = [chance.gauss(0.9, 0.05) for _ in range(seeds)]
        variants = [
            variant(str(i), *(share + chance.gauss(0, 0.01) for share in hard))
            for i in range(methods)
        ]
        variants.sort(key=lambda v: -v.mean("on_time_per_minute"))
        others = list(compare.table(variants))[1:]
        called += any("not clear" not in row[-1] for row in others)
    assert called < 0.07 * rounds
