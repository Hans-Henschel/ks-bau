"""Beispiel-Tests W-ABBAU-6 (SYS-SCHLANK-01, Beispiele 1 bis 3).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer, WFB-BEISPIELE-01). Vor dem
Bau duerfen sie rot sein; sie beschreiben das Verhalten NACH E3 bis E5.

Beispiel 1: ein neuer Plan in neuer Form (Design-Dokument, nicht auf main) OHNE
  Rueck-Link `> ⬆` und ohne `## Hans-Uebersicht` laeuft durch beide Stufen von
  `ks-papier` (Docwacht-Tor `abschluss`, dann `papier_check --gate --files-from`
  OHNE `--base`): Exit 0, kein Befund B, Docwacht `weiter`. Die Pruefer laufen
  als echte Prozesse aus einer Kopie von scripts/ in einem Wegwerf-Repo (ihre
  Wurzel ist der Ordner, in dem das Skript liegt).
Beispiel 2: Melder F6. Erwartete Test-Naht (der Bauer muss sie so nennen):
    papier_check.check_f6(*, gh_fn=None, ...) -> (status, msg, befunde)
  `gh_fn()` ohne Argumente liefert die GitHub-Antwort wie `gh issue list --state
  all --json number,state`: Liste von {"number": int, "state": "OPEN"|"CLOSED"};
  jede Ausnahme daraus (gh fehlt, kein Netz, keine Anmeldung ...) ergibt
  status "skip" mit dem Grund in `msg`. `gh_fn=None` fragt das echte `gh`.
  Befunde sind Dicts wie bei den anderen Meldern (`check` == "F6", Pfad des
  Papiers in `datei` oder `detail`); die Zuordnung Papier -> Ticket kommt aus
  dem Kopf-Feld `**Ticket:** #<n>` vor der ersten `## `-Ueberschrift. Ein
  Aufruf ohne Ticket-Liste (nur Schluesselwoerter) muss moeglich sein.
  Teil mit echtem gh: ohne gh oder ohne Anmeldung laut uebersprungen; ohne gh
  im PATH meldet der Lauf des Melders F6 "uebersprungen" mit Grund.
Beispiel 3: ein geaendertes Papier mit totem Link wird im echten
  `landen`-Schritt (`ticket_sitzung._papier_pruefen`, dort laeuft
  `papier_check --gate`) angehalten: Status "befund", Befund A mit dem Ziel.
  Erwartung gilt heute und nach dem Bau gleich ("wie heute").
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV_ORDNER = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Pruefer (papier_check, Docwacht, landen-Schritt) sind nur als echte Prozesse in Wegwerf-Repos mit eigener scripts/-Kopie und git-Verlauf pruefbar; ihre Wurzel haengt am Skript-Ort, ein Import im selben Prozess bewiese den Ticket-Weg nicht",
    zustaendig="SYS-SCHLANK-01",
)

WURZEL = Path(__file__).resolve().parents[1]
SCRIPTS = WURZEL / "scripts"

# Zeitgrenzen: gemessen ca. 3 s je papier_check-Lauf (ticket_sitzung.py:1032 Kommentar),
# die Grenze 180 s ist nur Haengeschutz gegen einen blockierten gh/git-Aufruf, kein Messwert.
GIT_ZEIT_S = 120
SKRIPT_ZEIT_S = 180
GH_ZEIT_S = 180  # gh issue list ueber das Netz; Haengeschutz

ABBAU_PLATZHALTER = ("tests/test_w_abbau_10_namen.py", "tests/test_w_abbau_11_sets.py")
BAUPLAENE = _REL_VORHABEN + "/bau-system/1500-t"
MEMOS = _REL_VORHABEN + "/bau-system/1500-t"


def _lauf(cmd, cwd, zeit=SKRIPT_ZEIT_S, env=None):
    e = dict(os.environ, PYTHONIOENCODING="utf-8")
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, timeout=zeit, env=e)
    return p


def _git(wurzel, *args):
    p = _lauf(["git", "-c", "core.autocrlf=false", "-c", "user.email=probe@example.invalid",
               "-c", "user.name=Probe", *args], wurzel, zeit=GIT_ZEIT_S)
    assert p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr)
    return p.stdout


def _schreibe(wurzel, rel, text):
    ziel = Path(wurzel) / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    return ziel


def _probe_repo(basis, name):
    """Wegwerf-Repo mit Kopie von scripts/ und den Wurzel-Modulen (die Pruefer
    importieren z. B. bauplan_lookup aus der Wurzel), Branch main, ein Commit."""
    wurzel = Path(basis) / name
    wurzel.mkdir(parents=True)
    ignor = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(SCRIPTS, wurzel / "scripts", ignore=ignor)
    for py in WURZEL.glob("*.py"):
        shutil.copy2(py, wurzel / py.name)
    (wurzel / "agents").mkdir()
    (wurzel / "agents" / "_overview.md").write_text("# Rollen\n", encoding="utf-8")
    _schreibe(wurzel, _REL_VORHABEN + "/RENOVATION_PLAN.md", "# Plan\n")
    # W11b: `_papier_pruefen` fuehrt bei reinem Text die zwei Abbau-Dateien aus; hier genuegen Platzhalter
    # (ihre echte Wirkung prueft tests/test_t2304_w11b_beispiele.py).
    for abbau in ABBAU_PLATZHALTER:
        _schreibe(wurzel, abbau, "def test_platzhalter():\n    assert True\n")
    _git(wurzel, "init", "-q", "-b", "main")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Ausgang")
    return wurzel


# --- Beispiel 1 -------------------------------------------------------------

NEUER_PLAN = """# BAUPLAN — Probe-Vorhaben

