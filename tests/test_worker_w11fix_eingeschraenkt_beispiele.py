# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W11-Fix (#2587): ausfuehrbare Beispiele zur Abnahme, vor dem Bau geschrieben.

Je Beispiel des Plans (Bauplan
`BAUPLAN_SYS-WORKER-01_W11-Fix_Tafel-eingeschraenkt.md`, Abschnitt "Beispiele zur Abnahme") ein
`test_beispiel_<nr>_...`. Die Tests treiben den echten Starter (`worker_start.starten`) und die echte
Tafel (`worker_tafel.lage`/`main`) gegen eine echte Wegwerf-Ablage (conftest isoliert sie je Test);
nur die Aussenwelt (gh, Modell, Netz, Werkzeuge) ist eingespritzt. Geprueft wird die Tafelzeile
`<routine> · EINGESCHRÄNKT · <quelle>: <grund> (<auswirkung>)` und die Statuszeile.

Am Stand vor dem Bau sind sie ROT, weil die Funktion fehlt: die Tafel kennt `EINGESCHRÄNKT` nicht,
die Ablage keine Spalte `eingeschraenkt`, die Skripte kein Feld. Es gibt keinen Import eines neuen Namens;
ein Fehlschlag kommt immer per Assert (oder per `pytest.fail` bei unbekannter Befehlszeilen-Option).
"""
import datetime
import itertools
import json
import sqlite3
import sys
import urllib.error
from datetime import datetime as _dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import ablage_zustand  # noqa: E402
import worker_ablage as wa  # noqa: E402
import worker_start as ws  # noqa: E402
import worker_tafel as wt  # noqa: E402
from _worker_ablage import AblageAussen  # noqa: E402

import test_worker_deadcode as tdc  # noqa: E402
import test_worker_neuerungen_beispiele as tn  # noqa: E402
import test_worker_pakete as tpk  # noqa: E402
import test_worker_pr_tag as tpt  # noqa: E402
import test_worker_newsfeed_stufen as tns  # noqa: E402
from test_worker_newsfeed_stufen import fake  # noqa: E402,F401  (Fixture: Newsfeed-Attrappe)
from test_worker_pr_tag import gh  # noqa: E402,F401  (Fixture: gefaelschtes gh)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Treibt ueber test_worker_pr_tag.py das echte Skript als Kindprozess (gefaelschtes gh) und ueber test_worker_newsfeed_stufen.py die volle newsfeed-Aufrufkette; lokal rund 4 s fuer alle 14 Beispiele.",
    zustaendig="Ticket #2587 (W11-Fix)",
)

HEUTE = datetime.date(2026, 11, 19)
JETZT = _dt(2026, 11, 19, 12, tzinfo=ZoneInfo("Europe/Berlin"))
EINGESCHRAENKT = "EINGESCHRÄNKT"


# --------------------------------------------------------------------------- #
# Tafel
# --------------------------------------------------------------------------- #
def zeitplan(*routinen):
    """Zeitplan mit `seit` in der Zukunft: nichts gilt als ausgeblieben, nur der Lauf zaehlt."""
    return {"chats": {"system": {"ticket": None}, "newsfeed": {"ticket": None}},
            "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
            "routinen": [{"routine": n, "gruppe": g, "cron": "0 5 * * *", "befehl": "x",
                          "lang": False, "seit": "2099-01-01", "aktiv": True} for n, g in routinen]}


def tafel(routine, gruppe="system"):
    return wt.lage(zeitplan((routine, gruppe)), jetzt=JETZT)


def zeilen_mit(text, marke):
    return [z for z in text.splitlines() if marke in z]


def tafel_main(argv):
    """`worker_tafel.main`; eine unbekannte Option (argparse) ist ein Fehlschlag mit Meldung, kein Absturz."""
    try:
        return wt.main(argv)
    except SystemExit as exc:
        pytest.fail("worker_tafel.main lehnt die Option ab (noch nicht gebaut): %r -> Exit %r" % (argv, exc.code))


# --------------------------------------------------------------------------- #
# Starter fuer beliebige Skript-Ergebnisse (modell: nein, kein Adapter)
# --------------------------------------------------------------------------- #
AUFTRAG_R = "---\nroutine: {r}\nskript: scripts/worker_{f}.py\nmodell: nein\nworker_ticket: 1963\n---\nProsa.\n"


class FakeR(AblageAussen):
    """Aussen-Huelle: das feste Skript liefert das eingespritzte Ergebnis, sonst nichts."""

    def __init__(self, root, routine, datei, skript):
        super().__init__(root)
        self.routine, self.datei, self.skript = routine, datei, skript

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            return AUFTRAG_R.format(r=self.routine, f=self.datei)
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)

    def berichte(self, routine):
        return self.vorberichte(routine, [])

    def festes_skript(self, skript_pfad, nur_pruefen, stand=None, **_):
        return json.loads(json.dumps(self.skript))


def haupt(tmp_path, routine, datei):
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / ("worker_%s.py" % datei)).write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / ("%s.md" % routine)).write_text(
        AUFTRAG_R.format(r=routine, f=datei), encoding="utf-8")
    return main


def starte(tmp_path, routine, datei, skript):
    """Ein echter Starter-Lauf; Rueckgabe (Exit, Chat-Ausgabe)."""
    ort = tmp_path / "Bau_System"
    if not ort.exists():
        haupt(tmp_path, routine, datei)
    f = FakeR(ort, routine, datei, skript)
    ausgabe = []
    rc = ws.starten(routine, False, root=ort, main_root=ort, aussen=f, heute=HEUTE, ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


def starte_n(tmp_path, skript):
    """neuerungen mit der Huelle der W10-Beispiele (Modell-Attrappe)."""
    ort = tn.ort.__wrapped__(tmp_path)
    f = tn.FakeN(ort, skript=skript)
    return tn.lauf(ort, f)


# --------------------------------------------------------------------------- #
# Newsfeed: die echte Aufrufkette der W7-Beispiele, das feste Skript wird nachgebessert
# --------------------------------------------------------------------------- #
_FRISCH = itertools.count(1)


def frisch():
    """Ein gueltiger Webfund im Fenster JEDES Laufs: Datum = Lauf-Tag der Attrappe (2026-11-15), eigene URL je
    Aufruf. Die Attrappe der W7-Tests liefert sonst immer denselben Fund vom 2026-11-14; nach dem ersten
    Lauf liegt der Fensterbeginn auf dem Berichtsstand 2026-11-15 und der Fund faellt als 'Datum ausserhalb
    Fenster' heraus. Das waere eine Einschraenkung aus der Vorbedingung, nicht aus dem Beispiel."""
    n = next(_FRISCH)
    return tns.fund(id="web-%d" % n, url="https://example.org/web-%d" % n, datum=tns.NOW.date().isoformat())


