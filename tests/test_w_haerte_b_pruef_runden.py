"""W-HAERTE-B (Ticket #495, SYS-HAERTE-01 Paket B): die Pruef-Runden-Sperre.

Beispiele 1 bis 12 und 14 bis 18 des Bauplans `BAUPLAN_SYS-HAERTE-01_W-HAERTE-B.md` (Abschnitt
Abnahme; Beispiel 13 entfaellt, B5 ist geparkt als P-4 -> dafuer kein Test), je mindestens ein Test,
Testname `test_beispiel_<nr>_<kurz>`. Geschrieben VOR dem Bau von einem anderen Modell als dem Bauer
(Trennung Test-Schreiber/Bauer). Diese Datei enthaelt keine Implementierung.

Aufbau: kein Modell-Lauf, kein Netz. `gegencheck.py` laeuft IM Prozess ueber `gc.main(argv)` mit
Attrappen fuer `run_adapter` (Urteil je Pruefer-Platz: GO | NO-GO | AUSFALL | RIEGEL),
`waehle_pairing` (festes Paar, keine Reserve) und den DOCWACHT-Waechter; die Git-Welt ist ein
Wegwerf-Repo in `tmp_path` (das Buch liegt dort unter `.git/ks_pruef_runden/`). Das Buch wird nie
von Hand beschrieben, sondern nur durch echte Laeufe der Attrappen-Welt aufgebaut: die Tests haengen
so nicht am JSON-Format des Buchs. `kontra.py` und die Graph-Knoten laufen mit `subprocess.run`
als Attrappe (Vorbild `test_kontra.py`, `test_graph_prototype_w_graph2.py`).

Annahmen ueber Namen, die der Plan nicht festlegt (jede steht im Test als `# Annahme:`):
  * Schalter `--hans-go`, `--ketten-papier` (wiederholbar), `--ketten-plan` an `gegencheck.py`
    (Plan nennt sie "Arbeitsname"); an `kontra.py` (`run`, `treue`) und am Graph-Starter nur `--hans-go`.
  * Das Buch liegt in `<git-common-dir>/ks_pruef_runden/*.json` (Plan B1, WG-6).
  * Argument-Attribut `hans_go` (kontra-Namespace, Graph-Zustandsfeld, Graph-Parser).
  * Graph meldet die Weigerung in `vorfeld_block_grund` mit dem Wortlaut "wartet auf Hans-Go".
  * Exit 5 bleibt in `kontra.py` ein von Null verschiedener Exit; die Meldung nennt "Hans-Go".

Soll-Zustand heute (vor dem Bau): rot, wo die Faehigkeit fehlt (alle Sperr-, Zaehl-, Ketten-,
Durchreich- und Graph-Faelle); gruen duerfen heute die Gegenproben sein (Beispiel 1 ohne Buch-Pruefung
gibt es nicht; gruen heute: Beispiel 12 Audit, Beispiel 4/5/6-Total-Ausfall-Teile ohne Sperre, die
Attrappen-Probe). Das Ergebnis je Test steht im Bericht des Test-Schreibers.
"""
# K1 (#1981): frueher test_beispiel_2_vierter_lauf_ohne_marke_exit_5_ohne_pruefer — ersetzt (Exit 5 entfaellt; vierter Lauf warnt laut).
import contextlib
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import gegencheck as gc  # noqa: E402
import kontra  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import test_kontra as _tk  # noqa: E402
import test_graph_prototype_w_graph2 as _tg  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="jedes Beispiel baut eine Kette ueber mehrere Laeufe von gegencheck.py in einer echten Wegwerf-Git-Welt (git init, Buch im git-dir); Kontra-/Graph-Faelle ueber die Prozessgrenze",
    zustaendig="#495",
)

MARKE = "2026-11-11 Go dritte Überarbeitungs-Runde"
# K1 (#1981, Hans-Ja 2026-11-15): Halt (5) nach Gewicht, nie nach Rundenzahl. Die Zaehlung bleibt; die vierte und jede
# weitere neue Fassung startet ihre Pruefer und warnt laut (stderr), Exit 5 / Sperre entfallen.
MELDUNG = "weitere Überarbeitungs-Runde"
GO, NOGO, AUSFALL, RIEGEL = "GO", "NO-GO", "AUSFALL", "RIEGEL"
# Standard-Urteil zum Aufbauen einer Kette: kein GO.GO, damit keine Freigabe entsteht.
KETTE = (NOGO, GO)
GO_GO = (GO, GO)
PLAETZE = (("opencode", "openai/gpt-6.1-sol"), ("opencode", "opencode-go/deepseek-v4.1-flash"))


# --- Attrappen-Welt --------------------------------------------------------------------------

class Ergebnis:
    """Ergebnis eines gegencheck.py-Laufs: Exit, stdout, stderr, gerufene Pruefer (Kennungen)."""

    def __init__(self, code, out, err, aufrufe):
        self.code, self.out, self.err, self.aufrufe = code, out, err, aufrufe

    @property
    def gestartet(self):
        return bool(self.aufrufe)

    @property
    def gesperrt(self):
        return self.code == 5 and not self.aufrufe  # K1: kommt nicht mehr vor (siehe gewarnt)

    @property
    def gewarnt(self):
        return self.gestartet and self.code != 5 and MELDUNG in self.err

    @property
    def ids(self):
        return sorted({a["pruefung_id"] for a in self.aufrufe})


