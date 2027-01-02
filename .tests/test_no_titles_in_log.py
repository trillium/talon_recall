"""Recall writes no window titles or app names into talon.log.

Under Talon, print goes to talon.log. Recall printed the app name and the start
of the window title at every focus change and every window save, so whatever a
browser tab or message window showed in its title ended up in the log.
"""

import importlib
import sys

import pytest

from test_overlay_perf import PKG_NAME, FakeApp, FakeWindow, env  # noqa: F401

TITLE = "Statement for account 4417 - Example Bank"
APP = "Example Browser"


@pytest.fixture
def recall(env, monkeypatch, tmp_path):  # noqa: F811
    """The focus and save modules, with one unsaved bank window in front."""
    # recall.py registers on_ready at import; the shared fake app has no register.
    monkeypatch.setattr(
        sys.modules["talon"].app, "register", lambda *a: None, raising=False
    )
    env.focus = importlib.import_module(f"{PKG_NAME}.recall")
    env.save = importlib.import_module(f"{PKG_NAME}.recall_save")
    env.state = env.mods["recall_state"]
    # The default path is the checkout's own saved_windows.json.
    monkeypatch.setattr(env.state, "STORAGE_FILE", tmp_path / "saved_windows.json")
    monkeypatch.setattr(env.state, "_persistent_highlight_enabled", True)
    env.window = FakeWindow(4242, TITLE)
    env.ui.set_apps([FakeApp(APP, [env.window], env.counters)])
    env.ui._active = env.window
    return env


def _assert_log_is_private(capsys):
    captured = capsys.readouterr()
    log = captured.out + captured.err
    assert TITLE not in log
    assert APP not in log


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