def newsfeed(fake, aenderung=None, funde=None):
    """Ein echter newsfeed-Lauf (Themen-KI, Suche, Schreiber als Attrappe); `aenderung(b)` aendert das
    Skript-JSON, wie es der Starter vom festen Skript bekommt. Ohne `funde` bekommt jeder Lauf einen
    frischen, gueltigen Webfund."""
    fake.funde = list(funde) if funde is not None else [frisch()]
    original = type(fake).festes_skript.__get__(fake)

    def neu(pfad, nur_pruefen, **kw):
        b = original(pfad, nur_pruefen, **kw)
        if aenderung is not None:
            aenderung(b)
        return b
    fake.festes_skript = neu
    return tns.lauf(fake)


# =========================================================================== #
# Beispiele
# =========================================================================== #
def test_beispiel_1_deckel_in_neuerungen_ist_eingeschraenkt(tmp_path):
    skript = tn.skript_n([], {"codex": "0.9.1"},
                         ueber_deckel=[{"werkzeug": "codex", "version": "0.9.1", "anzahl": 12}])
    rc, _ = starte_n(tmp_path, skript)
    assert rc == 0
    text = tafel("neuerungen", "newsfeed")
    assert text.startswith("HANDLUNGSBEDARF"), text
    assert ("neuerungen · %s · codex 0.9.1: Treffer über dem Deckel (12 Treffer nicht beurteilt)"
            % EINGESCHRAENKT) in text
    assert "· eingeschränkt · Exit 0" in text
    assert "neuerungen · letzter Lauf" in text and "· bericht ·" not in text
    assert "Kein Handlungsbedarf" not in text


