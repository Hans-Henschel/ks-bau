"""B'7.3c / T7-61..72: Ursachen gegen Wegwerf-Orte und Prozessgrenzen.
Abhaengigkeiten: lastsicht, ticket_sitzung, die zwei Cockpit-Schreiber,
ks_bau_a2_lauf, ks_bau_lauf_messung, secret_scan, graph_starter;
Fixture-Papiere, Zaehlerlisten und deren Bestandstests. Weitere: leer.
Faengt nicht: Linux-strace, volle Help-/collect-/tests-Probe, echtes gh.
V1: die Audit-Probe braucht echte Kinder; 60 s aus bounded_execute (H6).
"""
import contextlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
from scripts import ks_bau_a2_lauf as a2
from scripts import ks_bau_lauf_messung as m
from test_ks_bau_lauf_messung import bounded_execute
from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Effekt-Hook in Kindprozessen und Wegwerf-Git belegen Sperren und Help-Laeufe; ein Fake wuerde sie nur behaupten",
    zustaendig="ticket-4610 (W-KSBAU-6 B′7.5)",
)


@pytest.mark.parametrize("zeitfehler", [False, True])
def test_semgrep_lauf_hat_keine_versteckte_zeitgrenze(tmp_path, monkeypatch, zeitfehler):
    """T7-80: echter Adapter/Zaehler ohne Datei-Timer; errors bleibt Exit 2.
    Naechster Test test_zaehler_semgrep_prozessvertrag_ohne_installation
    prueft weder die geerbte Zeitgrenze noch errors trotz Prozess-Exit 0.
    V8-Abweichung: --timeout 0 entfernt den versteckten Produkt-Timer;
    Beleg: Probelauf 51544229242, semgrep 1.190.0 --help (Vorgabe 5 s).
    Faengt nicht: echte semgrep-Laufzeit unter Linux-strace (Probelauf).
    """
    from test_ks_bau_lauf_messung import git_repo, ZAehler_ATTRAPPE
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    repo = git_repo(tmp_path, {"scripts/sauber.py": "pass\n"})
    aufrufe = []
    def run(command, **kwargs):
        if command[0] != ZAehler_ATTRAPPE:
            kwargs.pop("creationflags", None)
            return subprocess.run(command, **kwargs, **verborgen_kwargs())
        aufrufe.append(command)
        assert command.count("--timeout") == 1, "semgrep braucht explizit --timeout 0"
        assert command[command.index("--timeout") + 1] == "0"
        assert "timeout" not in kwargs, "kein verdeckter Python-Prozess-Timer"
        errors = [{"type": "Timeout", "path": "scripts/sauber.py"}] if zeitfehler else []
        Path(command[command.index("-o") + 1]).write_text(
            json.dumps({"results": [], "errors": errors}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
    # Nur die Fremdprozess-Naht ersetzen, nicht subprocess.run global.
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(run=run, DEVNULL=subprocess.DEVNULL))
    result = m.zaehle(repo, semgrep_pfad=ZAehler_ATTRAPPE)
    assert len(aufrufe) == 1
    assert result["exit_code"] == (2 if zeitfehler else 0), result
    assert result["verdict"] == ("nicht_messbar" if zeitfehler else "gruen"), result
    art = "file_wurzel_als_papier_ort"
    assert result["rote_arten"][art]["status"] == ("nicht_messbar" if zeitfehler else "leer")
    if zeitfehler:
        assert "Timeout" in result["nicht_messbar_gruende"][art]


def test_laufwerks_buchstaben_liest_nur_den_system_ort(tmp_path, monkeypatch):
    """T7-61: ungebrauchte Wurzeln duerfen nicht einmal geprueft werden."""
    import lastsicht
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.delenv("KS_MAIN_ROOT", raising=False)
    ohne = lastsicht._laufwerks_buchstaben()
    koeder = str(tmp_path / "nicht-vorhanden")
    monkeypatch.setenv("KS_MAIN_ROOT", koeder)
    echt, zugriffe = os.path.isdir, []
    def isdir(p):
        zugriffe.append(os.fspath(p))
        return echt(p)
    monkeypatch.setattr(os.path, "isdir", isdir)
    assert lastsicht._laufwerks_buchstaben() == ohne
    assert koeder not in zugriffe


def test_beispiel_papiere_haben_keine_toten_verweise_im_beispiel_ordner(tmp_path):
    """T7-62: alle relativen Markdown-Ziele bleiben im kopierten Beispiel."""
    a2.beispiel_bilden(ROOT / "tests/fixtures/bauplaene_testdaten", tmp_path)
    fehler = []
    for p in tmp_path.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)", p.read_text(encoding="utf-8")):
            if re.match(r"[a-zA-Z]+:", link) or link.startswith("#"):
                continue
            ziel = (p.parent / link.split("#")[0]).resolve()
            if not ziel.is_file() or tmp_path.resolve() not in ziel.parents:
                fehler.append((p.name, link))
    assert not fehler, fehler


