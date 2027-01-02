#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests E0 zu Ticket #3360 (SYS-PRUEFER-LUNA-01), Beispiele 3 bis 6 und 8.

Plan: BAUPLAN_SYS-PRUEFER-LUNA-01.md
Offline: Zugangslisten und Katalog sind feste Eingaben (`runner=`, `katalog_pfad=`),
der Adapter-Aufruf in Beispiel 8 hat einen gesperrten Prozessstart.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Dateimenge kommt aus `git ls-files` (git-bekannt plus unversioniert-nicht-ignoriert, damit keine Schluessel- oder Anmeldedatei geoeffnet wird); ein Python-Weg ohne Kindprozess kennt die Ignore-Regeln nicht gleich. Ein Aufruf, unter 1 s gemessen; die Marke nennt nur den Kindprozess (Regel (d)).",
    zustaendig="ticket-3360")

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import modellkarte  # noqa: E402
import modellkarte_waechter as mw  # noqa: E402
import model_registry as mr  # noqa: E402

#: Echte Funktion festhalten: conftest ersetzt `alle_kandidaten` je Test durch eine Attrappe.
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten

ABGESCHALTET = ("deepseek/deepseek-flash", "zai/glm-5.3-flash",
                "zai-coding-plan/glm-5.2", "kimi-for-coding/k3")
BLEIBT = "opencode-go/deepseek-v4.1-flash"
KONTEN = {"deepseek", "zai", "zai-coding-plan", "kimi-for-coding",
          "kimi-code-plan-cn", "kimi-code-plan-global"}


@pytest.fixture(autouse=True)
def _kein_cache():
    mr.cache_leeren()
    yield
    mr.cache_leeren()


def _pi_tabelle(namen):
    zeilen = ["provider  model  context  max-out  thinking  images"]
    for n in namen:
        anbieter, modell = n.split("/", 1)
        zeilen.append("%s  %s  1M  65.5K  yes  yes" % (anbieter, modell))
    return "\n".join(zeilen)


def test_b3_abgeschaltete_konten_sind_keine_kandidaten(tmp_path):
    """Beispiel 3: keiner der vier Namen ist Kandidat (opencode und pi), opencode-go bleibt, Meldung nennt sie."""
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({
        "anthropic": {"models": {}},
        "opencode-go": {"models": {"deepseek-v4.1-flash": {"family": "deepseek-flash"}}},
    }), encoding="utf-8")
    namen = list(ABGESCHALTET) + [BLEIBT]
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner={"opencode": lambda: "\n".join(namen),
                "pi": lambda: _pi_tabelle(namen), "agy": lambda: ""},
        katalog_pfad=str(katalog), melder=meldungen.append)
    for cli in ("opencode", "pi"):
        modelle = {k["model"] for k in kandidaten if k["cli"] == cli}
        assert not (modelle & set(ABGESCHALTET)), (cli, sorted(modelle & set(ABGESCHALTET)))
        assert BLEIBT in modelle, (cli, sorted(modelle))
    text = "\n".join(m for m in meldungen if "CLI_KONTO_AUSSCHLUSS" in m)
    assert text, meldungen
    for name in ABGESCHALTET:
        assert name in text, (name, text)


def test_b4_namens_pruefung_lehnt_abgeschaltetes_konto_ab():
    """Beispiel 4: von Hand genannter Name aus einem abgeschalteten Konto wird vor dem Lauf abgelehnt."""
    liste = "\n".join(["deepseek/deepseek-flash", BLEIBT])
    ok, meldung = mr.pruefe_modellname(
        "opencode", "deepseek/deepseek-flash", runner=lambda: liste,
        melder=lambda _t: None)
    assert ok is False and "CLI_KONTO_AUSSCHLUSS" in meldung, (ok, meldung)
    ok2, meldung2 = mr.pruefe_modellname(
        "opencode", BLEIBT, runner=lambda: liste, melder=lambda _t: None)
    assert ok2 is True, meldung2


