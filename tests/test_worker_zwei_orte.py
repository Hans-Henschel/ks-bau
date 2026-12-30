"""E1: Auftrags-Ort und Werkzeug-Ort getrennt. Echte Starter-Kette, nur Prozess-Grenzen ersetzt; keine Wecker."""
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import programm_liste as pl
import worker_automationen as wau
import worker_neuerungen as wn
import worker_start as ws
import worker_tafel as wt
import wurzeln
from test_worker_start import AUFTRAG, Fake, HEUTE
from worker_ablage import WorkerFehler

# Naechster: test_neuerungen_liest_quellen_am_auftragsort: dort root explizit,
# hier Ticket-Kopie ohne KS_AUFTRAG_ORT. Plan U1 Beispiel 3:
# „benutzt jedes der vier die Fassung aus der Werkstatt“.
def test_nur_pruefen_ohne_root_liest_die_quelle_am_auftragsort(tmp_path, monkeypatch):
    from test_worker_werte_beispiele import _neuerungen
    werkstatt = tmp_path / 'werkstatt'
    monkeypatch.delenv('KS_AUFTRAG_ORT', raising=False)
    monkeypatch.setenv('REPO_ROOT', str(werkstatt))
    ticket = tmp_path / 'Bau_System.worktrees/7'
    assert _neuerungen(SimpleNamespace(werkstatt=werkstatt), ticket, monkeypatch) == 'WERKSTATT'
    # Beispiel 3 ersetzt inventar vollstaendig; hier echte Pins lesen,
    # nur Programm-Aufzaehlung und Installations-/Netz-Grenzen ersetzen.
    gesehen = {}
    original_inventar = pl.inventar
    def inventar(root, befehle, weitere):
        gesehen['inventar'] = (root, weitere)
        return original_inventar(root, befehle, weitere)
    monkeypatch.setattr(pl, 'inventar', inventar)
    monkeypatch.setattr(pl, 'installiert_lesen',
                        lambda inv, bef, zu, reg, root, weitere: gesehen.update(installiert=(root, weitere)))
    monkeypatch.setattr(pl, 'werkzeugnamen_zuordnen',
                        lambda root, inv, weitere: gesehen.update(namen=(root, weitere)))
    monkeypatch.setattr(pl, 'quellen_aufloesen',
                        lambda inv, reg, zuordnung: gesehen.update(quelle=zuordnung))
    # Ein zweites Ticket-Repo (Auftragsort fuer Inventar, nicht Quellen).
    auftrag = tmp_path / 'auftrag'
    (auftrag / 'docs/worker').mkdir(parents=True)
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(auftrag))
    for ort, paket in ((ticket, 'ticket-probe'), (auftrag, 'auftrag-probe'), (werkstatt, 'werkstatt-probe')):
        (ort / 'requirements.txt').write_text(paket + '==1.0\n', encoding='utf-8')
    inv = pl.sammeln(ticket, befehle=SimpleNamespace(lauf=lambda *a, **k: ''),
                     register=object(), werkstatt=werkstatt)
    assert {p['name'] for p in inv['programme']} == {'ticket-probe', 'auftrag-probe'}
    assert gesehen['quelle']['probe']['grund'] == 'WERKSTATT'
    for name in ('inventar', 'installiert', 'namen'):
        assert gesehen[name] == (ticket.resolve(), [auftrag.resolve()])