**Stand:** 2026-11-10 · **Bearbeiter:** ticket-9001 · **Ticket:** #901

## Hans-Übersicht

**Was die Initiative tut:** Die Probe läuft grün.

| Welle | Was sie tut (in einfach) | notwendigkeit | Status |
|---|---|---|---|
| Probe (W1) | Neuer Plan durch die Prüfung. | muss | 📋 |

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht

**Als Nächstes:** Die Probe läuft.

**Bei Dir:** nichts offen.

**Zuletzt geändert:** 2026-11-10: Probe angelegt.

**Ziel-Abnahme:** nicht erhoben · Grund: wird im Hauptplan geführt

## Ziel-Karte

| Feld | Wert |
|---|---|
| **Wer tut danach was anders** | Der Bauherr liest weniger. |
| **Woran gemessen** | Eine Probe läuft grün. |
| **Ausgangswert** | Probe läuft rot. |
| **Prüftermin** | 2026-12-01 |
| **Kernziele** | Z1 |
| **Versuchsobjekt** | keins |
| **Nicht-Ziele** | Nichts weiter. |

- **Z1** Die Probe läuft grün.

## Problem und Idee

Die Probe zeigt, dass ein neuer Plan ohne Rück-Link durchgeht.

## Vision-Anker

Die Probe ist ein Schritt zur schlanken Form.

1. Ein neuer Plan entsteht in der schlanken Form.
2. Die Prüfung lässt ihn durch.

**Visuelle Karte:**

```text
┌────────────┐   →   ┌────────────┐
│ Plan, neu  │       │ kein Befund│
└────────────┘       └────────────┘
```

## Entscheide

kein Eintrag

## Wellen

kein Eintrag

## Karten-Kern je Welle

kein Eintrag

## Technik

kein Eintrag

## Nachteile und verworfene Wege

kein Eintrag

## Fremdlösung

kein Eintrag

## Prüfungen