def _landen(tmp_path, monkeypatch, rolle, dateien, *, funde=None, schreiber=None, seiten=None):
    """Echter _cmd_landen-Weg; unabh. Formtore/PR/gh sind Systemgrenzen.
    Hier wird das Etikett nach LANDED, nicht der Form-/Transportweg geprueft.
    """
    import ticket_sitzung as ts
    import rot_tor
    ordner, steuer = tmp_path / "code", tmp_path / "steuer"
    ordner.mkdir(exist_ok=True)
    steuer.mkdir(exist_ok=True)
    args = SimpleNamespace(nr="5464", beispiele_hans_go=None, nur_pruefen=False,
                           tests=None, papier=rolle == "papier")
    mp = monkeypatch.setattr
    mp(ts, "basis", lambda a: tmp_path)
    mp(ts, "_ablage", lambda: tmp_path / "ablage")
    mp(ts, "_landeordner_suchen", lambda *a: ordner)
    mp(ts, "_ist_ks_bau_ordner", lambda *a: rolle in ("code", "papier"))
    mp(ts, "_ticket_lage", lambda *a: (False, 0))
    mp(ts, "_landeziel", lambda *a, **k: SimpleNamespace(
        rolle=rolle, projekt="ks-bau" if rolle == "code" else "fremd",
        ordner=steuer if rolle == "papier" else ordner, steuer=steuer))
    mp(ts, "papier_ordner_von", lambda *a: steuer)
    mp(ts, "_seitenstand", lambda wm, ort, **k: (
        seiten["code" if ort == ordner else "papier"] if seiten is not None
        else "GELANDET" if rolle == "papier" and ort == ordner else "OFFEN"))
    mp(ts, "_uncommittet", lambda *a: [])
    mp(ts, "_landeordner_pruefen", lambda *a: "ticket/5464-u4")
    mp(ts, "_projekt_repo_erreichbar", lambda *a: None)
    mp(ts, "_bau_repo", lambda: "o/ks-bau")
    mp(ts, "_repo_von", lambda *a: "o/projekt")
    def reihe(*a, **k):
        a[5].update(konflikt=False, zaehler=0, uebergabe="Uebergabe.md", audit_funde=funde or [])
        yield ts.FORM_ENDE
    mp(ts, "_pruefreihe", reihe)
    mp(ts, "_papiere_landen", lambda *a: None)
    mp(ts, "_ersatz_landen", lambda *a: [])
    mp(ts, "_landestand_mangel", lambda *a: (None, None))
    mp(rot_tor, "rot_tor_pruefen", lambda *a: (0, "Fake-Grenze"))
    import welle_merge
    mp(welle_merge, "pruefweg_dateien", lambda *a: [])   # liest echtes Git; hier ist git eine Attrappe
    mp(ts, "_abschluss_baustein", lambda *a: None)
    mp(ts, "git", lambda *a, **k: SimpleNamespace(stdout="\0".join(dateien) if a[0] == "diff" else "abc"))
    mp(ts, "_pr_text", lambda *a: "PR")
    mp(ts, "_pr_text_begrenzen", lambda text, *a, **k: text)
    mp(ts, "_pr_lesen", lambda *a: None)
    mp(ts, "_offene_prs_nachziehen", lambda *a: 0)
    mp(ts, "_hauptordner", lambda *a: steuer)
    mp(ts, "_pr_landen_mit_vortest", lambda *a, **k: SimpleNamespace(status="LANDED", message="Fake", pr="1"))
    for name in ("_issue_kommentar", "_folge_uebersehen_schreiben", "_fund_einordnungen_schreiben",
                 "_merge_nachlese", "_board_abgleich", "_ersatz_kommentare"):
        mp(ts, name, lambda *a, **k: None)
    if schreiber is not None:
        mp(ts, "_fund_einordnungen_schreiben", schreiber)
    mp(ts, "_zustand_landen", lambda *a: [])
    mp(ts, "_landen_zeile", lambda *a, **k: "Landung")
    mp(ts, "_landestand_zeile", lambda *a: "Stand")
    mp(ts, "_nach_landen", lambda *a: 0)
    aufrufe = []
    mp(ts, "_praxis_nach_landung", lambda *a: aufrufe.append(a))
    assert ts._cmd_landen(args, {}) == 0
    return aufrufe, ordner, steuer


@pytest.mark.parametrize("dateien", [["neu.py"], ["nur.md"]])
def test_landen_code_seite_ks_bau_schreibt_marke_art_code(tmp_path, monkeypatch, dateien):
    """T7-63: code-Rolle verlangt auch fuer reines Markdown art=code."""
    aufrufe, ordner, _ = _landen(tmp_path, monkeypatch, "code", dateien)
    assert aufrufe == [(ordner, "5464", "code")]


@pytest.mark.parametrize("rolle", ["werkstueck", "papier", "alt"])
def test_landen_fremd_projekt_und_papier_seite_behalten_art_papier(tmp_path, monkeypatch, rolle):
    """T7-64: Fremd/Papier bleiben im Steuer-Ort; alt behaelt praxis_art."""
    aufrufe, ordner, steuer = _landen(tmp_path, monkeypatch, rolle, ["nur.md"])
    assert aufrufe == [(ordner if rolle == "alt" else steuer, "5464", "papier")]


@pytest.mark.parametrize("skript", ["uebersetzer", "detailseiten"])
def test_neu_behobene_zugriffe_lesen_den_papier_ort(tmp_path, monkeypatch, skript):
    """T7-65: echte Schreibwege loesen KS_PAPIER_ROOT erst bei Nutzung auf."""
    papier = tmp_path / "papier"
    papier.mkdir()
    if skript == "uebersetzer":
        import cockpit_uebersetzer as ue
        monkeypatch.setattr(ue, "BELEG_ORDNER", None)
        monkeypatch.setattr(ue, "ausgabeort", lambda: tmp_path / "ausgabe")
        monkeypatch.setattr(ue, "lauf_sperre", lambda *a: contextlib.nullcontext())
        monkeypatch.setattr(ue, "_lauf", lambda *a: [])
        monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
        assert ue.main(["--stichprobe", "handgriff", "--anzahl", "1"]) == 0
        assert (papier / "docs" / "belege" / "cockpit_w15" / "stichprobe_handgriff.json").is_file()
    else:
        # Browser/Glance sind externe Grenzen. Leere Messmenge bleibt rot,
        # treibt aber den echten Bericht-Schreibweg bis zum mkstemp-Ziel.
        import types
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = lambda: contextlib.nullcontext()
        monkeypatch.setitem(sys.modules, "playwright.sync_api", api)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setattr(sys, "argv", ["messung_detailseiten.py"])
        modul = runpy.run_path(str(ROOT / "tools/cockpit/messung_detailseiten.py"))
        live = tmp_path / "live"
        live.mkdir()
        (live / "halte.json").write_text("{}", encoding="utf-8")
        fn = modul["main"]
        # Auch der alte, falsche Repo-Schreibort ist ein Wegwerf-Ort (H5).
        code = tmp_path / "code"
        (code / "tools/cockpit/assets").mkdir(parents=True)
        monkeypatch.setitem(fn.__globals__, "ROOT", code)
        monkeypatch.setitem(fn.__globals__, "LIVE", live)
        monkeypatch.setitem(fn.__globals__, "STAENDE", [])
        monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
        assert fn() == 1
        assert len(list((papier / "docs" / "belege" / "cockpit_w14").glob("messung_detailseiten-*.md"))) == 1


def test_uebersetzer_beleg_wird_dort_gelesen_wo_er_geschrieben_wird(tmp_path, monkeypatch, capsys):
    """T7-73: echter Stichproben-Schreiber und Freigabe mit getrennten Wurzeln.
    Faengt nicht: Modell/Orca; nur Adapter ist eine Attrappe (bestehende Welt).
    """
    from test_cockpit_uebersetzer import Welt, freigabe_eintrag
    welt = Welt(tmp_path, monkeypatch)
    code, papier = tmp_path / "code", tmp_path / "papier"
    code.mkdir()
    papier.mkdir()
    monkeypatch.setattr(welt.kurz, "ROOT", code)
    monkeypatch.setattr(welt.ue, "BELEG_ORDNER", None)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    welt.quellen(hand=[f"Dienst neu starten alpha{i}" for i in range(10)])
    assert welt.ue.main(["--stichprobe", "handgriff", "--anzahl", "10"]) == 0
    beleg = Path("docs") / "belege" / "cockpit_w15" / "stichprobe_handgriff.json"
    assert (papier / beleg).is_file() and not (code / beleg).exists()
    welt.freigabe.write_text(json.dumps({"handgriff": freigabe_eintrag(beleg)}), encoding="utf-8")
    assert welt.kurz.freigegeben("handgriff") is True
    # Nutzung muss neu aufloesen: auch ein alter absoluter Beleg darf einen
    # unbrauchbaren Papier-Ort nicht verdecken; sperren und den Grund melden.
    welt.freigabe.write_text(json.dumps({"handgriff": freigabe_eintrag(papier / beleg)}), encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path / "papier-fehlt"))
    capsys.readouterr()
    assert welt.kurz.freigegeben("handgriff") is False
    assert "Papier" in capsys.readouterr().err


