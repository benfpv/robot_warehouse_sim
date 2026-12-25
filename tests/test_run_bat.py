"""Starting it with run.bat, on a computer that has the packages and on one that does not."""

import os
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

import pytest

from warehouse_sim.settings import PROJECT_FOLDER

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="run.bat is for Windows")

FILE = PROJECT_FOLDER / "run.bat"
QUESTION = "Press Enter to download them"


def start(folder, *arguments, python, typed=None, **variables):
    """Run the run.bat in *folder* where *python* is the only one, and type *typed*, if anything."""
    windows = Path(os.environ["SYSTEMROOT"]) / "System32"
    surroundings = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PIP_", "PY"))}
    surroundings |= {"PATH": f"{python.parent};{windows}", "PIP_NO_INDEX": "1", **variables}
    line = f'"{windows / "cmd.exe"}" /d /s /c ""{folder / "run.bat"}" {" ".join(arguments)}"'
    given = {"stdin": subprocess.DEVNULL} if typed is None else {"input": typed}
    return subprocess.run(
        line, env=surroundings, cwd=windows, capture_output=True, text=True, timeout=120, **given
    )


@pytest.fixture
def folder(tmp_path):
    """A folder with an awkward name, and in it run.bat with a small program to start."""
    folder = tmp_path / "Robots & more (1)"
    folder.mkdir()
    shutil.copy(FILE, folder)
    (folder / "main.py").write_text(
        "import sys, cv2\nprint('started with', cv2.NAME, sys.argv[1:])\nsys.exit(len(sys.argv))\n",
        encoding="utf-8",
    )
    (folder / "requirements.txt").write_text("numpy>=1\nopencv-python>=4\n", encoding="utf-8")
    return folder


@pytest.fixture
def bare(tmp_path):
    """A Python without any packages."""
    venv.create(tmp_path / "bare")
    return tmp_path / "bare" / "Scripts" / "python.exe"


@pytest.fixture
def packages(tmp_path):
    """A folder to install from, with stand-ins for the packages, so that nothing is downloaded."""
    shelf = tmp_path / "packages"
    shelf.mkdir()
    for name, module in (("numpy", "numpy"), ("opencv_python", "cv2")):
        about = f"{name}-9.0.dist-info"
        with zipfile.ZipFile(shelf / f"{name}-9.0-py3-none-any.whl", "w") as wheel:
            wheel.writestr(f"{module}.py", "NAME = 'a stand-in'\n")
            wheel.writestr(
                f"{about}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: 9.0\n"
            )
            wheel.writestr(
                f"{about}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
            )
            wheel.writestr(f"{about}/RECORD", "")
    return shelf


def test_it_starts_the_real_program():
    done = start(
        PROJECT_FOLDER, "run", "--minutes", "0.1", "--seed", "1", python=Path(sys.executable)
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "packages due" in done.stdout


def test_it_installs_the_packages_once_when_told_to(folder, bare, packages):
    links = {"PIP_FIND_LINKS": packages.as_uri()}  # an address, as this is split at spaces
    done = start(folder, python=bare, typed="\n\n", **links)
    assert QUESTION in done.stdout
    assert "started with a stand-in []" in done.stdout, done.stdout + done.stderr
    assert done.returncode == 1  # what the program ended with
    again = start(folder, "--seed", "7", python=bare)
    assert again.stdout == "started with a stand-in ['--seed', '7']\n"
    assert (again.returncode, again.stderr) == (3, "")


def test_it_installs_nothing_unasked(folder, bare):
    done = start(folder, python=bare)
    assert QUESTION in done.stdout
    assert (done.returncode, done.stderr) == (1, "")
    assert not (folder / ".venv").exists()


def test_it_says_so_when_installing_fails_and_asks_again(folder, bare):
    for _ in range(2):
        done = start(folder, python=bare, typed="\n\n")
        assert QUESTION in done.stdout
        assert "could not be installed" in done.stdout
        assert "started" not in done.stdout
        assert done.returncode == 1


def test_it_says_so_when_there_is_no_python(folder, tmp_path):
    done = start(folder, python=tmp_path / "python.exe")
    assert "needs Python 3.11 or newer" in done.stdout
    assert (done.returncode, done.stderr) == (1, "")


def test_its_lines_end_as_windows_needs():
    """With other line ends, cmd can miss a label and go on in the wrong place."""
    text = FILE.read_bytes()
    assert text.count(b"\n") == text.count(b"\r\n") > 0