# Naechster auf origin/main: test_routinen_karte.py::test_e16_karte_aus_werkstatt;
# dort gueltiger Ort; hier beide alten WurzelFehler-Faenger mit echtem relativem Ort.
# Plan U1 Hans-Uebersicht | „an den laufenden Routinen ändert sich nichts“.
def test_unbrauchbarer_ort_bleibt_fuer_alte_leser_messbar(monkeypatch, capsys):
    import cockpit_quellen as cq
    import routinen_karte as rk

    for name in ('KS_AUFTRAG_ORT', 'REPO_ROOT', 'KS_MAIN_ROOT', 'MAIN_ROOT'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('KS_SYSTEM_ORT', 'relativ/ungueltig')
    daten = rk.routinen_lesen()
    assert daten['zustand'] == 'nicht_messbar'
    assert daten['routinen'] is None
    assert daten['grund'].startswith('Karte: ') and 'KS_SYSTEM_ORT' in daten['grund']
    assert cq.main(['routinen']) == 0
    aus = capsys.readouterr()
    fehler = json.loads(aus.out)
    assert isinstance(fehler, str) and 'KS_SYSTEM_ORT' in fehler
    assert aus.err == 'FEHLER: ' + fehler + '\n'
    assert 'Traceback' not in aus.err


KLON_URL = "https://example.invalid/team/ks-bau.git"


def repo(p):
    (p / ".git").mkdir(parents=True)
    (p / "scripts").mkdir()
    (p / "scripts/worker_start.py").write_text("# starter", encoding="utf-8")
    (p / "scripts/worker_aufraeumen.py").write_text("# script", encoding="utf-8")
    (p / "docs/worker").mkdir(parents=True)
    (p / "docs/worker/aufraeumen.md").write_text(AUFTRAG.format(modell="nein"), encoding="utf-8")
    return p


@pytest.fixture
def orte(tmp_path, monkeypatch):
    """(Auftrags-Ort, Werkzeug-Klon); die origin-Frage an git beantwortet eine Naht."""
    auftrag, klon = repo(tmp_path / "auftrag"), repo(tmp_path / "ks-bau/_haupt")
    for name in ("KS_AUFTRAG_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("REPO_ROOT", str(auftrag))
    monkeypatch.setattr(wurzeln, "_origin_adresse", lambda pfad, *args: (0, KLON_URL))
    monkeypatch.setattr(ws, "_HERE", klon / "scripts")
    monkeypatch.setattr(ws, "_repo", lambda: auftrag)
    monkeypatch.setattr(ws, "startort_hauptordner", lambda: str(auftrag))
    monkeypatch.setattr(wau, "_HERE", klon / "scripts")
    monkeypatch.setattr(wau, "wecker_hauptordner", lambda: auftrag.as_posix())
    return auftrag, klon


def mitschreiben(fake, monkeypatch):
    pfade, original = [], fake.festes_skript

    def skript(p, **kw):
        pfade.append(Path(p))
        return original(p, **kw)

    monkeypatch.setattr(fake, "festes_skript", skript)
    return pfade


# Naechster: test_routine_ohne_modell_kein_adapter; dort sind Auftrag und Werkzeug eins.
# Rueckverfolgung: Plan E1 Geplante Tests | Skript aus dem Werkzeug-Ort, Auftrag aus dem Auftrags-Ort
def test_skript_aus_werkzeug_auftrag_aus_auftragsort(orte, monkeypatch):
    auftrag, klon = orte
    monkeypatch.setattr(ws, "_lauf", lambda argv, cwd, *a, **kw: SimpleNamespace(
        returncode=0, stdout=("c" if Path(cwd) == klon else "d") * 40, stderr=""))
    (klon / "docs/worker/aufraeumen.md").unlink()     # der Auftrag liegt nur am Auftrags-Ort
    fake = Fake(auftrag, modell="nein")
    pfade, aus = mitschreiben(fake, monkeypatch), []
    assert ws.starten("aufraeumen", True, aussen=fake, heute=HEUTE, ausgabe=aus.append) == 0, aus
    assert pfade == [klon / "scripts/worker_aufraeumen.py"]
    assert "Skriptstand ccccccccc" in "\n".join(aus)
    assert wau.precheck_befehl() == "python %s/scripts/worker_automationen.py precheck" % klon.as_posix()


# Rueckverfolgung: Plan E1 Geplante Tests | ohne KS_SYSTEM_ORT oder Hauptordner gleich Kopie bricht vor jedem Skript ab
@pytest.mark.parametrize("lage", ["ohne_system_ort", "hauptordner_ist_kopie"])
def test_loeschschutz_bricht_vor_jedem_skript_ab(orte, monkeypatch, lage):
    auftrag, klon = orte
    if lage == "ohne_system_ort":
        monkeypatch.delenv("KS_SYSTEM_ORT")
    else:
        monkeypatch.setenv("KS_MAIN_ROOT", str(klon))
    fake = Fake(auftrag, modell="nein")
    pfade, aus = mitschreiben(fake, monkeypatch), []
    assert ws.starten("aufraeumen", True, aussen=fake, heute=HEUTE, ausgabe=aus.append) == ws.EXIT_FEHLSCHLAG
    assert pfade == [] and "Loesch-Schutz" in "\n".join(aus)
    kinder, abgelegt = [], []
    gekapselt = SimpleNamespace(durchreichen=kinder.append,
                                bericht_ablegen=lambda *a, **kw: abgelegt.append(a[2]))
    assert ws.langfuse_preise(gekapselt) == ws.EXIT_FEHLSCHLAG
    assert kinder == [] and "Loesch-Schutz" in abgelegt[0]


# Rueckverfolgung: Plan E1 Geplante Tests | fehlender oder leerer Ort bricht ab; Ticket-Ordner abgelehnt
def test_auftragsort_fehlt_oder_leer_bricht_ab(orte, tmp_path, monkeypatch):
    monkeypatch.setitem(ws.__dict__, "_REPO", None)
    ohne = tmp_path / "ohne"
    ohne.mkdir()
    for wert in ("", "   ", str(ohne)):
        monkeypatch.setenv("KS_AUFTRAG_ORT", wert)     # REPO_ROOT bleibt gueltig: kein Ausweichen dorthin
        with pytest.raises(WorkerFehler, match="KS_AUFTRAG_ORT"):
            wt.werkstatt_wurzel()
    gut = repo(tmp_path / "anderswo")
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(gut))
    assert wt.werkstatt_wurzel() == gut
    ticket = repo(tmp_path / "Bau_System.worktrees" / "7")
    with pytest.raises(WorkerFehler, match="Ticket-Ordner"):
        ws.auftragsort_pruefen(ticket)


def git_naht(klon_oder_alle, rufe, nachgezogen):
    def git(wurzel, *args):
        rufe.append((Path(wurzel).as_posix(), args[0]))
        if args == ("rev-parse", "origin/main"):
            return "neu"
        if args == ("rev-parse", "HEAD"):
            return "neu" if Path(wurzel).as_posix() in nachgezogen else "alt"
        return ""

    return git


# Rueckverfolgung: Plan E1 Geplante Tests | Vorpruefung zieht beide nach
def test_vorpruefung_zieht_beide_orte_nach(orte):
    auftrag, klon = orte
    rufe, nachgezogen = [], []

    def kind(wurzel, rest):
        nachgezogen.append(Path(wurzel).as_posix())
        return 0, "ok"

    assert wau.precheck(git=git_naht(None, rufe, nachgezogen), kind=kind, ausgabe=lambda z: None,
                        uhr=lambda: 0.0) == wau.EXIT_OK
    beide = [klon.as_posix(), auftrag.as_posix()]
    assert nachgezogen == beide
    assert [ort for ort, befehl in rufe if befehl == "fetch"] == beide


# Rueckverfolgung: Plan E1 Geplante Tests | erster Ort nicht nachziehbar: Abbruch, Meldung nennt ihn, zweiter unberuehrt
def test_vorpruefung_bricht_beim_ersten_ort_ab(orte):
    auftrag, klon = orte
    rufe, zeilen = [], []
    assert wau.precheck(git=git_naht(None, rufe, []), kind=lambda *_: (1, "eigene Aenderungen"),
                        ausgabe=zeilen.append, uhr=lambda: 0.0) == wau.EXIT_ABWEICHUNG
    assert {ort for ort, _ in rufe} == {klon.as_posix()}
    assert any(klon.as_posix() in z and "Abbruch" in z for z in zeilen)
    assert any("eigene Aenderungen" in z for z in zeilen)


# Naechster: test_skript_aus_werkzeug_auftrag_aus_auftragsort; dort laeuft alles aus der Kopie.
# Rueckverfolgung: Auftrag Nachbesserung Punkt 5 | nur Klon oder Hauptordner
def test_werkzeug_ort_aus_ticket_ordner_bricht_ab(orte, tmp_path, monkeypatch):
    auftrag, klon = orte
    ticket = repo(tmp_path / "Bau_System.worktrees" / "7")
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrag))
    monkeypatch.setattr(wau, "_HERE", ticket / "scripts")
    with pytest.raises(WorkerFehler, match="Wecker-Text"):
        wau.precheck_befehl()
    monkeypatch.setattr(wau, "_HERE", auftrag / "scripts")      # Hauptordner bleibt erlaubt
    assert auftrag.as_posix() in wau.precheck_befehl()


