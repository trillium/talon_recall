"""Dictated words stay out of talon.log.

Under Talon, print goes to talon.log. The dictation, clear, go and two-step
naming actions printed the words they were given, so everything the user
dictated was kept in a plain text log.
"""

import importlib
import sys
import types

import pytest

from test_overlay_perf import PKG_NAME, REPO_ROOT, env  # noqa: F401

USER_PKG = "talon_user_under_test"
SPOKEN = "transfer four hundred dollars to Dana"


def _bare_package(name):
    pkg = types.ModuleType(name)
    pkg.__path__ = [REPO_ROOT]
    return pkg


@pytest.fixture
def voice(env, monkeypatch, tmp_path):  # noqa: F811
    """The dictation, clear and naming actions, with typed text and keys recorded."""
    talon = sys.modules["talon"]

    grammar = types.ModuleType("talon.grammar")
    grammar.Phrase = type("Phrase", (), {})
    grammar.vm = types.SimpleNamespace(Phrase=grammar.Phrase)
    monkeypatch.setitem(sys.modules, "talon.grammar", grammar)
    monkeypatch.setattr(talon, "grammar", grammar, raising=False)
    monkeypatch.setattr(
        talon, "imgui",
        types.SimpleNamespace(open=lambda **k: lambda fn: fn, GUI=object),
        raising=False,
    )
    monkeypatch.setattr(
        talon.Context, "capture", lambda self, *a, **k: lambda fn: fn, raising=False
    )

    # clear_text_commands imports ..core, so it only loads one package below it.
    monkeypatch.setitem(sys.modules, USER_PKG, _bare_package(USER_PKG))
    monkeypatch.setitem(
        sys.modules, f"{USER_PKG}.recall", _bare_package(f"{USER_PKG}.recall")
    )

    env.typed, env.keys = [], []
    monkeypatch.setattr(talon.actions, "insert", env.typed.append, raising=False)
    monkeypatch.setattr(talon.actions, "key", env.keys.append, raising=False)
    monkeypatch.setattr(
        talon.actions, "edit",
        types.SimpleNamespace(
            left=lambda: env.keys.append("left"),
            right=lambda: env.keys.append("right"),
        ),
        raising=False,
    )

    env.dictate = importlib.import_module(
        f"{USER_PKG}.core.formatters.formatters"
    ).Actions
    env.clear = importlib.import_module(
        f"{USER_PKG}.recall.clear_text_commands"
    ).Actions
    env.history = importlib.import_module(f"{USER_PKG}.core.text.phrase_history")
    env.naming = importlib.import_module(f"{PKG_NAME}.recall_alias").Actions
    env.state = env.mods["recall_state"]
    # The default path is the checkout's own saved_windows.json.
    monkeypatch.setattr(env.state, "STORAGE_FILE", tmp_path / "saved_windows.json")
    monkeypatch.setattr(
        talon.actions.user, "add_recall_alias", env.naming.add_recall_alias,
        raising=False,
    )
    yield env
    for name in [n for n in sys.modules if n.startswith(USER_PKG + ".")]:
        del sys.modules[name]


@pytest.fixture
def log(capsys, caplog):
    caplog.set_level(0)

    def read():
        captured = capsys.readouterr()
        return (captured.out + captured.err + caplog.text).lower()

    return read


def _assert_no_spoken_words(log_text):
    assert [w for w in ("transfer", "hundred", "dollars", "dana") if w in log_text] == []


def test_dictating_formatted_text(voice, log):
    voice.dictate.insert_formatted(SPOKEN, "CAPITALIZE_FIRST_WORD")

    assert voice.typed == ["Transfer four hundred dollars to Dana"]
    _assert_no_spoken_words(log())


def test_dictating_several_strings(voice, log):
    voice.dictate.insert_many(["transfer four hundred ", "dollars to Dana"])

    assert voice.typed == ["transfer four hundred ", "dollars to Dana"]
    _assert_no_spoken_words(log())


@pytest.mark.parametrize("history, backspaces", [
    ([], 7),
    (["see you tomorrow"], 7),
    ([SPOKEN], 15),
], ids=["no history", "not in history", "in history"])
def test_clearing_back_to_a_word(voice, log, monkeypatch, history, backspaces):
    monkeypatch.setattr(voice.history, "phrase_history", history)

    voice.clear.clear_back_to_word("dollars")

    assert voice.keys == ["backspace"] * backspaces
    _assert_no_spoken_words(log())


@pytest.mark.parametrize("action, key", [
    ("clear_left_by_text", "backspace"),
    ("clear_right_by_text", "delete"),
    ("go_left_by_text", "left"),
    ("go_right_by_text", "right"),
])
def test_clearing_and_moving_by_spoken_text(voice, log, action, key):
    getattr(voice.clear, action)("dollars")

    assert voice.keys == [key] * 7
    _assert_no_spoken_words(log())


def test_answering_the_alias_prompt(voice, log):
    voice.state._pending_mode = "alias"
    voice.state._pending_name = "alpha"

    voice.naming.recall_pending_finish(["transfer", "dollars"])

    assert voice.state.saved_windows["alpha"]["aliases"] == ["transfer dollars"]
    _assert_no_spoken_words(log())


def test_promoting_words_that_are_no_alias(voice, log):
    voice.naming.recall_promote("transfer dollars")

    assert "transfer dollars" not in voice.state.saved_windows
    _assert_no_spoken_words(log())
