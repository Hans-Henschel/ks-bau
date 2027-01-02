"""BOT-T4 S3a: Beispiele für Wache und Lageanzeige."""
from datetime import datetime
import json
from pathlib import Path
import shlex
import sys
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path.cwd() / "scripts"))
import worker_automationen as wau
import worker_tafel as wt


AUFTRAG = "Wache nach deiner Rolle."
JETZT = datetime(2026, 11, 30, 12, tzinfo=ZoneInfo("Europe/Berlin"))


@pytest.fixture(autouse=True)
def ohne_echte_werkzeug_kopie(monkeypatch):
    """Diese Tests prüfen die Lage ohne zweites Repo; eine Kopie auf dem Rechner darf sie nicht umlenken."""
    monkeypatch.setattr(wau, "_klon_ort", lambda: None)


@pytest.fixture
def zeitplan(tmp_path, monkeypatch):
    daten = {
        "chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}},
        "zeitzone": "Europe/Berlin", "toleranz_min": 120,
        "lauf_frist_min": 240, "erneuern": "0 8 * * 1,3,5", "routinen": [],
        "wachen": [{"wache": "chef-wache", "bot": "ks-chef", "cron": "45 9 * * *",
                    "modell": "claude-sonnet-5-5", "auftrag": AUFTRAG,
                    "runs_in": "chat", "precheck": "chef-tor", "precheck_timeout_s": 180}],
    }
    pfad = tmp_path / "zeitplan.json"
    pfad.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")
    return pfad


def test_beispiel_10_erzeugen_wache(zeitplan):
    from ereignis import mit_absender_marke
    plan = wau.plan_lesen(zeitplan)
    ausgabe = []
    rc = wau.erzeugen(plan, "ks-chef", routing=lambda: pytest.fail("Fester Chat ruft keine Wahl"),
                     ausgabe=ausgabe.append)
    assert rc == 0
    assert len(ausgabe) == 2
    assert ausgabe[0].startswith("# Wahl worker:") and "Modell des Bots" in ausgabe[0]
    argv = shlex.split(ausgabe[1])
    assert argv[:3] == ["orca", "automations", "create"]
    for schalter, erwartet in (("--name", "KS-Worker-chef-wache"),
                              ("--trigger", "45 9 * * *"),
                              ("--timezone", "Europe/Berlin"),
                              ("--bot", "ks-chef"),
                              # #4085: Chef-Wache hat ein Zustandstor; Routinen-Standard wird separat geprüft.
                              ("--precheck", "python %s/scripts/chef_lage.py precheck" % wau.wecker_hauptordner()),
                              ("--precheck-timeout", "180"),
                              #5614: Absender-Marke am Wecker-Text gewollt (BAUPLAN KO-2)
                              ("--prompt", mit_absender_marke(AUFTRAG)),
                              ("--runs-in", "chat"),
                              ("--missed-run-grace-minutes", "525600")):
        assert argv.count(schalter) == 1
        assert argv[argv.index(schalter) + 1] == erwartet
    # E5a: alter Modell-Sollwert widersprach Orca: "A run in a chat continues on that chat's
    # agent, so --agent, --model and --effort need --runs-in new."
    assert "--model" not in argv and "--agent" not in argv
    assert argv.count("--disabled") == 1
    assert "--enabled" not in argv


def test_beispiel_11_tafel_zaehlt_wache_nicht(zeitplan):
    plan = wt.zeitplan_lesen(zeitplan, jetzt=JETZT)
    assert plan["wachen"][0]["wache"] == "chef-wache"
    for kurz in (False, True):
        text = wt.lage(plan, jetzt=JETZT, kurz=kurz)
        assert "chef-wache" not in text
        assert "AUSGEBLIEBEN" not in text