# Naechster: test_abgekoppelt_startet_kind_mit_ergebnis_block; dort ist der Ort gueltig.
# Rueckverfolgung: Auftrag Nachbesserung Punkt 6 | keine Marke ohne Ergebnis, sondern eine FEHLER-Zeile
def test_abgekoppelt_schlechter_auftragsort_ohne_start_marke(tmp_path, monkeypatch):
    marken, aus = [], []
    monkeypatch.setitem(ws.__dict__, "_REPO", None)
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(tmp_path))         # ohne docs/worker
    monkeypatch.setattr(ws, "_echt_start", lambda *a, **kw: None)
    monkeypatch.setattr(ws, "start_marke_schreiben", lambda *a, **kw: marken.append(a))
    rc = ws._abgekoppelt_starten("aufraeumen", ausgabe=lambda z, **kw: aus.append(z))
    assert rc == ws.EXIT_FEHLSCHLAG and marken == []
    assert any(z.startswith("FEHLER · aufraeumen") and "KS_AUFTRAG_ORT" in z for z in aus), aus


# Naechster: test_lokale_git_lesungen_teilen_sammelfrist; dort gibt es nur einen Ort.
# Rueckverfolgung: Auftrag Nachbesserung Punkt 3 | zieht dieselben Orte nach wie _precheck_orte()
def test_chef_tor_zieht_beide_orte_nach(orte, monkeypatch):
    import chef_lage as cl
    import welle_merge
    auftrag, klon = orte

    def git(haupt, *args, check=True, frist=None):
        alt = Path(haupt).as_posix() == klon.as_posix()          # nur die Kopie haengt zurueck
        aus = {("rev-parse", "HEAD"): "alt" if alt else "neu", ("rev-parse", "origin/main"): "neu",
               ("rev-parse", "--git-path", "FETCH_HEAD"): "fehlt"}.get(args, "")
        if args[0] == "rev-list":
            aus = "2"
        if args[0] == "log":
            aus = "2000-01-01T00:00:00+00:00"
        return SimpleNamespace(stdout=aus, returncode=0)

    monkeypatch.setattr(cl, "_git", git)
    monkeypatch.setattr(cl.ablage, "chef_nachzug_lesen",
                        lambda: {"ok_utc": cl.jetzt().isoformat(), "art": "abgelehnt", "grund": "g"})
    punkte = cl.rueckstand_lesen()
    assert [(p["schluessel"], p["klasse"]) for p in punkte] == [("werkzeugort", "Hauptordner-Rückstand")]
    gezogen, enden = [], []

    def nachzug(repo_ort, haupt, *a, **kw):
        gezogen.append(Path(haupt).as_posix())
        return SimpleNamespace(status="LANDED", message="ok")

    monkeypatch.setattr(welle_merge, "_pr_nachzug_unter_g", nachzug)
    monkeypatch.setattr(cl.ablage, "chef_nachzug_ende", lambda *a, **kw: enden.append(a))
    assert cl.nachziehen_kern("lauf") == 0
    assert gezogen == [klon.as_posix(), auftrag.as_posix()] and enden[0][1] == "ok", enden