def test_beispiel_2_eigenes_feld_und_ungueltiges_feld(tmp_path):
    gueltig = tn.skript_n([], {"codex": "0.9.1"}, eingeschraenkt=[
        {"quelle": "GitHub", "grund": "Grenze erreicht",
         "auswirkung": "Release-Notes von 3 Werkzeugen nicht gelesen"}])
    rc, _ = starte_n(tmp_path, gueltig)
    assert rc == 0
    assert ("neuerungen · %s · GitHub: Grenze erreicht (Release-Notes von 3 Werkzeugen nicht gelesen)"
            % EINGESCHRAENKT) in tafel("neuerungen", "newsfeed")
    for kaputt in ({"quelle": "GitHub", "auswirkung": "x"}, "keine Liste"):
        ungueltig = tn.skript_n([], {"codex": "0.9.1"},
                                eingeschraenkt=[kaputt] if isinstance(kaputt, dict) else kaputt)
        ort = tmp_path / "Bau_System"
        f = tn.FakeN(ort, skript=ungueltig)
        rc, _ = tn.lauf(ort, f)
        assert rc != 0
        text = tafel("neuerungen", "newsfeed")
        assert "neuerungen · FEHLER" in text and EINGESCHRAENKT not in text
        assert all(l["eingeschraenkt"] in ("[]", "") for l in wa.lage_lesen()["laeufe"]
                   if l["art"] == "fehler")


def test_beispiel_3_newsfeed_ohne_websuche(fake):
    schlecht = tns.themen()
    schlecht["suchliste"][0]["suchbegriff"] = "token"
    fake.responses = [schlecht, schlecht]
    rc, _ = newsfeed(fake)
    assert rc == 0
    assert fake.steps == [0, 1, 1, 3]            # Aufrufkette wie vorgesehen: Themen-KI zweimal, keine Websuche
    text = tafel("newsfeed", "newsfeed")
    suchliste = zeilen_mit(text, "newsfeed · %s · Suchliste: " % EINGESCHRAENKT)
    assert suchliste and suchliste[0].endswith("(Themen-KI verworfen; nur feste Quellen und Repo-Auszug)")
    assert ("newsfeed · %s · Websuche nicht gelaufen: Keine gueltige Suchliste aus Schritt 1 "
            "(Nur feste Quellen und Repo-Auszug)" % EINGESCHRAENKT) in text


def test_beispiel_4_warnung_allein_bleibt_gruen_pip_audit_skip_nicht(tmp_path):
    # Teil 1: nur ein Pin-Vergleichs-Hinweis (Pin neuer als PyPI) -> bericht, keine Zeile.
    texte = {tpk.CI: "alt==5.0\n", tpk.STACK: "", tpk.LOCK: "", tpk.ADAPTER: ""}
    f1 = tpk.Fake(texte=texte, audits={n: tpk.audit() for n in tpk.wp.LISTEN},
                  pypi={"alt": tpk.pypi_antwort("4.9")}, npm=False)
    daten = tpk.daten_von(f1)
    assert any(w.get("paket") == "alt" for w in daten["warnungen"])
    rc, _ = starte(tmp_path, "pakete", "pakete", daten)
    assert rc == 0
    text = tafel("pakete")
    assert EINGESCHRAENKT not in text and "· bericht · Exit 0" in text
    assert text.startswith("Kein Handlungsbedarf, nichts ausgeblieben.")
    # Teil 2: stattdessen ein pip-audit-Skip "nicht bei PyPI" -> eingeschraenkt.
    texte = {tpk.CI: "privat==1.0\n", tpk.STACK: "", tpk.LOCK: "", tpk.ADAPTER: ""}
    audits = {n: tpk.audit() for n in tpk.wp.LISTEN}
    audits[tpk.CI] = tpk.audit({"name": "privat", "skip_reason": tpk.wp.SKIP_NICHT_BEI_PYPI})
    f2 = tpk.Fake(texte=texte, audits=audits, pypi={"privat": tpk.pypi_antwort("1.0")}, npm=False)
    rc, _ = starte(tmp_path, "pakete", "pakete", tpk.daten_von(f2))
    assert rc == 0
    assert ("pakete · %s · PyPI: privat nicht bei PyPI (Updates und Sicherheitsabgleich dieses Pakets "
            "nicht geprüft)" % EINGESCHRAENKT) in tafel("pakete")


