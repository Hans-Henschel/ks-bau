"""SYS-GRAPH-PFLEGE-01, Ticket #3473 (Park-Gruppen G11a, G13): die abgenommenen
Beispiele 1-16 und 18-26 des Bauplans
`BAUPLAN_SYS-GRAPH-PFLEGE-01_W-FORTSETZEN-3473.md`
als Tests, geschrieben VOR dem Bau (der Bauer behandelt die Datei schreibgeschuetzt).
Beispiel 17 (Durchlauf der echten Kette) ist kein Test dieser Datei.

Kein Modell- und kein Netzaufruf, nur Wegwerf-Orte (tmp_path):

* Starter (Beispiele 1-5, 18-22) ueber `graph_starter.main(argv)`: ersetzt sind
  die Ticket-Kennung (`_ticket_identitaet`), der Kind-Start (`_starte_lauf`),
  die Modell-Karte, die Zugangsliste und die Liste der schreibfaehigen CLIs
  (Systemgrenzen); Quittungen schreibt der Starter echt.
* Graph (Beispiele 6-11, 23-26) ueber `run()` mit echtem SQLite-Checkpoint;
  ersetzt ist nur die Prozessgrenze (`subprocess.run`: Bauer, Pruefer,
  Rundenbrief-Pruefung). Der alte Faden entsteht durch einen echten Lauf 1 bis
  zum Ende an der Audit-Runden-Grenze (oder am Tor), Abwandlungen per
  `update_state` auf dem beendeten Faden.
* Pruefrunden-Buch (Beispiele 12, 13) mit Buch-Dateien im Wegwerf-Ordner.
* `status` (Beispiel 14) mit echtem Faden und Quittung.
"""
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Beispiele fahren den echten Graphen mit SQLite-Checkpoint "
                         "ueber mehrere Laeufe (Lauf 1 bis zur Audit-Grenze, Neustart) "
                         "und den echten Starter-Weg ueber main(argv)",
    zustaendig="SYS-GRAPH-PFLEGE-01 #3473",
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp
import graph_starter as gs
import pruef_runden as pr
from _prozess import (RECHNERLAST_ZEIT_ZEILE, griffe_bis_testende,
                      schreibe_bau_auftrag, tote_nummer_mit_griff)

_STARTE_ECHT = gs.starte
KENNUNG = "ticket-9001"
KOPF = "## Befund der Pruefung — Runde "


# =========================================================================== #
# Starter-Welt (Beispiele 1-5, 15, 16, 18-22)
# =========================================================================== #
class _Karte:
    """Modell-Karte an der Systemgrenze: nur die genannten Paare sind Bauer."""

    def __init__(self, frei):
        self.frei = set(frei)

    def bau_freigegeben(self, cli, model):
        return (cli, model) in self.frei

    def kategorie_quelle(self):
        return {}

    def bau_freigegebene(self):
        return sorted(self.frei)


class _Ergebnis:
    def __init__(self, rc, args, starts, out, err):
        self.rc, self.args, self.starts, self.out, self.err = rc, args, starts, out, err

    def uebernahme_zeile(self, run_id="vorlauf-1"):
        marke = "übernommen aus Lauf %s:" % run_id
        zeilen = [z for z in self.out.splitlines() if marke in z]
        assert len(zeilen) <= 1, zeilen
        return zeilen[0] if zeilen else None


class StarterWelt:
    def __init__(self, tmp_path, monkeypatch, capsys):
        self.mp, self.capsys = monkeypatch, capsys
        t = tmp_path / "ticket"
        self.t = t
        for rel, text in {
                "auftrag.md": "Bau-Auftrag ohne Papier-Nennung\n" + RECHNERLAST_ZEIT_ZEILE + "\n",
                "pruef.md": "Audit-Pruefung\n", "P.md": "# Plan P\n", "H.md": "# Haupt\n",
                "plan.md": "Plan-Auftrag\n", "x.md": "anderer Plan-Auftrag\n",
                "neu.md": "# Plan neu\n", "a.md": "# Plan a\n",
                "liste.txt": "P.md\n", "neu.txt": "neu.md\n",
                "B.md": "Beispiel-Auftrag\n", "tests/x.py": "x = 1\n",
                "nennt.md": "Bitte docs aus P.md uebernehmen.\n",
                "D/t.py": "t = 1\n", "E/u.py": "u = 1\n"}.items():
            (t / rel).parent.mkdir(parents=True, exist_ok=True)
            (t / rel).write_text(text, encoding="utf-8")
        self.D, self.Dt = str(t / "D"), str(t / "D" / "t.py")
        self.E, self.Eu = str(t / "E"), str(t / "E" / "u.py")
        monkeypatch.chdir(t)
        monkeypatch.setattr(gs, "REPO_ROOT", t)
        monkeypatch.setattr(gp, "REPO_ROOT", t)
        # Kein Faden: die Vorgabe-Datenbank zeigt in den Wegwerf-Ordner (nicht da).
        monkeypatch.setattr(gp, "CHECKPOINT_DB_VORGABE", t / "_runtime" / "cp.sqlite")
        self.ablage = tmp_path / "graph_laeufe"
        monkeypatch.setattr(gs, "_LAUF_DIR", str(self.ablage))
        monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", KENNUNG))
        import model_registry
        monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
        monkeypatch.setattr(gs, "_modellkarte", lambda: _Karte(
            {("pi", "m1"), ("pi", "m2"), ("opencode", "m1"), ("codex", "gpt-x")}))
        monkeypatch.setattr(gs, "_schreibfaehige_clis", lambda: ("opencode", "claude", "codex", "pi"))
        self.starts = []
        self.faden = None
        # Die Prozessgrenze ist ersetzt: den vom Vorlauf gespeicherten Zustand
        # ebenfalls an der Lesegrenze liefern, nicht mit der Quittung verwechseln.
        monkeypatch.setattr(gp, "faden_steuere_stand", lambda *a: {
            "fehler": None, "vorhanden": self.faden is not None,
            "werte": self.faden, "wartender_halt_grund": None})

        def _kind(argv, python, log_pfad):
            self.starts.append(list(argv))
            return gs.LaufStart(4242, None)
        monkeypatch.setattr(gs, "_starte_lauf", _kind)
        self.pfadtest = []
        echt_pfad = gs._test_pfad_im_bau_ordner

        def _pfadtest(bau, test):
            self.pfadtest.append((bau, test))
            return echt_pfad(bau, test)
        monkeypatch.setattr(gs, "_test_pfad_im_bau_ordner", _pfadtest)

    # Die Angaben aus Beispiel 1 (ausdruecklich auch die Vorgaben --build-cli/--native).
    def basis(self):
        return ["--build-model", "m1", "--build-task-file", "auftrag.md",
                "--prompt-file", "pruef.md", "--build-out-dir", self.D,
                "--test-path", self.Dt, "--plan-doc", "P.md", "--konzept-doc", "keins",
                "--hauptplan-doc", "H.md", "--build-cli", "pi", "--native", "claude",
                "--plan-modell", "m1"]

    @staticmethod
    def angaben(argv):
        return gs._fortsetz_angaben(gs.build_parser().parse_args(argv))

    def quittung(self, argv, run_id="vorlauf-1", mit_angaben=True):
        """Quittung eines Vorlaufs der Kennung, wie `starte()` sie schreibt, als
        JUENGSTE abgelegt (aeltere Quittungen werden zurueckdatiert); Starts
        danach schreiben ihre eigene, noch juengere Quittung."""
        jetzt = datetime.now().timestamp()
        for i, frueher in enumerate(self.quittungen()):
            os.utime(frueher, (jetzt - 7200 - i, jetzt - 7200 - i))
        pfad = gs._lauf_dateiname(KENNUNG, run_id, "json")
        daten = {"run_id": run_id, "welle_id": KENNUNG, "set_id": KENNUNG,
                 "pid": None, "started_at": None, "log": None, "checkpoint_db": None,
                 "angelegt_at": "2026-12-01T00:00:00+00:00"}
        if mit_angaben:
            daten["start_angaben"] = self.angaben(argv)
            args = gs.build_parser().parse_args(argv)
            self.faden = {"build_cli": args.build_cli, "build_model": args.build_model}
        else:
            self.faden = None
        gs._schreibe_json_atomar(pfad, daten)
        os.utime(pfad, (jetzt - 3600, jetzt - 3600))
        return pfad

    def quittungen(self):
        if not self.ablage.is_dir():
            return []
        return sorted(p for p in self.ablage.glob("*.json") if not p.name.endswith(".env.json"))

    def start(self, argv):
        gesehen = {}

        def _huelle(args):
            gesehen["args"] = args
            return _STARTE_ECHT(args)
        self.mp.setattr(gs, "starte", _huelle)
        vorher = len(self.starts)
        self.capsys.readouterr()
        try:
            rc = gs.main(list(argv))
        except SystemExit as exc:
            rc = exc.code
        cap = self.capsys.readouterr()
        return _Ergebnis(rc, gesehen.get("args"), self.starts[vorher:], cap.out, cap.err)


def _ohne(argv, *flags):
    aus, i = [], 0
    while i < len(argv):
        if argv[i] in flags:
            i += 2
            continue
        aus.append(argv[i])
        i += 1
    return aus


def _paare(angaben):
    return list(zip(angaben[::2], angaben[1::2]))