# Naechster: tests/test_langfuse_bewertung.py (Stichprobe); dort gibt es nur ein Repo.
# Rueckverfolgung: Auftrag Nachbesserung Punkt 4 | erst als nicht aufloesbar, wenn er in beiden Repos fehlt
def test_go_stichprobe_prueft_commit_in_beiden_repos(orte, monkeypatch):
    import langfuse_bewertung as lb
    auftrag, klon = orte
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrag))
    monkeypatch.setattr(lb, "__file__", str(klon / "scripts" / "langfuse_bewertung.py"))

    def git(args, *, input=None, ort=None):
        aus = ""
        if args[0] == "cat-file":
            sha = input.split("^")[0]
            aus = "%s commit" % sha if ort == klon.resolve() and sha == "beef" else input.strip() + " missing"
        if args[0] == "show":
            aus = "1\nkein Ticket"
        return SimpleNamespace(stdout=aus, stderr="", returncode=0)

    monkeypatch.setattr(lb, "_stichprobe_git", git)
    faelle = [{"expected": {"verdict": "GO"}, "metadata": {"stand": "sauber", "commit": sha},
               "input": {"papier": []}} for sha in ("beef", "dead")]
    gruende = {}
    lb.stichprobe_pool(faelle, gruende=gruende)
    assert gruende["Ticket nicht bestimmbar"] == 1 and gruende["Commit nicht aufloesbar"] == 1, gruende


# Rueckverfolgung: Plan E1 Geplante Tests | Klon-Erkennung nach Umzug an einen anderen Elternordner
def test_klon_erkennung_nach_umzug(tmp_path):
    def git(*args):     # 60 s: grosszuegig, ein Haenger endet rot (H6)
        subprocess.run(["git", *args], check=True, stdin=subprocess.DEVNULL, timeout=60)

    alt = tmp_path / "a" / "ks-bau" / "_haupt"
    alt.mkdir(parents=True)
    git("init", "-q", str(alt))
    git("-C", str(alt), "remote", "add", "origin", KLON_URL)
    assert wurzeln.ist_werkzeug_klon(alt)
    neu = tmp_path / "b" / "tiefer" / "ks-bau" / "_haupt"
    neu.parent.mkdir(parents=True)
    alt.rename(neu)
    assert wurzeln.ist_werkzeug_klon(neu)
    git("-C", str(neu), "remote", "set-url", "origin", "git@example.invalid:team/kalter-stern.git")
    assert not wurzeln.ist_werkzeug_klon(neu)


# Naechster: test_go_stichprobe_prueft_commit_in_beiden_repos; dort endet es bei der Ziehung, nicht beim Export.
# Rueckverfolgung: Auftrag Punkt 1 | das Repo, in dem der Commit gefunden wurde, mitgeben und dort benutzen
def test_go_nachpruefung_und_sichtung_exportieren_aus_dem_fund_repo(orte, monkeypatch):
    import go_nachpruefung as gn
    import go_sichtung_lauf as gs
    import langfuse_bewertung as lb
    auftrag, klon = orte
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrag))
    monkeypatch.setattr(lb, "__file__", str(klon / "scripts" / "langfuse_bewertung.py"))
    liegt = {"beef": klon.resolve(), "cafe": auftrag}

    def git(args, *, input=None, ort=None):
        sha = input.split("^")[0]
        aus = "%s commit" % sha if liegt[sha] == (ort or auftrag) else input.strip() + " missing"
        return SimpleNamespace(returncode=0, stdout=aus, stderr="")

    exporte = []

    def export(commit, ordner, repo=None):
        exporte.append((commit, Path(repo or ".")))
        raise ValueError("Ende der Probe")

    monkeypatch.setattr(lb, "_stichprobe_git", git)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", lambda lauf: auftrag.parent / "basis" / lauf)
    monkeypatch.setattr(gn.gc, "_blind_basis_entfernen", lambda basis: None)
    monkeypatch.setattr(gn, "modell_waehlen", lambda *a, **kw: {"cli": "c", "model": "m"})
    monkeypatch.setattr(gn, "melden", lambda text: None)
    monkeypatch.setattr(gs, "ausfall_ablegen", lambda *a: None)
    for sha in ("beef", "cafe"):
        fall = {"metadata": {"pruefung_id": "p", "pruef_platz": 1, "pruef_versuch": 1, "model": "m",
                             "stand": "sauber", "commit": sha},
                "expected": {"verdict": "GO", "begruendung": "b", "begruendung_gekuerzt": False},
                "input": {"prompt": "p", "papier": []}}
        register = SimpleNamespace(abbruch_laeuft=lambda: False, austragen=lambda slot: None)
        assert gn.fall_pruefen(fall, register) is False
        gs.gruppe_sichten(7, [("p", 1, "k", fall)], "m", {"ausfall": 0})
    je_sha = {sha: {repo for c, repo in exporte if c == sha} for sha in ("beef", "cafe")}
    assert je_sha == {"beef": {klon.resolve()}, "cafe": {auftrag}}, exporte