ALT_DDL = ("""CREATE TABLE laeufe(
                id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
                gestartet TEXT, beendet TEXT,
                art TEXT CHECK(art IN ('bericht','fehler')), exit_code INTEGER,
                modell TEXT, handlung INTEGER, body TEXT)""",
           """CREATE TABLE faelle(
                routine TEXT, schluessel TEXT, text TEXT, erstmals_lauf_id INTEGER,
                zuletzt_lauf_id INTEGER, offen INTEGER,
                PRIMARY KEY(routine, schluessel))""")


def test_beispiel_5_alte_ablage_ueberlebt_und_heilt(tmp_path):
    ziel = Path(ablage_zustand.pfad("worker.sqlite"))
    ziel.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(ziel)
    for ddl in ALT_DDL:
        db.execute(ddl)
    for i, routine in enumerate(("aufraeumen", "pr-tag")):
        db.execute("INSERT INTO laeufe VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (i + 1, routine, "2026-11-18", "2026-11-18T04:00:00+00:00", "2026-11-18T04:00:01+00:00",
                    "bericht", 0, "ohne", 0, "alter Bericht"))
    db.execute("PRAGMA user_version=1")
    db.commit()
    db.close()
    # 1. Die Tafel liest Version 1 (kein Absturz, keine Einschraenkung) und schreibt nichts.
    text = wt.lage(zeitplan(("aufraeumen", "system"), ("pr-tag", "system")), jetzt=JETZT)
    assert EINGESCHRAENKT not in text and "aufraeumen · letzter Lauf" in text
    assert sqlite3.connect(ziel).execute("PRAGMA user_version").fetchone()[0] == 1
    # 2. Ein eingeschraenkter Lauf schreibt (Migration), alte Laeufe bleiben, die Zeile erscheint.
    skript = tn.skript_n([], {"codex": "0.9.1"},
                         ueber_deckel=[{"werkzeug": "codex", "version": "0.9.1", "anzahl": 12}])
    ort = tn.ort.__wrapped__(tmp_path)
    rc, _ = tn.lauf(ort, tn.FakeN(ort, skript=skript))
    assert rc == 0
    db = sqlite3.connect(ziel)
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert db.execute("SELECT count(*) FROM laeufe WHERE body='alter Bericht'").fetchone()[0] == 2
    db.close()
    assert EINGESCHRAENKT in tafel("neuerungen", "newsfeed")
    # 3. Der naechste vollstaendige Lauf macht die Zeile weg.
    rc, _ = tn.lauf(ort, tn.FakeN(ort, skript=tn.skript_n([], {"codex": "0.9.2"})))
    assert rc == 0
    text = tafel("neuerungen", "newsfeed")
    assert EINGESCHRAENKT not in text and "· bericht · Exit 0" in text


def test_beispiel_6_tote_newsfeed_quelle_aus_fehler(fake):
    eintrag = {"quelle": "reddit", "grund": "HTTP 404", "auswirkung": "Keine Kandidaten aus diesem Abruf"}
    rc, _ = newsfeed(fake, lambda b: b.__setitem__("fehler", [eintrag]))
    assert rc == 0
    assert ("newsfeed · %s · reddit: HTTP 404 (Keine Kandidaten aus diesem Abruf)" % EINGESCHRAENKT
            ) in tafel("newsfeed", "newsfeed")