kein Eintrag
"""

DOCWACHT_CODE = (
    "import sys; sys.path.insert(0, 'scripts'); import docwacht_bauplan_waechter as w; "
    "erg, zeilen = w.docwacht_tor(sys.argv[1:], 'abschluss', schreiben=False); "
    "print('\\n'.join(zeilen)); print('ERGEBNIS=' + erg)")


def test_b1_neuer_plan_in_altform_ist_kein_befund(tmp_path):
    wurzel = _probe_repo(tmp_path, "b1")
    rel = BAUPLAENE + "/BAUPLAN_PROBE.md"
    _schreibe(wurzel, rel, NEUER_PLAN)
    # Reha E2b (Weg A): ein neuer Plan trägt wieder Hans-Übersicht (und keinen
    # Rück-Link, der hier nicht Thema ist).
    assert "Hans-Übersicht" in NEUER_PLAN
    # Der Plan ist neu: es gibt ihn auf main nicht.
    assert "BAUPLAN_PROBE" not in _git(wurzel, "ls-tree", "-r", "--name-only", "main")

    # Stufe 1 von ks-papier: Docwacht (wie ks-papier.yml / ticket_sitzung.DOCWACHT_ABSCHNITT)
    dw = _lauf([sys.executable, "-c", DOCWACHT_CODE, rel], wurzel)
    assert "ERGEBNIS=weiter" in dw.stdout, (
        "Docwacht haelt den neuen Plan an:\n%s\n%s" % (dw.stdout[-2500:], dw.stderr[-800:]))

    # Stufe 2: papier_check --gate, Liste der Papiere, OHNE --base (E4: --base entfaellt)
    liste = Path(wurzel) / "papiere.txt"
    liste.write_bytes((rel + "\n").encode("utf-8"))
    p = _lauf([sys.executable, "scripts/papier_check.py", "--gate", "--json",
               "--files-from", str(liste)], wurzel)
    assert p.returncode == 0, "Exit %s statt 0:\n%s\n%s" % (p.returncode, p.stdout[-2500:], p.stderr[-800:])
    befunde = json.loads(p.stdout)
    zu_plan = [b for b in befunde if b.get("datei") == "BAUPLAN_PROBE.md"]
    assert not [b for b in zu_plan if b.get("check") == "B"], zu_plan
    zaehlend = [b for b in zu_plan if b.get("check") in ("A", "B", "C", "D", "H", "K")]
    assert zaehlend == [], zaehlend


# --- Beispiel 2 -------------------------------------------------------------

F6_TREIBER = """
import json, sys
sys.path.insert(0, "scripts")
import papier_check as r
daten = json.load(open(sys.argv[1], encoding="utf-8"))
def gh_fn():
    if daten["modus"] == "fehler":
        raise RuntimeError(daten["text"])
    return daten["antwort"]
