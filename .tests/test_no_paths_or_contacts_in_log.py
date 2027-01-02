"""Folder paths and contact details stay out of talon.log.

Under Talon, print and logging both go to talon.log. Restoring a window whose
folder was gone printed the folder's path, and so did a herdr alias whose folder
had no tab. A contact that was incomplete, unreadable or oddly written was
logged with its name, email address and nicknames.
"""

import importlib
import json
import subprocess
import sys
import types

import pytest

from test_no_dictation_in_log import USER_PKG, _bare_package, log  # noqa: F401
from test_overlay_perf import PKG_NAME, env  # noqa: F401


def _log_without(private_words, log):
    """Check everything logged so far for private words, and return it."""
    log_text = log()
    assert [w for w in private_words if w in log_text] == []
    return log_text


@pytest.mark.parametrize("app", ["Code", "Terminal"])
def test_restoring_a_window_whose_folder_is_gone(
    env, log, monkeypatch, tmp_path, app  # noqa: F811
):
    talon = sys.modules["talon"]
    monkeypatch.setattr(
        talon, "imgui",
        types.SimpleNamespace(open=lambda **k: lambda fn: fn, GUI=object),
        raising=False,
    )
    revive = importlib.import_module(f"{PKG_NAME}.recall_revive").Actions
    recalled = []
    monkeypatch.setattr(
        talon.actions.user, "recall_window", recalled.append, raising=False
    )
    env.mods["recall_state"].saved_windows["letters"] = {
        "id": 4242, "app": app, "title": "", "aliases": [],
        "path": str(tmp_path / "example-clinic" / "patients"),
    }

    revive.restore_window("letters")

    assert recalled == ["letters"]
    assert "window 4242" in _log_without(("clinic", "patients"), log)


def test_herdr_alias_whose_folder_has_no_tab(env, log, monkeypatch):  # noqa: F811
    herdr = importlib.import_module(f"{PKG_NAME}.herdr_focus")
    agents = {"result": {"agents": [{"pane_id": "w2:p2", "cwd": "/srv/other"}]}}
    commands = []

    def run(command, **kwargs):
        commands.append(command[1:])
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(agents))

    monkeypatch.setattr(herdr.subprocess, "run", run)

    herdr.Actions.herdr_focus_tab("cwd:work/example-clinic")

    assert commands == [["agent", "list"]]
    assert "no herdr tab found" in _log_without(("clinic", "work/"), log)


@pytest.fixture
def load_contacts(env, monkeypatch, tmp_path):  # noqa: F811
    """Call it with the text of the two contact files; returns the spoken emails."""
    talon = sys.modules["talon"]
    watched = []

    def watch(path):
        return lambda fn: watched.append((path, fn)) or fn

    monkeypatch.setattr(
        talon, "resource", types.SimpleNamespace(watch=watch), raising=False
    )
    monkeypatch.setitem(sys.modules, USER_PKG, _bare_package(USER_PKG))

    def load(contacts_json="[]", contacts_csv="Name,Email\n"):
        settings = importlib.import_module(f"{USER_PKG}.core.user_settings")
        # The default folder is the checkout's own private folder.
        monkeypatch.setattr(settings, "PRIVATE_DIR", tmp_path)
        (tmp_path / "contacts.json").write_text(contacts_json)
        (tmp_path / "contacts.csv").write_text(contacts_csv)
        contacts = importlib.import_module(f"{USER_PKG}.core.contacts.contacts")
        # Talon reads a watched file only once the script that watches it has loaded.
        for path, on_update in watched:
            with open(path) as f:
                on_update(f)
        return contacts.ctx.lists["user.contact_emails"]

    yield load
    for name in [n for n in sys.modules if n.startswith(USER_PKG + ".")]:
        del sys.modules[name]


DANA = {"email": "dana@example.com", "full_name": "Dana Whitlock", "nicknames": ["Dee"]}
DANA_SPOKEN = {
    "Dana Whitlock": "dana@example.com",
    "Dana": "dana@example.com",
    "Dee": "dana@example.com",
}
PRIVATE_WORDS = ("priya", "prya", "raman", "pree", "peach", "example.org")


@pytest.mark.parametrize("contact, reason", [
    (
        {"full_name": "Priya Raman", "nicknames": ["Peaches"]},
        "skipping contact 2 in contacts.json: no email",
    ),
    (
        {"email": "priya@example.org", "full_name": None, "nicknames": ["Peaches"]},
        "error parsing contact 2 in contacts.json (typeerror)",
    ),
    ("Priya Raman", "error parsing contact 2 in contacts.json (attributeerror)"),
], ids=["no email", "no name", "not a contact"])
def test_contact_that_is_skipped(load_contacts, log, contact, reason):  # noqa: F811
    emails = load_contacts(contacts_json=json.dumps([DANA, contact]))

    assert emails == DANA_SPOKEN
    assert reason in _log_without(PRIVATE_WORDS, log)


@pytest.mark.parametrize("names, spoken, reason", [
    (
        {"full_name": "Pree Raman Jr: Priya Raman"},
        "Priya",
        "pronunciation parts don't match name parts for contact 2",
    ),
    (
        {"full_name": "Pree Prya: Priya Priya"},
        "Prya",
        "multiple different pronunciations found for part of the name of contact 2",
    ),
    (
        {"full_name": "Priya Raman", "nicknames": ["Pea: Peaches", "Peach: Peaches"]},
        "Peach",
        "multiple different pronunciations found for a nickname of contact 2",
    ),
], ids=["uneven name", "repeated name", "repeated nickname"])
def test_contact_with_unclear_pronunciation(
    load_contacts, log, names, spoken, reason  # noqa: F811
):
    contact = {"email": "priya@example.org", **names}

    emails = load_contacts(contacts_json=json.dumps([DANA, contact]))

    assert emails[spoken] == "priya@example.org"
    assert reason in _log_without(PRIVATE_WORDS, log)


@pytest.mark.parametrize("contacts_csv, spoken, reason", [
    (
        "Name,Email\nDana,dana@example.com\nPriya Raman,\n",
        {"Dana": "dana@example.com"},
        "skipping a contact in contacts.csv: no email",
    ),
    (
        "Name,Email\nDana,dana@example.com\nPriya,priya@example.org,Peaches\n",
        {"Dana": "dana@example.com", "Priya": "priya@example.org"},
        "more than two values in row 3.",
    ),
    (
        "Priya,priya@example.org\nDana,dana@example.com\n",
        {"Dana": "dana@example.com"},
        "malformed headers. should be ['name', 'email'].",
    ),
], ids=["no email", "extra value", "no header row"])
def test_contacts_csv_row_that_is_not_as_expected(
    load_contacts, log, contacts_csv, spoken, reason  # noqa: F811
):
    emails = load_contacts(contacts_csv=contacts_csv)

    assert emails == spoken
    assert reason in _log_without(PRIVATE_WORDS, log)