# Naechster: test_abgekoppelt_schlechter_auftragsort_ohne_start_marke; dort faellt der Auftrags-Ort, nicht die Herkunft.
# Rueckverfolgung: Auftrag Punkt 2 | In den geschuetzten Block ziehen und vor der Start-Marke pruefen
def test_herkunft_nicht_lesbar_endet_mit_ergebnis_statt_traceback(orte, tmp_path, monkeypatch):
    auftrag, klon = orte
    monkeypatch.setattr(wurzeln, "_origin_adresse", lambda pfad, *args: (1, ""))
    marken, zeilen, aus = [], [], []
    monkeypatch.setattr(ws, "start_marke_schreiben", lambda *a, **kw: marken.append(a))
    monkeypatch.setattr(ws, "_letzter_lauf", lambda routine: (None, 0))
    fake = Fake(auftrag, modell="nein")
    monkeypatch.setattr(fake, "bericht_ablegen", lambda *a, **kw: zeilen.append((a[1], kw.get("kennung"))))
    with ws._lauf_kontext("kennung-kind", True):       # abgekoppeltes Kind: die Marke steht schon
        rc = ws.starten("aufraeumen", aussen=fake, heute=HEUTE, ausgabe=aus.append)
    assert rc == ws.EXIT_FEHLSCHLAG and zeilen == [("fehler", "kennung-kind")] and marken == []
    text = "\n".join(aus)
    assert "FEHLER · aufraeumen" in text and "ERGEBNIS · aufraeumen" in text and "origin" in text, text
    monkeypatch.setattr(ws, "_echt_start", lambda *a, **kw: None)
    aus.clear()
    rc = ws._abgekoppelt_starten("aufraeumen", ausgabe=lambda z, **kw: aus.append(z))
    assert rc == ws.EXIT_FEHLSCHLAG and marken == [], aus
    assert any(z.startswith("ERGEBNIS · aufraeumen") for z in aus), aus


# Naechster: test_go_nachpruefung_und_sichtung_exportieren_aus_dem_fund_repo; dort antwortet git immer.
# Rueckverfolgung: Auftrag Audit-Funde Punkt 3 | Ein git-Aussetzer beim Bestimmen des Repos kostet hoechstens den einen Fall
def test_go_repo_aussetzer_kostet_nur_den_fall(orte, monkeypatch):
    import go_nachpruefung as gn
    import go_sichtung_lauf as gs
    import langfuse_bewertung as lb
    auftrag, klon = orte
    # Ohne KS_AUFTRAG_ORT: nur dann fragt das Bestimmen der Repos git nach der Herkunft (Fall aus dem Audit).
    monkeypatch.setattr(lb, "__file__", str(klon / "scripts" / "langfuse_bewertung.py"))
    herkunft, aussetzer, exporte, meldungen = [], [True], [], []

    def origin(pfad, *args):
        herkunft.append(pfad)
        return (1, "") if aussetzer and aussetzer.pop() else (0, KLON_URL)

    def export(commit, ordner, repo=None):
        exporte.append(commit)
        raise ValueError("Ende der Probe")

    monkeypatch.setattr(wurzeln, "_origin_adresse", origin)
    monkeypatch.setattr(lb, "_stichprobe_git", lambda args, *, input=None, ort=None:
                        SimpleNamespace(returncode=0, stdout="0a commit", stderr=""))
    monkeypatch.setattr(gn.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", lambda lauf: auftrag.parent / "basis" / lauf)
    monkeypatch.setattr(gn.gc, "_blind_basis_entfernen", lambda basis: None)
    monkeypatch.setattr(gn, "modell_waehlen", lambda *a, **kw: {"cli": "c", "model": "m"})
    monkeypatch.setattr(gn, "melden", meldungen.append)
    monkeypatch.setattr(gs, "ausfall_ablegen", lambda *a: None)

    def fall(nr, sha):
        return {"metadata": {"pruefung_id": "p%d" % nr, "pruef_platz": 1, "pruef_versuch": 1, "model": "m",
                             "stand": "sauber", "commit": sha},
                "expected": {"verdict": "GO", "begruendung": "b", "begruendung_gekuerzt": False},
                "input": {"prompt": "p", "papier": []}}

    repos = lb.RepoWahl()
    register = SimpleNamespace(abbruch_laeuft=lambda: False, austragen=lambda slot: None)
    assert gn.fall_pruefen(fall(1, "aaaa"), register, repos=repos) is False
    assert exporte == [] and any("p1" in z and "origin" in z for z in meldungen), meldungen
    assert gn.fall_pruefen(fall(2, "bbbb"), register, repos=repos) is False
    assert set(exporte) == {"bbbb"}
    fragen = len(herkunft)
    assert gn.fall_pruefen(fall(3, "cccc"), register, repos=repos) is False
    assert len(herkunft) == fragen      # beide Repos nur einmal je Lauf bestimmt

    aussetzer.append(True)
    exporte.clear()
    zaehler = {"ausfall": 0}
    gs.gruppe_sichten(7, [("p1", 1, "k", fall(1, "aaaa")), ("p2", 1, "k", fall(2, "bbbb"))], "m", zaehler)
    assert set(exporte) == {"bbbb"} and zaehler["ausfall"] == 2, (exporte, zaehler)


# Naechster: test_skript_aus_werkzeug_auftrag_aus_auftragsort; dort ist der Stand der Kopie nicht geprueft.
# Rueckverfolgung: Auftrag Audit-Funde Punkt 4 | vor skriptstand auch im Werkzeug-Ort abrufen
def test_skriptstand_der_kopie_wird_vorher_abgerufen(orte, monkeypatch):
    auftrag, klon = orte
    rufe = []

    class Kopie:
        def __init__(self, root):
            self.root = Path(root)

        def git(self, *args):
            rufe.append((self.root, args[0]))
            if args == ("rev-parse", "origin/main"):
                return ("d" if (self.root, "fetch") in rufe else "c") * 40
            return "c" * 40

    monkeypatch.setattr(ws, "Aussen", Kopie)
    monkeypatch.setattr(ws, "start_marke_schreiben", lambda *a, **kw: "k")
    monkeypatch.setattr(ws, "_letzter_lauf", lambda routine: (None, 0))
    fake = Fake(auftrag, modell="nein")
    monkeypatch.setattr(fake, "bericht_ablegen", lambda *a, **kw: "1")
    aus = []
    ws.starten("aufraeumen", aussen=fake, heute=HEUTE, ausgabe=aus.append)
    assert [befehl for ort, befehl in rufe if ort.resolve() == klon.resolve()][:1] == ["fetch"], rufe
    assert "(origin/main %s" % ("d" * 7) in "\n".join(aus), "\n".join(aus)


# Naechster: tests/test_programm_liste.py (ein Repo fuer beides); dort liegen Zuordnung und Inventar am selben Ort.
# Rueckverfolgung: Plan, Abschnitt a, Tabelle Zwei Orte | `docs/worker/*`, `git fetch`, `origin/main` des Auftrags
def test_neuerungen_liest_quellen_am_auftragsort(orte, monkeypatch, capsys):
    auftrag, klon = orte
    (auftrag / "requirements-a.txt").write_text("nur-auftrag==1\nbeide==1\n", encoding="utf-8")
    (klon / "requirements-k.txt").write_text("nur-werkzeug==1\nbeide==1\n", encoding="utf-8")
    zuordnung = auftrag / "docs/worker/programm_quellen.json"
    zuordnung.write_text('{"nur-werkzeug": {"art": "github", "adresse": "a/b", "grund": "Probe"}}',
                         encoding="utf-8")

    def nicht_da(*a, **kw):
        raise OSError("nicht da")

    monkeypatch.setattr(pl, "Befehle", lambda root: SimpleNamespace(root=root, lauf=nicht_da))
    monkeypatch.setattr(pl, "Register", lambda: SimpleNamespace(pypi=nicht_da, npm=nicht_da, endoflife=nicht_da))
    gesehen = []
    monkeypatch.setattr(wn, "Quellen", lambda *a, **kw: None)
    monkeypatch.setattr(wn, "verarbeite", lambda q, stand, root, inventar: gesehen.append(inventar) or {})
    assert wn.main([], root=klon) == 0
    programme = [p for p in gesehen[0]["programme"] if p["art"] == "bibliothek"]
    assert [p["name"] for p in programme] == ["beide", "nur-auftrag", "nur-werkzeug"]
    assert programme[2]["quelle"] == {"art": "github", "adresse": "a/b"}
    zuordnung.unlink()                       # Wegwerf-Datei dieses Tests
    capsys.readouterr()
    assert wn.main([], root=klon) == 1 and len(gesehen) == 1
    assert "programm_quellen.json" in capsys.readouterr().err


# Naechster: test_werkzeug_ort_aus_ticket_ordner_bricht_ab (nur Wecker-Text); dort laeuft keine gekapselte Routine.
# Rueckverfolgung: Auftrag Punkt 3 | Gekapselte Routinen duerfen nicht aus einem Ticket-Ordner laufen
def test_gekapselte_routine_laeuft_nicht_aus_ticket_ordner(orte, tmp_path, monkeypatch):
    auftrag, _ = orte
    ticket = repo(tmp_path / "Bau_System.worktrees" / "7")
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrag))
    monkeypatch.setattr(ws, "_HERE", ticket / "scripts")
    kinder, abgelegt = [], []
    gekapselt = SimpleNamespace(durchreichen=kinder.append,
                                bericht_ablegen=lambda *a, **kw: abgelegt.append(a[2]))
    assert ws.langfuse_preise(gekapselt) == ws.EXIT_FEHLSCHLAG
    assert kinder == [] and "Werkzeug-Ort" in abgelegt[0]