def test_b5_waechter_fuehrt_abgeschaltete_konten_getrennt_und_nicht_als_drift():
    """Beispiel 5: ausgeschlossene Namen unter `ausgeschlossen`, Unbekanntes bleibt `uneingeordnet`."""
    gelistet = {("opencode", BLEIBT): {}}

    def live(*namen):
        return lambda melder=None: {"opencode": [BLEIBT] + list(namen)}

    erg = mw.pruefe(kategorie_fn=lambda: gelistet,
                    namen_fn=live("deepseek/deepseek-flash", "zai/glm-5.2", "commandcode/foo/bar"))
    assert erg.get("ausgeschlossen") == [("opencode", "deepseek/deepseek-flash"),
                                         ("opencode", "zai/glm-5.2")], erg
    assert erg["uneingeordnet"] == [("opencode", "commandcode/foo/bar")], erg
    sauber = mw.pruefe(kategorie_fn=lambda: gelistet,
                       namen_fn=live("deepseek/deepseek-flash", "zai/glm-5.2"))
    assert sauber.get("ausgeschlossen"), sauber
    assert sauber["uneingeordnet"] == [] and sauber["tot"] == [], sauber
    assert mw._hat_drift(sauber) is False
    assert "ausgeschlossen" in mw.render_report(sauber).lower()


def test_b6_karte_und_registry_widersprechen_sich_nicht():
    """Beispiel 6: kein Paar der echten Karte gehört zu einem ausgeschlossenen Konto; die Konten sind eingetragen."""
    for cli in ("opencode", "pi"):
        eingetragen = set(mr.CLI_KONTO_AUSSCHLUSS.get(cli, ()))
        assert KONTEN <= eingetragen, (cli, sorted(KONTEN - eingetragen))
    for (cli, model) in modellkarte.kategorie_quelle():
        assert mr.konto(model) not in mr.CLI_KONTO_AUSSCHLUSS.get(cli, ()), (cli, model)


# --- Beispiel 8 ------------------------------------------------------------
_MUSTER = re.compile(
    "claude" + r"_fremd\b|fremd[-_]zugang|claude-glm|claude-ds|PI_ZUGAENGE"
    + r"|_CLAUDE_FREMD\b|_fremd_argv|FREMD_ZUGAENGE")
_AUSGENOMMEN = {"node_modules", "_runtime", "__pycache__", "_archive",
                "befunde", "belege", "regeln", "vorhaben", "fixtures"}
#: wie `--exclude=` im Plan-Befehl: die Beispiel-Testdatei enthaelt die Suchliterale selbst.
_SELBST = "test_konten_ausschluss_3360.py"


def test_b8_adapter_kennt_den_fremd_schalter_nicht_mehr(tmp_path, monkeypatch, capsys):
    """Beispiel 8, Teil 1: `--fremd-zugang ds` wird als unbekanntes Argument abgelehnt (kein Prozessstart)."""
    import cli_adapter as ca

    def verboten(*a, **kw):
        raise RuntimeError("Prozessstart im Test verboten")
    monkeypatch.setattr(ca.subprocess, "Popen", verboten)
    monkeypatch.setattr(ca.subprocess, "run", verboten)
    prompt = tmp_path / "p.txt"
    prompt.write_text("PONG", encoding="utf-8")
    argv = ["run", "--cli", "claude", "--model", "claude-sonnet-5-5",
            "--prompt-file", str(prompt), "--fremd-zugang", "ds"]
    try:
        ca.main(argv)
    except SystemExit as exc:
        assert exc.code == 2, exc.code
        assert "unrecognized arguments" in capsys.readouterr().err
    except Exception as exc:  # noqa: BLE001 — Schalter wurde angenommen, ein Lauf begann
        pytest.fail("Schalter --fremd-zugang wird noch angenommen (%s)" % exc)
    else:
        pytest.fail("Schalter --fremd-zugang wird noch angenommen (kein Abbruch)")


def test_b8_repo_enthaelt_keine_anbieter_zugangsreste():
    """Beispiel 8, Teil 2: dieselbe Dateimenge wie `git grep --untracked` im Plan (git-bekannt plus
    unversioniert-nicht-ignoriert), gleiche Ordner- und Selbst-Ausnahme; keine anderen Dateien werden geoeffnet."""
    # timeout=300 s: Wert grosszuegig, Quelle: `git ls-files` im Repo dauert gemessen unter 2 s (Sicherheitsfaktor 150);
    # ein haengendes git lasse den Test scheitern statt ewig zu warten (regel_testbau_harte_regeln H6).
    roh = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=str(REPO_ROOT), capture_output=True, check=True,
                         stdin=subprocess.DEVNULL, timeout=300,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)).stdout
    treffer = []
    for rel in sorted(set(p for p in roh.decode("utf-8").split("\0") if p)):
        teile = rel.split("/")
        if set(teile[:-1]) & _AUSGENOMMEN or teile[-1] == _SELBST:
            continue
        with open(os.path.join(str(REPO_ROOT), rel), "rb") as fh:  # Lesefehler lassen den Test scheitern
            text = fh.read().decode("utf-8", errors="replace")
        if _MUSTER.search(text):
            treffer.append(rel)
    assert treffer == [], treffer