class Welt:
    """Wegwerf-Git-Repo + Attrappen fuer gegencheck.py (im Prozess)."""

    def __init__(self, repo):
        self.repo = repo
        self.urteile = KETTE
        self.aufrufe = []

    # -- Buch (nur lesend; Ort laut Plan B1) --
    @property
    def buch_ordner(self):
        return self.repo / ".git" / "ks_pruef_runden"

    def buch(self):
        return sorted(self.buch_ordner.glob("*.json")) if self.buch_ordner.is_dir() else []

    def buch_text(self):
        return "\n".join(p.read_text(encoding="utf-8") for p in self.buch())

    # -- Attrappen --
    def _adapter(self, cli, model, prompt_file, timeout, effort=None, popen_fn=None,
                 pid_melder=None, **kw):
        self.aufrufe.append(dict(kw, cli=cli, model=model))
        spez = self.urteile[int(kw["pruef_platz"])]
        basis = {"cli": cli, "model": model}
        if spez == GO:
            return dict(basis, adapter_exit=0, returncode=0, raw_output="VERDIKT: GO\n", error="")
        if spez == NOGO:
            return dict(basis, adapter_exit=0, returncode=0, error="",
                        raw_output="VERDIKT: NO-GO\n1. Blocker: scripts/x.py:12 — falsch\n")
        if spez == RIEGEL:
            return dict(basis, adapter_exit=3, returncode=3, raw_output="", error="Geheimnis-Riegel")
        return dict(basis, adapter_exit=1, returncode=1, raw_output="", error="boom")

    def inprozess(self, argv, urteile=None):
        """gc.main(argv) im Prozess; (code, stdout, stderr, aufrufe dieses Laufs)."""
        if urteile is not None:
            self.urteile = urteile
        davor = len(self.aufrufe)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = gc.main(argv)
            except SystemExit as exc:          # argparse: unbekannter Schalter -> lesbarer Fehlschlag statt Abbruch
                code = exc.code if isinstance(exc.code, int) else 1
        return Ergebnis(code, out.getvalue(), err.getvalue(), self.aufrufe[davor:])

    # -- Dateien --
    def schreibe(self, rel, text):
        pfad = self.repo / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(text, encoding="utf-8")
        return rel

    # -- Laufarten --
    def plan(self, text, urteile=KETTE, hans_go=None, name="PLAN.md", art="plan", extra=()):
        """`gegencheck.py --pruef-art plan --prompt-file <name>` auf der Fassung `text`."""
        self.schreibe(name, text)
        argv = ["--native", "claude", "--prompt-file", name, "--pruef-art", art]
        if hans_go is not None:
            argv += ["--hans-go", hans_go]
        return self.inprozess(argv + list(extra), urteile)

    def treue(self, b_text, nr, urteile=KETTE, hans_go=None):
        """Treue-Lauf wie ihn kontra.py baut: Grundlage-Kopie im neuen treue_grundlage_-Ordner."""
        self.schreibe("konzepte/K.md", "# Konzept K\n\nZ1 Zusage.\n")
        self.schreibe("bauplaene/B.md", b_text)
        kopie = self.schreibe("plan/_runtime/treue_grundlage_%s/0_K.md" % nr, "# Konzept K\n\nZ1 Zusage.\n")
        self.schreibe("plan/_runtime/ks_treue_%s.md" % nr, "Treue-Prompt\n")
        # Annahme: Schalter --ketten-papier (wiederholbar, Ursprungs-Pfade) und --ketten-plan (Plan-Doc).
        argv = ["--native", "claude", "--prompt-file", "plan/_runtime/ks_treue_%s.md" % nr,
                "--pruef-art", "treue", "--papier-datei", kopie, "--papier-datei", "bauplaene/B.md",
                "--ketten-papier", "konzepte/K.md", "--ketten-papier", "bauplaene/B.md",
                "--ketten-plan", "bauplaene/B.md"]
        if hans_go is not None:
            argv += ["--hans-go", hans_go]
        return self.inprozess(argv, urteile)

    def kontra(self, b_text, urteile=KETTE, hans_go=None):
        """Kontra-Lauf wie ihn kontra.py run baut: Plan-Doc B als Papier, Angriffs-Prompt konstant."""
        self.schreibe("bauplaene/B.md", b_text)
        self.schreibe("plan/_runtime/ks_kontra.md", "Kontra-Angriff\n")
        argv = ["--native", "claude", "--prompt-file", "plan/_runtime/ks_kontra.md",
                "--pruef-art", "kontra", "--papier-datei", "bauplaene/B.md",
                "--ketten-papier", "bauplaene/B.md", "--ketten-plan", "bauplaene/B.md"]
        if hans_go is not None:
            argv += ["--hans-go", hans_go]
        return self.inprozess(argv, urteile)


def fassung(name):
    return "# PLAN P\n\nFassung %s\n\n## Prüfungen\n\n| Art | Lauf | Modelle | Urteil | Log-Pfad |\n|---|---|---|---|---|\n" % name


def mit_pruefzeile(text, lauf="20261111T010101-aaaaaaaa"):
    return text + "| Plan-Gegencheck | %s · Runde 1 | `m1` · `m2` | NO-GO · GO | `plan/_runtime/x.log` |\n" % lauf


@pytest.fixture
def welt(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
                    "-m", "Start"], cwd=str(repo), check=True)
    monkeypatch.chdir(repo)
    w = Welt(repo)
    for var in ("KS_SPUREN_AN", "LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", repo / "plan" / "_runtime")
    monkeypatch.setattr(gc, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda *a, **k: None)
    monkeypatch.setattr(gc, "run_adapter", w._adapter)
    monkeypatch.setattr(gc, "waehle_pairing",
                        lambda *a, **k: (list(PLAETZE), "test", []))
    return w


def baue_kette(w, namen, urteile=KETTE, name="PLAN.md"):
    """Laeuft die Fassungen `namen` nacheinander (ohne Marke); jeder Lauf muss starten."""
    ergebnisse = []
    for n in namen:
        r = w.plan(fassung(n), urteile=urteile, name=name)
        assert r.gestartet and r.code != 5, ("Aufbau-Lauf %s wurde gesperrt" % n, r.err)
        ergebnisse.append(r)
    return ergebnisse


def ist_weigerung(r):
    """K1: ``Weigerung`` heisst jetzt: der Lauf startet und warnt laut, weil die Fassung ueber der Zaehl-Schwelle liegt."""
    return r.gewarnt


# --- Probe der Attrappen-Welt (nicht Teil der Abnahme) -----------------------------------------

def test_attrappe_urteile_ergeben_erwartete_exits(welt):
    """Gegenprobe der Test-Infrastruktur (heute gruen): die Attrappen liefern die Exits GO/NO-GO/Ausfall/Riegel."""
    assert welt.plan(fassung("p1"), urteile=GO_GO).code == 0
    assert welt.plan(fassung("p2"), urteile=KETTE).code == 2
    assert welt.plan(fassung("p3"), urteile=(AUSFALL, AUSFALL)).code == 1
    assert welt.plan(fassung("p4"), urteile=(GO, RIEGEL)).code == 3


