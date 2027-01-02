"""The user's saved window list never travels with the package.

Saved windows carry window titles and folder paths, so the list must not ship
in a clone, and saving a window must not offer the file to git.
"""

import importlib
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from test_overlay_perf import REPO_ROOT, env  # noqa: F401

CLONE_PKG = "recall_fresh_clone"


def _git(*args, cwd):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def fresh_clone(tmp_path):
    """A new repository holding only the files git tracks here."""
    if not (Path(REPO_ROOT) / ".git").exists() or not shutil.which("git"):
        pytest.skip("needs a git checkout")
    clone = tmp_path / "recall"
    for name in _git("ls-files", "-z", cwd=REPO_ROOT).split("\0"):
        source = Path(REPO_ROOT) / name
        if name and source.is_file():
            target = clone / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    _git("init", "-q", cwd=clone)
    _git("add", "-A", "-f", cwd=clone)
    _git(
        "-c", "user.name=Test", "-c", "user.email=test@example.com",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", "clone", cwd=clone,
    )
    return clone


@pytest.fixture
def recall_in_clone(env, fresh_clone, monkeypatch):  # noqa: F811
    """Recall's state and save action, loaded from the clone as Talon loads them."""
    pkg = types.ModuleType(CLONE_PKG)
    pkg.__path__ = [str(fresh_clone)]
    monkeypatch.setitem(sys.modules, CLONE_PKG, pkg)
    yield types.SimpleNamespace(
        state=importlib.import_module(f"{CLONE_PKG}.recall_state"),
        save=importlib.import_module(f"{CLONE_PKG}.recall_save").Actions,
    )
    for name in [n for n in sys.modules if n.startswith(CLONE_PKG + ".")]:
        del sys.modules[name]


def test_fresh_clone_starts_empty_and_keeps_the_first_save_out_of_git(
    fresh_clone, recall_in_clone
):
    recall_in_clone.state.load_saved_windows()
    assert recall_in_clone.state.saved_windows == {}
    assert recall_in_clone.state.archived_windows == {}

    recall_in_clone.save.save_window("edgar")

    saved = json.loads((fresh_clone / "saved_windows.json").read_text())
    assert saved["edgar"]["title"] == "alpha-term"
    _git("add", "-A", cwd=fresh_clone)
    assert _git("status", "--porcelain", "--", "saved_windows.json", cwd=fresh_clone) == ""


def test_example_list_loads(fresh_clone, recall_in_clone):
    shutil.copyfile(
        fresh_clone / "saved_windows.example.json", fresh_clone / "saved_windows.json"
    )

    recall_in_clone.state.load_saved_windows()

    assert set(recall_in_clone.state.saved_windows) == {"editor", "browser", "notes"}
    assert set(recall_in_clone.state.archived_windows) == {"old-window"}
