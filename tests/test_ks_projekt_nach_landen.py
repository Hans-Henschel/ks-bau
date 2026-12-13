"""Etappe 6.3b (#4329): `nach_landen` in ks-projekt.json zieht ks-bau-installiert nach.

Der Landeweg (kalter-stern, ticket_sitzung._fremd_nach_landen_befehl) startet die
Liste ohne Shell und ersetzt ein erstes `python` durch sys.executable; der Test
macht das nach.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="nach_landen startet git als echte Kindprozesse gegen ein tmp-Repo; ohne den Start ist der Nachzug nicht belegt",
    zustaendig="ticket-4329",
)

WURZEL = Path(__file__).resolve().parent.parent
GIT_ID = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]


def _befehl():
    daten = json.loads((WURZEL / "ks-projekt.json").read_text(encoding="utf-8"))
    befehl = daten["nach_landen"]
    assert isinstance(befehl, list) and befehl and all(isinstance(t, str) for t in befehl)
    if befehl[0] == "python":
        befehl = [sys.executable] + befehl[1:]
    return befehl


def _git(*args, cwd):
    subprocess.run(
        ["git", *GIT_ID, *args], cwd=cwd, check=True, capture_output=True, text=True, **verborgen_kwargs()
    )


def _kopf(ordner):
    out = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ordner, check=True, capture_output=True, text=True,
        **verborgen_kwargs(),
    )
    return out.stdout.strip()


def test_nach_landen_ohne_ort_scheitert_laut(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "KS_SYSTEM_ORT"}
    res = subprocess.run(
        _befehl(), cwd=tmp_path, env=env, capture_output=True, text=True, **verborgen_kwargs()
    )
    assert res.returncode != 0
    assert "KS_SYSTEM_ORT" in res.stderr


def test_nach_landen_zieht_kopie_nach(tmp_path):
    bare = tmp_path / "bare.git"
    _git("init", "--bare", "-b", "main", str(bare), cwd=tmp_path)
    erst = tmp_path / "erst"
    _git("clone", str(bare), str(erst), cwd=tmp_path)
    (erst / "a.txt").write_text("1", encoding="utf-8")
    _git("add", "a.txt", cwd=erst)
    _git("commit", "-m", "eins", cwd=erst)
    _git("push", "origin", "HEAD:main", cwd=erst)

    kopie = tmp_path / "ks-bau-installiert"
    _git("clone", str(bare), str(kopie), cwd=tmp_path)

    (erst / "a.txt").write_text("2", encoding="utf-8")
    _git("commit", "-am", "zwei", cwd=erst)
    _git("push", "origin", "HEAD:main", cwd=erst)
    neu = _kopf(erst)
    assert _kopf(kopie) != neu

    env = dict(os.environ, KS_SYSTEM_ORT=str(tmp_path))
    res = subprocess.run(
        _befehl(), cwd=tmp_path, env=env, capture_output=True, text=True, **verborgen_kwargs()
    )
    assert res.returncode == 0, res.stderr
    assert _kopf(kopie) == neu
