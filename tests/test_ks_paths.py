"""claude_projects_dir(): Reihenfolge KS_CLAUDE_PROJECTS_DIR -> CLAUDE_CONFIG_DIR -> HOME (E1 #1470)."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ks_paths.py"
SPEC = importlib.util.spec_from_file_location("ks_paths", SCRIPT)
ks_paths = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ks_paths)


@pytest.fixture
def umgebung(monkeypatch, tmp_path):
    monkeypatch.delenv("KS_CLAUDE_PROJECTS_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "heim"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "heim"))
    return tmp_path


def test_nichts_gesetzt_home_standard(umgebung):
    erwartet = ks_paths.user_home_fs() + "/.claude/projects"
    assert ks_paths.claude_projects_dir() == erwartet
    assert "\\" not in erwartet


def test_config_dir_vor_home(umgebung, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/tmp/cfg")
    assert ks_paths.claude_projects_dir() == "/tmp/cfg/projects"


def test_config_dir_normalisiert(umgebung, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "C:\\cfg\\")
    assert ks_paths.claude_projects_dir() == "C:/cfg/projects"


def test_config_dir_leer_ist_ungesetzt(umgebung, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    assert ks_paths.claude_projects_dir() == ks_paths.user_home_fs() + "/.claude/projects"


def test_ks_override_gewinnt(umgebung, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/tmp/cfg")
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", "/tmp/ks")
    assert ks_paths.claude_projects_dir() == "/tmp/ks"


def test_ks_override_ohne_config_dir(umgebung, monkeypatch):
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", "/tmp/ks")
    assert ks_paths.claude_projects_dir() == "/tmp/ks"