# Naechster: test_neuerungen_liest_quellen_am_auftragsort; dort nur `requirements`, keine Sperrdatei und kein MCP-Paket.
# Rueckverfolgung: Auftrag Audit-Funde Punkt 1 | bei doppeltem Pin gilt der Werkzeug-Ort
def test_doppelter_pin_werkzeug_ort_gewinnt(orte, tmp_path, monkeypatch):
    auftrag, klon = orte
    for ort, version in ((auftrag, "1.0.0"), (klon, "2.0.0")):
        (ort / "package-lock.json").write_text(
            '{"packages": {"node_modules/beide": {"version": "%s"}}}' % version, encoding="utf-8")
        (ort / ".mcp.json").write_text(
            '{"mcpServers": {"m": {"command": "npx", "args": ["paket-%s"]}}}' % ort.name, encoding="utf-8")
    monkeypatch.setattr(pl.Path, "home", classmethod(lambda cls: tmp_path / "heim"))   # kein echter Paket-Cache

    def nicht_da(*a, **kw):
        raise OSError("nicht da")

    assert pl._npm_installation(pl._orte(klon, [auftrag]), "beide") == ("2.0.0", "Sperrdatei")
    inv = pl.inventar(klon, SimpleNamespace(root=klon, lauf=nicht_da), [auftrag])
    assert [p["paket"] for p in inv["programme"] if p["art"] == "mcp-server"] == ["paket-_haupt"]