@pytest.mark.parametrize("ort", ["haupt", "kopie", "5464"])
@pytest.mark.parametrize("papier_variable", [None, "", " ", "\t", "getrennt"])
def test_beleg_freigabe_startet_ohne_papier_variable_keinen_prozess(
        tmp_path, monkeypatch, capsys, ort, papier_variable):
    """T7-84: Freigabe liest nur Dateien, auch im numerischen Ticket-Ordner.

    Faengt: Git-Start beim Lesen, stilles Freigeben ohne lokalen Beleg und
    Leerraum in KS_PAPIER_ROOT (gilt wie leer und startet keinen Prozess).
    Faengt nicht: echten Zeitplan oder den laufenden Cockpit-Dienst.
    Naechster Bestand: T7-73 prueft getrennte Orte, verbietet aber keine Prozesse;
    test_worker_ablage_reparatur prueft die andere Grenze (Wegwerf-Zeitplan).
    """
    from test_cockpit_uebersetzer import beleg_schreiben, kurz_modul, freigabe_eintrag

    kurz = kurz_modul()
    root = tmp_path / ort
    root.mkdir()
    papier = tmp_path / "papier"
    papier.mkdir()
    monkeypatch.setattr(kurz, "ROOT", root)
    freigabe = root / "freigabe.json"
    monkeypatch.setattr(kurz, "FREIGABE_DATEI", freigabe)
    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    if papier_variable == "getrennt":
        monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    elif papier_variable is not None:
        # Wert woertlich setzen: "" bis "\t" tragen keinen Ort und zaehlen wie leer.
        monkeypatch.setenv("KS_PAPIER_ROOT", papier_variable)
    relativ = Path("docs") / "belege" / "probe.json"
    basis = papier if papier_variable == "getrennt" else root
    beleg = basis / relativ
    beleg.parent.mkdir(parents=True)
    beleg_schreiben(beleg)
    freigabe.write_text(json.dumps({"handgriff": freigabe_eintrag(relativ)}), encoding="utf-8")

    def verboten(*args, **kwargs):
        pytest.fail("Freigabe startet einen Prozess")

    monkeypatch.setattr("subprocess.Popen", verboten)
    monkeypatch.setattr("subprocess.run", verboten)
    capsys.readouterr()
    assert kurz.freigegeben("handgriff") is True
    assert capsys.readouterr().err == ""
    # Nur die eigene Wegwerf-Datei verschieben; ein fremder Beleg hilft nicht.
    beleg.rename(beleg.with_suffix(".weg"))
    assert kurz.freigegeben("handgriff") is False
    meldung = capsys.readouterr().err
    assert str(beleg) in meldung and "KS_PAPIER_ROOT" in meldung
    assert len(meldung.splitlines()) == 1


@pytest.mark.parametrize("herkunft", ["ks-bau", "kalter-stern"])
def test_fern_lauf_vergleicht_den_commit_des_repos_am_ziel(tmp_path, monkeypatch, herkunft):
    """T7-74: Fern-Code wird ausgefuehrt; SHA stammt aus dem Ziel-Repo.
    Faengt nicht: echtes Orca/PowerShell/Fern-Git; Fern5329 ersetzt diese Grenzen.
    """
    from test_orca_ticket import Fake, Fern5329, ot
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    # #6080: Ziel-Code kommt nun aus ks-bau, nicht fest aus kalter-stern.
    code_repo = caller.grundkopie_pfad("ks-bau")
    code_repo.mkdir()
    caller.herkunft[ot.ROOT] = f"https://github.com/Hans-Henschel/{herkunft}.git"
    original, gelesen = caller.git, []
    def git(*args, **kw):
        if args == ("merge-base", "HEAD", "origin/main"):
            gelesen.append(kw.get("cwd", ot.ROOT))
            return SimpleNamespace(stdout=("b" if Path(gelesen[-1]) == code_repo else "a") * 40,
                                   returncode=0)
        return original(*args, **kw)
    monkeypatch.setattr(caller, "git", git)
    fern = Fern5329(caller, target, monkeypatch)
    args = SimpleNamespace(rechner="Hans02", ticket=2118, hans_wort="ja", pruefen=True)
    assert "nur geprueft" in ot.fern_beenden(caller, args)
    assert fern.target_git[0] == ["merge-base", "--is-ancestor",
                                 ("a" if herkunft == "ks-bau" else "b") * 40, "HEAD"]
    assert gelesen == [ot.ROOT if herkunft == "ks-bau" else code_repo]
    assert target.effects == caller.effects == []


@pytest.mark.parametrize("codestand,papierstand", [("OFFEN", "OFFEN"), ("OFFEN", "LEER"), ("LEER", "OFFEN")])
def test_landen_code_seite_schreibt_fund_einordnungen_genau_einmal(tmp_path, monkeypatch, codestand, papierstand):
    """T7-75: echter Landepfad, Code dann Papier und Wiederholungen.
    Faengt nicht: echtes gh/Langfuse; Einordnungs-Schreibgrenze wird mitgezaehlt.
    """
    funde = [{"fund_id": "audit-fund-1", "einordnung": "A"}]
    seiten, aufrufe = {"code": codestand, "papier": papierstand}, []
    besitzer = "papier" if codestand == "LEER" else "code"
    erwartet = [("5464", funde, tmp_path / ("steuer" if besitzer == "papier" else "code"))]
    def schreiben(*args):
        aufrufe.append(args)
    for rolle in ("code", "code", "papier", "papier"):
        with monkeypatch.context() as mp:
            _landen(tmp_path, mp, rolle, ["neu.py"], funde=funde,
                    schreiber=schreiben, seiten=seiten)
        if rolle == "code":
            assert aufrufe == (erwartet if besitzer == "code" else [])
        if seiten[rolle] == "OFFEN":
            seiten[rolle] = "GELANDET"
    assert aufrufe == erwartet
    # Fremd-Werkstueck bleibt ohne eigene Audit-Einordnungen wie zuvor.
    with monkeypatch.context() as mp:
        _landen(tmp_path, mp, "werkstueck", ["neu.py"], funde=funde, schreiber=schreiben)
    assert len(aufrufe) == 1