# --- Beispiele 1 bis 5 ------------------------------------------------------------------------

def test_beispiel_1_drei_laeufe_ohne_marke_buch_hat_drei_dateien(welt):
    """Beispiel 1: Erstpruefung und zwei Ueberarbeitungen laufen ohne Marke; das Buch hat drei Dateien."""
    ergebnisse = baue_kette(welt, ["a", "b", "c"])
    assert len(welt.buch()) == 3, welt.buch()
    # Annahme: der gezaehlte Wert ersetzt "unbekannt" (Plan B2); der genaue Zaehlstand (vor oder nach dem Lauf) bleibt offen.
    for r in ergebnisse:
        werte = {a["pruef_runde"] for a in r.aufrufe}
        assert len(werte) == 1 and next(iter(werte)).isdigit(), werte


def test_beispiel_2_vierter_lauf_ohne_marke_warnt_laut_und_laeuft(welt):
    """Beispiel 2 (K1, #1981): der vierte Lauf ohne --hans-go startet seine Pruefer, warnt laut, nennt die drei Laeufe; vierte Buch-Datei."""
    dreier = baue_kette(welt, ["a", "b", "c"])
    r = welt.plan(fassung("d"))
    assert r.code != 5 and r.gestartet, (r.code, r.err)      # keine Sperre mehr
    assert MELDUNG in r.err, r.err
    for davor in dreier:
        assert davor.ids[0] in r.err, ("gezaehlter Lauf fehlt in der Liste", davor.ids, r.err)
    assert len(welt.buch()) == 4, welt.buch()                # die Zaehlung bleibt, der vierte Lauf steht im Buch


def test_beispiel_3_vierter_lauf_mit_marke_laeuft_marke_im_buch_und_befund(welt):
    """Beispiel 3: mit --hans-go laeuft der vierte Lauf, die Marke steht im Buch und im Lauf-Befund; ein fuenfter braucht eine eigene Marke."""
    baue_kette(welt, ["a", "b", "c"])
    r4 = welt.plan(fassung("d"), hans_go=MARKE)
    assert r4.gestartet and r4.code != 5, r4.err
    assert MARKE in welt.buch_text()                         # Annahme: Marke als Klartext im Buch
    # Annahme: der Lauf-Befund (stdout-Report oder stderr) nennt die Marke, ggf. JSON-escaped.
    assert MARKE in r4.out + r4.err or json.dumps(MARKE)[1:-1] in r4.out + r4.err
    assert len(welt.buch()) == 4
    r5 = welt.plan(fassung("e"))
    assert ist_weigerung(r5), r5.err
    r5b = welt.plan(fassung("e"), hans_go="2026-11-12 Go vierte Runde")
    assert r5b.gestartet and r5b.code != 5, r5b.err


def test_beispiel_3_wiederholung_der_freigegebenen_fassung_braucht_keine_neue_marke(welt):
    """Beispiel 3 / E-5: die Marke gilt fuer die Fassung, die sie eroeffnet; ein weiterer Versuch derselben Fassung laeuft ohne neue Marke."""
    baue_kette(welt, ["a", "b", "c"])
    assert welt.plan(fassung("d"), hans_go=MARKE).gestartet
    wieder = welt.plan(fassung("d"))
    assert wieder.gestartet and wieder.code != 5, wieder.err


@pytest.mark.parametrize("leer", ["", "   ", "\t"])
def test_beispiel_4_leere_marke_gilt_als_fehlend(welt, leer):
    """Beispiel 4: --hans-go leer oder nur Leerzeichen gilt als fehlend (Exit 5 wie Beispiel 2)."""
    baue_kette(welt, ["a", "b", "c"])
    r = welt.plan(fassung("d"), hans_go=leer)
    assert ist_weigerung(r), (r.code, r.err)   # K1: leere Marke = keine Marke -> laute Warnung, Lauf laeuft
    assert len(welt.buch()) == 4


def test_beispiel_5_geheimnis_riegel_zaehlt_nicht(welt):
    """Beispiel 5: zwei gezaehlte Laeufe, dazwischen Exit 3; der naechste Lauf ist der dritte und laeuft ohne Marke."""
    baue_kette(welt, ["a", "b"])
    riegel = welt.plan(fassung("x"), urteile=(GO, RIEGEL))
    assert riegel.code == 3
    dritter = welt.plan(fassung("c"), urteile=KETTE)
    assert dritter.gestartet and dritter.code != 5, dritter.err
    # Beleg, dass er als dritter zaehlt (und der Riegel-Lauf nicht): der vierte neue Lauf wird gesperrt.
    assert ist_weigerung(welt.plan(fassung("d")))


# --- Beispiel 6: Ausfall, Wiederholung, Prueflinie --------------------------------------------

def test_beispiel_6_wiederholung_am_gleichen_text_zaehlt_nicht_neu(welt):
    """Beispiel 6: ein Pruefer ohne Urteil -> Fassung zaehlt einmal; der Router traegt nur seine Pruef-Zeile ein, derselbe Text noch einmal -> zaehlt nicht neu."""
    a = fassung("a")
    welt.plan(a, urteile=(NOGO, AUSFALL))                              # Fassung a zaehlt mit dem einen Urteil (PG-4)
    wieder = welt.plan(mit_pruefzeile(a), urteile=(NOGO, NOGO))        # Wiederholung desselben Textes + Pruef-Zeile
    assert wieder.gestartet and wieder.code != 5
    # Waere die Wiederholung eine neue Fassung, waere c schon die vierte und gesperrt.
    assert welt.plan(fassung("b")).gestartet
    c = welt.plan(fassung("c"))
    assert c.gestartet and c.code != 5, ("Wiederholung zaehlte faelschlich als eigene Runde", c.err)
    # ... und c war die dritte: die inhaltliche Aenderung d ist eine weitere Runde und wird gesperrt.
    assert ist_weigerung(welt.plan(fassung("d")))


def test_beispiel_6_total_ausfall_zaehlt_nicht(welt):
    """Beispiel 6: liefert kein Pruefer ein Urteil (Total-Ausfall), zaehlt die Fassung nicht."""
    r = welt.plan(fassung("a"), urteile=(AUSFALL, AUSFALL))
    assert r.code == 1
    baue_kette(welt, ["b", "c", "d"])                                  # 3 gezaehlte Fassungen, a nicht darunter
    assert ist_weigerung(welt.plan(fassung("e")))                      # erst die vierte gezaehlte braucht die Marke


