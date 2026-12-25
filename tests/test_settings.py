"""The settings file: what it can hold, and what it says when something is wrong."""

import dataclasses
import tomllib
from pathlib import Path

import pytest

from warehouse_sim import settings as config
from warehouse_sim.engine.warehouse import Warehouse, methods
from warehouse_sim.settings import Settings, SettingsError


def load(tmp_path, text):
    path = tmp_path / "settings.toml"
    path.write_text(text, encoding="utf-8")
    return config.load(path)


def test_the_file_that_comes_with_it_has_every_setting_with_its_default():
    text = config.DEFAULT_FILE.read_text(encoding="utf-8")
    assert "\n# seed = " in text  # the one that has no value by default
    defaults = dataclasses.asdict(Settings())
    del defaults["seed"]
    assert tomllib.loads(text) == _as_in_a_file(defaults)
    assert config.load() == Settings()


def _as_in_a_file(value):
    """*value* as the settings file of the project has it."""
    if isinstance(value, dict):
        return {name: _as_in_a_file(part) for name, part in value.items()}
    if isinstance(value, Path):
        return value.relative_to(config.PROJECT_FOLDER).as_posix()
    return list(value) if isinstance(value, tuple) else value


def test_a_file_only_needs_what_differs(tmp_path):
    settings = load(tmp_path, "seed = 7\n[robots]\ncount = 30\n")
    assert (settings.seed, settings.robots.count) == (7, 30)
    assert settings.robots.most == Settings().robots.most
    assert settings.chargers == Settings().chargers


def test_paths_in_a_file_start_from_its_folder(tmp_path):
    settings = load(tmp_path, '[floor]\nzone_map = "maps/zones.png"\n')
    assert settings.floor.zone_map == tmp_path / "maps" / "zones.png"
    assert settings.floor.charger_map == Settings().floor.charger_map  # there wherever the file is
    settings = settings.with_values({"packages.items": "mine.csv"})
    assert settings.packages.items == Path("mine.csv")  # from the folder one is in


def test_a_new_kind_starts_from_the_standard_one(tmp_path):
    settings = load(tmp_path, "[robot_types.slow]\nmax_speed = 6\n")
    slow = settings.robot_types["slow"]
    assert slow == dataclasses.replace(settings.robot_types["standard"], max_speed=6.0)


def test_a_new_policy_can_be_used_by_its_name(tmp_path):
    text = "seed = 1\n[flow_policies.flood]\nper_robot = 9\n[methods]\nflow = 'flood'\n"
    warehouse = Warehouse(load(tmp_path, text))
    warehouse.run(5)
    assert warehouse.flow.limit > 9 * 18 * 0.9


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[robots]\ncuont = 3", "robots.cuont"),
        ("[robots]\ncount = 0", "robots.count"),
        ("[robots]\ncount = 61", "robots.count"),
        ("[robots]\ncount = 3.5", "whole number"),
        ("[robots]\ncount = true", "whole number"),
        ("[robots.mix]\nflying = 1", "flying"),
        ("robots = 5", "robots"),
        ("[robot_types.standard]\nmax_speed = 50", "one cell a tick"),
        ("[robot_types.standard]\nstart_battery = [90, 20]", "start_battery"),
        ("[robot_types.standard]\nstart_battery = 90", "2 numbers"),
        ("[charging_policies.eco]\nthreshold = 90", "full_level"),
        ("[dashboard]\nmain_view = [100, 100]", "main_view"),
        ('[log]\nlevel = "LOUD"', "log.level"),
        ("[log]\nfile = 5", "log.file must be text"),
        ("this is not a settings file", "not a valid settings file"),
        ("[planning]\nmoves_per_robot = inf", "planning.moves_per_robot must be a finite number"),
        ("[robot_types.standard]\ndrain_rate = [4, nan]", "drain_rate must be a finite number"),
        ("[planning]\nmoves_per_robot = -1", "moves_per_robot"),
        ("[planning]\ndetour_per_second = -1", "detour_per_second"),
        ("[packages]\nurgent_time = -1", "urgent_time"),
        ("[packages]\nlongest_row = 0", "longest_row"),
        ("[chargers]\ntop_up_below = 98", "top_up_below"),
        ("[chargers]\ntop_up_pressure = -1", "top_up_pressure"),
        ("[zones]\nfull_above = 0.3", "empty_below"),
        ("[zones]\nsmallest = -1", "zones.smallest"),
        ("[robot_types.standard]\nstart_battery = [90, 120]", "start_battery"),
        ("[robot_types.standard]\nbraking = 0", "braking"),
        ("[robot_types.standard]\ncornering = 0", "cornering"),
        ("[robot_types.standard]\nidle_drain = -1", "idle_drain"),
        ("[robot_types.standard]\nloaded_drain = -1", "loaded_drain"),
        ("[charging_policies.eco]\nthreshold_rise = -30", "threshold_rise"),
    ],
)
def test_a_mistake_is_named(tmp_path, text, message):
    with pytest.raises(SettingsError, match=message):
        load(tmp_path, text)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(SettingsError, match=r"nowhere\.toml"):
        config.load(tmp_path / "nowhere.toml")


@pytest.mark.parametrize("job", list(methods(Settings())))
def test_an_unknown_method_is_named_with_those_there_are(job):
    settings = Settings().changed({"methods": {job: "magic"}})
    with pytest.raises(SettingsError, match=f"'magic' for {job}; there is "):
        Warehouse(settings)


@pytest.mark.parametrize(
    ("job", "name"), [(job, name) for job, names in methods(Settings()).items() for name in names]
)
def test_every_method_works(build, run, job, name):
    warehouse = build(methods={job: name}, roads={"first_interval": 1.0})
    run(warehouse, 45)
    assert warehouse.chosen[job] == name
    assert warehouse.tally.collected > 5


def test_values_that_need_each_other_can_be_given_in_any_order():
    settings = Settings().with_values(
        {
            "robots.count": 90,
            "robots.most": 100,
            "robots.mix.big": 1,
            "robot_types.big.max_speed": 9,
        }
    )
    assert (settings.robots.count, settings.robots.most) == (90, 100)
    assert settings.robots.mix == {"big": 1.0}
    assert settings.robot_types["big"].max_speed == 9.0


def test_a_group_cannot_be_a_single_value():
    for values in ({"robots": 5, "robots.count": 3}, {"robots.count": 3, "robots": 5}):
        with pytest.raises(SettingsError, match="robots is a group of settings"):
            Settings().with_values(values)


@pytest.mark.parametrize("text", ["5", "2.5", "[1, 2]", "eco", "a b"])
def test_values_from_the_command_line(text):
    values = {"5": 5, "2.5": 2.5, "[1, 2]": [1, 2]}
    assert config.parsed(text) == values.get(text, text)