def test_beispiel_7_nebensachen_bleiben_gruen_unbekanntes_nicht(fake):
    nebensachen = [
        {"quelle": "quelle-x", "grund": "doppelt", "auswirkung": "2 Kandidaten verworfen"},
        {"quelle": "Such-KI", "grund": "bekannt/doppelt", "auswirkung": "2 Kandidaten verworfen"},
        {"quelle": "Such-KI", "grund": "ungueltig", "auswirkung": "1 Kandidaten verworfen"},
        {"quelle": "Gedaechtnis", "grund": "x", "auswirkung": "Ein Berichtsmerkmal nicht gelesen"},
        {"quelle": "https://example.org/bild.png", "grund": "HTTP 404",
         "auswirkung": "Artikelbild nicht gelesen; Kandidat bleibt mit bild=null"},
        {"quelle": "Suchliste", "grund": "Suchliste wenig neu",
         "auswirkung": "Nach einem Neuaufruf weiter mit gepruefter Liste"},
    ]
    assert newsfeed(fake, lambda b: b.__setitem__("fehler", list(nebensachen)))[0] == 0
    text = tafel("newsfeed", "newsfeed")
    assert EINGESCHRAENKT not in text, text
    assert "· bericht · Exit 0" in text
    # Zusaetzlich ein unbekannter Eintrag und der Deckel der Websuche: genau diese sind eingeschraenkt.
    assert newsfeed(fake, lambda b: b.__setitem__("fehler", nebensachen + [
        {"quelle": "neue-quelle", "grund": "kaputt", "auswirkung": "Quelle nicht gelesen"},
        {"quelle": "Such-KI", "grund": "ueber 25", "auswirkung": "4 Kandidaten verworfen"}]))[0] == 0
    text = tafel("newsfeed", "newsfeed")
    zeilen = zeilen_mit(text, EINGESCHRAENKT)
    assert len(zeilen) == 2, zeilen
    assert any("neue-quelle: kaputt (Quelle nicht gelesen)" in z for z in zeilen)
    assert any("Such-KI: ueber 25 (4 Kandidaten verworfen)" in z for z in zeilen)


def test_beispiel_8_schreiber_budget_laesst_kandidaten_aus(fake):
    def gross(b):
        for i in range(3):
            b["kandidaten"].append({"id": "gross%d" % i, "titel": "Gross %d" % i, "url": "https://example.org/g%d" % i,
                                    "datum": "2026-11-1%d" % (i + 1), "quelle": "Fester Feed", "bild": None,
                                    "auszug": "x" * 50000})
    rc, _ = newsfeed(fake, gross)
    assert rc == 0
    assert fake.writer_data["kandidaten_nicht_gelesen"] >= 1                          # Vorbedingung: Budget griff
    assert any(e["quelle"] == "Schreiber-Prompt" for e in fake.daten["fehler"])
    text = tafel("newsfeed", "newsfeed")
    zeilen = zeilen_mit(text, "newsfeed · %s · Schreiber-Prompt: Budget 120000 Zeichen (" % EINGESCHRAENKT)
    assert len(zeilen) == 1 and zeilen[0].endswith("Kandidaten nicht gelesen)"), text


def test_beispiel_9_deadcode_radon_auswertungsfehler(tmp_path):
    b = tdc.lauf(tdc.Welt(radon=tdc.fix("radon.txt") + tdc.fix("radon_syntaxfehler.txt")))
    rc, _ = starte(tmp_path, "deadcode", "deadcode", b)
    assert rc == 0
    assert ("deadcode · %s · radon: 1 Datei nicht ausgewertet (invalid syntax (<unknown>, line 1))" % EINGESCHRAENKT
            ) in tafel("deadcode")
    # Nur eine stderr-Zeile oder der Stand-Abgleich: keine Zeile.
    ruhig = tdc.lauf(tdc.Welt(origin="d" * 40, err_radon="ein Hinweis auf stderr"))
    rc, _ = starte(tmp_path, "deadcode", "deadcode", ruhig)
    assert rc == 0
    text = tafel("deadcode")
    assert EINGESCHRAENKT not in text and "· bericht · Exit 0" in text


