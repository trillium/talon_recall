"""recall-set-path edits the list of the package it ships in.

The README installs the package at ~/.talon/user/recall, and Recall keeps
saved_windows.json in the package directory, wherever that is.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _install(package_dir):
    package_dir.mkdir(parents=True)
    shutil.copy2(ROOT / "recall-set-path", package_dir)
    shutil.copyfile(
        ROOT / "saved_windows.example.json", package_dir / "saved_windows.json"
    )
    return package_dir


def _saved_paths(package_dir):
    data = json.loads((package_dir / "saved_windows.json").read_text())
    return {name: data[name]["path"] for name in ("editor", "browser", "notes")}


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def clone(home):
    return _install(home / ".talon/user/recall")


def _run(script, *args, home, cwd):
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd,
        env={**os.environ, "HOME": str(home), "USERPROFILE": str(home)},
        capture_output=True,
        text=True,
    )


def test_readme_clone_changes_its_own_list_only(home, clone):
    other = _install(home / ".talon/user/trillium_talon/plugin/recall")

    result = _run(
        clone / "recall-set-path", "editor", "/srv/new-project", home=home, cwd=home
    )

    assert result.returncode == 0, result.stderr
    assert _saved_paths(clone) == {
        "editor": "/srv/new-project",
        "browser": "/",
        "notes": "/Users/username/Documents/notes",
    }
    assert _saved_paths(other)["editor"] == "/Users/username/code/my-project"


def test_link_on_the_path_reaches_the_clone(home, clone):
    link = home / "bin/recall-set-path"
    link.parent.mkdir()
    try:
        link.symlink_to(clone / "recall-set-path")
    except OSError:
        pytest.skip("this system does not allow symlinks")

    result = _run(link, "editor", "/srv/new-project", home=home, cwd=home)

    assert result.returncode == 0, result.stderr
    assert _saved_paths(clone)["editor"] == "/srv/new-project"
