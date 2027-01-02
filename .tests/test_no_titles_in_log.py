"""Recall writes no window titles or app names into talon.log.

Under Talon, print goes to talon.log, and so does the error an action raises.
Recall printed the app name and the start of the window title at every focus
change, every window save and every diagnostics run. The app switcher named the
window, the app or the spoken text in its errors. So whatever a browser tab or
message window showed in its title ended up in the log.
"""

import importlib
import importlib.util
import itertools
import sys
import traceback
import types
from pathlib import Path

import pytest

from test_overlay_perf import (  # noqa: F401
    PKG_NAME,
    REPO_ROOT,
    FakeApp,
    FakeSkiaCanvas,
    FakeWindow,
    env,
)

TITLE = "Statement for account 4417 - Example Bank"
APP = "Example Browser"
# Words, not the whole texts: a log line may hold only the start of a title.
PRIVATE_WORDS = ("statement", "account", "browser")


@pytest.fixture
def recall(env, monkeypatch, tmp_path):  # noqa: F811
    """The focus, save and diagnostics modules, with one unsaved bank window in front."""
    env.focus = importlib.import_module(f"{PKG_NAME}.recall")
    env.save = importlib.import_module(f"{PKG_NAME}.recall_save")
    env.diag = importlib.import_module(f"{PKG_NAME}.recall_diag")
    env.state = env.mods["recall_state"]
    # The default path is the checkout's own saved_windows.json.
    monkeypatch.setattr(env.state, "STORAGE_FILE", tmp_path / "saved_windows.json")
    monkeypatch.setattr(env.state, "_persistent_highlight_enabled", True)
    env.window = FakeWindow(4242, TITLE)
    env.app = FakeApp(APP, [env.window], env.counters)
    env.app.pid = 8810
    env.app.exe = f"/Applications/{APP}.app/Contents/MacOS/{APP}"
    env.ui.set_apps([env.app])
    env.ui._active = env.window
    return env


@pytest.fixture(
    params=["core/app_switcher/app_switcher.py", ".scripts/app_switcher.sanitized.py"]
)
def load_switcher(request, recall, monkeypatch):
    """Call it with a platform to load the app switcher.

    Runs each test on both copies: the sync script overwrites the first with the second.
    """

    def load(platform):
        monkeypatch.setattr(sys.modules["talon"].app, "platform", platform)
        spec = importlib.util.spec_from_file_location(
            "app_switcher_under_test", Path(REPO_ROOT, request.param)
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load


@pytest.fixture
def stuck_switcher(load_switcher, recall, monkeypatch):
    """The app switcher while another app stays in front, whatever gets focused."""
    other = FakeWindow(4343, "Inbox")
    FakeApp("Example Mail", [other], recall.counters)
    recall.ui._active = other
    switcher = load_switcher("mac")
    # Each look at the clock is a second later, so the one-second wait ends at once.
    clock = types.SimpleNamespace(perf_counter=itertools.count().__next__)
    monkeypatch.setattr(switcher, "time", clock)
    return switcher


def _log_error_of(action, *args):
    """Run an action that must fail, and log its error as Talon does."""
    with pytest.raises(RuntimeError) as error:
        action(*args)
    # No stack frames: their file paths belong to the checkout, not to the error.
    traceback.print_exception(error.value, limit=0)


def _assert_log_is_private(capsys, *more_private_words):
    """Check everything logged so far, and return it."""
    captured = capsys.readouterr()
    log = captured.out + captured.err
    private = (*PRIVATE_WORDS, *more_private_words)
    assert [word for word in private if word.lower() in log.lower()] == []
    return log


def test_focus_change_logs_no_title_or_app(recall, capsys):
    recall.state.saved_windows["bank"] = {
        "id": 4242, "app": APP, "title": TITLE, "path": None, "aliases": [],
    }

    recall.focus._on_focus_change(recall.window)

    assert recall.mods["recall_overlay_persistent"]._persistent_name == "bank"
    _assert_log_is_private(capsys)


def test_saving_a_window_logs_no_title_or_app(recall, capsys):
    recall.save.Actions.save_window("bank")

    assert recall.state.saved_windows["bank"]["title"] == TITLE
    assert recall.state.saved_windows["bank"]["app"] == APP
    _assert_log_is_private(capsys)


def test_saving_a_window_under_a_second_name_logs_no_title_or_app(recall, capsys):
    recall.save.Actions.save_window("bank")
    capsys.readouterr()

    recall.save.Actions.save_window("money")

    assert recall.state.saved_windows["bank"]["aliases"] == ["money"]
    _assert_log_is_private(capsys)


def test_diagnostics_log_no_title_or_app(recall, capsys):
    persistent = recall.mods["recall_overlay_persistent"]
    recall.save.Actions.save_window("bank")
    persistent.show_persistent_highlight(recall.window, "bank")
    persistent.on_draw_persistent(FakeSkiaCanvas())
    persistent._rebuild_click_canvases()
    capsys.readouterr()

    recall.diag.Actions.recall_diag()

    log = _assert_log_is_private(capsys)
    assert "Active window: 4242" in log
    assert "[PASS] bank" in log
    assert "chain=OK -> window 4242" in log


def test_window_that_stays_behind_is_logged_by_id(stuck_switcher, recall, capsys):
    _log_error_of(stuck_switcher.Actions.switcher_focus_window, recall.window)

    assert "Can't focus window 4242" in _assert_log_is_private(capsys)


def test_app_that_stays_behind_is_logged_by_pid(stuck_switcher, recall, capsys):
    _log_error_of(stuck_switcher.Actions.switcher_focus_app, recall.app)

    assert "Can't focus app with pid 8810" in _assert_log_is_private(capsys)


@pytest.mark.parametrize("name, reason", [
    (APP, "App not running"),
    ("see you at the clinic", "App not running"),
    ("TV", "less than 3 chars"),
], ids=["app that quit", "spoken text", "short spoken text"])
def test_app_that_is_not_running_is_logged_without_its_name(
    load_switcher, recall, capsys, name, reason
):
    switcher = load_switcher("mac")
    switcher.update_running_list()
    recall.ui.set_apps([])

    _log_error_of(switcher.Actions.get_running_app, name)

    assert reason in _assert_log_is_private(capsys, name)


def test_unreadable_linux_application_file_is_logged_without_its_name(
    load_switcher, tmp_path, capsys
):
    switcher = load_switcher("linux")
    switcher.linux_application_directories = [str(tmp_path)]
    (tmp_path / "example-mail.desktop").write_text(
        "[Desktop Entry]\nName=Example Mail\nExec=/usr/bin/example-mail\n"
    )
    (tmp_path / "example-browser.desktop").write_text(
        "[Desktop Entry]\nName=Example Browser\nDBusActivatable=true\n"
    )

    assert switcher.get_apps() == {"Example Mail": "/usr/bin/example-mail"}

    log = _assert_log_is_private(capsys)
    assert "skipped parsing an application file (KeyError)" in log