@pytest.fixture
def sw(tmp_path, monkeypatch, capsys):
    return StarterWelt(tmp_path, monkeypatch, capsys)


# =========================================================================== #
# Graph-Welt (Beispiele 6-11, 23-26)
# =========================================================================== #
PLAN_DOCS = ["docs/plan_erbe.md"]


class _Prozess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class GraphWelt:
    """Wegwerf-Wurzel mit Plan-Papier, Auftrag, Pruefttext und Checkpoint; nur die
    Prozessgrenze ist ersetzt. Der Pruefer liefert je Lauf ein belegtes NO-GO mit
    eigener `pruefung_id` (wie `gegencheck.py` je Lauf), der Bauer schreibt nichts."""

    def __init__(self, wurzel, monkeypatch, capsys, welle="TEST-erbe"):
        self.w, self.mp, self.capsys, self.welle = wurzel, monkeypatch, capsys, welle
        for rel, text in {"docs/plan_erbe.md": "Fassung X\n",
                          "auftrag.md": "ORIGINAL-AUFTRAG\n" + RECHNERLAST_ZEIT_ZEILE + "\n",
                          "prompt.md": "Pruefe den Bau.\n",
                          "planauftrag.md": "Schreibe den Plan.\n",
                          "tests/t_probe.py": "x = 1\n"}.items():
            (wurzel / rel).parent.mkdir(parents=True, exist_ok=True)
            (wurzel / rel).write_text(text, encoding="utf-8")
        (wurzel / "_runtime").mkdir(parents=True, exist_ok=True)
        self.db = str(wurzel / "_runtime" / "cp.sqlite")
        monkeypatch.setattr(gp, "REPO_ROOT", wurzel)
        monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(wurzel / "haupt"))
        monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")
        self.audit_nr = 0
        self.ereignisse = []          # ("bau"|"brief", pfad, inhalt) | ("pruefen", n)
        self.bau_hook = None
        self.preflight_rc = 0         # Exit der brief_preflight-Attrappe
        self.audit_text = lambda n: ("BLOCKER-R%d" % n, "audit%06d" % n)
        monkeypatch.setattr(gp.subprocess, "run", self._prozess)

    def _prozess(self, cmd, *a, **k):
        teile = [str(c) for c in cmd]
        if str(gp.GEGENCHECK_SCRIPT) in teile:
            self.audit_nr += 1
            blocker, pid = self.audit_text(self.audit_nr)
            self.ereignisse.append(("pruefen", self.audit_nr))
            f = {"cli": "opencode", "model": "m", "adapter_exit": 0, "returncode": 0,
                 "run_status": "ok", "verdict": "NO-GO", "blockers": [blocker],
                 "note": "", "pruefblockade": [], "pruefung_id": pid}
            return _Prozess(2, json.dumps({"native": "claude", "native_key": "claude",
                                           "findings": [f], "exit_verdict": "NO-GO"}))
        if any(t.endswith("brief_preflight.py") for t in teile):
            pfad = teile[teile.index("--brief-file") + 1]
            inhalt = (Path(pfad).read_text(encoding="utf-8")
                      if Path(pfad).is_file() else None)
            self.ereignisse.append(("brief", pfad, inhalt))
            return _Prozess(self.preflight_rc, "", "" if self.preflight_rc == 0
                            else "Attrappe: Rundenbrief ungueltig\n")
        if str(gp.BUILD_SCRIPT) in teile:
            pfad = teile[teile.index("--task-file") + 1]
            inhalt = (Path(pfad).read_text(encoding="utf-8")
                      if Path(pfad).is_file() else None)
            self.ereignisse.append(("bau", pfad, inhalt))
            if self.bau_hook:
                self.bau_hook(len(self.baue()))
            return _Prozess(0, "")
        return _Prozess(0, "")

    def baue(self, ab=0):
        return [e for e in self.ereignisse[ab:] if e[0] == "bau"]

    def plan(self, inhalt):
        (self.w / PLAN_DOCS[0]).write_text(inhalt, encoding="utf-8")
        return self.fp()

    def fp(self):
        fp, grund, _ = gp._plan_pruefwert(self.w, PLAN_DOCS)
        assert fp, grund
        return fp

    def zustand(self, **kw):
        """Frischer Start-Zustand wie aus `main()` (Mangel-Felder leer)."""
        st = {
            "welle_id": self.welle, "set_id": "ticket-9002",
            "build_cli": "opencode", "build_model": "some-model",
            "build_task_file": str(self.w / "auftrag.md"), "build_out_dir": "out",
            "build_returncode": None, "test_path": ["tests/t_probe.py"],
            "test_returncode": None, "test_commit_sha": None, "native": "claude",
            "prompt_file": str(self.w / "prompt.md"), "pruefen_returncode": None,
            "pruefen_verdict": None, "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
            "versuche_stale": 0, "modell_wechsel": 0, "fingerprint_historie": [],
            "pruefer_override": [], "wechsel_vermerk": [], "effort_override": [],
            "bau_modell_override": None, "bau_cli_override": None,
            "pruefen_report": None, "eskalation_log": [], "abbruch_grund": None,
            "lauf_start_ts": None, "eskalation_aktiv": True, "letzte_quelle": "",
            "naechstes_ziel": "", "test_gate_ok": None, "test_output_tail": [],
            "main_root": None, "bau_go_block_grund": None, "checkpoint_db": self.db,
            "plan_tor_scharf": False, "plan_block_grund": None,
            "vorfeld_tor_scharf": False, "steuer_profil_name": "test",
            "steuer_profil_halt_vor": [], "steuer_profil_halt_nach": [],
            "teil": None, "antwort_halt_antwort": None, "antwort_halt_grund": None,
            "freigegebener_plan_fp": None, "freigabe_block_grund": None,
            # wie der Starter: --e2-rueckkanal scharf
            "e2_rueckkanal_scharf": True,
            "e2_maengel": [], "e2_task_file": None, "audit_nogo_runden": 0,
            "audit_nogo_wortlaut": [], "plan_docs": list(PLAN_DOCS),
        }
        st.update(kw)
        return st

    def lauf1(self, **kw):
        """Echter Lauf 1: jedes belegte Audit-NO-GO haelt, der Router urteilt
        `bindet`, bis der Lauf endet (Audit-Runden-Grenze oder Tor-Ende)."""
        st = self.zustand(**kw)
        erg = gp.run(st, steuer_profil="test")
        antworten = 0
        while erg.get("__interrupt__"):
            antworten += 1
            assert antworten <= 4, "Lauf 1 endet nicht"
            erg = gp.run(st, fortsetzen="bindet", steuer_profil="test")
        return erg

    def _cfg(self, welle=None):
        return {"configurable": {"thread_id": welle or self.welle}}

    def faden(self, welle=None):
        return dict(gp.build_graph(self.db).get_state(self._cfg(welle)).values)

    def faden_setzen(self, werte, welle=None):
        """Abwandlung auf dem BEENDETEN Faden; er bleibt beendet (kein Halt)."""
        c = gp.build_graph(self.db)
        c.update_state(self._cfg(welle), werte, as_node="abbruch_node")
        assert tuple(c.get_state(self._cfg(welle)).next) == ()

    def lauf2(self, von="bau", stopp=False, bis=None, **kw):
        """Neuer Lauf derselben Kennung. Der Eintritts-Zustand wird am ersten
        Knoten (`plan_node`) abgelesen; `stopp` beendet den Lauf dort (Attrappe
        hinter dem Erbe-Schritt), sonst laeuft der echte Knoten weiter.
        Die Attrappe gilt nur fuer diesen einen Lauf: danach steht wieder der
        echte `plan_node` (sonst endete ein folgender Lauf 1 am Plan-Knoten)."""
        eintritt = []
        echt = gp.plan_node

        def _plan(state):
            eintritt.append(dict(state))
            if stopp:
                return {"plan_block_grund": "Attrappe: Ende nach dem Eintritt"}
            return echt(state)
        self.mp.setattr(gp, "plan_node", _plan)
        self.capsys.readouterr()
        ab = len(self.ereignisse)
        laufargs = {"steuer_profil": "test"}
        if von is not None:
            laufargs["von"] = von
        if bis is not None:
            laufargs["bis"] = bis
        try:
            erg = gp.run(self.zustand(**kw), **laufargs)
        finally:
            self.mp.setattr(gp, "plan_node", echt)
        assert gp.plan_node is echt
        err = self.capsys.readouterr().err
        assert eintritt, "der neue Lauf hat keinen Knoten betreten: %s" % err[-2000:]
        return erg, eintritt[0], err, ab


def _erbe_zeile(err):
    zeilen = [z for z in err.splitlines() if z.startswith("[ERBE]")]
    assert len(zeilen) == 1, "genau eine [ERBE]-Zeile erwartet, gefunden: %r" % zeilen
    return zeilen[0]


def _koepfe(text):
    return (text or "").count(KOPF)


def _ist_null(eintritt):
    assert not eintritt.get("e2_maengel"), eintritt.get("e2_maengel")
    assert not eintritt.get("audit_nogo_wortlaut"), eintritt.get("audit_nogo_wortlaut")
    assert int(eintritt.get("audit_nogo_runden") or 0) == 0