status, msg, befunde = r.check_f6(gh_fn=gh_fn)
print("F6JSON=" + json.dumps({"status": status, "msg": msg, "befunde": befunde}, ensure_ascii=False))
"""


def _papier(wurzel, rel, ticket_zeile):
    kopf = "# BAUPLAN — Probe\n\n"
    if ticket_zeile:
        kopf += ticket_zeile + "\n\n"
    _schreibe(wurzel, rel, kopf + "## Ziel\n\nEin Satz.\n")


def _f6(wurzel, daten):
    # Die Antwort geht ueber eine Datei, nicht ueber die Befehlszeile: 1000 Eintraege
    # sprengen unter Windows die Grenze von 32767 Zeichen (WinError 206).
    antwort = Path(wurzel) / "gh_antwort.json"
    antwort.write_bytes(json.dumps(daten).encode("utf-8"))
    p = _lauf([sys.executable, "-c", F6_TREIBER, str(antwort)], wurzel)
    zeilen = [z for z in p.stdout.splitlines() if z.startswith("F6JSON=")]
    assert zeilen, "check_f6(gh_fn=...) lief nicht (Naht fehlt?):\n%s\n%s" % (
        p.stdout[-1500:], p.stderr[-1500:])
    return json.loads(zeilen[-1][len("F6JSON="):])


def _text(b):
    return " ".join(str(b.get(k) or "") for k in ("datei", "detail"))


@pytest.fixture(scope="module")
def f6_repo(tmp_path_factory):
    wurzel = _probe_repo(tmp_path_factory.mktemp("abbau6"), "b2")
    _papier(wurzel, BAUPLAENE + "/BAUPLAN_GESCHLOSSEN.md", "**Ticket:** #901")
    _papier(wurzel, BAUPLAENE + "/BAUPLAN_OFFEN.md", "**Ticket:** #902")
    _papier(wurzel, BAUPLAENE + "/BAUPLAN_GEMISCHT.md", "**Ticket:** #903, #904")
    _papier(wurzel, BAUPLAENE + "/BAUPLAN_BEIDE_ZU.md", "**Ticket:** #905, #906")
    _papier(wurzel, BAUPLAENE + "/BAUPLAN_OHNE_FELD.md", "")
    _papier(wurzel, MEMOS + "/MEMO_KEIN_ISSUE.md", "**Ticket:** #999")
    _papier(wurzel, _REL_VORHABEN + "/" + _ARCHIV_ORDNER + "/BAUPLAN_IM_ARCHIV.md", "**Ticket:** #901")
    return wurzel


ANTWORT = [
    {"number": 901, "state": "CLOSED"}, {"number": 902, "state": "OPEN"},
    {"number": 903, "state": "CLOSED"}, {"number": 904, "state": "OPEN"},
    {"number": 905, "state": "CLOSED"}, {"number": 906, "state": "CLOSED"},
]


def test_b2_f6_nennt_aktiven_plan_eines_geschlossenen_tickets(f6_repo):
    erg = _f6(f6_repo, {"modus": "ok", "antwort": ANTWORT})
    assert erg["status"] == "warn", erg
    f6 = [b for b in erg["befunde"] if b.get("check") == "F6"]
    genannt = " ".join(_text(b) for b in f6)
    assert "BAUPLAN_GESCHLOSSEN.md" in genannt, erg
    assert "901" in genannt
    # alle Nummern geschlossen -> Befund mit beiden Nummern
    assert "BAUPLAN_BEIDE_ZU.md" in genannt and "905" in genannt and "906" in genannt, erg
    # nicht genannt: offenes Ticket, gemischtes Papier (eine Nummer offen), kein Feld, Archiv
    for name in ("BAUPLAN_OFFEN", "BAUPLAN_GEMISCHT", "BAUPLAN_OHNE_FELD", "BAUPLAN_IM_ARCHIV"):
        assert name not in genannt, "%s darf nicht genannt werden: %s" % (name, erg)
    # Nummer ohne Issue: Hinweis, kein Befund F6
    hinweis = [b for b in erg["befunde"] if b.get("check") == "F6-hinweis"]
    assert hinweis and "999" in _text(hinweis[0]), erg
    assert "BAUPLAN_KEIN_ISSUE" not in genannt and "MEMO_KEIN_ISSUE" not in genannt


def test_b2_f6_gh_fehler_ist_skip_mit_grund_nie_ok(f6_repo):
    erg = _f6(f6_repo, {"modus": "fehler", "text": "gh nicht angemeldet: Probegrund"})
    assert erg["status"] == "skip", erg
    assert "Probegrund" in erg["msg"], erg
    assert erg["befunde"] == [], erg


def test_b2_f6_abgeschnittene_liste_ist_skip(f6_repo):
    voll = [{"number": n, "state": "OPEN"} for n in range(1, 1001)]
    erg = _f6(f6_repo, {"modus": "ok", "antwort": voll})
    assert erg["status"] == "skip" and "1000" in erg["msg"], erg


def _pfad_ohne_gh():
    # Negativtest braucht den Fundort, keinen erfolgreichen Programmstart.
    gh = shutil.which("gh")
    if gh is None:
        # Fehlendes gh ist gerade die Voraussetzung des Negativtests, kein Skip.
        return os.environ.get("PATH", "")
    gh_dir = os.path.normcase(os.path.dirname(gh))
    git_dir = os.path.normcase(os.path.dirname(shutil.which("git") or ""))
    py_dir = os.path.normcase(os.path.dirname(sys.executable))
    if gh_dir in (git_dir, py_dir):
        pytest.skip("bewusst: gh liegt im selben Ordner wie git/python: nicht aus dem PATH loesbar")
    return os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep)
                           if os.path.normcase(p) != gh_dir)


@pytest.mark.parametrize("gefunden", [False, True])
def test_pfad_ohne_gh_braucht_kein_startbares_gh(monkeypatch, gefunden):
    import _werkzeug_probe

    monkeypatch.setattr(_werkzeug_probe, "erste_startbare",
                        lambda kandidaten: (None, "gh: nicht startbar"))
    gh_dir = os.path.join("X:", "gh-probe")
    anderes = os.path.join("X:", "anderes-werkzeug")
    monkeypatch.setenv("PATH", os.pathsep.join((gh_dir, anderes)))
    monkeypatch.setattr(shutil, "which", lambda name:
                        os.path.join(gh_dir, "gh.exe") if name == "gh" and gefunden else None)
    assert _pfad_ohne_gh() == (anderes if gefunden else os.pathsep.join((gh_dir, anderes)))


def test_b2_melder_ohne_gh_meldet_uebersprungen_mit_grund(f6_repo):
    p = _lauf([sys.executable, "scripts/papier_check.py"], f6_repo,
              env={"PATH": _pfad_ohne_gh()})
    assert p.returncode == 0, p.stderr[-1500:]
    zeilen = p.stdout.splitlines()
    kopf = [i for i, z in enumerate(zeilen) if "Check F6" in z]
    assert kopf, "keine F6-Zeile in der Ausgabe:\n%s" % p.stdout[-2500:]
    # Kopfzeile des Melders plus seine Meldung (die folgende eingerueckte Zeile)
    text = "\n".join(zeilen[kopf[0]:kopf[0] + 2])
    assert "übersprungen" in text and re.search(r"\bgh\b", text, re.I), text


@pytest.mark.nur_lokal("gh-Anmeldung")
def test_b2_f6_mit_echtem_gh_laeuft_oder_ueberspringt_laut():
    if shutil.which("gh") is None:
        pytest.skip("bewusst: gh fehlt im PATH: Teil mit echtem GitHub uebersprungen")
    if _lauf(["gh", "auth", "status"], WURZEL, zeit=GH_ZEIT_S).returncode != 0:
        pytest.skip("bewusst: gh nicht angemeldet: Teil mit echtem GitHub uebersprungen")
    treiber = (
        "import json, sys; sys.path.insert(0, 'scripts'); import papier_check as r; "
        "s, m, b = r.check_f6(); "
        "print('F6JSON=' + json.dumps({'status': s, 'msg': m, 'befunde': b}, ensure_ascii=False))")
    p = _lauf([sys.executable, "-c", treiber], WURZEL, zeit=GH_ZEIT_S)
    zeilen = [z for z in p.stdout.splitlines() if z.startswith("F6JSON=")]
    assert zeilen, "echter F6-Lauf ohne Ergebnis:\n%s\n%s" % (p.stdout[-1500:], p.stderr[-1500:])
    erg = json.loads(zeilen[-1][len("F6JSON="):])
    assert erg["status"] in ("ok", "warn", "skip"), erg
    assert erg["msg"].strip(), erg
    for b in erg["befunde"]:
        assert b.get("check") in ("F6", "F6-hinweis"), b


# --- Beispiel 3 -------------------------------------------------------------

MEMO_ALT = """> ⬆ **Übersicht:** [Übersicht](../../RENOVATION_PLAN.md)