@pytest.mark.parametrize("erlaubt,fern", [(True, "Hans02"), (False, "Hans02"), (False, None)])
def test_ruhen_kern_reicht_ordnerlos_freigabe_und_fern_ort_durch(tmp_path, monkeypatch, erlaubt, fern):
    """T7-76: registrierter fehlender Code-Ordner, beide Seiten fehlen.
    Echter ruhen_kern/ruhen_ks_bau-Vorlauf; Halt vor jeder Wirkung.
    Faengt nicht: echtes Orca/Fernrechner oder spaeteres Raeumen.
    """
    import orca_ticket as ot
    haupt = {art: tmp_path / art for art in ("ks-bau", "kalter-stern")}
    for p in haupt.values():
        (p / ".git").mkdir(parents=True)
    ziel = SimpleNamespace(nr="5464", repo=haupt["ks-bau"], pfad=tmp_path / "code-fehlt")
    naht = SimpleNamespace(grundkopie_pfad=lambda art: haupt[art],
                           papier_soll=lambda nr: tmp_path / "papier-fehlt",
                           papier_vorhanden=lambda *a: None)
    monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [ziel])
    # V7 (#6533): Attrappe ohne git; die Umleitung prueft tests/test_ruhen_alt_ordner_6533.py.
    monkeypatch.setattr(ot, "ende_naht", lambda naht, nr, **k: naht)
    gesehen = []
    class VorWirkung(Exception):
        pass
    def ordnerlos(*a, **k):
        gesehen.append("ordnerlos")
        raise VorWirkung("ordnerlos")
    def warten(*a, **k):
        gesehen.append("warten")
        raise VorWirkung("warten")
    monkeypatch.setattr(ot, "ordnerlos_pruefen", ordnerlos)
    monkeypatch.setattr(ot, "_ruhe_abwarten", warten)
    if fern and not erlaubt:
        with pytest.raises(ot.Abbruch, match=f"am Rechner {fern} kein Ordner zu #5464; nichts geaendert"):
            ot.ruhen_kern(naht, "5464", "ja", fern_ort=fern, ordnerlos_erlaubt=erlaubt)
        assert gesehen == []
    else:
        erwartet = "warten" if erlaubt else "ordnerlos"
        with pytest.raises(VorWirkung, match=erwartet):
            ot.ruhen_kern(naht, "5464", "ja", fern_ort=fern, ordnerlos_erlaubt=erlaubt)
        assert gesehen == [erwartet]


def _hook(tmp_path):
    """Echter Hook ohne globale Installation; Ereignisse explizit getrieben."""
    code = tmp_path / "klon"
    code.mkdir()
    cfg = dict(log=str(tmp_path / "hook.jsonl"), blocked=[str(code / p) for p in m.BLOCKED_DIRS],
               code_root=str(code), secrets=[], writable=str(tmp_path), owned=[],
               probe="help", command=[], help_guard=True, hook_dir=str(tmp_path), patterns=list(m.PATTERNS))
    ns = {"__name__": "test_hook"}
    # Nur die irreversible Registrierung ersetzen, nicht die audit-Entscheidung.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("KS_PROBE_CONFIG", json.dumps(cfg))
        mp.setattr(sys, "addaudithook", lambda f: None)
        mp.setattr(__import__("atexit"), "register", lambda f: None)
        exec(m.HOOK, ns)
    return ns, code


@pytest.mark.parametrize("text", [False, True])
@pytest.mark.parametrize("prefix", [[], ["-C", "ein ordner"]])
@pytest.mark.parametrize("befehl", [["rev-parse", "--show-toplevel"], ["worktree", "list", "--porcelain"]])
def test_help_sperre_erlaubt_die_zwei_lesenden_git_aufrufe(tmp_path, text, prefix, befehl):
    """T7-66: Liste und Windows-Kommandozeile, optional -C."""
    import subprocess
    ns, _ = _hook(tmp_path)
    argv = ["git", *prefix, *befehl]
    try:
        ns["audit"]("subprocess.Popen", ("git", subprocess.list2cmdline(argv) if text else argv, None, None))
    finally:
        os.close(ns["fd"])


@pytest.mark.parametrize("argv", [["git", "status"], ["git", "worktree", "add", "x"],
    ["git", "-c", "a=b", "rev-parse", "HEAD"], ["git", "rev-parse", "--output=x", "HEAD"],
    ["git", "worktree", "list", "--expire=now"], ["anderes", "rev-parse"],
    ["git", "rev-parse", "--help"], ["git", "worktree", "list", "--help"]])
@pytest.mark.parametrize("text", [False, True])
def test_help_sperre_bleibt_fuer_jeden_anderen_prozess(tmp_path, argv, text):
    """T7-67: keine generelle git-/Programm-Ausnahme oder Fremdoptionen."""
    import subprocess
    ns, _ = _hook(tmp_path)
    try:
        with pytest.raises(PermissionError, match="Kindprogramm"):
            ns["audit"]("subprocess.Popen", (argv[0], subprocess.list2cmdline(argv) if text else argv, None, None))
        with pytest.raises(PermissionError):
            ns["audit"]("subprocess.Popen", ("anderes", ["git", "rev-parse", "HEAD"], None, None))
    finally:
        os.close(ns["fd"])


def test_regeln_im_klon_kein_treffer_ausserhalb_treffer(tmp_path):
    """T7-68: nur der eigene regeln-Teilbaum ist Produkt, fremde Kopie nicht."""
    ns, code = _hook(tmp_path)
    try:
        ns["audit"]("open", (str(code / "regeln" / "x"), "r", 0))
        for pfad in (tmp_path / "fremd" / "regeln" / "x", code / "fremde-kopie" / "regeln" / "x"):
            with pytest.raises(PermissionError, match="sperrt Zugriff"):
                ns["audit"]("open", (str(pfad), "r", 0))
        assert len([r for r in m._rows(tmp_path / "hook.jsonl") if r["kind"] == "hit"]) == 2
    finally:
        os.close(ns["fd"])


def test_help_netz_loopback_erlaubt_fremde_adresse_gesperrt(tmp_path):
    """T7-69: lokale Imports/Dienste moeglich, externe Adresse gesperrt."""
    ns, _ = _hook(tmp_path)
    try:
        for event in ("socket.bind", "socket.connect", "socket.getaddrinfo"):
            for host in ("127.0.0.1", "::1", "localhost"):
                ns["audit"](event, (host, 80) if event == "socket.getaddrinfo" else (None, (host, 80)))
            with pytest.raises(PermissionError, match="network-guard"):
                ns["audit"](event, ("192.0.2.1", 80) if event == "socket.getaddrinfo" else (None, ("192.0.2.1", 80)))
    finally:
        os.close(ns["fd"])