@pytest.fixture
def welt(tmp_path, monkeypatch, capsys):
    zaehler = {"n": 0}

    def neu(welle="TEST-erbe"):
        zaehler["n"] += 1
        return GraphWelt(tmp_path / ("w%d" % zaehler["n"]), monkeypatch, capsys, welle)
    return neu


def _tor_ende(monkeypatch, knoten, feld, nach_bau=3):
    """Hülle um den ECHTEN Knoten: beim `nach_bau`-ten Aufruf endet der Lauf an
    seinem Tor (Feld gesetzt, Route END), sonst laeuft der echte Knoten.
    Begruendung: fuer TEST-Kennungen gibt `commit_node` immer {} zurueck, und
    das scharfe Uebernahme-Tor verlangt einen echten pytest-Bericht."""
    echt = getattr(gp, knoten)
    zahl = {"n": 0}

    def _huelle(state):
        zahl["n"] += 1
        if zahl["n"] == nach_bau:
            return {feld: "Attrappe: Tor-Ende nach dem Bau, vor dem Test"}
        return echt(state)
    monkeypatch.setattr(gp, knoten, _huelle)


def _test_spur(monkeypatch):
    spur = []
    echt = gp.test_node

    def _t(state):
        spur.append(1)
        return echt(state)
    monkeypatch.setattr(gp, "test_node", _t)
    return spur


# =========================================================================== #
# Beispiel 1
# =========================================================================== #
DESTS_1 = ("build_model", "build_task_file", "prompt_file", "build_out_dir", "test_path",
           "plan_doc", "konzept_doc", "hauptplan_doc", "build_cli", "native", "plan_modell")


def test_beispiel_1_fortsetzen_uebernimmt_angaben(sw):
    sw.quittung(sw.basis())
    erg = sw.start(["--fortsetzen", "go"])
    assert erg.rc == 0, erg.err
    ref = gs.build_parser().parse_args(sw.basis())
    for dest in DESTS_1:
        assert getattr(erg.args, dest) == getattr(ref, dest), dest
    zeile = erg.uebernahme_zeile()
    assert zeile is not None, "keine Uebernahme-Zeile: %s" % erg.out
    for flag, wert in _paare(sw.angaben(sw.basis())):
        assert "%s %s" % (flag, wert) in zeile, (flag, wert, zeile)
    assert len(erg.starts) == 1
    # Dieselbe gekapselte Kommandozeile wie mit allen Angaben von Hand.
    hand = sw.start(sw.basis() + ["--fortsetzen", "go"])
    assert hand.rc == 0, hand.err
    assert erg.starts[0] == hand.starts[0]

    # Gegenprobe: Quittung ohne --plan-modell -> laute Meldung, nichts gestartet.
    sw.mp.setattr(gs, "_LAUF_DIR", str(sw.t / "ablage2"))
    sw.ablage = sw.t / "ablage2"
    sw.quittung(_ohne(sw.basis(), "--plan-modell"))
    vorher = sw.quittungen()
    gegen = sw.start(["--fortsetzen", "go"])
    assert gegen.rc == 2
    assert ("Kontra/Treue/Plan-Gegencheck ohne --plan-auftrag braucht --plan-modell "
            "MODELL|keins.") in gegen.err, gegen.err
    assert gegen.args.plan_modell is None
    assert not gegen.starts and sw.quittungen() == vorher


# =========================================================================== #
# Beispiel 2
# =========================================================================== #
def test_beispiel_2_ausdrueckliches_geht_vor(sw):
    sw.quittung(sw.basis())
    fort = sw.start(["--build-cli", "pi", "--build-model", "m2", "--fortsetzen", "go"])
    assert fort.rc == 0, fort.err
    assert fort.args.build_model == "m1"  # Wie der Graph: Faden, kein Modellwechsel.
    assert "massgeblich ist das Paar im Faden" in fort.out
    sw.quittung(sw.basis())
    # Ausdrueckliche Angaben gehen beim NEUSTART unveraendert vor.
    erg = sw.start(["--build-cli", "pi", "--build-model", "m2", "--von", "plan"])
    assert erg.rc == 0, erg.err
    assert erg.args.build_model == "m2"
    assert erg.args.build_cli == "pi"
    zeile = erg.uebernahme_zeile()
    assert zeile is not None, erg.out
    assert "--build-model" not in zeile and "--build-cli" not in zeile, zeile
    # Gruppe G3 (--build-model/--build-cli) auch nach der Parser-Auswertung ausnehmen:
    # 4d: angaben() setzt keine stille --build-cli mehr ein.
    for flag, wert in _paare(sw.angaben(_ohne(sw.basis(), "--build-model", "--build-cli"))):
        if flag in ("--build-model", "--build-cli"):
            continue
        assert "%s %s" % (flag, wert) in zeile, (flag, wert)
    assert erg.args.build_task_file == "auftrag.md" and erg.args.plan_doc == ["P.md"]

    # Gegenprobe G3: Quittung mit codex und Modell.
    codex = _ohne(sw.basis(), "--build-cli", "--build-model") + [
        "--build-cli", "codex", "--build-model", "gpt-x"]
    sw.quittung(codex, run_id="vorlauf-2")
    # --build-cli ausdruecklich (gleich der Vorgabe pi): das Modell wird nicht uebernommen.
    nur_cli = sw.start(["--build-cli", "pi", "--fortsetzen", "go"])
    assert nur_cli.args.build_cli == "pi" and nur_cli.args.build_model is None
    assert nur_cli.rc == 2 and "Paar unvollständig: --build-model fehlt" in nur_cli.err, nur_cli.err
    assert not nur_cli.starts
    # 4d: Nur --build-model ist ein halber Wunsch, keine Vorgabe-CLI.
    nur_modell = sw.start(["--build-model", "m3", "--fortsetzen", "go"])
    assert nur_modell.args.build_cli is None and nur_modell.args.build_model == "m3"
    assert nur_modell.rc == 2 and "beide angeben oder beide weglassen" in nur_modell.err
    assert not nur_modell.starts
    # Ohne beide Schalter: codex und sein Modell werden uebernommen und genannt.
    beide = sw.start(["--fortsetzen", "go"])
    assert beide.rc == 0, beide.err
    assert beide.args.build_cli == "codex" and beide.args.build_model == "gpt-x"
    zeile = beide.uebernahme_zeile("vorlauf-2")
    assert zeile and "--build-cli codex" in zeile and "--build-model gpt-x" in zeile


# =========================================================================== #
# Beispiel 3
# =========================================================================== #
def test_beispiel_3_ohne_quittung_bleibt_pflicht_meldung(sw):
    ohne = sw.start(["--fortsetzen", "go"])
    assert ohne.rc == 2
    assert "Fortsetzen: Faden nicht lesbar oder nicht vorhanden" in ohne.err, ohne.err
    assert not ohne.starts and sw.quittungen() == []

    sw.quittung(sw.basis(), mit_angaben=False)
    vorher = sw.quittungen()
    alt = sw.start(["--fortsetzen", "go"])
    assert alt.rc == 2
    assert "Fortsetzen: Faden nicht lesbar oder nicht vorhanden" in alt.err, alt.err
    assert "Quittung ohne start_angaben" in alt.out + alt.err
    assert not alt.starts and sw.quittungen() == vorher


# =========================================================================== #
# Beispiel 4
# =========================================================================== #
def test_beispiel_4_neustart_uebernimmt_nur_stationsangaben(sw):
    mit_auftrag = sw.basis() + ["--plan-auftrag", "plan.md"]
    sw.quittung(mit_auftrag)

    bau = sw.start(["--von", "bau"])
    assert bau.rc == 0, bau.err
    assert bau.args.build_model == "m1" and bau.args.build_task_file == "auftrag.md"
    assert bau.args.build_out_dir == sw.D and bau.args.test_path == [sw.Dt]
    assert bau.args.plan_doc == ["P.md"]
    assert bau.args.plan_auftrag is None and bau.args.plan_modell is None
    teil, fehler = gs._teil_pruefen_vor_dem_lauf(bau.args)
    assert fehler is None and teil["von"] == "bau"

    # Vor jedem Teilfall ist die Quittung des Vorlaufs wieder die juengste.
    sw.quittung(mit_auftrag)
    plan = sw.start(["--von", "plan"])
    assert plan.rc == 0, plan.err
    assert plan.args.plan_auftrag == "plan.md" and plan.args.plan_modell is None

    # --fortsetzen mit Teil bau..landung im Faden: keins von beiden.
    sw.mp.setattr(gs, "_teil_aus_faden", lambda db, kennung: {
        "von": "bau", "bis": "landung", "laeuft": ["bau", "test", "pruefung", "landung"],
        "ausgelassen": ["plan", "kontra", "treue", "gegencheck"],
        "einstieg": "build_node", "ende_vor": None})
    sw.quittung(mit_auftrag)
    fort_teil = sw.start(["--fortsetzen", "go"])
    assert fort_teil.rc == 0, fort_teil.err
    assert fort_teil.args.plan_auftrag is None and fort_teil.args.plan_modell is None
    assert fort_teil.args.build_model == "m1"
    # Voll-Lauf-Faden (kein Teil): --plan-auftrag wird uebernommen, --plan-modell nicht.
    sw.mp.setattr(gs, "_teil_aus_faden", lambda db, kennung: None)
    sw.quittung(mit_auftrag)
    fort_voll = sw.start(["--fortsetzen", "go"])
    assert fort_voll.rc == 0, fort_voll.err
    assert fort_voll.args.plan_auftrag == "plan.md" and fort_voll.args.plan_modell is None

    sw.quittung(mit_auftrag)
    gegen = sw.start(["--von", "gegencheck"])
    assert gegen.rc == 0, gegen.err
    assert gegen.args.plan_modell == "m1" and gegen.args.plan_auftrag is None
    assert gs._tafel().plan_modell_fehler(vars(gegen.args), pruefung_laeuft=True) is None

    sw.quittung(mit_auftrag)
    ausdruecklich = sw.start(["--von", "gegencheck", "--plan-auftrag", "x.md"])
    assert ausdruecklich.args.plan_modell is None
    assert ausdruecklich.rc == 2
    assert "--plan-auftrag mit --von gegencheck" in ausdruecklich.err, ausdruecklich.err

    # bzw. `keins` mit Grund (Quittung ohne Plan-Auftrag).
    keins = _ohne(sw.basis(), "--plan-modell") + [
        "--plan-modell", "keins", "--plan-modell-grund", "Autor unbekannt"]
    sw.quittung(keins, run_id="vorlauf-2")
    gegen_keins = sw.start(["--von", "gegencheck"])
    assert gegen_keins.rc == 0, gegen_keins.err
    assert gegen_keins.args.plan_modell == "keins"
    assert gegen_keins.args.plan_modell_grund == "Autor unbekannt"