def test_beispiel_6_inhaltliche_aenderung_ist_weitere_runde_derselben_kette(welt):
    """Beispiel 6: aendert der Router den Plan inhaltlich, ist das eine neue Fassung und zaehlt als weitere Runde derselben Kette."""
    baue_kette(welt, ["a", "b", "c"])
    assert ist_weigerung(welt.plan(fassung("c-ueberarbeitet")))


# --- Beispiel 7: Freigabe setzt zurueck, andere Pfade andere Kette -----------------------------

def test_beispiel_7_freigabe_beendet_die_kette(welt):
    """Beispiel 7: nach einer Freigabe (beide Pruefer GO) ist die naechste Aenderung Lauf 1 einer neuen Kette."""
    welt.plan(fassung("a"), urteile=KETTE)
    welt.plan(fassung("b"), urteile=(NOGO, NOGO))
    assert welt.plan(fassung("c"), urteile=GO_GO).code == 0            # Freigabe
    for n in ("d", "e", "f"):                                          # neue Kette: Laeufe 1 bis 3 ohne Marke
        r = welt.plan(fassung(n))
        assert r.gestartet and r.code != 5, (n, r.err)
    assert ist_weigerung(welt.plan(fassung("g")))                      # die neue Kette ist erst bei drei voll


def test_beispiel_7_anderer_plan_pfad_hat_eigene_kette(welt):
    """Beispiel 7: ein anderer Plan-Pfad hat von Anfang an eine eigene Kette."""
    baue_kette(welt, ["a", "b", "c"], name="PLAN.md")
    r = welt.plan(fassung("x"), name="ANDERER_PLAN.md")
    assert r.gestartet and r.code != 5, r.err
    assert ist_weigerung(welt.plan(fassung("d"), name="PLAN.md"))      # die erste Kette bleibt gesperrt


# --- Beispiel 8: kontra.py -------------------------------------------------------------------

class _Motor:
    """subprocess.run-Attrappe fuer kontra.py: sammelt Befehle; Exit/Report waehlbar."""

    def __init__(self, returncode=0, stdout=None, stderr_zeile=None, raw=None):
        self.befehle, self.returncode, self.stderr_zeile = [], returncode, stderr_zeile
        self.stdout, self.raw = stdout, raw

    def __call__(self, befehl, **_kw):
        self.befehle.append(list(befehl))
        if self.stderr_zeile:
            sys.stderr.write(self.stderr_zeile)            # kontra.py erbt stderr des Motors
        stdout = self.stdout
        if stdout is None:
            roh = {"raw": self.raw} if self.raw else {}      # ohne raw: Standard-Rohtext von _tk._finding
            stdout = "" if self.returncode == 5 else json.dumps(_tk._report(
                _tk._finding("claude-sonnet-5-5", cli="claude", **roh), _tk._finding("openai/gpt-6.1-sol", **roh)))
        return types.SimpleNamespace(stdout=stdout, stderr="", returncode=self.returncode)


# Auswertbarer Kontra-Rohtext fuer `kontra.py run` (Kopf + Befundzeile nach BEFUND_RE); `treue` bleibt beim Tabellenkopf.
_KONTRA_ROH = "## KONTRA-BEFUND\nBauteil A -> streichen - Beleg: scripts/a.py:10\n"

_STDERR_SPERRE = "[PRUEFRUNDE] ⛔ dritte Überarbeitungs-Runde ohne Hans-Go — gezählte Läufe: 1, 2, 3\n"


def _kontra_run(monkeypatch, tmp_path, motor, argv_extra=(), nr=0):
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\n\nVolltext des Plans.\n", encoding="utf-8")
    monkeypatch.setattr(kontra.subprocess, "run", motor)
    monkeypatch.setattr(kontra, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))
    argv = ["run", "--native", "claude", "--plan-doc", str(plan),
            "--out", str(tmp_path / ("angriff_%d.md" % nr))] + list(argv_extra)
    args = kontra.baue_parser().parse_args(argv)           # Annahme: --hans-go ist ein Schalter von `run`
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.run(args)
    return code, out.getvalue(), err.getvalue(), plan


def _kontra_treue(monkeypatch, tmp_path, motor, nr, hans_go=None):
    """kontra.treue mit Versuchsobjekt-Konzept: legt je Aufruf einen NEUEN treue_grundlage_-Ordner an."""
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    vo = tmp_path / "docs" / "vorhaben" / "bau-system" / "1500-t" / "KONZEPT_SYS-DL-01.md"
    vo.parent.mkdir(parents=True, exist_ok=True)
    vo.write_text("# KONZEPT — DL\nKernziel: Zuege abnehmen.\n", encoding="utf-8")
    konzept, plan = _tk._treue_docs(tmp_path, vo_konzept="SYS-DL-01", vo_plan="SYS-DL-01")
    monkeypatch.setattr(kontra.subprocess, "run", motor)
    monkeypatch.setattr(kontra, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))
    argv = ["treue", "--native", "claude", "--plan-doc", str(konzept), "--plan-doc", str(plan),
            "--out", str(tmp_path / ("treue_prompt_%d.md" % nr))]
    if hans_go is not None:
        argv += ["--hans-go", hans_go]
    args = kontra.baue_parser().parse_args(argv)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.treue(args)
    return code, out.getvalue(), err.getvalue(), konzept, plan


def _wert_nach(befehl, flag):
    return [befehl[i + 1] for i, t in enumerate(befehl) if t == flag]


@pytest.mark.parametrize("verb", ["run", "treue"])
def test_beispiel_8_kontra_meldet_die_weigerung_benannt(monkeypatch, tmp_path, verb):
    """Beispiel 8: kontra.py (run und treue) meldet Exit 5 des Motors als benannte Weigerung, nicht als 'nicht auswertbar'."""
    motor = _Motor(returncode=5, stderr_zeile=_STDERR_SPERRE)
    if verb == "run":
        code, out, err, _plan = _kontra_run(monkeypatch, tmp_path, motor)
    else:
        code, out, err, _k, _p = _kontra_treue(monkeypatch, tmp_path, motor, nr=0)
    assert len(motor.befehle) == 1
    assert code != 0                                          # Annahme: Weigerung bleibt ein Nicht-Null-Exit
    gemeldet = out + err
    assert "Hans-Go" in gemeldet.replace(_STDERR_SPERRE, ""), gemeldet   # kontra.py nennt die Weigerung selbst
    for ausfall_wort in ("keinen lesbaren Befund", "nicht auswertbar", "0 von 2"):
        assert ausfall_wort not in gemeldet, (ausfall_wort, gemeldet)