def test_beispiel_10_pakete_pypi_404(tmp_path):
    fehler = urllib.error.HTTPError("https://pypi.org/pypi/privat/json", 404, "Not Found", {}, None)
    texte = {tpk.CI: "privat==1.0\nanyio==4.14.1\n", tpk.STACK: "", tpk.LOCK: "", tpk.ADAPTER: ""}
    f = tpk.Fake(texte=texte, audits={n: tpk.audit() for n in tpk.wp.LISTEN}, pypi={"privat": fehler}, npm=False)
    rc, _ = starte(tmp_path, "pakete", "pakete", tpk.daten_von(f))
    assert rc == 0
    assert ("pakete · %s · PyPI: privat HTTP 404 (Updates und Sicherheitsabgleich dieses Pakets nicht geprüft)"
            % EINGESCHRAENKT) in tafel("pakete")
    # Ohne 404 und nur Pin-Hinweise: keine Zeile.
    f2 = tpk.Fake(texte={tpk.CI: "anyio==4.14.1\n", tpk.STACK: "", tpk.LOCK: "", tpk.ADAPTER: ""},
                  audits={n: tpk.audit() for n in tpk.wp.LISTEN}, npm=False)
    rc, _ = starte(tmp_path, "pakete", "pakete", tpk.daten_von(f2))
    assert rc == 0
    assert EINGESCHRAENKT not in tafel("pakete")


def ziehung(tmp_path, n):
    datei = tmp_path / "go-nachpruefung-ziehung.json"
    datei.write_text(json.dumps([{"metadata": {"pruefung_id": "p%d" % i, "pruef_platz": 0}} for i in range(n)]),
                     encoding="utf-8")
    return datei


def kette(tmp_path, n, monkeypatch, rc_nachpruefung):
    """Die Kette aus `zeitplan.json`, Schritt fuer Schritt: go_nachpruefung, dann der Handeintrag
    (Datei der Einschraenkung nur bei Exit 0 uebergeben)."""
    import go_nachpruefung as gn
    monkeypatch.setattr(gn, "nachpruefen", lambda faelle: rc_nachpruefung)
    monkeypatch.setattr(gn, "melden", lambda *a, **k: None)      # nach dem Test zurueckgesetzt
    datei = ziehung(tmp_path, n)
    rc = gn.main(["--datei", str(datei)])
    assert rc == rc_nachpruefung
    eingeschraenkt = Path(str(datei) + ".eingeschraenkt.json")
    if rc == 0:
        assert eingeschraenkt.is_file(), "go_nachpruefung.py schreibt die Datei der Einschränkung nicht"
    argv = ["lauf-eintragen", "go-nachpruefung", "--exit", str(rc)]
    if rc == 0:
        argv += ["--eingeschraenkt-datei", str(eingeschraenkt)]
    assert tafel_main(argv) == 0
    return eingeschraenkt


def test_beispiel_11_go_nachpruefung_zu_kurze_ziehung(tmp_path, monkeypatch):
    datei = kette(tmp_path, 12, monkeypatch, 0)
    assert datei.is_file() and json.loads(datei.read_text(encoding="utf-8"))
    assert ("go-nachpruefung · %s · Stichprobe: gezogen 12 von 20 (weniger Fälle nachgeprüft als Soll)"
            % EINGESCHRAENKT) in tafel("go-nachpruefung")
    # Volle Ziehung: die Datei wird ueberschrieben (nicht geloescht) und ist leer, keine Zeile.
    datei = kette(tmp_path, 20, monkeypatch, 0)
    assert datei.is_file() and json.loads(datei.read_text(encoding="utf-8")) == []
    assert EINGESCHRAENKT not in tafel("go-nachpruefung")
    # Exit 1: der FEHLER-Eintrag gewinnt, die Einschraenkung wird nie uebergeben.
    kette(tmp_path, 12, monkeypatch, 1)
    text = tafel("go-nachpruefung")
    assert "go-nachpruefung · FEHLER" in text and EINGESCHRAENKT not in text