# =========================================================================== #
# Beispiel 5
# =========================================================================== #
def test_beispiel_5_angaben_reisen_ueber_zwei_fortsetzen(sw):
    sw.quittung(sw.basis())
    zweiter = sw.start(["--fortsetzen", "go"])
    assert zweiter.rc == 0, zweiter.err
    quittung = gs._lade_quittung(KENNUNG, KENNUNG, None)
    assert quittung["run_id"] != "vorlauf-1"
    assert quittung["start_angaben"] == sw.angaben(sw.basis())
    dritter = sw.start(["--fortsetzen", "go"])
    assert dritter.rc == 0, dritter.err
    assert dritter.starts[0] == zweiter.starts[0]


# =========================================================================== #
# Beispiel 6
# =========================================================================== #
def _fortschreiben_marke(report):
    """Marke eines Reports ueber den oeffentlichen Weg `e2_maengel_fortschreiben`."""
    _m, _neu, marke = gp.e2_maengel_fortschreiben(
        {"e2_maengel": [], "letzte_quelle": "pruefung", "pruefen_report": report,
         "e2_report_fp": None})
    assert marke
    return marke


def test_beispiel_6_neustart_bau_erbt_bei_gleichem_plan(welt):
    w = welt()
    x = w.fp()
    ende = w.lauf1()
    assert "max_audit_runden=2" in (ende.get("abbruch_grund") or "")
    alt = w.faden()
    assert len(alt["e2_maengel"]) == 2 and alt["letzte_quelle"] == "pruefung"
    assert alt["audit_nogo_runden"] == 2 and alt["e2_task_file"]
    assert alt.get("plan_fp_bau") == x, "Lauf 1 setzt plan_fp_bau im build_node"
    w.faden_setzen({"audit_nogo_wortlaut": ["Wortlaut des vorletzten Befunds"]})
    report = alt["pruefen_report"]

    _erg, eintritt, err, ab = w.lauf2(von="bau")
    assert eintritt["e2_maengel"][:2] == alt["e2_maengel"]
    assert len(eintritt["e2_maengel"]) == 3
    assert eintritt["e2_maengel"][2].startswith(KOPF + "3")
    assert "BLOCKER-R3" in eintritt["e2_maengel"][2]
    wortlaut = gp._audit_nogo_wortlaut(report)
    assert wortlaut and eintritt["audit_nogo_wortlaut"] == wortlaut
    assert eintritt["audit_nogo_runden"] == 2
    assert not eintritt.get("letzte_quelle") and not eintritt.get("pruefen_report")
    assert eintritt.get("e2_task_file") is None
    zeile = _erbe_zeile(err)
    assert ("Plan-Fingerabdruck gleich (%s): Mängel 2, Rundenstand 2 übernommen" % x) in zeile
    bau = w.baue(ab)[0]
    assert bau[1].endswith("auftrag.e2-runde3.md"), bau[1]
    assert bau[2].startswith("ORIGINAL-AUFTRAG")
    assert _koepfe(bau[2]) == 3 and bau[2].count(KOPF + "3") == 1
    for n in (1, 2, 3):
        assert bau[2].count("BLOCKER-R%d" % n) == 1, n

    # Gegenproben: kein zusaetzlicher Block.
    for name, aenderung in (
            ("letzte_quelle test", lambda r: {"letzte_quelle": "test"}),
            ("Report schon angehaengt", lambda r: {"e2_report_fp": _fortschreiben_marke(r)}),
            ("parse_fehler", lambda r: {"pruefen_report": {"parse_fehler": "unlesbar"}}),
            ("leere Findings", lambda r: {"pruefen_report": {"findings": [], "exit_code": 2}})):
        g = welt()
        g.lauf1()
        g.faden_setzen(aenderung(g.faden()["pruefen_report"]))
        _erg, ein, err, _ab = g.lauf2(von="bau", stopp=True)
        assert len(ein["e2_maengel"]) == 2, name
        assert "Plan-Fingerabdruck gleich (%s)" % x in _erbe_zeile(err), name


# =========================================================================== #
# Beispiel 7
# =========================================================================== #
def test_beispiel_7_anderer_plan_beginnt_bei_null(welt):
    w = welt()
    x = w.fp()
    w.lauf1()
    y = w.plan("Fassung Y\n")
    assert x != y
    _erg, eintritt, err, _ab = w.lauf2(von="bau", stopp=True)
    _ist_null(eintritt)
    assert ("Plan-Fassung geändert (%s → %s): Neustart bei null" % (x, y)) in _erbe_zeile(err)


# =========================================================================== #
# Beispiel 8
# =========================================================================== #
def test_beispiel_8_fehlender_fingerabdruck_beginnt_bei_null(welt):
    # Alter Faden ohne Fingerabdruck (Lauf 1 ohne Plan-Papiere).
    a = welt()
    a.lauf1(plan_docs=[])
    alt = a.faden()
    assert not alt.get("plan_fp_bau") and not alt.get("erwarteter_plan_fp")
    assert not alt.get("freigegebener_plan_fp")
    _erg, eintritt, err, _ab = a.lauf2(von="bau", stopp=True)
    _ist_null(eintritt)
    assert "Plan-Stand nicht vergleichbar" in _erbe_zeile(err)

    # Neuer Lauf ohne Plan-Papiere.
    b = welt()
    b.lauf1()
    # #5342: Teil vor `pruefung` enden lassen — hier wird der fehlende Plan
    # gebraucht, die Station pruefung verlangt ihn laut Tafel.
    _erg, eintritt, err, _ab = b.lauf2(von="bau", stopp=True, plan_docs=[],
                                      bis="test")
    _ist_null(eintritt)
    assert "Plan-Stand nicht vergleichbar" in _erbe_zeile(err)

    # Gegenprobe: nur erwarteter_plan_fp X (plan_fp_bau leer) -> Rueckfall, erbt.
    c = welt()
    x = c.fp()
    c.lauf1()
    c.faden_setzen({"plan_fp_bau": None, "erwarteter_plan_fp": x})
    _erg, eintritt, err, _ab = c.lauf2(von="bau", stopp=True)
    assert len(eintritt["e2_maengel"]) == 3
    assert ("Plan-Fingerabdruck gleich (%s)" % x) in _erbe_zeile(err)

    # Gegenprobe: plan_fp_bau X und erwarteter_plan_fp W != X -> verglichen wird X.
    d = welt()
    x = d.fp()
    wfp = d.plan("Fassung W\n")
    assert d.plan("Fassung X\n") == x and wfp != x
    d.lauf1()
    d.faden_setzen({"erwarteter_plan_fp": wfp})
    _erg, eintritt, err, _ab = d.lauf2(von="bau", stopp=True)
    assert len(eintritt["e2_maengel"]) == 3
    assert ("Plan-Fingerabdruck gleich (%s)" % x) in _erbe_zeile(err)

    e = welt()
    e.lauf1()
    e.faden_setzen({"erwarteter_plan_fp": wfp})
    e.plan("Fassung W\n")
    _erg, eintritt, err, _ab = e.lauf2(von="bau", stopp=True)
    _ist_null(eintritt)
    assert ("Plan-Fassung geändert (%s → %s)" % (x, wfp)) in _erbe_zeile(err)


# =========================================================================== #
# Beispiel 9
# =========================================================================== #
def test_beispiel_9_nur_einstieg_bau_erbt(welt):
    for station in ("test", "pruefung", "gegencheck"):
        w = welt()
        w.lauf1()
        _erg, eintritt, err, _ab = w.lauf2(von=station, stopp=True)
        _ist_null(eintritt)
        assert ("Einstieg %s erbt nicht (erbt nur ab: bau)" % station) in _erbe_zeile(err)
    voll = welt()
    voll.lauf1()
    _erg, eintritt, err, _ab = voll.lauf2(von=None, stopp=True)
    _ist_null(eintritt)
    assert "Einstieg plan (Voll-Lauf)" in _erbe_zeile(err)