def test_beispiel_8_kontra_run_reicht_die_marke_durch_und_laeuft(monkeypatch, tmp_path):
    """Beispiel 8: mit --hans-go wird die Marke an gegencheck.py durchgereicht (run); der Lauf laeuft."""
    motor = _Motor(returncode=0, raw=_KONTRA_ROH)
    code, _out, _err, plan = _kontra_run(monkeypatch, tmp_path, motor, ["--hans-go", MARKE])
    assert code == 0 and len(motor.befehle) == 1
    assert _wert_nach(motor.befehle[0], "--hans-go") == [MARKE]
    # Annahme: kontra.py reicht das Plan-Doc als Ursprungs-Pfad und als Plan der Kette durch.
    assert {str(Path(p).resolve()) for p in _wert_nach(motor.befehle[0], "--ketten-papier")} == {str(plan.resolve())}
    assert {str(Path(p).resolve()) for p in _wert_nach(motor.befehle[0], "--ketten-plan")} == {str(plan.resolve())}


def test_beispiel_8_kontra_treue_reicht_die_marke_durch_und_laeuft(monkeypatch, tmp_path):
    """Beispiel 8: mit --hans-go wird die Marke an gegencheck.py durchgereicht (treue); der Lauf laeuft."""
    motor = _Motor(returncode=0)
    code, _out, _err, _k, _p = _kontra_treue(monkeypatch, tmp_path, motor, nr=0, hans_go=MARKE)
    assert code == 0 and len(motor.befehle) == 1
    assert _wert_nach(motor.befehle[0], "--hans-go") == [MARKE]


def test_beispiel_8_ohne_marke_keine_marke_in_der_zeile(monkeypatch, tmp_path):
    """Beispiel 8, Gegenprobe: ohne --hans-go steht kein --hans-go in der gegencheck-Zeile (kontra.py erfindet keine Marke)."""
    motor = _Motor(returncode=0)
    _kontra_run(monkeypatch, tmp_path, motor)
    assert "--hans-go" not in motor.befehle[0]


# --- Beispiel 9: Hand und Graph im selben Buch --------------------------------------------------

def _graph_laeuft_im_prozess(welt):
    """subprocess.run-Attrappe fuer die Graph-Knoten: gegencheck.py-Aufrufe laufen im Prozess in dieselbe Welt."""
    echtes_run = subprocess.run

    def fake(cmd, *a, **k):
        if len(cmd) > 1 and str(cmd[1]).endswith("gegencheck.py"):
            r = welt.inprozess(list(cmd[2:]))
            return _tg.FakeCompletedProcess(r.code, r.out, r.err)
        return echtes_run(cmd, *a, **k)
    return fake


def test_beispiel_9_hand_und_graph_zaehlen_in_dasselbe_buch(welt):
    """Beispiel 9: zwei Laeufe per Hand, ein dritter im Graphen auf dieselbe Kette -> Buch zaehlt drei; der vierte wird in jedem Weg verweigert."""
    welt.plan(fassung("a"))
    welt.plan(fassung("b"))
    plan_abs = str(welt.repo / "PLAN.md")
    welt.schreibe("PLAN.md", fassung("c"))
    welt.urteile = KETTE
    state = _tg._wb3_state(plan_docs=[plan_abs])
    with patch.object(subprocess, "run", side_effect=_graph_laeuft_im_prozess(welt)):
        out = gp.gegencheck_node(state)
    assert len(welt.buch()) == 3, (welt.buch(), out)
    # Hand-Weg: vierter Lauf (neue Fassung) wird verweigert.
    assert ist_weigerung(welt.plan(fassung("d")))
    # Graph-Weg: vierter Lauf (neue Fassung) endet benannt, kein Pruefer startet.
    welt.schreibe("PLAN.md", fassung("e"))
    gestartet_vorher = len(welt.aufrufe)
    with patch.object(subprocess, "run", side_effect=_graph_laeuft_im_prozess(welt)):
        out4 = gp.gegencheck_node(_tg._wb3_state(plan_docs=[plan_abs]))
    # K1 (#1981): auch der Graph-Weg wird nicht mehr gesperrt; die Pruefer starten, das Buch zaehlt weiter.
    assert len(welt.aufrufe) > gestartet_vorher
    assert "wartet auf Hans-Go" not in str(out4.get("vorfeld_block_grund")), out4
    assert len(welt.buch()) == 5


# --- Beispiel 10: Graph --------------------------------------------------------------------------

_EXIT5_STDERR = ("[PRUEFRUNDE] ⛔ dritte Überarbeitungs-Runde ohne Hans-Go — gezählte Läufe: "
                 "20261111T010101-aaaaaaaa, 20261111T020202-bbbbbbbb, 20261111T030303-cccccccc\n")


def _pruefe_benanntes_ende(out):
    grund = str(out.get("vorfeld_block_grund"))
    assert "wartet auf Hans-Go" in grund, grund                 # Annahme: Wortlaut der Meldung im Block-Grund
    assert "Werkzeug-/Aufruf-/IO-Fehler" not in grund, grund    # nicht als Ausfall


def test_beispiel_10_gegencheck_node_exit_5_ohne_wiederholung():
    """Beispiel 10: gegencheck_node endet bei Exit 5 benannt, ohne Wiederholung (Regel 6) und nicht als Ausfall."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return _tg.FakeCompletedProcess(5, "", _EXIT5_STDERR)

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_tg._wb3_state())
    assert len(calls) == 1                                       # keine Wiederholung
    _pruefe_benanntes_ende(out)
    assert out.get("plan_gc_ausfall_vermerk") is None
    assert gp.route_nach_gegencheck({**_tg._wb3_state(), **out}) == gp.END


def test_beispiel_10_kontra_node_exit_5_benannt():
    """Beispiel 10: kontra_node endet bei Exit 5 benannt, nicht als Ausfall."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return _tg.FakeCompletedProcess(5, "", _EXIT5_STDERR)

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.kontra_node(_tg._wb3_state())
    assert len(calls) == 1
    _pruefe_benanntes_ende(out)
    assert gp.route_nach_kontra({**_tg._wb3_state(), **out}) == gp.END


