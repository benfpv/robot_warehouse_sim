"""What the README says about files, settings and methods is true."""

import re
import tomllib

import pytest

from warehouse_sim import compare, floors, measure
from warehouse_sim.engine.warehouse import methods
from warehouse_sim.settings import PROJECT_FOLDER, Settings

TEXT = (PROJECT_FOLDER / "README.md").read_text(encoding="utf-8")


def section(title):
    """The part of the README below the heading *title*, up to the next one as large."""
    marks, _ = title.split(" ", 1)
    return re.search(rf"^{re.escape(title)}\n(.*?)(?=^{marks} |\Z)", TEXT, re.M | re.S)[1]


def test_its_examples_of_settings_work():
    examples = re.findall(r"^```toml\n(.*?)^```", TEXT, re.M | re.S)
    assert examples
    for example in examples:
        assert Settings().changed(tomllib.loads(example)) != Settings()


def test_its_list_of_files_is_complete():
    listed = set(re.findall(r"[\w.]+\.\w+(?=[\s,])", section("## Project Structure")))
    package = PROJECT_FOLDER / "warehouse_sim"
    there = {p.name for p in package.rglob("*.py") if "panels" not in p.parts}
    there |= {p.name for p in (PROJECT_FOLDER / "resources").iterdir()}
    there -= {"__init__.py"}
    assert there <= listed
    missing = [n for n in listed if n not in there and not (PROJECT_FOLDER / n).exists()]
    assert missing == []


@pytest.mark.parametrize("job", list(methods(Settings())))
def test_it_explains_every_method_and_marks_the_default(job):
    rows = [row.split("|")[1:-1] for row in section("## Methods").splitlines() if row[:1] == "|"]
    names, inside = [], False
    for row in rows:
        inside = row[0].strip() == f"`{job}`" or (inside and not row[0].strip())
        names += [row[2].strip()] if inside else []
    assert {name.strip("*`") for name in names} == set(methods(Settings())[job])
    default = [name.strip("*`") for name in names if name.startswith("**")]
    assert default == [getattr(Settings().methods, job)]


def rows_of(title, first):
    """The cells of the table below the heading *title* whose first column is called *first*."""
    lines = section(title).split(f"| {first} |", 1)[1].split("\n\n", 1)[0].splitlines()
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def test_its_table_has_what_the_measure_command_measures():
    """The figures in it are only right if they came from that command, line for line."""
    planned = [
        [compare.Variant(pick, []).name, name, compare.arriving(one.settings), each.length]
        for each in measure.MEASUREMENTS
        for name, one in zip(each.floors, each.comparisons(Settings()), strict=True)
        for pick in one.picks
    ]
    rows = rows_of("### What Was Measured", "Compared")
    assert sorted(row[:4] for row in rows) == sorted(planned)
    assert {len(row) for row in rows} == {len(measure.HEADINGS)}


@pytest.mark.parametrize("job", [job for job in methods(Settings()) if job != "arrivals"])
def test_every_method_is_measured(job):
    """So that a default is never only said to be the best one."""
    comparisons = [one for each in measure.MEASUREMENTS for one in each.comparisons(Settings())]
    measured = {pick.get(f"methods.{job}") for one in comparisons for pick in one.picks}
    assert set(methods(Settings())[job]) <= measured


def test_it_lists_every_floor():
    rows = rows_of("### What Was Measured", "Floor")
    assert [row[0].strip("`") for row in rows] == list(floors.FLOORS)
    for name, size, robots, chargers, *_ in rows:
        plan = floors.on(Settings(), name.strip("`"))
        assert size == f"{plan.floor.width} by {plan.floor.height}"
        assert (robots, chargers) == (str(plan.robots.count), str(plan.chargers.count))


def test_its_links_to_its_own_headings_work():
    headings = re.findall(r"^#+ (.+)$", TEXT, re.M)
    anchors = {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings}
    for link in re.findall(r"\]\(#([^)]+)\)", TEXT):
        assert link in anchors