# =========================================================================== #
# Beispiel 10
# =========================================================================== #
def test_beispiel_10_auftrag_wird_aus_aktuellem_original_neu_abgeleitet(welt):
    w = welt()
    w.lauf1()
    original = w.w / "auftrag.md"
    original.write_text("NEUER-AUFTRAG\n", encoding="utf-8")
    alte_ableitung = w.w / "auftrag.e2-runde3.md"
    alte_ableitung.write_text("ALTER-INHALT\n", encoding="utf-8")

    _erg, eintritt, _err, ab = w.lauf2(von="bau")
    assert len(eintritt["e2_maengel"]) == 3
    ereignisse = w.ereignisse[ab:]
    bau_stelle = next(i for i, e in enumerate(ereignisse) if e[0] == "bau")
    bau = ereignisse[bau_stelle]
    assert Path(bau[1]) == alte_ableitung
    assert bau[2].startswith("NEUER-AUFTRAG") and "ALTER-INHALT" not in bau[2]
    assert _koepfe(bau[2]) == 3
    for n in (1, 2, 3):
        assert bau[2].count("BLOCKER-R%d" % n) == 1, n
    briefe = [e for e in ereignisse[:bau_stelle] if e[0] == "brief"]
    assert briefe and Path(briefe[-1][1]) == alte_ableitung
    # Geprueft wurde genau der Rundenbrief, den der Bauer bekommt.
    assert briefe[-1][2] == bau[2]
    assert original.read_text(encoding="utf-8") == "NEUER-AUFTRAG\n"

    # Der Rundenbrief laeuft wirklich DURCH brief_preflight: lehnt die Pruefung
    # ihn ab, bekommt der Bauer nichts (kein build.py), statt still weiterzubauen.
    g = welt()
    g.lauf1()
    schreibe_bau_auftrag(g.w / "auftrag.md", "NEUER-AUFTRAG\n")
    g.preflight_rc = 1
    ab = len(g.ereignisse)
    with pytest.raises(RuntimeError, match="Rundenbrief blockiert"):
        g.lauf2(von="bau")
    ereignisse = g.ereignisse[ab:]
    briefe = [e for e in ereignisse if e[0] == "brief"]
    assert briefe and Path(briefe[-1][1]) == g.w / "auftrag.e2-runde3.md"
    assert briefe[-1][2].startswith("NEUER-AUFTRAG") and _koepfe(briefe[-1][2]) == 3
    assert not [e for e in ereignisse if e[0] == "bau"]


# =========================================================================== #
# Beispiel 11
# =========================================================================== #
def test_beispiel_11_geerbter_stand_zaehlt_gegen_die_grenze(welt):
    # Geerbter Stand 2: das erste NO-GO des neuen Laufs endet an der Grenze.
    w = welt()
    w.lauf1()
    erg, eintritt, _err, ab = w.lauf2(von="bau")
    assert eintritt["audit_nogo_runden"] == 2
    assert not erg.get("__interrupt__")
    assert "max_audit_runden=2" in (erg.get("abbruch_grund") or "")
    assert len(w.baue(ab)) == 1

    # Geerbter Stand 1: dasselbe NO-GO geht einmal zurueck zum Bau.
    g = welt()
    g.lauf1()
    g.faden_setzen({"audit_nogo_runden": 1})
    erg, eintritt, _err, ab = g.lauf2(von="bau")
    assert eintritt["audit_nogo_runden"] == 1
    assert erg.get("__interrupt__"), "das NO-GO haelt vor dem Rueckweg zum Bau"
    assert erg.get("audit_nogo_runden") == 2
    erster = g.baue(ab)[0][2]
    assert _koepfe(erster) == 3
    for n in (1, 2, 3):
        assert erster.count("BLOCKER-R%d" % n) == 1, n
    weiter = gp.run(g.zustand(), fortsetzen="bindet", steuer_profil="test")
    zweiter = g.baue(ab)[1][2]
    for n in (1, 2, 3):
        assert zweiter.count("BLOCKER-R%d" % n) == 1, n
    assert _koepfe(zweiter) == 4
    assert "max_audit_runden=2" in (weiter.get("abbruch_grund") or "")


# =========================================================================== #
# Beispiele 12 und 13 (Pruefrunden-Buch)
# =========================================================================== #
PLAN_KETTE = {"art": "plan", "papiere": ["B.md"]}


def _buch_lauf(nr, hashwert, ticket=None, *, go=False, slots=("A",), pid=None):
    lauf = {"pruefung_id": pid or str(nr), "kette": PLAN_KETTE, "art": "plan",
            "hash": hashwert, "plan_doc": "B.md",
            "start": "%03d-0" % nr, "ende": "%03d-1" % nr,
            "plaetze": [{"slot": s, "model": "test"} for s in slots],
            "alle_go": go, "exit": 0 if go else 2, "hans_go": ""}
    if ticket is not None:
        lauf["ticket"] = ticket
    return lauf


def _buch_laeufe():
    return [_buch_lauf(1, "h100a", "ticket-100", pid="lauf-t100-1"),
            _buch_lauf(2, "h100b", "ticket-100", pid="lauf-t100-2"),
            _buch_lauf(3, "h100c", "ticket-100", pid="lauf-t100-3"),
            _buch_lauf(4, "h200", "ticket-200", pid="lauf-t200-1"),
            _buch_lauf(5, "hohne1", pid="lauf-ohne-1"),
            _buch_lauf(6, "hohne2", pid="lauf-ohne-2")]


def test_beispiel_12_buch_zaehlt_je_ticket(tmp_path, monkeypatch):
    laeufe = _buch_laeufe()
    eigen = pr.stand(laeufe, PLAN_KETTE, "B.md", ticket="ticket-200")
    assert eigen["hashes"] == {"h200"}
    assert len(eigen["hashes"]) + ("h200" not in eigen["hashes"]) == 1   # Runde 1
    # (a) Hand-Lauf ohne Ticket zaehlt wie heute alle sechs.
    assert pr.stand(laeufe, PLAN_KETTE, "B.md", ticket=None)["hashes"] == {
        "h100a", "h100b", "h100c", "h200", "hohne1", "hohne2"}
    # (b) ticketlose Laeufe zaehlen fuer kein Ticket.
    assert pr.stand(laeufe, PLAN_KETTE, "B.md", ticket="ticket-100")["hashes"] == {
        "h100a", "h100b", "h100c"}
    assert "hohne1" not in eigen["hashes"] and "hohne2" not in eigen["hashes"]
    # messen() bleibt unveraendert: Aufrufform messen(ticket) und Zuordnung
    # ticketloser Laeufe ueber pruefung_id aus den Spuren, sonst Luecke.
    import inspect

    import spuren_backend as sb
    assert list(inspect.signature(pr.messen).parameters) == ["ticket"]
    ordner = tmp_path / "buch_messen"
    ordner.mkdir()
    for lauf in laeufe:
        (ordner / (lauf["pruefung_id"] + ".json")).write_text(
            json.dumps(lauf), encoding="utf-8")
    monkeypatch.setattr(pr, "git_orte", lambda: (tmp_path, ordner))
    huellen = [{"extra": {"metadata": {"pruef_art": "plan", "pruefung_id": pid}}}
               for pid in ("lauf-t100-1", "lauf-t100-2", "lauf-t100-3", "lauf-ohne-1")]
    monkeypatch.setattr(sb, "laeufe_der_welle", lambda kennung, limit: (huellen, False))
    gemessen = pr.messen("100")
    zuordnung = {l["pruefung_id"]: l["zuordnung"] for l in gemessen["eintraege"]}
    assert zuordnung == {"lauf-t100-1": "ticket", "lauf-t100-2": "ticket",
                         "lauf-t100-3": "ticket", "lauf-ohne-1": "Langfuse.pruefung_id"}
    assert "lauf-t200-1" not in zuordnung and "lauf-ohne-2" not in zuordnung
    assert any(l.startswith("Alte Einträge ohne Ticket, diesem Ticket nicht zuordenbar")
               and l.endswith(": 1") for l in gemessen["luecken"])
    # (c) ein GO von ticket-100 (zwei Plaetze, nach dem Lauf von ticket-200)
    # setzt den Zaehler von ticket-200 nicht zurueck.
    mit_go = laeufe + [_buch_lauf(7, "frei", "ticket-100", go=True, slots=("A", "B", "C"),
                                  pid="lauf-t100-go")]
    assert "h200" not in pr.stand(mit_go, PLAN_KETTE, "B.md", ticket=None)["hashes"]
    assert pr.stand(mit_go, PLAN_KETTE, "B.md", ticket="ticket-200")["hashes"] == {"h200"}