def test_beispiel_12_suchbegriffe_nicht_gesucht_aber_rangfolge_deckel_nicht(fake):
    def deckel(b):
        b["quellen"] = [{"quelle": "hn", "nicht_gelesen": 7, "suchbegriffe_nicht_gelesen": 3,
                         "auszug_zeichen_nicht_gelesen": 0}]
    rc, _ = newsfeed(fake, deckel)
    assert rc == 0
    assert "newsfeed · %s · hn: Deckel erreicht (3 Suchbegriffe nicht gesucht)" % EINGESCHRAENKT in tafel(
        "newsfeed", "newsfeed")
    # Nur Rangfolge-Deckel und Kuerzung innerhalb eines Eintrags: normaler Hinweis, keine Zeile.
    def rangfolge(b):
        b["quellen"] = [{"quelle": "hn", "nicht_gelesen": 7, "suchbegriffe_nicht_gelesen": 0,
                         "auszug_zeichen_nicht_gelesen": 5}]
    rc, _ = newsfeed(fake, rangfolge)
    assert rc == 0
    assert EINGESCHRAENKT not in tafel("newsfeed", "newsfeed")


def test_beispiel_13_ganz_verworfene_websuch_antwort(fake):
    erwartet = ("newsfeed · %s · Such-KI: keine brauchbare Websuch-Antwort (3 Einträge verworfen, 0 übernommen)"
                % EINGESCHRAENKT)
    assert newsfeed(fake, funde=[{}, {}, {}])[0] == 0
    assert sum(fake.daten["such_funde_verworfen"].values()) == 3     # Vorbedingung: alle drei verworfen
    assert not [k for k in fake.daten["kandidaten"] if k.get("quelle") == "Such-KI"]
    assert erwartet in tafel("newsfeed", "newsfeed")
    # Nur bekannte Dubletten: keine Auslassung, keine Zeile.
    dublette = tns.fund(id="dup", url="https://example.org/fest", datum=tns.NOW.date().isoformat())
    assert newsfeed(fake, funde=[dublette])[0] == 0
    assert fake.daten["such_funde_verworfen"] == {"bekannt/doppelt": 1}          # Vorbedingung: wirklich eine Dublette
    assert EINGESCHRAENKT not in tafel("newsfeed", "newsfeed")
    # Ein Eintrag uebernommen, zwei verworfen: keine Gesamt-Zeile.
    assert newsfeed(fake, funde=[frisch(), {}, {}])[0] == 0
    assert "keine brauchbare Websuch-Antwort" not in tafel("newsfeed", "newsfeed")


def test_beispiel_14_pr_tag_abrufgrenze_vor_dem_datumsfilter(gh, tmp_path):
    mitternacht = tpt.ortszeit_utc(2026, 11, 14, 0, 0)
    gh.cfg["prs"] = ([tpt.pr(n, "Ticket #%d: s" % (1000 + n % 3)) for n in range(1, 101)]
                     + [tpt.pr(101, "Ticket #9: x", merged=mitternacht)])
    b = tpt.json_lauf(gh)
    assert len(b["prs"]) == 100 and b["warnungen"] == []       # der Filter versteckt die Grenze
    rc, _ = starte(tmp_path, "pr-tag", "pr_tag", b)
    assert rc == 0
    assert ("pr-tag · %s · gh: Abrufgrenze erreicht (101 PRs angefragt, weitere Tages-PRs können fehlen)"
            % EINGESCHRAENKT) in tafel("pr-tag")
    # 99 PRs in der Antwort: die Grenze ist nicht erreicht, keine Zeile.
    gh.cfg["prs"] = [tpt.pr(n, "Ticket #%d: s" % (1000 + n % 3)) for n in range(1, 100)]
    rc, _ = starte(tmp_path, "pr-tag", "pr_tag", tpt.json_lauf(gh))
    assert rc == 0
    assert EINGESCHRAENKT not in tafel("pr-tag")