# Naechster: test_neuerungen_liest_quellen_am_auftragsort; dort ersetzt eine Naht `verarbeite`, kein Beleg-Bestand.
# Rueckverfolgung: Auftrag Audit-Funde Punkt 2 | der Beleg-Bestand umfasst beide Orte, wie das Inventar
def test_beleg_bestand_umfasst_beide_orte(orte, monkeypatch):
    auftrag, klon = orte
    for ort in (auftrag, klon):
        (ort / "scripts/gleich.py").write_text("ort = '%s'\n" % ort.name, encoding="utf-8")
        (ort / ".claude/skills").mkdir(parents=True)
    (auftrag / ".claude/skills/s.md").write_text("nutzt probeplugin\n", encoding="utf-8")
    bestand = wn._bestand_e4(klon)
    assert bestand.zeile("scripts/gleich.py", 1) == "ort = '_haupt'"
    assert bestand.zeile("auftrag:scripts/gleich.py", 1) == "ort = 'auftrag'"
    assert {"scripts/gleich.py", "auftrag:scripts/gleich.py"} <= set(bestand.python)
    basis = wn._basis({"name": "probeplugin", "art": "plugin"}, bestand)     # Pfad-Regeln greifen auch dort
    assert [z[0] for z in basis.zeilen] == ["auftrag:.claude/skills/s.md"]
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(klon))                          # ein Ort: nur einmal, ohne Vorsatz
    pfade = [z[0] for z in wn._bestand_e4(klon)]
    assert pfade.count("scripts/gleich.py") == 1 and not [p for p in pfade if p.startswith("auftrag:")]


# Naechster: test_vorpruefung_bricht_beim_ersten_ort_ab; dort faellt der Nachzug, die Zeit reicht.
# Rueckverfolgung: Auftrag Audit a062369 Punkt 1 | vor jedem weiteren Ort das Restbudget pruefen
def test_vorpruefung_ohne_restbudget_laesst_zweiten_ort(orte):
    auftrag, klon = orte
    rufe, nachgezogen, zeilen, uhr = [], [], [], [0.0]

    def kind(wurzel, rest):
        nachgezogen.append(Path(wurzel).as_posix())
        uhr[0] = 40.0
        return 0, "ok"

    assert wau.precheck(git=git_naht(None, rufe, nachgezogen), kind=kind, ausgabe=zeilen.append,
                        uhr=lambda: uhr[0]) == wau.EXIT_ABWEICHUNG
    assert {ort for ort, _ in rufe} == {klon.as_posix()}
    assert auftrag.as_posix() in zeilen[-1] and "Restbudget 5 s" in zeilen[-1], zeilen


# Naechster: tests/test_worker_automationen.py::test_precheck_b17_neuvergleich_zeitgrenze; dort haengt erst der Neuvergleich.
# Rueckverfolgung: Auftrag Audit a062369 Punkt 1 | Jeder `git fetch` der Vorpruefung bekommt eine Zeitgrenze
def test_vorpruefung_fetch_zeitgrenze_aus_restbudget(monkeypatch):
    grenzen, zeilen = [], []

    def haengt(argv, **kwargs):
        grenzen.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))

    monkeypatch.setattr(wau.subprocess, "run", haengt)
    assert wau.precheck("X", ausgabe=zeilen.append, uhr=lambda: 0.0) == wau.EXIT_ABWEICHUNG
    assert grenzen == [wau.PRECHECK_BUDGET_S]
    assert any("git fetch am Ort X" in z and "Restbudget 45 s" in z for z in zeilen), zeilen