def test_beispiel_13_buch_runde_und_warntext_je_ticket(tmp_path):
    papier = tmp_path / "B.md"
    papier.write_text("# Plan B\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    ordner.mkdir()
    jetzt = pr.fassungs_hash([papier], tmp_path)
    for lauf in _buch_laeufe():
        if lauf.get("ticket") == "ticket-200":
            lauf["hash"] = jetzt
        (ordner / (lauf["pruefung_id"] + ".json")).write_text(
            json.dumps(lauf), encoding="utf-8")
    buch = pr.Buch("plan", [papier], papier, "lauf-neu", "", orte=(tmp_path, ordner),
                   uhr=lambda: "999-0", ticket="ticket-200")
    assert buch.runde == "1"
    text = buch.warntext()
    assert "lauf-t200-1" in text
    for fremd in ("lauf-ohne-1", "lauf-ohne-2", "lauf-t100-1", "lauf-t100-2", "lauf-t100-3"):
        assert fremd not in text, fremd


# =========================================================================== #
# Beispiel 14 (status)
# =========================================================================== #
def _mini_faden(db, welle, knoten, werte, halt=False):
    """Echter SqliteSaver-Faden; `knoten` ist der zuletzt abgeschlossene Knoten
    (Name aus dem echten Graphen), `halt` = statischer Profil-Halt vor build_node."""
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(gp.GraphState)
    if halt:
        g.add_node("plan_node", lambda s: dict(werte))
        g.add_node("build_node", lambda s: {})
        g.add_edge(START, "plan_node")
        g.add_edge("plan_node", "build_node")
        g.add_edge("build_node", END)
    else:
        g.add_node(knoten, lambda s: dict(werte))
        g.add_edge(START, knoten)
        g.add_edge(knoten, END)
    conn = sqlite3.connect(str(db), check_same_thread=False)
    try:
        c = g.compile(checkpointer=SqliteSaver(conn))
        eingabe = {"welle_id": welle, "steuer_profil_name": "vor_bau" if halt else "test",
                   "steuer_profil_halt_vor": ["build_node"] if halt else [],
                   "steuer_profil_halt_nach": []}
        c.invoke(eingabe, config={"configurable": {"thread_id": welle}},
                 interrupt_before=["build_node"] if halt else [])
    finally:
        conn.close()


def _status(tmp_path, monkeypatch, capsys, name, knoten, werte, exit_code, halt=False):
    wurzel = tmp_path / name
    (wurzel / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", wurzel)
    monkeypatch.setattr(gs, "_LAUF_DIR", str(wurzel / "graph_laeufe"))
    db = wurzel / "_runtime" / "cp.sqlite"
    welle = "ticket-9014"
    start = datetime.now(UTC) - timedelta(minutes=2)
    _mini_faden(db, welle, knoten, werte, halt=halt)
    ende = datetime.now(UTC) + timedelta(minutes=2)
    log = wurzel / "lauf.log"
    log.write_text("Meldungen\n", encoding="utf-8")
    gs._schreibe_json_atomar(gs._lauf_dateiname(welle, "lauf-14", "json"), {
        "run_id": "lauf-14", "welle_id": welle, "set_id": welle,
        "pid": tote_nummer_mit_griff(), "started_at": start.isoformat(), "log": str(log),
        "checkpoint_db": str(db), "main_root": None, "start_angaben": [],
        "ende": {"run_id": "lauf-14", "exit_code": exit_code,
                 "finished_at": ende.isoformat()}})
    capsys.readouterr()
    rc = gs.main(["status", "--welle-id", welle, "--set-id", welle,
                  "--checkpoint-db", str(db), "--run-id", "lauf-14"])
    return rc, capsys.readouterr().out.splitlines()


def test_beispiel_14_status_fehlerende_nennt_neustart(tmp_path, monkeypatch, capsys):
    grenze = ("Grenze max_audit_runden=2 gerissen: 2 Ueberarbeitungs-Runden gegen "
              "belegte Audit-NO-GOs ohne GO")
    bloecke = [KOPF + "1\nBlocker:\n  - A", KOPF + "2\nBlocker:\n  - B"]
    with griffe_bis_testende():
        rc, zeilen = _status(tmp_path, monkeypatch, capsys, "fehlerende", "abbruch_node",
                             {"e2_maengel": bloecke, "abbruch_grund": grenze}, 1)
        assert rc == 1
        fehl = next(i for i, z in enumerate(zeilen) if "Zustand: Fehlerende" in z)
        neu = [i for i, z in enumerate(zeilen) if "Neustart: python scripts/graph_starter.py" in z]
        assert neu and neu[0] > fehl, zeilen
        zeile = zeilen[neu[0]]
        assert "Neustart: python scripts/graph_starter.py --von bau" in zeile, zeile
        assert "Start-Angaben" in zeile and "bei gleichem Plan-Stand" in zeile, zeile
        assert "offene Mängel" in zeile and "übernommen" in zeile
        assert "nicht übernommen" not in zeile

        # Knoten ohne Station, keine Maengel: Platzhalter statt geratener Station.
        rc, zeilen = _status(tmp_path, monkeypatch, capsys, "ohne_station", "eskalation_node",
                             {"abbruch_grund": "Abbruch ohne Station"}, 1)
        zeile = next(z for z in zeilen if "Neustart:" in z)
        assert "--von <station>" in zeile, zeile
        assert not any("--von %s" % s in zeile for s in gs._tafel().STATIONEN), zeile

        # Station test, 2 Maengelbloecke im Faden: keine Uebernahme versprochen.
        rc, zeilen = _status(tmp_path, monkeypatch, capsys, "station_test", "test_node",
                             {"e2_maengel": bloecke, "abbruch_grund": "Test rot"}, 1)
        zeile = next(z for z in zeilen if "Neustart:" in z)
        assert "--von test" in zeile, zeile
        assert "offene Mängel werden nicht übernommen (erbt nur ab bau)" in zeile, zeile
        assert "im Faden: 2 Mängelblöcke" in zeile, zeile
        assert "bei gleichem Plan-Stand" not in zeile

        # Gegenprobe: fertig und Halt unveraendert, ohne Neustart-Zeile.
        rc, zeilen = _status(tmp_path, monkeypatch, capsys, "fertig", "abschluss_node", {}, 0)
        assert rc == 0 and any("Zustand: fertig" in z for z in zeilen), zeilen
        assert not any("Neustart:" in z for z in zeilen)
        rc, zeilen = _status(tmp_path, monkeypatch, capsys, "halt", None, {}, 2, halt=True)
        assert rc == 2 and any("Zustand: Halt" in z for z in zeilen), zeilen
        assert not any("Neustart:" in z for z in zeilen)


# =========================================================================== #
# Beispiel 15
# =========================================================================== #
def test_beispiel_15_audit_halt_nennt_bindet_zuerst():
    import re
    zeilen = gs._go_halt_fortsetz_zeilen(None, "dynamisch",
                                         {"audit_halt_anlass": "audit-nogo"})
    bindet = next(i for i, z in enumerate(zeilen) if "--fortsetzen bindet" in z)
    go = next(i for i, z in enumerate(zeilen) if "--fortsetzen go " in z or z.endswith("--fortsetzen go"))
    assert bindet < go, zeilen
    assert re.search(r"zur(ü|ue)ck an den Bauer", zeilen[bindet]), zeilen[bindet]
    assert "Einwand wird nicht behoben" in zeilen[go], zeilen[go]
    assert "Gegenposition in die Bilanz" in zeilen[go] and "Halt 5" in zeilen[go]


# =========================================================================== #
# Beispiel 16
# =========================================================================== #
HINWEIS_16 = ("Neuer Lauf ohne --fortsetzen", "python scripts/graph_starter.py --von <station>",
              "(Start-Angaben kommen aus der Quittung)")


def test_beispiel_16_ablehnung_und_hilfe_nennen_den_weg(capsys):
    args = gs.build_parser().parse_args(["--fortsetzen", "go", "--von", "bau"])
    teil, fehler = gs._teil_pruefen_vor_dem_lauf(args)
    assert teil is None and fehler and "beim Fortsetzen nicht möglich" in fehler
    for stueck in HINWEIS_16:
        assert stueck in fehler, (stueck, fehler)

    capsys.readouterr()
    erg = gp.run({"welle_id": "TEST-b16"}, fortsetzen="go", von="bau")
    grund = erg.get("teil_block_grund") or ""
    err = capsys.readouterr().err
    assert "beim Fortsetzen nicht möglich" in grund
    for stueck in HINWEIS_16:
        assert stueck in grund, (stueck, grund)
        assert stueck in err, (stueck, err)

    hilfen = {a.dest: a.help or "" for a in gs.build_parser()._actions}
    for dest in ("fortsetzen", "von"):
        assert "--von <station>" in hilfen[dest], (dest, hilfen[dest])
        assert "Start-Angaben kommen aus der Quittung" in hilfen[dest], (dest, hilfen[dest])


# =========================================================================== #
# Beispiel 18 (G1)
# =========================================================================== #
def test_beispiel_18_plan_quelle_gruppenweise(sw):
    sw.quittung(_ohne(sw.basis(), "--plan-doc") + ["--plan-docs-from", "liste.txt"])
    erg = sw.start(["--von", "bau", "--plan-doc", "neu.md"])
    assert erg.rc == 0, erg.err
    assert erg.args.plan_doc == ["neu.md"] and erg.args.plan_docs_from is None
    assert "gleichzeitig" not in erg.err
    assert erg.args.build_model == "m1"

    sw.quittung(_ohne(sw.basis(), "--plan-doc") + ["--plan-doc", "a.md"], run_id="vorlauf-2")
    gegen = sw.start(["--von", "bau", "--plan-docs-from", "neu.txt"])
    assert gegen.rc == 0, gegen.err
    assert gegen.args.plan_doc == [] and gegen.args.plan_docs_from == "neu.txt"


# =========================================================================== #
# Beispiel 19 (G2)
# =========================================================================== #
def test_beispiel_19_modell_und_grund_gruppenweise(sw):
    keins = _ohne(sw.basis(), "--plan-modell") + [
        "--plan-modell", "keins", "--plan-modell-grund", "Autor unbekannt"]
    sw.quittung(keins)
    erg = sw.start(["--von", "gegencheck", "--plan-modell", "m2"])
    assert erg.rc == 0, erg.err
    assert erg.args.plan_modell == "m2" and erg.args.plan_modell_grund is None
    assert gs._tafel().plan_modell_fehler(vars(erg.args), pruefung_laeuft=True) is None
    assert erg.args.build_model == "m1"

    sw.quittung(keins)
    gegen = sw.start(["--von", "gegencheck", "--plan-modell-grund", "x"])
    assert gegen.args.plan_modell is None and gegen.args.plan_modell_grund == "x"
    assert gegen.rc == 2
    assert "--plan-modell-grund ist nur mit --plan-modell keins zulässig" in gegen.err, gegen.err
    assert not gegen.starts


# =========================================================================== #
# Beispiel 20 (abgeleitetes Plan-Modell)
# =========================================================================== #
def test_beispiel_20_plan_modell_wird_abgeleitet_wie_neulauf(sw):
    quittung = _ohne(sw.basis(), "--plan-modell") + ["--plan-auftrag", "plan.md"]
    sw.quittung(quittung)
    erg = sw.start(["--von", "gegencheck"])
    assert erg.rc == 0, erg.err
    assert erg.args.plan_modell == "m1" and erg.args.plan_auftrag is None
    zeile = erg.uebernahme_zeile()
    assert zeile and "--plan-modell m1" in zeile and "abgeleitet aus --build-model" in zeile
    assert gs._tafel().plan_modell_fehler(vars(erg.args), pruefung_laeuft=True) is None
    teil, fehler = gs._teil_pruefen_vor_dem_lauf(erg.args)
    assert fehler is None and teil["von"] == "gegencheck"
    angaben = sw.angaben(quittung)
    assert gs._plan_modell_aus_angaben(angaben) == "m1"
    assert gs._shell_angaben(["--plan-modell", "m1"]) in gs._neulauf_befehl(angaben)

    sw.quittung(_ohne(sw.basis(), "--plan-modell"), run_id="vorlauf-2")
    gegen = sw.start(["--von", "gegencheck"])
    assert gegen.args.plan_modell is None
    assert gegen.rc == 2
    assert ("Kontra/Treue/Plan-Gegencheck ohne --plan-auftrag braucht --plan-modell "
            "MODELL|keins.") in gegen.err, gegen.err


# =========================================================================== #
# Beispiel 21 (G3, G4)
# =========================================================================== #
def test_beispiel_21_pflichtpaare_laut_statt_pruefausfall(sw):
    sw.quittung(sw.basis())
    vorher = sw.quittungen()
    erg = sw.start(["--von", "test", "--test-path", sw.Eu])
    assert erg.args.build_out_dir is None
    assert erg.rc == 2 and "Paar unvollständig: --build-out-dir fehlt" in erg.err, erg.err
    assert not erg.starts and sw.quittungen() == vorher

    beide = sw.start(["--von", "test", "--test-path", sw.Eu, "--build-out-dir", sw.E])
    assert beide.rc == 0, beide.err
    assert beide.args.build_out_dir == sw.E and beide.args.test_path == [sw.Eu]
    assert (sw.E, sw.Eu) in sw.pfadtest
    sw.pfadtest.clear()
    sw.quittung(sw.basis())
    keins = sw.start(["--von", "test"])
    assert keins.rc == 0, keins.err
    assert keins.args.build_out_dir == sw.D and keins.args.test_path == [sw.Dt]
    assert (sw.D, sw.Dt) in sw.pfadtest

    # G3
    codex = _ohne(sw.basis(), "--build-cli", "--build-model") + [
        "--build-cli", "codex", "--build-model", "gpt-x"]
    sw.quittung(codex, run_id="vorlauf-2")
    cli = sw.start(["--von", "bau", "--build-cli", "pi"])
    assert cli.args.build_model is None
    assert cli.rc == 2 and "Paar unvollständig: --build-model fehlt" in cli.err, cli.err
    modell = sw.start(["--von", "bau", "--build-model", "m3"])
    assert modell.args.build_cli is None
    assert modell.rc == 2 and "beide angeben oder beide weglassen" in modell.err, modell.err

    # G4 ohne Quittungs-Wert: wie heute, kein Paar-Abbruch, Pfad-Test entfaellt.
    sw.mp.setattr(gs, "_LAUF_DIR", str(sw.t / "leer"))
    sw.ablage = sw.t / "leer"
    sw.pfadtest.clear()
    leer = sw.start(["--von", "test", "--test-path", sw.Eu, "--prompt-file", "pruef.md",
                     # #5342: Station pruefung verlangt --plan-doc und --build-model
                     # laut Tafel; hier ohne Quittung ausdruecklich mitgegeben.
                     "--plan-doc", "P.md", "--build-model", "m1"])
    assert leer.rc == 0, leer.err
    assert "Paar unvollständig" not in leer.err and sw.pfadtest == []
    sw.quittung(_ohne(sw.basis(), "--build-out-dir"), run_id="vorlauf-3")
    ohne_dir = sw.start(["--von", "test", "--test-path", sw.Eu])
    assert ohne_dir.rc == 0, ohne_dir.err
    assert "Paar unvollständig" not in ohne_dir.err and sw.pfadtest == []
    assert ohne_dir.args.prompt_file == "pruef.md"


# =========================================================================== #
# Beispiel 22 (G5, Wertpruefungen)
# =========================================================================== #
def test_beispiel_22_beispiel_gruppe_und_wertpruefungen(sw):
    sw.quittung(sw.basis() + ["--beispiel-auftrag", "B.md", "--beispiel-test", "tests/x.py",
                              "--beispiel-cli", "opencode", "--beispiel-model", "bm"])
    erg = sw.start(["--von", "bau", "--beispiel-cli", "x"])
    assert erg.args.beispiel_cli == "x"
    assert erg.args.beispiel_auftrag is None and erg.args.beispiel_test is None
    assert erg.args.beispiel_model is None
    assert erg.args.build_model == "m1"
    zeile = erg.uebernahme_zeile()
    assert zeile and "--beispiel" not in zeile

    sw.quittung(_ohne(sw.basis(), "--build-task-file") + ["--build-task-file", "nennt.md"],
                run_id="vorlauf-2")
    nennt = sw.start(["--von", "bau"])
    assert nennt.args.build_task_file == "nennt.md"
    assert nennt.rc == 2 and "nennt das mit --plan-doc gebundene Plan-Papier" in nennt.err, nennt.err
    assert not nennt.starts

    sw.quittung(_ohne(sw.basis(), "--build-task-file") + ["--build-task-file", "weg.md"],
                run_id="vorlauf-3")
    weg = sw.start(["--von", "bau"])
    assert weg.args.build_task_file == "weg.md"
    assert weg.rc == 2 and "--build-task-file 'weg.md' existiert nicht" in weg.err, weg.err
    assert not weg.starts


# =========================================================================== #
# Beispiel 23
# =========================================================================== #
def _vorfeld_attrappen(w, monkeypatch):
    """Plan-Station schreibt Fassung Y; Kontra, Treue und Plan-Gegencheck sind
    Attrappen ohne Befund; der Antwort-Halt bleibt echt fuer den Audit-Halt."""
    def _plandoc(state):
        (w.w / PLAN_DOCS[0]).write_text("Fassung Y\n", encoding="utf-8")
        return {}
    monkeypatch.setattr(gp, "plandoc_node", _plandoc)
    monkeypatch.setattr(gp, "kontra_node", lambda s: {})
    monkeypatch.setattr(gp, "treue_node", lambda s: {})
    monkeypatch.setattr(gp, "gegencheck_node", lambda s: {})
    echt = gp._antwort_halt_mit_uebergabe
    monkeypatch.setattr(gp, "_antwort_halt_mit_uebergabe",
                        lambda s: echt(s) if s.get("audit_halt_anlass") else {})


def _voll_lauf1(w, monkeypatch):
    x = w.fp()
    _vorfeld_attrappen(w, monkeypatch)
    ende = w.lauf1(vorfeld_tor_scharf=True, plan_auftrag=str(w.w / "planauftrag.md"),
                   konzept_doc="keins", hauptplan_doc=PLAN_DOCS[0])
    assert len(ende.get("e2_maengel") or []) == 2
    y = w.fp()
    assert x != y
    assert w.faden().get("plan_fp_bau") == y, "build_node setzt die Fassung, die der Bau sah"
    return x, y


def test_beispiel_23_bau_fassung_nicht_laufstart(welt, monkeypatch):
    w = welt("TEST-erbe-voll")
    x, y = _voll_lauf1(w, monkeypatch)
    _erg, eintritt, err, _ab = w.lauf2(von="bau", stopp=True)
    assert ("Plan-Fingerabdruck gleich (%s)" % y) in _erbe_zeile(err)
    assert len(eintritt["e2_maengel"]) == 3

    g = welt("TEST-erbe-voll")
    x, y = _voll_lauf1(g, monkeypatch)
    assert g.plan("Fassung X\n") == x
    _erg, eintritt, err, _ab = g.lauf2(von="bau", stopp=True)
    _ist_null(eintritt)
    assert ("Plan-Fassung geändert (%s → %s)" % (y, x)) in _erbe_zeile(err)


# =========================================================================== #
# Beispiel 24
# =========================================================================== #
def _lauf1_tor(w, monkeypatch, knoten, feld):
    _tor_ende(monkeypatch, knoten, feld)
    spur = _test_spur(monkeypatch)
    ende = w.lauf1()
    assert ende.get(feld), "Lauf 1 endete nicht am Tor"
    assert len(spur) == 2, "test_node lief nach dem dritten Bau"
    alt = w.faden()
    assert len(alt["e2_maengel"]) == 2 and alt["e2_maengel"][1].startswith(KOPF + "2")
    assert alt["letzte_quelle"] == "pruefung" and "BLOCKER-R2" in json.dumps(alt["pruefen_report"])
    assert alt.get("e2_report_fp"), "build_node setzt die Marke beim Anhaengen"
    return alt


def _neustart_ein_block(w):
    _erg, eintritt, err, ab = w.lauf2(von="bau")
    assert len(eintritt["e2_maengel"]) == 2
    bau = w.baue(ab)[0][2]
    assert _koepfe(bau) == 2 and bau.count(KOPF + "2") == 1
    assert bau.count("BLOCKER-R2") == 1 and KOPF + "3" not in bau
    return eintritt, err


def test_beispiel_24_ende_vor_test_haengt_nicht_doppelt_an(welt, monkeypatch, tmp_path):
    import pruefer_rotation
    # Ende am Commit-Tor.
    w = welt()
    _lauf1_tor(w, monkeypatch, "commit_node", "commit_block_grund")
    eintritt, _err = _neustart_ein_block(w)
    # Ein spaeterer neuer Audit-Befund mit anderem Report wird als Runde 3 angehaengt.
    neuer_report = {"findings": [{"cli": "opencode", "model": "m", "verdict": "NO-GO",
                                  "blockers": ["NEUER-BLOCKER"], "pruefung_id": "audit-neu"}],
                    "exit_code": 2}
    maengel, neu, _marke = gp.e2_maengel_fortschreiben(
        dict(eintritt, letzte_quelle="pruefung", pruefen_report=neuer_report))
    assert neu and len(maengel) == 3 and maengel[2].startswith(KOPF + "3")
    assert "NEUER-BLOCKER" in maengel[2]

    # (a) Ende am Uebernahme-Tor: gleiches Ergebnis.
    monkeypatch.undo()
    # #6084: undo entfernt auch die Test-Ablage aus conftest; nie echte Sperren lesen.
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    a = welt()
    _lauf1_tor(a, monkeypatch, "uebernahme_node", "uebernahme_block_grund")
    _neustart_ein_block(a)

    # (b) Knotenfehler im build_node selbst: nichts angehaengt, beim Erben genau einmal.
    monkeypatch.undo()
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    b = welt()

    def _knotenfehler(n):
        if n == 3:
            raise RuntimeError("Knotenfehler-Attrappe im Bau")
    b.bau_hook = _knotenfehler
    with pytest.raises(RuntimeError, match="Knotenfehler-Attrappe"):
        b.lauf1()
    b.bau_hook = None
    alt = b.faden()
    assert len(alt["e2_maengel"]) == 1 and alt["letzte_quelle"] == "pruefung"
    _neustart_ein_block(b)

    # (c) Alt-Faden ohne Marke, letzter Block = Report-Rumpf: nicht doppelt.
    monkeypatch.undo()
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    c = welt()
    _lauf1_tor(c, monkeypatch, "commit_node", "commit_block_grund")
    c.faden_setzen({"e2_report_fp": None})
    _eintritt, err = _neustart_ein_block(c)
    assert "Marke fehlt, Wortlaut-Vergleich" in _erbe_zeile(err)
    # ... und mit anderem Rumpf: angehaengt (kein stiller Verlust).
    monkeypatch.undo()
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    d = welt()
    alt = _lauf1_tor(d, monkeypatch, "commit_node", "commit_block_grund")
    anders = json.loads(json.dumps(alt["pruefen_report"]))
    anders["findings"][0]["blockers"] = ["ANDERER-BLOCKER"]
    d.faden_setzen({"e2_report_fp": None, "pruefen_report": anders})
    _erg, eintritt, _err, _ab = d.lauf2(von="bau", stopp=True)
    assert len(eintritt["e2_maengel"]) == 3 and "ANDERER-BLOCKER" in eintritt["e2_maengel"][2]

    # Einheitstest: zweimal mit demselben Zustand haengt einmal an.
    zustand = {"e2_maengel": [], "letzte_quelle": "pruefung",
               "pruefen_report": neuer_report, "e2_report_fp": None}
    maengel, neu, marke = gp.e2_maengel_fortschreiben(zustand)
    assert neu and len(maengel) == 1 and marke
    zustand.update(e2_maengel=maengel, e2_report_fp=marke)
    maengel2, neu2, _marke2 = gp.e2_maengel_fortschreiben(zustand)
    assert not neu2 and maengel2 == maengel


# =========================================================================== #
# Beispiel 25
# =========================================================================== #
def _produktiv_attrappen(monkeypatch):
    for name in ("pruefe_schalter_invarianten", "pruefe_ticket_zweig", "pruefe_invarianten"):
        monkeypatch.setattr(gp, name, lambda state: (True, ""))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("9020", ""))


def _alter_faden_9020(w):
    """Der alte Faden der Kennung ticket-9020: die Werte eines echten Lauf 1
    (Grenze-Ende), als beendeter Faden dieser Kennung abgelegt."""
    w.lauf1()
    werte = w.faden()
    werte.update(welle_id="ticket-9020", set_id="ticket-9020")
    w.faden_setzen(werte, welle="ticket-9020")
    return werte


def test_beispiel_25_produktive_kennung_erbt_trotz_start_bindung(welt, monkeypatch):
    _produktiv_attrappen(monkeypatch)
    w = welt("TEST-erbe-quelle")
    x = w.fp()
    alt = _alter_faden_9020(w)
    assert alt.get("plan_fp_bau") == x
    w.welle = "ticket-9020"
    _erg, eintritt, err, _ab = w.lauf2(von="bau", stopp=True, welle_id="ticket-9020",
                                       set_id="ticket-9020", produktiv=True)
    assert ("[FREIGABE] Teil ohne Plan-Gegencheck — Plan-Prüfwert beim Start gebunden (%s)"
            % x) in err
    assert eintritt.get("erwarteter_plan_fp") == x
    assert ("Plan-Fingerabdruck gleich (%s)" % x) in _erbe_zeile(err)
    assert len(eintritt["e2_maengel"]) == 3 and eintritt.get("e2_report_fp")

    g = welt("TEST-erbe-quelle")
    x = g.fp()
    _alter_faden_9020(g)
    y = g.plan("Fassung Y\n")
    g.welle = "ticket-9020"
    _erg, eintritt, err, _ab = g.lauf2(von="bau", stopp=True, welle_id="ticket-9020",
                                       set_id="ticket-9020", produktiv=True)
    assert ("Plan-Fassung geändert (%s → %s)" % (x, y)) in _erbe_zeile(err)
    _ist_null(eintritt)
    assert eintritt.get("erwarteter_plan_fp") == y


# =========================================================================== #
# Beispiel 26
# =========================================================================== #
def _gleicher_text(n):
    """Audit 1 eigener Text; Audit 2 (A) und 3 (B) gleicher Text, andere Kennung."""
    if n == 1:
        return "BLOCKER-R1", "audit000001"
    if n in (2, 3):
        return "GLEICHER-BLOCKER", "audit-%s" % "AB"[n - 2]
    return "BLOCKER-R%d" % n, "audit%06d" % n


def test_beispiel_26_gleicher_text_andere_pruefung_id_zwei_bloecke(welt, monkeypatch):
    w = welt()
    w.audit_text = _gleicher_text
    w.lauf1()
    alt = w.faden()
    report_b = alt["pruefen_report"]
    assert report_b["findings"][0]["pruefung_id"] == "audit-B"
    assert "GLEICHER-BLOCKER" in alt["e2_maengel"][1]
    report_a = json.loads(json.dumps(report_b))
    report_a["findings"][0]["pruefung_id"] = "audit-A"
    assert _fortschreiben_marke(report_a) != _fortschreiben_marke(report_b)
    _erg, eintritt, _err, ab = w.lauf2(von="bau")
    maengel = eintritt["e2_maengel"]
    assert len(maengel) == 3
    assert maengel[1].startswith(KOPF + "2") and maengel[2].startswith(KOPF + "3")
    assert "GLEICHER-BLOCKER" in maengel[1] and "GLEICHER-BLOCKER" in maengel[2]
    assert w.baue(ab)[0][2].count("GLEICHER-BLOCKER") == 2

    # Gegenprobe: derselbe Report A angehaengt, Ende am Commit-Tor -> ein Block.
    g = welt()
    g.audit_text = _gleicher_text
    _tor_ende(monkeypatch, "commit_node", "commit_block_grund")
    g.lauf1()
    _erg, eintritt, _err, ab = g.lauf2(von="bau")
    assert len(eintritt["e2_maengel"]) == 2
    assert g.baue(ab)[0][2].count("GLEICHER-BLOCKER") == 1