def test_help_von_secret_scan_und_graph_starter_exit_0_ausserhalb_eines_ticket_ordners(tmp_path):
    """T7-70: beide Help-Huellen unter echtem Effekt-Hook, neutraler leerer cwd."""
    # Das gemeinsame Git-Verzeichnis kann ausserhalb der Code-Wurzel das Probe-Muster enthalten.
    git_dir = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL, **verborgen_kwargs(),
    ).stdout.strip()
    if "bau_system" in git_dir.lower() and not Path(git_dir).resolve().is_relative_to(ROOT.resolve()):
        pytest.skip("bewusst: gemeinsames Git-Verzeichnis traegt das Probe-Muster bau_system (lokaler Ticket-Ordner); laeuft in CI und ks-bau")
    probes = [("help", [sys.executable, str(ROOT / "scripts" / (s + ".py")), "--help"])
              for s in ("secret_scan", "graph_starter")]
    result = m.run_probes(probes, [], tmp_path / "logs", ROOT, execute=bounded_execute)
    assert result["denied"] == 0, result
    assert result["failed_commands"] == 0, result
    assert result["exit_code"] == 0, result


def test_umgebung_entfernt_github_step_summary(tmp_path, monkeypatch):
    """T7-71: geerbtes GitHub-Schreibziel wird explizit entfernt."""
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    for job in ("mess", "koeder"):
        assert a2.umgebung(job, str(ROOT), str(tmp_path), "/ks-koeder-werkstatt-test")["GITHUB_STEP_SUMMARY"] is None


def test_erzeugnis_schritt_ist_erste_probe_des_mess_jobs(tmp_path, monkeypatch):
    """T7-72: erste A2-Probe unter gleichem Runner, drei echte Erzeugnisse im Klon.
    Kein collect/tests-Lauf: nur diese erste Probe wird ausgefuehrt.
    """
    klon, papier = tmp_path / "klon", tmp_path / "papier"
    klon.mkdir()
    papier.mkdir()
    (klon / "agents").mkdir()
    # Wurzel-Vertrag verlangt einen eigenen Git-Bestand; 30 s H6-Sicherung.
    subprocess.run(["git", "init", str(klon)], check=True, capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
    shutil.copytree(ROOT / "scripts", klon / "scripts", ignore=shutil.ignore_patterns("__pycache__", "regeln_lagen.json"))
    shutil.copytree(ROOT / "regeln", klon / "regeln", ignore=shutil.ignore_patterns("MEMORY.md", "_archive"))
    shutil.copy2(ROOT / "utils.py", klon / "utils.py")
    monkeypatch.setattr(a2, "hook_aufrufe", lambda *a, **k: [])
    monkeypatch.setattr(a2, "huellen_mit_verworfenem_stderr", lambda *a: {})
    menge = a2.proben("mess", str(klon), str(papier), str(tmp_path / "koeder"))
    erste = menge[0]
    assert erste["name"] == "erzeugnisse"
    assert menge[1]["name"] == "messen"
    env = dict(os.environ)
    env.update(KS_PAPIER_ROOT=str(papier), KS_SYSTEM_ORT=str(tmp_path), PYTHONIOENCODING="utf-8")
    env.pop("KS_MAIN_ROOT", None)
    antwort = a2._starte(erste, env)
    assert antwort == 0, antwort
    assert (klon / "regeln" / "MEMORY.md").is_file()
    assert (klon / "scripts" / "regeln_lagen.json").is_file()
    assert (papier / "docs" / "referenz" / "REFERENZ_Regelkarte-Uebersicht.md").is_file()


@pytest.mark.parametrize("skript", ["uebersetzer", "detailseiten"])
@pytest.mark.parametrize("fehlerart", ["wurzel", "mkdir"])
def test_uebersetzer_prueft_papier_ort_vor_den_modell_aufrufen(tmp_path, monkeypatch, capsys, skript, fehlerart):
    """T7-77: unbrauchbarer Beleg-Ort bricht kontrolliert VOR teurer Arbeit ab.
    Naechster Test T7-65 prueft nur erfolgreiches Schreiben, nicht Fehler/Reihenfolge.
    Faengt nicht: echtes Modell, Browser oder Linux.
    """
    import cockpit_uebersetzer as ue
    papier = tmp_path / "papier"
    if fehlerart == "mkdir":
        papier.mkdir()
        (papier / "docs").write_text("kein Ordner", encoding="utf-8")
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    aufrufe = []
    if skript == "uebersetzer":
        monkeypatch.setattr(ue, "BELEG_ORDNER", None)
        monkeypatch.setattr(ue, "ausgabeort", lambda: tmp_path / "ausgabe")
        monkeypatch.setattr(ue, "lauf_sperre", lambda *a: contextlib.nullcontext())
        monkeypatch.setattr(ue, "_lauf", lambda *a: aufrufe.append("modell") or [])
        rc = ue.main(["--stichprobe", "handgriff", "--anzahl", "1"])
    else:
        import types
        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = lambda: aufrufe.append("browser") or contextlib.nullcontext()
        monkeypatch.setitem(sys.modules, "playwright.sync_api", api)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setattr(sys, "argv", ["messung_detailseiten.py"])
        fn = runpy.run_path(str(ROOT / "tools/cockpit/messung_detailseiten.py"))["main"]
        live, code = tmp_path / "live", tmp_path / "code"
        live.mkdir()
        (live / "halte.json").write_text("{}", encoding="utf-8")
        (code / "tools/cockpit/assets").mkdir(parents=True)
        for k, v in {"ROOT": code, "LIVE": live, "STAENDE": []}.items():
            monkeypatch.setitem(fn.__globals__, k, v)
        rc = fn()
    assert rc == 1
    assert aufrufe == [], "Beleg-Ort muss vor Modell/Browser geprueft werden"
    assert "Beleg nicht schreibbar:" in capsys.readouterr().err


@pytest.mark.parametrize("fall", ["working", "blocked", "waiting", "unlesbar", "eintrag-fehlt",
                                  "rang-blocked", "rang-unlesbar", "unsauber", "unbekannt", "spaet-working", "ruhig"])
def test_ruhen_ks_bau_schliesst_keine_shell_vor_der_pruefung_beider_ordner(tmp_path, monkeypatch, capsys, fall):
    """T7-81: leere Papier-Shell erst nach BEIDEN Ordner-Vorpruefungen.
    Unbekannte Dateien: zugesagte Handgriff-Zeile bleibt, keine Raeum-Wirkung.
    T7-51 prueft rm/Vermerk/Marke, aber kein close einer leeren Papier-Shell.
    Faengt nicht: echtes Orca/gh. Git bleibt echt, alle Orte sind temporaer.
    """
    from scripts import orca_ticket as ot
    from test_wksbau6_b7_u3 import KWelt, RNR, _f_unbekannte_datei
    from test_orca_ticket_ruhen import StartTerminals, ruhen_lauf, sitzung, handgriffe_abfangen
    handgriffe = handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(w.haupt))
    terminals = StartTerminals(w, monkeypatch)
    terminale_original = w.terminale_im
    def terminale(ordner, **kwargs):
        # V7: CLI-Grenze korrigieren, keine Assertion abschwaechen: Orca --worktree
        # liefert die Papier-Shell nicht nochmals als Code-Shell (T7-81/T7-82).
        return [t for t in terminale_original(ordner, **kwargs)
                if ot.norm(t["worktreePath"]) == ot.norm(ordner)]
    monkeypatch.setattr(w, "terminale_im", terminale)
    original, aufrufe = ot._ruhe_abwarten, []
    git_original, wechsel = w.git, []

    def git(*args, **kwargs):
        result = git_original(*args, **kwargs)
        if fall == "spaet-working" and args == ("fetch", "origin") and not wechsel:
            wechsel.append(1)
            w.sitzungen[ot.norm(w.code)] = sitzung("working")
        return result

    monkeypatch.setattr(w, "git", git)

    def warten(*args, **kwargs):
        aufrufe.append(1)
        if len(aufrufe) > 1:
            assert not terminals.geschlossen(), "Papier-Shell vor Ruecksprung ins Warten geschlossen"
            assert fall in ("working", "spaet-working"), "blocked/unlesbar muss vor working Vorrang haben"
            w.sitzungen[ot.norm(w.code)] = sitzung("done")
        result = original(*args, **kwargs)
        if len(aufrufe) == 1:
            # Zustandswechsel NACH P2a: echte P6-Lesung darf nicht umgangen werden.
            if fall in ("working", "blocked", "waiting"):
                w.sitzungen[ot.norm(w.code)] = sitzung(fall)
            elif fall in ("unlesbar", "rang-unlesbar"):
                w.sitzungen[ot.norm(w.code)] = ot.Abbruch("Code-Sitzung unlesbar")
            elif fall == "rang-blocked":
                w.sitzungen[ot.norm(w.code)] = sitzung("blocked")
            elif fall == "eintrag-fehlt":
                w.code_entry = False
            elif fall == "unsauber":
                (w.code / "lose.txt").write_text("x", encoding="utf-8")
            elif fall == "unbekannt":
                _f_unbekannte_datei(w)
            if fall.startswith("rang-"):
                w.sitzungen[ot.norm(w.target)] = sitzung("working")
        return result

    monkeypatch.setattr(ot, "_ruhe_abwarten", warten)
    rc, out = ruhen_lauf(w, capsys, nr=RNR)
    if fall in ("working", "spaet-working", "ruhig"):
        assert rc == 0, out
        assert len(terminals.geschlossen()) == 1
        assert len(aufrufe) == {"ruhig": 1, "working": 2, "spaet-working": 3}[fall]
    else:
        assert rc != 0, out
        assert not terminals.geschlossen(), "Papier-Shell vor Code-Vorpruefung geschlossen"
        assert not w.wirkungen(), (w.wirkungen(), out)
        assert not w.vermerke() and w.labels == {"laeuft"}, (w.vermerke(), w.labels, out)
        assert w.target.exists() and w.code.exists()
        if fall == "unbekannt":
            assert len(handgriffe) == 1, (handgriffe, out)
            assert "x.geheim" in out
        else:
            assert not handgriffe, (handgriffe, out)


