"""herdr binary resolution + host-terminal raise are portable (macOS + Linux)."""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load():
    spec = importlib.util.spec_from_file_location("rha", ROOT / "recall_herdr_agents.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_env_override_wins(monkeypatch):
    monkeypatch.setenv("HERDR_BIN", "/x/herdr")
    assert load().resolve_herdr() == "/x/herdr"


def test_path_lookup(monkeypatch):
    monkeypatch.delenv("HERDR_BIN", raising=False)
    m = load()
    monkeypatch.setattr(m.shutil, "which", lambda n: "/p/herdr")
    assert m.resolve_herdr() == "/p/herdr"


def test_fallback_dir_when_not_on_path(monkeypatch, tmp_path):
    monkeypatch.delenv("HERDR_BIN", raising=False)
    fake = tmp_path / "herdr"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    m = load()
    monkeypatch.setattr(m.shutil, "which", lambda n: None)
    monkeypatch.setattr(m, "_HERDR_FALLBACKS", ("/nonexistent/herdr", str(fake)))
    assert m.resolve_herdr() == str(fake)


def test_bare_name_when_nothing_found(monkeypatch):
    monkeypatch.delenv("HERDR_BIN", raising=False)
    m = load()
    monkeypatch.setattr(m.shutil, "which", lambda n: None)
    monkeypatch.setattr(m, "_HERDR_FALLBACKS", ())
    assert m.resolve_herdr() == "herdr"


@pytest.mark.parametrize("plat,expect_call", [("linux", False), ("darwin", True)])
def test_raise_host_terminal_only_on_mac(monkeypatch, plat, expect_call):
    m = load()
    calls = []
    monkeypatch.setattr(m.sys, "platform", plat)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: calls.append(a[0]))
    m.raise_host_terminal("WezTerm")
    assert bool(calls) is expect_call
    if expect_call:
        assert calls[0] == ["open", "-a", "WezTerm"]


def test_get_agent_tabs_uses_resolved_binary_and_caches(monkeypatch):
    m = load()
    m.HERDR = "/opt/x/herdr"
    seen = []

    def fake_run(cmd, **k):
        seen.append(cmd)
        out = json.dumps({"result": {"agents": [
            {"name": "omarchy-ops", "pane_id": "w2:p2", "tab_id": "w2:t1",
             "agent_status": "idle"}]}})
        return subprocess.CompletedProcess(cmd, 0, stdout=out)

    monkeypatch.setattr(m.subprocess, "run", fake_run)
    tabs = m.get_agent_tabs()
    m.get_agent_tabs()
    assert seen == [["/opt/x/herdr", "agent", "list"]]  # 2nd call served from TTL cache
    assert tabs[0]["key"] == "agent:omarchy-ops"


def test_missing_binary_degrades_to_empty(monkeypatch):
    m = load()

    def boom(*a, **k):
        raise FileNotFoundError("herdr")

    monkeypatch.setattr(m.subprocess, "run", boom)
    assert m.get_agent_tabs() == []
