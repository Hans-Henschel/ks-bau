"""Vier Abnahme-Beispiele W-HT-2; vor dem Bau bewusst rot.

Betroffen: nur diese neue Datei; Produkt-Abhaengigkeit: scripts/halte_tafel.py
(noch nicht vorhanden). Weitere geaenderte Abhaengigkeiten: leer.
V1: Alle Beispiele nutzen die im Auftrag festgelegte Unterprozess-Schnittstelle.
V5: Kein Lastlauf vor dem Bau: das fehlende Produktivskript macht sie stets rot.
"""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


WURZEL = Path(__file__).resolve().parents[1]
SCHLUESSEL = (
    "h4", "h5", "h7", "start", "beispiele",
    "abschluss", "sonstig", "familien",
)
# Wert: 120 s; Quelle: tests/test_ticket_sitzung_fremd.py, Fake-CLI-Aufruf.
# Folge: Ein haengender direkter Testprozess wird als Timeout rot (testbau H6).
ZEITGRENZE_S = 120
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Auftrag schreibt die echte CLI-Prozessgrenze vor.",
    zustaendig="Ticket #1866 / W-HT-2",
)

FAKE_GH = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + r'''
import json
import os
from pathlib import Path
from _spur_datei import zeile_anhaengen

args = sys.argv[1:]
zeile_anhaengen(os.environ["KS_HT_TEST_LOG"], json.dumps(args))
# #5423: echte Prozess-Attrappe liefert jetzt REST-Kopf und Einzelseiten.
if args[:1] == ["api"] or args[:2] == ["issue", "view"]:
    nr = args[1].split("/issues/")[1].split("/")[0] if args[0] == "api" else args[2]
    daten = json.loads(Path(os.environ["KS_HT_TEST_DATEN"]).read_text(encoding="utf-8"))
    if nr not in daten or daten[nr] is None:
        print("Ticket " + nr + " nicht erreichbar", file=sys.stderr)
        sys.exit(1)
    sys.path.insert(0, os.environ["KS_HT_TEST_HELPER"])
    from _gh_kommentar_seiten import rest_antwort
    print(json.dumps(rest_antwort(args, daten[nr]) if args[0] == "api" else daten[nr]))
    sys.exit(0)
if args[:2] in (["issue", "comment"], ["issue", "edit"]):
    sys.exit(0)
print("Unerwarteter Fake-gh-Aufruf: " + repr(args), file=sys.stderr)
sys.exit(2)
'''


@pytest.fixture
def welt(tmp_path):
    """Eigene gh-Attrappe und Daten je Beispiel; nie das echte gh benutzen."""
    fake = tmp_path / "fake_gh.py"
    daten = tmp_path / "issues.json"
    log = tmp_path / "gh.jsonl"
    fake.write_text(FAKE_GH, encoding="utf-8")
    daten.write_text(json.dumps({
        "9000": _ticket(), "1844": _ticket(), "1845": _ticket(),
    }), encoding="utf-8")
    log.write_text("", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        KS_GH_BIN=json.dumps([sys.executable, str(fake)]),
        KS_HALTE_TAFEL_TICKET="9000",
        KS_HT_TEST_HELPER=str(WURZEL / "tests"),  # #5423: gemeinsamer reiner Daten-Helfer.
        KS_HT_TEST_DATEN=str(daten),
        KS_HT_TEST_LOG=str(log),
        GH_HOST="blocked.invalid",
        GH_TOKEN="gesperrt-im-test",
    )
    return {"env": env, "daten": daten, "log": log, "fake": fake}


def _ticket(*kommentare):
    return {"body": "", "comments": [
        {"body": text, "createdAt": "2026-11-13T00:00:00Z",
         "author": {"login": "x"}}
        for text in kommentare
    ]}


def _lauf(welt, *args):
    return subprocess.run(
        [sys.executable, "scripts/halte_tafel.py", *args],
        cwd=WURZEL, env=welt["env"], capture_output=True, text=True,
        encoding="utf-8", stdin=subprocess.DEVNULL, timeout=ZEITGRENZE_S,
    )


def _stellung(welt, nr, erwartet):
    lauf = _lauf(welt, "zeigen", nr, "h5")
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    zeilen = [zeile.strip() for zeile in lauf.stdout.splitlines() if zeile.strip()]
    assert zeilen, lauf.stdout + lauf.stderr
    assert zeilen[0] == erwartet, lauf.stdout + lauf.stderr


def test_beispiel_1_frische_tafel_ist_an(welt):
    _stellung(welt, "1844", "an")


def test_beispiel_2_ticket_hat_vorrang_vor_tafel(welt):
    welt["daten"].write_text(json.dumps({
        "9000": _ticket("Halte-Tafel: h5=semi"),
        "1844": _ticket("Halte-Tafel: h5=aus"),
        "1845": _ticket(),
    }), encoding="utf-8")
    _stellung(welt, "1844", "aus")
    _stellung(welt, "1845", "semi")


def test_beispiel_3_tafel_nicht_lesbar_alle_an(welt):
    welt["daten"].write_text(json.dumps({
        "9000": None, "1844": _ticket(), "1845": _ticket(),
    }), encoding="utf-8")
    lauf = _lauf(welt, "zeigen", "1844")
    ausgabe = lauf.stdout + lauf.stderr
    assert lauf.returncode == 0, ausgabe
    assert "Tafel nicht lesbar, alle an" in ausgabe
    for schluessel in SCHLUESSEL:
        treffer = re.findall(
            rf"^{schluessel}\b.*?\b(an|semi|aus)\b", lauf.stdout, re.MULTILINE,
        )
        assert treffer == ["an"], f"{schluessel}: {ausgabe}"


def test_beispiel_4_verbotene_aufrufe_schreiben_nichts(welt):
    faelle = (
        ("setzen", "h2=aus", "--wortlaut", "x", "--fundort", "Chat"),
        ("setzen", "h5=aus", "--fundort", "Chat"),
    )
    # Erst beide ausfuehren, damit auch beim roten ersten Fall beide geprueft sind.
    ergebnisse = []
    for args in faelle:
        lauf = _lauf(welt, *args)
        aufrufe = [json.loads(zeile) for zeile in
                   welt["log"].read_text(encoding="utf-8").splitlines()]
        schreibend = [args for args in aufrufe
                     if args[:2] in (["issue", "comment"], ["issue", "edit"])]
        ergebnisse.append((lauf.returncode, schreibend, lauf.stdout + lauf.stderr))
    for code, schreibend, ausgabe in ergebnisse:
        assert code == 2, ausgabe
        assert schreibend == [], schreibend