@pytest.mark.parametrize("fall", [
    "code-terminal", "working-datei", "working-unbekannt", "papier-blocked",
    "papier-eintrag-fehlt", "papier-eigen", "beide-unbekannt", "plan-working",
])
def test_ruhen_ks_bau_phasenfolge_erst_alles_pruefen_dann_wirken(tmp_path, monkeypatch, capsys, fall):
    """T7-82: A/B/C/D fuer beide Ordner vor Handgriff/close; E vor letzter B-Lesung.
    T7-81 kombiniert working nicht mit unsauber/ignoriert und hat nur eine Shell.
    Faengt nicht: echtes Orca oder Wechsel zwischen letzter Lesung und Wirkung.
    """
    from scripts import orca_ticket as ot
    from test_wksbau6_b7_u3 import KWelt, RNR, _f_unbekannte_datei
    from test_orca_ticket_ruhen import StartTerminals, ruhen_lauf, sitzung, handgriffe_abfangen

    handgriffe = handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(w.haupt))
    terminals = StartTerminals(w, monkeypatch)
    if fall == "code-terminal":
        terminals.eintraege.append(dict(terminals.eintraege[0], handle="code-start", ptyId="code-pty",
                                       worktreePath=str(w.code), worktreeId=f"repo-code::{w.code}",
                                       preview=f"PS {w.code}>"))
        terminals.memory["worktrees"][0]["sessions"].append({"sessionId": "code-pty", "pid": 202})
        terminals.prozesse[202] = ("pwsh.exe", terminals.start, [303])
        orca_original = w.orca
        def orca(*args):
            if args[:4] == ("terminal", "read", "--terminal", "code-start"):
                return {"terminal": dict(terminals.bild["terminal"], handle="code-start", tail=[f"PS {w.code}>"])}
            return orca_original(*args)
        monkeypatch.setattr(w, "orca", orca)

    terminale_original = w.terminale_im
    def terminale(ordner, **kwargs):
        # Orca --worktree filtert bereits am CLI; der gemeinsame Fake liefert sonst alle.
        return [t for t in terminale_original(ordner, **kwargs)
                if ot.norm(t["worktreePath"]) == ot.norm(ordner)]
    monkeypatch.setattr(w, "terminale_im", terminale)

    sauber_original, geprueft = ot.ordner_sauber_pruefen, []
    def sauber(naht, ziel, *args, **kwargs):
        geprueft.append(ot.norm(ziel.pfad))
        return sauber_original(naht, ziel, *args, **kwargs)
    monkeypatch.setattr(ot, "ordner_sauber_pruefen", sauber)
    handgriff_original = ot._handgriff_ablegen
    def handgriff(*args, **kwargs):
        assert {ot.norm(w.target), ot.norm(w.code)} <= set(geprueft), "Handgriff vor beiden D-Pruefungen"
        assert not terminals.geschlossen() and not w.wirkungen()
        return handgriff_original(*args, **kwargs)
    monkeypatch.setattr(ot, "_handgriff_ablegen", handgriff)

    warten_original, warte_aufrufe = ot._ruhe_abwarten, []
    code_inhalt = (w.code / "code.py").read_bytes()
    def warten(*args, **kwargs):
        warte_aufrufe.append(1)
        if len(warte_aufrufe) > 1:
            assert not terminals.geschlossen() and not handgriffe and not w.wirkungen()
            assert fall in ("working-datei", "working-unbekannt", "plan-working")
            (w.code / "code.py").write_bytes(code_inhalt)
            if (w.code / "x.geheim").exists():
                (w.code / "x.geheim").unlink()
            w.sitzungen[ot.norm(w.code)] = sitzung("done")
        result = warten_original(*args, **kwargs)
        if len(warte_aufrufe) == 1:
            if fall in ("working-datei", "working-unbekannt"):
                w.sitzungen[ot.norm(w.code)] = sitzung("working")
                if fall == "working-datei":
                    (w.code / "code.py").write_text("x = 2\n", encoding="utf-8")
                else:
                    _f_unbekannte_datei(w)
            elif fall.startswith("papier-") or fall == "beide-unbekannt":
                _f_unbekannte_datei(SimpleNamespace(code=w.target))
                if fall == "papier-blocked":
                    w.sitzungen[ot.norm(w.code)] = sitzung("blocked")
                elif fall == "papier-eintrag-fehlt":
                    w.code_entry = False
                elif fall == "papier-eigen":
                    monkeypatch.chdir(w.code)
                else:
                    _f_unbekannte_datei(w)
        return result
    monkeypatch.setattr(ot, "_ruhe_abwarten", warten)
    planen_original, plan_aufrufe = ot._ruhe_sichern_planen, []
    def planen(*args, **kwargs):
        result = planen_original(*args, **kwargs)
        plan_aufrufe.append(1)
        if fall == "plan-working" and len(plan_aufrufe) == 2:
            w.sitzungen[ot.norm(w.code)] = sitzung("working")
        return result
    monkeypatch.setattr(ot, "_ruhe_sichern_planen", planen)
    if fall == "plan-working":
        def pause(n):
            assert not terminals.geschlossen() and not handgriffe and not w.wirkungen()
            w.sitzungen[ot.norm(w.code)] = sitzung("done")
        w.bei_pause = pause

    rc, out = ruhen_lauf(w, capsys, nr=RNR)
    if fall in ("working-datei", "working-unbekannt", "plan-working"):
        assert rc == 0, out
        assert len(warte_aufrufe) >= 2, "working muss ohne Wirkung zurueck ins Warten"
        assert len(terminals.geschlossen()) == 1 and not handgriffe
        assert not w.target.exists() and not w.code.exists()
        assert len(w.vermerke()) == 1 and "laeuft" not in w.labels
    else:
        assert rc != 0, out
        assert not terminals.geschlossen(), "Shell vor Ende aller Pruefungen geschlossen"
        assert not w.wirkungen() and not w.vermerke() and w.labels == {"laeuft"}
        assert w.target.exists() and w.code.exists()
        assert len(handgriffe) == (2 if fall == "beide-unbekannt" else 0), (handgriffe, out)
        if fall == "code-terminal":
            assert "code-start" in out and "Name/Kindprozess" in out, out