# MEMO — Probe-Notiz

**Stand:** 2026-11-05

Eine Notiz. Verweis: [Plan](../../RENOVATION_PLAN.md).
"""


def test_b3_toter_link_in_geaendertem_papier_haelt_landen_an(tmp_path):
    wurzel = _probe_repo(tmp_path, "b3")
    rel = MEMOS + "/MEMO_PROBE_NOTIZ.md"
    _schreibe(wurzel, rel, MEMO_ALT)
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "Papier auf main")
    _git(wurzel, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(wurzel, "checkout", "-q", "-b", "ticket/901-probe")

    sys.path.insert(0, str(SCRIPTS))
    try:
        import ticket_sitzung
    finally:
        sys.path.remove(str(SCRIPTS))

    # Gegenprobe: ein geaendertes Papier mit heilem Link haelt nicht an.
    _schreibe(wurzel, rel, MEMO_ALT + "\nZusatz: [Plan nochmal](../../RENOVATION_PLAN.md).\n")
    _git(wurzel, "commit", "-q", "-am", "Papier geaendert, Link heil")
    status, text = ticket_sitzung._papier_pruefen(wurzel)
    assert status == "ok", "heiles Papier haelt an: %s\n%s" % (status, text)

    # Hauptprobe: derselbe Weg mit totem Link.
    _schreibe(wurzel, rel, MEMO_ALT + "\nZusatz: [Weg](gibt-es-nicht.md).\n")
    _git(wurzel, "commit", "-q", "-am", "Papier geaendert, toter Link")
    status, text = ticket_sitzung._papier_pruefen(wurzel)
    assert status == "befund", "Status %s statt befund:\n%s" % (status, text)
    # landen kuerzt die Ausgabe auf das Ende (INTEGRITAET_TAIL): die Summenzeile
    # "(A=1, B=0, ...)" bleibt, der einzelne Link-Befund nicht immer.
    assert re.search(r"\bA=[1-9]", text), text