def test_beispiel_10_treue_node_exit_5_benannt(tmp_path, monkeypatch):
    """Beispiel 10: treue_node endet bei Exit 5 benannt, ohne Wiederholung, nicht als Ausfall."""
    state = _tg._treue_bau_state(tmp_path, monkeypatch)
    calls = []

    def runner(cmd, **kwargs):
        calls.append(list(cmd))
        return _tg.FakeCompletedProcess(5, "", _EXIT5_STDERR)

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.treue_node(state)
    assert len(calls) == 1
    _pruefe_benanntes_ende(out)
    assert "ohne gültigen JSON-Befund" not in str(out.get("vorfeld_block_grund"))
    assert gp.route_nach_treue(out) == gp.END


def test_beispiel_10_startoption_hans_go_wird_durchgereicht(tmp_path, monkeypatch):
    """Beispiel 10: mit Startoption --hans-go reichen alle drei Knoten die Marke an die Skripte durch (Vorbild --docwacht-notausgang)."""
    # Annahme: Zustandsfeld und Parser-Attribut heissen `hans_go`.
    pflicht = ["--welle-id", "TEST-hg", "--set-id", "ticket-9010", "--native", "claude",
               "--prompt-file", "x.md", "--build-cli", "claude", "--build-model", "m",
               "--build-task-file", "t.md", "--build-out-dir", "o", "--test-path", "t.py"]
    assert gp._build_arg_parser().parse_args(pflicht + ["--hans-go", MARKE]).hans_go == MARKE
    assert gp._build_arg_parser().parse_args(pflicht).hans_go is None
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return _tg.FakeCompletedProcess(1, "", "Traceback ...")

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.kontra_node(_tg._wb3_state(hans_go=MARKE))
        gp.gegencheck_node(_tg._wb3_state(hans_go=MARKE))
    for cmd in calls:
        assert cmd[cmd.index("--hans-go") + 1] == MARKE, cmd
    t_state = _tg._treue_bau_state(tmp_path, monkeypatch, hans_go=MARKE)
    t_calls = []
    monkeypatch.setattr(gp.subprocess, "run",
                        lambda cmd, **k: t_calls.append(list(cmd)) or _tg.FakeCompletedProcess(1, "", "Traceback ..."))
    gp.treue_node(t_state)
    assert t_calls[0][t_calls[0].index("--hans-go") + 1] == MARKE