@pytest.mark.parametrize("fall", [
    "code-fremd", "papier-unbekannt-code-fremd", "code-detached",
    "rev-papier", "rev-code", "wechsel-fremd", "wechsel-ticket", "ignoriert-fehler",
])
def test_ruhen_ks_bau_falscher_zweig_legt_keine_handgriff_zeile_ab(tmp_path, monkeypatch, fall):
    """T7-83: alle Zweige vor Sauberkeit; nur deren Fehler erzeugen Handgriffe.
    T7-82 kombiniert unbekannte Dateien nicht mit falschen/unlesbaren Zweigen.
    Faengt auch A->D-Zweigwechsel und verdeckten P7-Ursprungsfehler.
    Faengt nicht: echtes Orca/gh; Git echt, Zweig-/Lesefehler an CLI-Grenze.
    """
    from scripts import orca_ticket as ot
    from test_wksbau6_b7_u3 import KWelt, RNR, RZWEIG, _f_unbekannte_datei
    from test_orca_ticket_ruhen import RUHE_WORT, handgriffe_abfangen

    handgriffe = handgriffe_abfangen(monkeypatch)
    w = KWelt(tmp_path / "w", monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(w.haupt))
    _f_unbekannte_datei(w)
    if fall in ("papier-unbekannt-code-fremd", "wechsel-fremd", "wechsel-ticket"):
        _f_unbekannte_datei(SimpleNamespace(code=w.target))
    ursprung = ot.Abbruch("rev-parse Ursprungsfehler")
    spaet = []
    git_original = w.git

    def git(*args, **kwargs):
        pfad = Path(kwargs.get("cwd", ot.ROOT))
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            if fall == "rev-papier" and pfad == w.target or fall == "rev-code" and pfad == w.code:
                raise ursprung
            if pfad == w.code:
                if fall in ("code-fremd", "papier-unbekannt-code-fremd") or fall == "wechsel-fremd" and spaet:
                    return SimpleNamespace(stdout="ticket/9999-fremd\n")
                if fall == "code-detached":
                    return SimpleNamespace(stdout="HEAD\n")
                if fall == "wechsel-ticket" and spaet:
                    return SimpleNamespace(stdout=f"ticket/{RNR}-anderer\n")
        # Bei defektem rev-parse darf ein zweiter Git-Fehler ihn nicht verdecken.
        if fall.startswith("rev-") and args[:1] == ("ls-files",):
            raise ot.Abbruch("ls-files Folgefehler")
        return git_original(*args, **kwargs)

    monkeypatch.setattr(w, "git", git)
    terminal_original, geschlossen = ot._leere_terminals_schliessen, []

    def terminale(*args, **kwargs):
        if kwargs.get("nur_pruefen"):
            spaet.append(True)  # nach A/B, vor D; gleicher Commit auf anderem Zweig
        else:
            geschlossen.append(True)
        return terminal_original(*args, **kwargs)

    monkeypatch.setattr(ot, "_leere_terminals_schliessen", terminale)
    sauber_original, geprueft = ot.ordner_sauber_pruefen, []
    sauber_fehler = []

    def sauber(*args, **kwargs):
        geprueft.append(args[1].pfad)
        try:
            return sauber_original(*args, **kwargs)
        except ot.Abbruch as exc:
            sauber_fehler.append(exc)
            raise

    monkeypatch.setattr(ot, "ordner_sauber_pruefen", sauber)
    ignoriert_original = ot.ignorierte_dateien

    def ignoriert(naht, pfad):
        if fall == "ignoriert-fehler" and sauber_fehler:
            raise ot.Abbruch("ignorierte_dateien Folgefehler")
        return ignoriert_original(naht, pfad)

    monkeypatch.setattr(ot, "ignorierte_dateien", ignoriert)
    with pytest.raises(ot.Abbruch) as exc:
        ot.ruhen_ks_bau(w, RNR, RUHE_WORT, ot.Ziel(w.code, RZWEIG, repo=w.klon))
    if fall.startswith("rev-"):
        assert exc.value is ursprung, str(exc.value)
    elif fall == "ignoriert-fehler":
        assert sauber_fehler and exc.value is sauber_fehler[0], str(exc.value)
        assert "Ordner unsauber" in str(exc.value)
    elif fall == "wechsel-ticket":
        assert "Zweig seit der Vorpruefung geaendert" in str(exc.value)
    else:
        assert "kein Ticket-Zweig" in str(exc.value), str(exc.value)
    assert not handgriffe, handgriffe
    if fall != "ignoriert-fehler":
        assert not geprueft, "Zweigfehler muss vor JEDER Sauberkeits-Pruefung abbrechen"
    assert not geschlossen and not w.wirkungen() and not w.vermerke()
    assert w.labels == {"laeuft"} and w.target.exists() and w.code.exists()


