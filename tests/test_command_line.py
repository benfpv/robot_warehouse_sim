"""The commands, and the comparison of methods."""

import math
import subprocess
import sys
from random import Random

import pytest

from warehouse_sim import __main__, compare
from warehouse_sim.engine.tally import Score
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
        (["run", "--minutes", "nan"], "--minutes"),
        (["run", "--minutes", "inf"], "--minutes"),
        (["--settings", "nowhere.toml", "run"], "nowhere.toml"),
    ],
)
def test_a_mistake_gives_a_message_and_no_traceback(command, arguments, message):
    code, _, errors = command(*arguments)
    assert code == 2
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
    assert "2 seeds" in out
    assert "flow steady, roads none" in out
    assert "flow throughput, roads none" in out


@pytest.mark.parametrize("program", [["-m", "warehouse_sim"], ["main.py"]])
def test_both_ways_to_start_it(program):
    arguments = [sys.executable, "-B", *program, "run", "--minutes", "0.1", "--seed", "1"]
    done = subprocess.run(arguments, cwd=PROJECT_FOLDER, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "packages due" in done.stdout


# ── Comparing ───────────────────────────────────────────────────────────


def test_every_combination_is_compared():
    picks = compare.combinations(Settings(), ["flow=steady,balanced", "roads"])
    assert len(picks) == 4
    assert {"flow": "balanced", "roads": "none"} in picks


def test_the_way_packages_arrive_cannot_be_compared():
    with pytest.raises(SettingsError, match="'arrivals' cannot be compared"):
        compare.combinations(Settings(), ["arrivals"])


def score_of(on_time):
    return Score(due=100, on_time=on_time, lateness=1.0, collected=100, distance=10.0, energy=5.0)


def variant(name, *shares):
    return compare.Variant({"flow": name}, [score_of(share) for share in shares])


def test_a_difference_is_taken_seed_by_seed():
    """Both do worse with the second seed, but one is always the same bit ahead."""
    best, other = variant("a", 0.95, 0.60, 0.90), variant("b", 0.93, 0.58, 0.88)
    ahead, error = best.ahead_of(other)
    assert ahead == pytest.approx(0.02)
    assert error == pytest.approx(0, abs=1e-9)


def test_only_clear_differences_are_called_clear():
    best = variant("a", 0.95, 0.90, 0.93)
    lines = list(compare.table([best, variant("b", 0.96, 0.88, 0.93), variant("c", 0.5, 0.4, 0.5)]))
    assert "not clear" in lines[2]
    assert "not clear" not in lines[3]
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
        variants.sort(key=lambda v: -v.mean("on_time"))
        lines = list(compare.table(variants))[2:]
        called += any("not clear" not in line for line in lines)
    assert called < 0.07 * rounds