# Naechster: test_vorpruefung_fetch_zeitgrenze_aus_restbudget; dort gibt es keinen Enkel-Prozess, der die Ausgabe haelt.
# Rueckverfolgung: Auftrag Audit a062369 Punkt 1 | laeuft sie ab, ebenfalls Grundzeile und Exit
def test_git_zeitgrenze_greift_trotz_helferprozess(monkeypatch):
    echt = subprocess.run
    code = ("import subprocess,sys,time; "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(8)']); time.sleep(8)")
    monkeypatch.setattr(wau.subprocess, "run", lambda argv, **kw: echt([sys.executable, "-c", code], **kw))
    beginn = time.monotonic()
    with pytest.raises(WorkerFehler, match="Zeitgrenze 1 s"):
        wau._git("X", "fetch", "origin", timeout=1)
    assert time.monotonic() - beginn < 6     # mit Rohren erst nach den 8 s des Enkels


# Naechster: test_doppelter_pin_werkzeug_ort_gewinnt; dort ist an beiden Orten ein npx-Paket, `dienst` bleibt gleich.
# Rueckverfolgung: Auftrag Audit a062369 Punkt 3 | `paket`, `paket_art` und `dienst` gemeinsam vom Werkzeug-Ort
@pytest.mark.parametrize("werkzeug, auftragsort, soll", [
    ({"command": "npx", "args": ["foo-mcp"]}, {"url": "https://example.invalid/mcp"}, ("foo-mcp", "npm", False)),
    ({"url": "https://example.invalid/mcp"}, {"command": "npx", "args": ["foo-mcp"]}, (None, "pypi", True)),
])
def test_mcp_eintrag_kommt_geschlossen_vom_werkzeug_ort(orte, werkzeug, auftragsort, soll):
    auftrag, klon = orte
    for ort, config in ((auftrag, auftragsort), (klon, werkzeug)):
        (ort / ".mcp.json").write_text(json.dumps({"mcpServers": {"foo": config}}), encoding="utf-8")

    def nicht_da(*a, **kw):
        raise OSError("nicht da")

    inv = pl.inventar(klon, SimpleNamespace(root=klon, lauf=nicht_da), [auftrag])
    assert [(p["paket"], p["paket_art"], p["dienst"]) for p in inv["programme"] if p["art"] == "mcp-server"] == [soll]


# Naechster: tests/test_worker_ablage.py::test_w13_fall_fix_unbekannter_commit_ist_laut; dort ein 404 ohne Begruendung.
# Rueckverfolgung: Code-Durchsicht dc25dab88ca6 | Laeufe und Koepfe kommen nur aus dem Ticket-Repo
def test_fall_fix_lehnt_commit_ausserhalb_des_ticket_repos_ab(monkeypatch):
    import ticket_sitzung as ts
    import worker_ablage as wa
    rufe = []

    def gh(*args):     # im Repo des Skripts gaebe es den Commit; gefragt werden darf es nicht
        rufe.append(args[1])
        if ts.TICKET_REPO in args[1]:
            raise SystemExit("gh: No commit found for SHA: abc (HTTP 422)")
        return json.dumps({"sha": "f" * 40, "commit": {"committer": {"date": "2026-12-01T10:00:00Z"}}})

    monkeypatch.setattr(ts, "_gh", gh)
    with pytest.raises(WorkerFehler, match="nicht im Ticket-Repo.*nur dort gemessen.*nicht eingetragen"):
        wa.fall_fix("t::a", "abc")
    assert rufe == ["repos/%s/commits/abc" % ts.TICKET_REPO]
    assert wa.gedaechtnis_export()["fixes"] == []


# Naechster: test_herkunft_nicht_lesbar_endet_mit_ergebnis_statt_traceback; dort laeuft der Starter, nicht main().
# Rueckverfolgung: Code-Durchsicht 24a48ca52823, Fund 1 | catch both errors in `programm_liste.main`
@pytest.mark.parametrize("skript, fehler", [("langfuse_bewertung", WorkerFehler), ("programm_liste", WorkerFehler),
                                            ("programm_liste", FileNotFoundError)])
def test_main_meldet_ortsfehler_als_eine_zeile(monkeypatch, capsys, skript, fehler):
    import langfuse_bewertung as lb

    def werfen(*a, **kw):
        raise fehler("Ort fehlt")

    modul, name, argv = ((lb, "stichprobe", ["stichprobe", "--datei", "x"]) if skript == "langfuse_bewertung"
                         else (pl, "sammeln", []))
    monkeypatch.setattr(modul, name, werfen)
    assert modul.main(argv) == 1
    assert capsys.readouterr().err == "[%s] Fehler: Ort fehlt\n" % skript


# Naechster: test_auftragsort_fehlt_oder_leer_bricht_ab; dort setzt der Test die Variable selbst und will sie.
# Rueckverfolgung: Code-Durchsicht 21523ae91548, Fund 5 | add `KS_AUFTRAG_ORT` to `_ORTS_VARIABLEN`
@pytest.mark.parametrize("hilfe", ["eigener_baum", "ohne_orte"])
def test_ort_hilfen_nehmen_auftragsort_weg(tmp_path, monkeypatch, hilfe):
    import os

    import _ort_hilfe
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(repo(tmp_path / "echt")))
    getattr(_ort_hilfe, hilfe)(monkeypatch)
    assert "KS_AUFTRAG_ORT" not in os.environ


# Naechster: test_go_repo_aussetzer_kostet_nur_den_fall; dort faellt die Herkunfts-Frage, git selbst antwortet immer.
# Rueckverfolgung: Code-Durchsicht ee59e0a3860c, RepoWahl | nur ein nachweislich fehlender Commit fuehrt weiter
def test_repo_wahl_meldet_git_fehler_statt_weiterzugehen(orte, monkeypatch):
    import go_nachpruefung as gn
    import langfuse_bewertung as lb
    auftrag, klon = orte
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrag))
    monkeypatch.setattr(lb, "__file__", str(klon / "scripts" / "langfuse_bewertung.py"))

    def git(ort, *args):     # 60 s: grosszuegig, ein Haenger endet rot (H6)
        return subprocess.run(["git", "-C", str(ort), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *args], check=True, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60).stdout.strip()

    for ort in (auftrag, klon):
        (ort / ".git").rmdir()
    git(klon, "init", "-q")
    git(klon, "commit", "-q", "--allow-empty", "-m", "stand")
    sha = git(klon, "rev-parse", "HEAD")
    (auftrag / ".git").write_text("kaputt", encoding="utf-8")     # defektes Repo am ersten Ort
    repos = lb.RepoWahl()
    with pytest.raises(lb.spuren_backend.SpurenBackendFehler) as fehler:
        repos(sha)
    assert str(auftrag) in str(fehler.value) and "gitfile" in str(fehler.value), fehler.value
    meldungen = []
    monkeypatch.setattr(gn, "melden", meldungen.append)
    fall = {"metadata": {"pruefung_id": "p1", "pruef_platz": 1, "pruef_versuch": 1, "model": "m",
                         "stand": "sauber", "commit": sha},
            "expected": {"verdict": "GO", "begruendung": "b", "begruendung_gekuerzt": False},
            "input": {"prompt": "p", "papier": []}}
    assert gn.fall_pruefen(fall, SimpleNamespace(), repos=repos) is False
    assert any("Repo des Stands nicht bestimmbar" in z and "gitfile" in z for z in meldungen), meldungen
    (auftrag / ".git").unlink()
    git(auftrag, "init", "-q")
    assert repos(sha) == klon.resolve() and repos("0" * 40) is None