@pytest.mark.parametrize("help_guard", [False, True])
@pytest.mark.parametrize("program", ["anderes", "git"])
def test_help_sperre_git_pruefung_stuerzt_an_fremder_befehlszeile_nicht_ab(tmp_path, monkeypatch, help_guard, program):
    """T7-78: Windows-Text mit offener Quote: kein Parser-Absturz, Help bleibt zu.
    T7-67 hat nur korrekt zerlegbare Zeilen; kein echtes Orca/Linux.
    """
    ns, _ = _hook(tmp_path)
    ns["cfg"]["help_guard"] = help_guard
    try:
        # Erstes Argument vollstaendig, spaeteres Argument Windows-gueltig,
        # fuer shlex jedoch unvollstaendig. process_start liest nur bis arg.
        argv = program + ' arg "offen'
        git_aufrufe = []
        if not help_guard:
            def verboten(*a):
                git_aufrufe.append(a)
                pytest.fail("Git-Ausnahme darf ausserhalb help nicht geprueft werden")
            monkeypatch.setitem(ns, "lesendes_git", verboten)
        if help_guard:
            with pytest.raises(PermissionError, match="Kindprogramm"):
                ns["audit"]("subprocess.Popen", (program, argv, None, None))
            assert ns["lesendes_git"]("subprocess.Popen", (program, argv, None, None)) is False
        else:
            ns["audit"]("subprocess.Popen", (program, argv, None, None))
            assert git_aufrufe == [], "Ohne Help darf lesendes_git nicht aufgerufen werden"
    finally:
        os.close(ns["fd"])


def test_ruhen_ks_bau_raeumt_orca_rest_nach_warten_nicht_doppelt(tmp_path, monkeypatch):
    """T7-79: zwei Reste derselben Seite, zweites rm wartet einmal.
    Echter ruhen_ks_bau/_orca_rest_raeumen-Weg, Git/Orca sind Grenzen.
    T7-53 prueft einen neuen Aufruf nach ganzer Teilseite, nicht W5-Wiederlauf.
    Faengt nicht: echtes Orca, Modell, Linux.
    """
    import orca_ticket as ot
    seiten = []
    for art in ("papier", "code"):
        haupt = tmp_path / art
        (haupt / ".git").mkdir(parents=True)
        seiten.append(SimpleNamespace(art=art, haupt=haupt, ordner=None,
                                      soll=tmp_path / (art + "-fehlt"), praefix="ks-bau:" if art == "code" else ""))
    reste = [{"id": str(i), "path": str(seiten[1].soll), "hostId": "local",
              "branch": "refs/heads/ticket/5464-probe"} for i in (1, 2)]
    da, rm, git_wirkungen = {"1", "2"}, [], []
    registriert, zweig = {s.art: True for s in seiten}, {s.art: True for s in seiten}
    wartet = [False]
    def orca(*a):
        if a[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        if a[:2] == ("worktree", "list"):
            return {"worktrees": [e for e in reste if e["id"] in da], "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        assert a[:3] == ("worktree", "rm", "--worktree")
        ident = a[3][3:]
        rm.append(ident)
        assert ident in da, "schon entfernter Orca-Rest erneut geraeumt"
        if ident == "2" and rm.count("2") == 1:
            wartet[0] = True
            raise ot.Abbruch("working")
        da.remove(ident)
        return {}
    def git(*a, cwd=None, **kw):
        art = Path(cwd).name
        out = ""
        if a[:2] == ("worktree", "list") and registriert[art]:
            out = "worktree " + str(next(s.soll for s in seiten if s.art == art)) + "\0"
        elif a[:2] == ("worktree", "remove"):
            assert registriert[art]
            registriert[art] = False
            git_wirkungen.append((art, "registrierung"))
        elif a[:2] == ("branch", "--list") and zweig[art]:
            out = "ticket/5464-probe"
        return SimpleNamespace(stdout=out, returncode=0)
    naht = SimpleNamespace(orca=orca, git=git, werkstuecke=lambda nr: [], terminale_im=lambda *a, **k: [])
    mp = monkeypatch.setattr
    mp(ot, "_ruhe_seiten", lambda *a: seiten)
    mp(ot, "_ruhe_abwarten", lambda *a, **k: (None, False))
    mp(ot, "_ruhe_ticket", lambda *a: SimpleNamespace(kommentare=[], hat_marke=True, epoche=0))
    mp(ot, "_ruhe_notiz_pflicht", lambda *a: None)
    mp(ot, "_ticket_zweige", lambda *a: [("ticket/5464-probe", False)])
    mp(ot, "_remote_ticket_zweige", lambda *a: [])
    mp(ot, "_ruhe_arbeit_pruefen", lambda *a, **k: None)
    def lesen(*a, **k):
        if wartet[0]:
            wartet[0] = False
            return "sitzung"
        return None
    mp(ot, "_ruhe_w5_lesen", lesen)
    mp(ot, "_ruhe_sichern_planen", lambda *a, **k: [])
    mp(ot, "_ruhe_sichern_ausfuehren", lambda *a: [])
    mp(ot, "_ruhe_vermerk", lambda *a: True)
    mp(ot, "_ruhe_marke_ab", lambda *a: True)
    mp(ot, "_ruhe_ergebnis", lambda *a: "ruht")
    def entfernen(naht, name, **kw):
        art = Path(kw["cwd"]).name
        assert zweig[art]
        zweig[art] = False
        git_wirkungen.append((art, "zweig"))
    mp(ot, "restzweig_entfernen", entfernen)
    assert ot.ruhen_ks_bau(naht, "5464", "ja", ordnerlos_erlaubt=True) == "ruht"
    assert rm == ["1", "2", "2"] and not da
    assert git_wirkungen == [("papier", "registrierung"), ("papier", "zweig"),
                            ("code", "registrierung"), ("code", "zweig")]
    # Die zwei uebrigen Teil-Wirkungen lesen frisch; Wiederholung tut nichts.
    for s in seiten:
        ot._ruhe_registrierung_austragen(naht, s)
        ot._ruhe_zweige_raeumen(naht, "5464", [("ticket/5464-probe", False)], {}, s.haupt)
    assert len(git_wirkungen) == 4