def test_beispiel_10_ohne_startoption_steht_keine_marke_in_der_zeile():
    """Beispiel 10, Gegenprobe: ohne Startoption bleibt die argv byte-gleich (kein --hans-go angehaengt)."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return _tg.FakeCompletedProcess(1, "", "Traceback ...")

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.gegencheck_node(_tg._wb3_state())
    assert calls and all("--hans-go" not in c for c in calls)


# --- Beispiel 11: ohne Spuren, Buch defekt ---------------------------------------------------------

def test_beispiel_11_ohne_spuren_sperrt_der_vierte_lauf_genauso(welt, monkeypatch):
    """Beispiel 11: KS_SPUREN_AN nicht gesetzt und kein Langfuse-Zugang -> der vierte Lauf wird genauso gesperrt."""
    for var in ("KS_SPUREN_AN", "LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        assert var not in os.environ                              # die Welt hat sie entfernt
    baue_kette(welt, ["a", "b", "c"])
    assert ist_weigerung(welt.plan(fassung("d")))


def test_beispiel_11_buch_nicht_schreibbar_laeuft_mit_lauter_zeile(welt):
    """Beispiel 11: ist das Buch nicht schreibbar, laeuft der Lauf mit der Zeile 'Zaehlung nicht moeglich ... Runde unbekannt', pruef_runde = unbekannt."""
    (welt.repo / ".git" / "ks_pruef_runden").write_text("kein Ordner", encoding="utf-8")   # blockiert das Buch
    r = welt.plan(fassung("a"))
    assert r.gestartet and r.code != 5, r.err
    assert "Zählung nicht möglich" in r.err, r.err
    assert "Runde unbekannt" in r.err, r.err
    assert {a["pruef_runde"] for a in r.aufrufe} == {"unbekannt"}


# --- Beispiel 12: Gegenprobe Audit -----------------------------------------------------------------

def test_beispiel_12_audit_im_hand_weg_wird_nicht_gesperrt(welt):
    """Beispiel 12 (Gegenprobe, heute gruen): vier Laeufe --pruef-art audit im Hand-Weg -> der vierte wird nicht verweigert (E-7/P-3)."""
    for n in range(1, 5):
        welt.schreibe("brief_%d.md" % n, "Audit-Brief Fassung %d\n" % n)
        # #5342: der Audit-Aufruf verlangt Bau-Modell, Ticket und Plan-Papier;
        # Bau-Modell aus fremder Familie (anthropic) zum festen Pruefer-Paar
        # (opencode/gpt + deepseek), damit die Wahl-Attrappe unveraendert greift.
        r = welt.inprozess(["--native", "claude", "--prompt-file", "brief_%d.md" % n,
                            "--pruef-art", "audit",
                            "--bau-modell", "claude-sonnet-5-5",
                            "--audit-ticket", "495",
                            "--audit-plan-doc", "brief_%d.md" % n], urteile=KETTE)
        assert r.code != 5 and r.gestartet, (n, r.err)
        assert MELDUNG not in r.err


# --- Beispiel 14: Zaehlregel-Gegenprobe --------------------------------------------------------------

def test_beispiel_14_wiederholung_der_fassung_mit_einem_urteil_laeuft(welt):
    """Beispiel 14: a, b mit je zwei Plaetzen, c mit einem Platz -> gezaehlt 3; die Wiederholung von c laeuft ohne Marke, eine neue Fassung d braucht sie."""
    welt.plan(fassung("a"), urteile=KETTE)
    welt.plan(fassung("b"), urteile=KETTE)
    welt.plan(fassung("c"), urteile=(NOGO, AUSFALL))
    wieder = welt.plan(fassung("c"), urteile=(NOGO, GO))
    assert wieder.gestartet and wieder.code != 5, wieder.err
    d = welt.plan(fassung("d"))
    assert ist_weigerung(d), d.err
    assert welt.plan(fassung("d"), hans_go=MARKE).gestartet


def test_beispiel_14_rueckkehr_auf_gezaehlte_fassung_zaehlt_nicht(welt):
    """Beispiel 14: ein weiterer Versuch auf einer schon gezaehlten Fassung (auch nach Rueckkehr auf eine frueheren) zaehlt nicht."""
    welt.plan(fassung("a"))
    welt.plan(fassung("b"))
    zurueck = welt.plan(fassung("a"))                                  # Rueckkehr auf die erste Fassung
    assert zurueck.gestartet and zurueck.code != 5
    c = welt.plan(fassung("c"))
    assert c.gestartet and c.code != 5, ("Rueckkehr zaehlte faelschlich als Runde", c.err)
    assert ist_weigerung(welt.plan(fassung("d")))


def test_beispiel_14_total_ausfall_und_riegel_zaehlen_nicht(welt):
    """Beispiel 14: ein Lauf ohne auswertbares Urteil (Total-Ausfall) und ein Lauf mit Exit 3 zaehlen nicht."""
    welt.plan(fassung("a"), urteile=(AUSFALL, AUSFALL))
    welt.plan(fassung("b"), urteile=(GO, RIEGEL))
    baue_kette(welt, ["c", "d", "e"])
    assert ist_weigerung(welt.plan(fassung("f")))


# --- Beispiel 15: Kettenschluessel Treue ---------------------------------------------------------------

def test_beispiel_15_gegencheck_erkennt_die_treue_kette_an_den_ursprungs_pfaden(welt):
    """Beispiel 15: drei Treue-Laeufe mit je anderer Grundlage-Kopie -> der vierte ohne --hans-go wird verweigert (Exit 5), mit Marke laeuft er."""
    for nr, text in enumerate(("# Bauplan B\n\nFassung a\n", "# Bauplan B\n\nFassung b\n", "# Bauplan B\n\nFassung c\n")):
        r = welt.treue(text, nr)
        assert r.gestartet and r.code != 5, (nr, r.err)
    vierter = welt.treue("# Bauplan B\n\nFassung d\n", 3)
    assert ist_weigerung(vierter), (vierter.code, vierter.err)
    mit_go = welt.treue("# Bauplan B\n\nFassung d\n", 4, hans_go=MARKE)
    assert mit_go.gestartet and mit_go.code != 5, mit_go.err


def test_beispiel_15_kontra_reicht_ursprungs_pfade_statt_grundlage_kopie_durch(monkeypatch, tmp_path):
    """Beispiel 15: kontra.py treue reicht Konzept und Bauplan als Kettenschluessel durch, nie die treue_grundlage_-Kopie; der Schluessel bleibt ueber Aufrufe gleich."""
    schluessel, kopien = [], []
    for nr in range(3):
        motor = _Motor(returncode=0)
        code, _o, _e, konzept, plan = _kontra_treue(monkeypatch, tmp_path, motor, nr=nr)
        assert code == 0 and len(motor.befehle) == 1, _e
        befehl = motor.befehle[0]
        ketten = _wert_nach(befehl, "--ketten-papier")             # Annahme: Schalter-Name
        assert ketten and not any("treue_grundlage_" in k for k in ketten), ketten
        assert {str(Path(k).resolve()) for k in ketten} == {str(konzept.resolve()), str(plan.resolve())}
        assert {str(Path(p).resolve()) for p in _wert_nach(befehl, "--ketten-plan")} == {str(plan.resolve())}
        schluessel.append(sorted(str(Path(k).resolve()) for k in ketten))
        kopien.append(_wert_nach(befehl, "--papier-datei")[0])
    assert schluessel[0] == schluessel[1] == schluessel[2]
    assert len(set(kopien)) == 3 and all("treue_grundlage_" in k for k in kopien), kopien


def test_beispiel_15_kontra_treue_meldet_die_weigerung_benannt(monkeypatch, tmp_path):
    """Beispiel 15: kontra.py treue meldet die Weigerung benannt (nicht als 'nicht auswertbar')."""
    motor = _Motor(returncode=5, stderr_zeile=_STDERR_SPERRE)
    code, out, err, _k, _p = _kontra_treue(monkeypatch, tmp_path, motor, nr=0)
    assert code != 0
    assert "Hans-Go" in (out + err).replace(_STDERR_SPERRE, ""), err
    assert "keinen lesbaren Befund" not in err and "0 von 2" not in out + err


# --- Beispiel 16: Gegenfall A -----------------------------------------------------------------------

def test_beispiel_16_urteile_ueber_zwei_versuche_zaehlen_eine_runde(welt):
    """Beispiel 16: Fassung c, Versuch 1 nur Platz A, Wiederholung nur Platz B -> eine Runde; Wiederholung und weiterer Versuch laufen ohne Marke, d braucht sie."""
    welt.plan(fassung("a"), urteile=KETTE)
    welt.plan(fassung("b"), urteile=KETTE)
    v1 = welt.plan(fassung("c"), urteile=(NOGO, AUSFALL))                # nur Platz A
    assert v1.gestartet
    v2 = welt.plan(fassung("c"), urteile=(AUSFALL, NOGO))                # Wiederholung: nur Platz B
    assert v2.gestartet and v2.code != 5, v2.err
    v3 = welt.plan(fassung("c"), urteile=(NOGO, NOGO))                   # weiterer Versuch: keine vierte Runde
    assert v3.gestartet and v3.code != 5, v3.err
    assert ist_weigerung(welt.plan(fassung("d")))
    assert welt.plan(fassung("d"), hans_go=MARKE).gestartet


def test_beispiel_16_derselbe_platz_zweimal_zaehlt_einmal(welt):
    """Beispiel 16: urteilt derselbe Platz in beiden Versuchen (A, A), zaehlt die Fassung ebenfalls einmal (und ist keine Freigabe)."""
    welt.plan(fassung("a"), urteile=KETTE)
    welt.plan(fassung("b"), urteile=KETTE)
    welt.plan(fassung("c"), urteile=(GO, AUSFALL))
    zweiter = welt.plan(fassung("c"), urteile=(GO, AUSFALL))
    assert zweiter.gestartet and zweiter.code != 5, zweiter.err
    assert ist_weigerung(welt.plan(fassung("d")))                        # weder vierte Runde noch Freigabe-Reset


def test_beispiel_16_freigabe_zaehlt_die_plaetze_beider_versuche_zusammen(welt):
    """Beispiel 16: fuer die Freigabe zaehlen die Plaetze beider Versuche zusammen (zwei Plaetze, alle GO) -> die Kette ist beendet."""
    welt.plan(fassung("a"), urteile=KETTE)
    welt.plan(fassung("b"), urteile=KETTE)
    welt.plan(fassung("c"), urteile=(GO, AUSFALL))
    welt.plan(fassung("c"), urteile=(AUSFALL, GO))                       # zusammen: A-GO + B-GO = Freigabe
    for n in ("d", "e", "f"):                                            # neue Kette, Laeufe 1 bis 3 ohne Marke
        r = welt.plan(fassung(n))
        assert r.gestartet and r.code != 5, (n, r.err)
    assert ist_weigerung(welt.plan(fassung("g")))


# --- Beispiel 17: Gegenfall B ------------------------------------------------------------------------

def _drei_treue(welt):
    for nr, n in enumerate(("a", "b", "c")):
        assert welt.treue("# Bauplan B\n\nFassung %s\n" % n, nr).gestartet


def test_beispiel_17_freigabe_des_konzepts_setzt_die_treue_kette_nicht_zurueck(welt):
    """Beispiel 17: Plan-Gegencheck GO.GO nur auf das Konzept K -> die Treue-Kette zu B bleibt bei 3, der vierte Lauf wird verweigert."""
    _drei_treue(welt)
    assert welt.plan("# Konzept K\n\nFreigabe\n", urteile=GO_GO, name="konzepte/K.md").code == 0
    assert ist_weigerung(welt.treue("# Bauplan B\n\nFassung d\n", 10))


def test_beispiel_17_nur_die_freigabe_von_b_setzt_die_treue_kette_zurueck(welt):
    """Beispiel 17: erst ein Plan-Gegencheck GO.GO auf B als Plan-Doc setzt die Treue-Kette auf 0."""
    _drei_treue(welt)
    assert welt.plan("# Bauplan B\n\nFreigabe\n", urteile=GO_GO, name="bauplaene/B.md").code == 0
    r = welt.treue("# Bauplan B\n\nFassung d\n", 10)
    assert r.gestartet and r.code != 5, r.err


def test_beispiel_17_freigabe_der_menge_k_b_oder_mit_einem_urteil_setzt_nicht_zurueck(welt):
    """Beispiel 17: Freigabe der Menge {K, B} oder GO.GO mit nur einem auswertbaren Urteil setzt die Treue-Kette nicht zurueck."""
    _drei_treue(welt)
    # Menge {K, B} als eigene Plan-Kette freigegeben (Annahme: ketten-papier gibt die Pfad-Menge der Plan-Kette an).
    welt.schreibe("konzepte/K.md", "# Konzept K\n")
    menge = welt.plan("# Bauplan B\n\nFreigabe Menge\n", urteile=GO_GO, name="bauplaene/B.md",
                      extra=["--papier-datei", "konzepte/K.md", "--papier-datei", "bauplaene/B.md",
                             "--ketten-papier", "konzepte/K.md", "--ketten-papier", "bauplaene/B.md"])
    assert menge.code == 0
    eins = welt.plan("# Bauplan B\n\nFreigabe mit einem Urteil\n", urteile=(GO, AUSFALL), name="bauplaene/B.md")
    assert eins.gestartet
    assert ist_weigerung(welt.treue("# Bauplan B\n\nFassung d\n", 10))


def test_beispiel_17_kontra_kette_auf_b_nur_die_freigabe_von_b_setzt_zurueck(welt):
    """Beispiel 17: dasselbe fuer eine Kontra-Kette auf B: Freigabe von K setzt nicht zurueck, Freigabe von B setzt zurueck."""
    for n in ("a", "b", "c"):
        assert welt.kontra("# Bauplan B\n\nFassung %s\n" % n).gestartet
    welt.plan("# Konzept K\n\nFreigabe\n", urteile=GO_GO, name="konzepte/K.md")
    assert ist_weigerung(welt.kontra("# Bauplan B\n\nFassung d\n"))
    assert welt.plan("# Bauplan B\n\nFreigabe\n", urteile=GO_GO, name="bauplaene/B.md").code == 0
    r = welt.kontra("# Bauplan B\n\nFassung e\n")
    assert r.gestartet and r.code != 5, r.err


# --- Beispiel 18: Mischfall NO-GO + Ausfall ---------------------------------------------------------

def test_beispiel_18_mischfall_nogo_plus_ausfall_zaehlt_drei(welt):
    """Beispiel 18: drei Fassungen mit je Platz A NO-GO und Platz B Ausfall -> drei Runden (keine Freigabe); die vierte ohne Marke endet mit Exit 5, mit Marke laeuft sie."""
    for n in ("a", "b", "c"):
        r = welt.plan(fassung(n), urteile=(NOGO, AUSFALL))
        assert r.gestartet and r.code != 5
    d = welt.plan(fassung("d"), urteile=(NOGO, AUSFALL))
    assert ist_weigerung(d), (d.code, d.err)
    assert len(welt.buch()) == 4                    # K1: der vierte Lauf startet und zaehlt
    mit = welt.plan(fassung("d"), urteile=(NOGO, AUSFALL), hans_go=MARKE)
    assert mit.gestartet and mit.code != 5, mit.err


def test_beispiel_18_total_ausfall_bei_vier_fassungen_zaehlt_null(welt):
    """Beispiel 18: liefert bei vier Fassungen kein Pruefer ein auswertbares Urteil, zaehlen sie 0; der naechste Lauf laeuft ohne Marke."""
    for n in ("a", "b", "c", "d"):
        r = welt.plan(fassung(n), urteile=(AUSFALL, AUSFALL))
        assert r.gestartet and r.code == 1, (n, r.err)
    e = welt.plan(fassung("e"), urteile=KETTE)
    assert e.gestartet and e.code != 5, e.err
