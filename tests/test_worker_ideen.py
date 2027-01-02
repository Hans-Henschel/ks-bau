"""W12 E5: Ideen-Vorschlaege — Extraktoren, Ablage-Vertrag, Annahme, Tafel.

Ohne Netz, ohne Modell, ohne Kindprozess (H1/H6): GitHub und die Betriebssystem-
Sperre sind Attrappen; die Ablage und die echte SQLite-Datei in `tmp_path` bleiben
echt (V4). Die Beispiele selbst stehen in `tests/test_worker_w12_ideen_beispiele.py`.
"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import pytest

import worker_ablage as wa
import worker_ideen as wi
import worker_tafel as wt

HEUTE = date(2026, 11, 20)
JETZT = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
ZEIT = JETZT.isoformat()


# --------------------------------------------------------------------------- #
# Attrappen an den Systemgrenzen
# --------------------------------------------------------------------------- #
class FakeGh:
    """gh-Naht: liefert wie `ticket_sitzung._gh` Text, scheitert mit SystemExit."""

    def __init__(self, *, kinder=(), suche=(), create="url", ausfall=None):
        self.kinder = list(kinder)
        self.suche = list(suche)
        self.create = create
        self.ausfall = ausfall
        self.aufrufe = []
        self.angelegt = []
        self.beim_lesen = None

    def __call__(self, *args, **kwargs):
        self.aufrufe.append(args)
        if args[:2] == ("issue", "create"):
            if self.create == "fehler":
                raise SystemExit("gh issue create fehlgeschlagen")
            nummer = 800 + len(self.angelegt)
            self.angelegt.append({"number": nummer, "state": "OPEN",
                                  "body": args[args.index("--body") + 1]})
            self.kinder.append(self.angelegt[-1])
            return ("https://github.com/test/repo/issues/%d\n" % nummer
                    if self.create == "url" else "Antwort ohne Ticket-URL")
        if args[:2] == ("issue", "list"):
            if self.ausfall == "suche":
                raise SystemExit("Marker-Suche ausgefallen")
            return json.dumps(self.suche)
        if args[0] == "api" and any("/issues/2618/sub_issues" in str(a) for a in args):
            if self.beim_lesen is not None:
                haken, self.beim_lesen = self.beim_lesen, None
                haken()
            if self.ausfall == "kinder":
                raise SystemExit("Unter-Tickets nicht lesbar")
            return json.dumps(self.kinder)
        raise AssertionError(("nicht spezifizierter gh-Aufruf", args))


class FakeSperre:
    """Sperre-Naht; belegt bleibt belegt, bis der Halter sie verlaesst."""

    def __init__(self, fehlerklasse=wa.WorkerFehler):
        self.fehlerklasse = fehlerklasse
        self.belegt = False
        self.erhalten = 0
        self.abgewiesen = 0

    @contextmanager
    def __call__(self, pfad, *, timeout):
        assert timeout == 0
        assert Path(pfad) == Path(os.environ["KS_ABLAGE_ORDNER"]) / "ideen-annahme.sperre"
        if self.belegt:
            self.abgewiesen += 1
            raise self.fehlerklasse("Eine andere Annahme läuft")
        self.belegt = True
        self.erhalten += 1
        try:
            yield self
        finally:
            self.belegt = False


# --------------------------------------------------------------------------- #
# Daten und Helfer
# --------------------------------------------------------------------------- #
def paketdaten(*, fix=("12.2.0",)):
    melden = [{"nr": 0, "grund": "sicherheit", "detail": "pillow==12.1.0:CVE-%d" % i,
               "paket": "pillow", "version": "12.1.0", "id": "CVE-%d" % i,
               "behoben_ab": list(fix), "listen": ["requirements.txt"], "quelle": "pip-audit"}
              for i in range(3)]
    melden.append({"nr": 0, "grund": "sicherheit", "detail": "altpaket==1.0:CVE-alt",
                   "paket": "altpaket", "version": "1.0", "id": "CVE-alt",
                   "behoben_ab": [], "listen": ["requirements.txt"], "quelle": "pip-audit"})
    return {"routine": "pakete", "melden": melden, "uebersprungen": [], "warnungen": []}


def deadcodedaten():
    return {"routine": "deadcode", "uebersprungen": [], "warnungen": [], "melden": [
        {"nr": 0, "grund": "toter-code", "detail": "scripts/a.py::alt", "stufe": "bestaetigt",
         "zeile": 1, "art": "function", "vertrauen": 100, "stimmen": 2},
        {"nr": 0, "grund": "toter-code", "detail": "scripts/a.py::nur_eine", "stufe": "einzeln",
         "zeile": 2, "art": "function", "vertrauen": 60, "stimmen": 1}]}


def neuerungsdaten(zitat="Original-Skript-Zitat"):
    return {"routine": "neuerungen", "uebersprungen": [], "warnungen": [], "melden": [
        {"kennung": "codex@0.9.1#4", "werkzeug": "codex", "version": "0.9.1", "zitat": zitat,
         "fundstellen": ["scripts/worker_start.py:4"]}],
        "vorschlaege": [{"kennung": "codex@0.9.1#4", "urteil": "gebrochen"}]}


def newsfeeddaten():
    urls = ["HTTPS://Example.org/Artikel?x=1&utm_source=a#oben",
            "https://example.org/Artikel?x=1&utm_source=b#unten",
            "https://example.org/direkt"]
    kandidaten = [{"id": "k%d" % i, "titel": "Artikel %d" % i, "url": url,
                   "datum": HEUTE.isoformat(), "quelle": "Feed %d" % i, "bild": None}
                  for i, url in enumerate(urls)]
    meldungen = [{"id": k["id"], "block": block, "bezug": "KS", "headline": k["titel"],
                  "zusammenfassung": "Ein Kerninhalt.", "warum_ks": "Neuer Weg.",
                  "einordnung": "neu"}
                 for k, block in zip(kandidaten, ("idee", "idee", "direkt"))]
    return {"routine": "newsfeed", "kandidaten": kandidaten, "kontext": "KS",
            "antwort": {"meldungen": meldungen, "drift": [], "wenig_los": False,
                        "auffälligkeiten": []}}


def vorschlag(schluessel, nummer=1):
    routine = schluessel.split(":", 1)[0]
    kurz = hashlib.sha1(schluessel.encode("utf-8")).hexdigest()[:6]
    return {"schluessel": schluessel, "routine": routine,
            "titel": "WORKER-%s-%s-01: Satz %02d" % (routine.upper(), kurz, nummer),
            "text": "Kerninhalt %02d" % nummer, "lauf_datum": HEUTE.isoformat()}


def speichern(vorschlaege, *, art="bericht"):
    return wa.lauf_schreiben("pakete", art, "Testbericht", [], False, lauf_datum=HEUTE,
                             gestartet=ZEIT, beendet=ZEIT, vorschlaege=vorschlaege)


def alle():
    return [v for status in wa.STATUS for v in wa.vorschlaege_lesen(status)]


def marker(vorschlag):
    return "<!-- worker-idee: %s -->" % vorschlag["schluessel"]


def annehmen(ids, gh, sperre):
    zeilen = []
    wi.annehmen(ids, gh=gh, sperre=sperre, ausgabe=zeilen.append)
    return "\n".join(zeilen)


# --------------------------------------------------------------------------- #
# Extraktoren und Schluessel
# --------------------------------------------------------------------------- #
def test_pakete_ein_vorschlag_je_paket_und_version_ohne_bekannten_fix_nicht():
    liste = wi.ideen_sammeln("pakete", paketdaten(), HEUTE)
    assert [v["schluessel"] for v in liste] == ["pakete:pillow==12.1.0"]
    assert liste[0]["titel"].endswith("pillow 12.1.0 auf 12.2.0 heben (3 bekannte Sicherheitslücken)")
    assert liste[0]["lauf_datum"] == "2026-11-20"
    # ohne bekannten Fix entsteht kein Vorschlag (altpaket ist ohne Fix schon aussen vor)
    assert wi.ideen_sammeln("pakete", paketdaten(fix=()), HEUTE) == []


def test_pakete_gruppenwahl_nach_versionsordnung_und_unlesbar_laut():
    def fund(behoben, nr):
        return {"nr": 0, "grund": "sicherheit", "detail": "pkg==1.0:%d" % nr, "paket": "pkg",
                "version": "1.0", "id": "ID-%d" % nr, "behoben_ab": behoben, "listen": []}
    daten = {"melden": [fund(["1.2rc1", "1.3"], 1), fund(["1.2", "1.3"], 2)]}
    liste = wi.ideen_sammeln("pakete", daten, HEUTE)
    assert "auf 1.2 heben" in liste[0]["titel"]
    with pytest.raises(wa.WorkerFehler):
        wi.ideen_sammeln("pakete", {"melden": [fund(["kaputt"], 3)]}, HEUTE)


def test_pakete_npm_fix_zaehlt_auch_ohne_versionsangabe():
    melden = [{"nr": 0, "grund": "sicherheit", "detail": "npm:pkg@1.0:GHSA-1",
               "paket": "pkg", "version": "1.0", "id": "GHSA-1", "behoben_ab": [],
               "fix_verfuegbar": True, "listen": ["package-lock.json"], "quelle": "npm audit"}]
    liste = wi.ideen_sammeln("pakete", {"melden": melden}, HEUTE)
    assert [v["schluessel"] for v in liste] == ["pakete:pkg==1.0"]
    assert wi.NPM_FIX_OHNE_VERSION in liste[0]["titel"]
    ohne_fix = dict(melden[0], fix_verfuegbar=False)
    assert wi.ideen_sammeln("pakete", {"melden": [ohne_fix]}, HEUTE) == []
    objekt_ohne_version = dict(melden[0], fix_verfuegbar={"name": "pkg"})
    assert [v["schluessel"] for v in wi.ideen_sammeln(
        "pakete", {"melden": [objekt_ohne_version]}, HEUTE)] == ["pakete:pkg==1.0"]


def test_deadcode_nur_bestaetigt_und_je_funktion():
    liste = wi.ideen_sammeln("deadcode", deadcodedaten(), HEUTE)
    assert [v["schluessel"] for v in liste] == ["deadcode:scripts/a.py::alt"]
    assert "alt in scripts/a.py" in liste[0]["titel"]


def test_neuerungen_nur_gepruefte_modellzeilen_und_unbekannte_kennung_laut():
    liste = wi.ideen_sammeln("neuerungen", neuerungsdaten(), HEUTE)
    assert [v["schluessel"] for v in liste] == ["neuerungen:codex@0.9.1#4"]
    assert "Original-Skript-Zitat" in liste[0]["text"]
    assert wi.ideen_sammeln("neuerungen", dict(neuerungsdaten(), vorschlaege=[]), HEUTE) == []
    with pytest.raises(wa.WorkerFehler, match="unbekannter Kennung"):
        wi.ideen_sammeln("neuerungen", dict(neuerungsdaten(), vorschlaege=[
            {"kennung": "fremd@0.9.1#4", "urteil": "gebrochen"}], melden=[]), HEUTE)


@pytest.mark.parametrize("routine", ["vorschlaege", "wackler", "regeln", "systemzustand",
                                     "aufraeumen", "pr-tag"])
def test_routinen_ohne_vorschlag_liefern_leer(routine):
    assert wi.ideen_sammeln(routine, {"melden": [], "uebersprungen": [], "warnungen": []},
                            HEUTE) == []


def test_newsfeed_nur_ideen_und_derselbe_artikel_einmal():
    daten = newsfeeddaten()
    liste = wi.ideen_sammeln("newsfeed", daten, HEUTE)
    assert [v["schluessel"] for v in liste] == ["newsfeed:https://example.org/Artikel?x=1"]
    d = newsfeeddaten()
    d["antwort"]["meldungen"] = []
    assert wi.ideen_sammeln("newsfeed", d, HEUTE) == []
    gerendert = {"ideen_neu": [{"id": "k0", "headline": "Titel", "zusammenfassung": "Inhalt",
                                "bezug": "KS", "url": "https://example.org/a"}],
                 "kandidaten": [], "kontext": "KS"}
    assert [v["schluessel"] for v in wi.ideen_sammeln("newsfeed", gerendert, HEUTE)] == [
        "newsfeed:https://example.org/a"]


def test_newsfeed_leerer_bezug_ohne_bezugszeile():
    """E12: main erlaubt Ideen ohne Bezug; dann entfaellt die Zeile, der Schluessel bleibt."""
    daten = newsfeeddaten()
    daten["antwort"]["meldungen"] = [dict(daten["antwort"]["meldungen"][0], bezug="")]
    liste = wi.ideen_sammeln("newsfeed", daten, HEUTE)
    assert len(liste) == 1
    assert liste[0]["schluessel"] == "newsfeed:https://example.org/Artikel?x=1"
    assert "Bezug:" not in liste[0]["text"]
    assert "Quelle:" in liste[0]["text"]


def test_newsfeed_leerraum_bezug_wie_leer():
    daten = newsfeeddaten()
    daten["antwort"]["meldungen"] = [dict(daten["antwort"]["meldungen"][0], bezug=" \t ")]
    liste = wi.ideen_sammeln("newsfeed", daten, HEUTE)
    assert len(liste) == 1 and "Bezug:" not in liste[0]["text"]


def test_newsfeed_gefuellter_bezug_bleibt_als_zeile():
    liste = wi.ideen_sammeln("newsfeed", newsfeeddaten(), HEUTE)
    assert len(liste) == 1
    assert "Bezug: KS" in liste[0]["text"]


def test_newsfeed_bezug_nicht_text_ist_laut():
    daten = newsfeeddaten()
    daten["antwort"]["meldungen"] = [dict(daten["antwort"]["meldungen"][0], bezug=None)]
    with pytest.raises(wa.WorkerFehler, match="bezug"):
        wi.ideen_sammeln("newsfeed", daten, HEUTE)


def test_newsfeed_leerer_bezug_zweiter_lauf_kein_doppel():
    daten = newsfeeddaten()
    daten["antwort"]["meldungen"] = [dict(daten["antwort"]["meldungen"][0], bezug="")]
    liste = wi.ideen_sammeln("newsfeed", daten, HEUTE)
    speichern(liste)
    speichern(liste)
    assert len(alle()) == 1
    assert wi.neue_vorschlaege(liste) == []


@pytest.mark.parametrize("eingabe", ["@name", " @name", "(@name", "-@name", "/@name",
                                     ".@name", "x@name"])
def test_entschaerfung_macht_jedes_erwaehnungs_at_unlesbar(eingabe):
    assert wi.at_entschaerfen(eingabe) == eingabe.replace("@", "@\u200b")


def test_entschaerfung_laesst_kennung_und_wort_ziffer_lesbar():
    assert wi.at_entschaerfen("werkzeug@1.2.3 foo@123") == "werkzeug@1.2.3 foo@123"


def test_newsfeed_quelle_kann_kein_merkmal_faelschen():
    """Die Kandidaten-URL bleibt lesbar, ein eingebetteter Marker wird unschaedlich."""
    daten = newsfeeddaten()
    daten["kandidaten"][0]["url"] = "https://example.org/a#<!-- worker-idee: fremd -->"
    daten["antwort"]["meldungen"] = daten["antwort"]["meldungen"][:1]
    liste = wi.ideen_sammeln("newsfeed", daten, HEUTE)
    assert len(liste) == 1
    assert "<!-- worker-" not in liste[0]["text"]
    assert "<!-- worker-idee: fremd" not in liste[0]["text"]
    assert "example.org/a" in liste[0]["text"]


def test_fremdtext_ohne_merkmal_und_ohne_url_im_zitat():
    boese = "@name -@name <!-- worker-idee: falsch --> https://evil.invalid/x www.evil.invalid"
    v = wi.ideen_sammeln("neuerungen", neuerungsdaten(boese + " example.com"), HEUTE)[0]
    for feld in ("titel", "text"):
        assert "@\u200b" in v[feld] or "@" not in v[feld]
        assert "<!-- worker-" not in v[feld] and "-->" not in v[feld]
        assert "evil.invalid" not in v[feld]
    assert v["text"].count("[Link entfernt]") == 2
    assert "example.com" in v["text"]


@pytest.mark.parametrize("url,erwartet", [
    ("HTTPS://Example.org/Artikel?x=1&utm_source=a#oben", "https://example.org/Artikel?x=1"),
    ("https://example.org/Artikel?x=1&utm_source=b#unten", "https://example.org/Artikel?x=1"),
    ("https://example.org/a?utm_campaign=weg&x=1#f", "https://example.org/a?x=1"),
    ("https://example.org/a?fbclid=weg&x=1", "https://example.org/a?x=1"),
    ("https://example.org/a?gclid=weg&x=1", "https://example.org/a?x=1"),
    ("https://example.org/a?mc_cid=weg&x=1", "https://example.org/a?x=1"),
    ("https://example.org/a?mc_eid=weg&x=1", "https://example.org/a?x=1"),
    ("https://example.org/a?utm_medium=weg&x=1", "https://example.org/a?x=1"),
])
def test_url_schluessel_normalisiert(url, erwartet):
    assert wi.url_schluessel(url) == erwartet


def test_url_schluessel_laut_ohne_url():
    with pytest.raises(wa.WorkerFehler, match="newsfeed-URL"):
        wi.url_schluessel("")


# --------------------------------------------------------------------------- #
# Ablage-Vertrag
# --------------------------------------------------------------------------- #
def test_zweiter_lauf_und_entschieden_bleibt_entschieden():
    liste = wi.ideen_sammeln("pakete", paketdaten(), HEUTE)
    speichern(liste)
    speichern(liste)
    assert len(alle()) == 1
    v = wa.vorschlaege_lesen("offen")[0]
    wa.vorschlag_entscheiden(v["id"], "abgelehnt")
    assert wi.neue_vorschlaege(liste) == []
    speichern(liste)
    assert wa.vorschlaege_lesen("offen") == []
    assert wa.vorschlaege_lesen("abgelehnt")[0]["status"] == "abgelehnt"


def test_erlaubte_uebergaenge():
    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1"), vorschlag("pakete:c==1")])
    a, b, c = wa.vorschlaege_lesen("offen")
    wa.vorschlag_entscheiden(a["id"], "in_annahme")
    wa.vorschlag_entscheiden(a["id"], "angenommen", ticket_nr=700)
    wa.vorschlag_entscheiden(b["id"], "abgelehnt")
    wa.vorschlag_entscheiden(c["id"], "in_annahme")
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 700
    assert [v["schluessel"] for v in wa.vorschlaege_lesen("abgelehnt")] == ["pakete:b==1"]
    assert [v["schluessel"] for v in wa.vorschlaege_lesen("in_annahme")] == ["pakete:c==1"]


@pytest.mark.parametrize("weg", [
    ("offen", "angenommen"), ("in_annahme", "abgelehnt"), ("in_annahme", "offen"),
    ("angenommen", "in_annahme"), ("angenommen", "abgelehnt"), ("abgelehnt", "in_annahme"),
    ("abgelehnt", "offen")])
def test_verbotene_uebergaenge_sind_laut(weg):
    speichern([vorschlag("pakete:a==1")])
    id = wa.vorschlaege_lesen("offen")[0]["id"]
    if weg[0] == "in_annahme":
        wa.vorschlag_entscheiden(id, "in_annahme")
    elif weg[0] in ("angenommen", "abgelehnt"):
        wa.vorschlag_entscheiden(id, "abgelehnt" if weg[0] == "abgelehnt" else "in_annahme")
        if weg[0] == "angenommen":
            wa.vorschlag_entscheiden(id, "angenommen", ticket_nr=700)
    with pytest.raises(wa.WorkerFehler, match="darf nicht"):
        wa.vorschlag_entscheiden(id, weg[1], ticket_nr=700 if weg[1] == "angenommen" else None)


def test_angenommen_ohne_nummer_ist_laut():
    speichern([vorschlag("pakete:a==1")])
    id = wa.vorschlaege_lesen("offen")[0]["id"]
    wa.vorschlag_entscheiden(id, "in_annahme")
    with pytest.raises(wa.WorkerFehler, match="Ticket-Nummer"):
        wa.vorschlag_entscheiden(id, "angenommen")


def test_unbekannter_vorschlag_ist_laut():
    speichern([vorschlag("pakete:a==1")])
    with pytest.raises(wa.WorkerFehler, match="kein Vorschlag"):
        wa.vorschlag_entscheiden(99, "abgelehnt")


def test_gleicher_kurz_hash_ist_keine_identitaet():
    a, b = "pakete:kollision6691==1", "pakete:kollision7308==1"
    assert hashlib.sha1(a.encode()).hexdigest()[:6] == hashlib.sha1(b.encode()).hexdigest()[:6]
    assert vorschlag(a)["titel"] == vorschlag(b)["titel"]
    speichern([vorschlag(a)])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh(kinder=[{"number": 712, "body": marker(vorschlag(b)), "state": "CLOSED"}])
    text = annehmen([v["id"]], gh, FakeSperre())
    assert len(gh.angelegt) == 1 and "712" not in text
    assert gh.angelegt[0]["body"].rstrip().endswith(marker(v))


def test_marker_mit_leerzeichen_im_schluessel_wird_wiedererkannt():
    """Deadcode-Pfade duerfen Leerzeichen tragen; der volle Marker bleibt lesbar."""
    v = vorschlag("deadcode:scripts/mit leerzeichen.py::alt")
    speichern([v])
    vid = wa.vorschlaege_lesen("offen")[0]["id"]
    gh = FakeGh(kinder=[{"number": 712, "body": marker(v), "state": "CLOSED"}])
    text = annehmen([vid], gh, FakeSperre())
    assert gh.angelegt == []
    assert "existiert schon als #712" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 712


def test_kaputter_fremder_marker_bricht_die_annahme_nicht():
    """Ein fremder Body mit `<!--` im Schluessel ist kein Marker und kein Blocker."""
    speichern([vorschlag("pakete:a==1")])
    vid = wa.vorschlaege_lesen("offen")[0]["id"]
    gh = FakeGh(kinder=[{"number": 700, "body": "<!-- worker-idee: a<!-- b -->",
                         "state": "CLOSED"}])
    text = annehmen([vid], gh, FakeSperre())
    assert len(gh.angelegt) == 1
    assert "800" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 800


# --------------------------------------------------------------------------- #
# Annehmen und Ablehnen
# --------------------------------------------------------------------------- #
def test_annehmen_legt_unter_ticket_mit_marken_und_marker_an():
    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1")])
    v = wa.vorschlaege_lesen("offen")[1]
    gh = FakeGh(kinder=[{"number": 700, "body": "Anderes Ticket", "state": "CLOSED"}])
    text = annehmen([v["id"]], gh, FakeSperre())
    args = next(a for a in gh.aufrufe if a[:2] == ("issue", "create"))
    assert args[args.index("--parent") + 1] == "2618"
    assert {args[i + 1] for i, a in enumerate(args) if a == "--label"} == {"idee", "notwendigkeit:kann"}
    body = args[args.index("--body") + 1]
    assert body.rstrip().endswith(marker(v)) and body.count(marker(v)) == 1
    assert "Ist-Stand" in body and "Vorschlag eines Workers, von Hans angenommen am" in body
    assert "800" in text and "Sammel-Ticket trägt jetzt 2 von 100" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 800


def test_voller_marker_verhindert_zweites_ticket():
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh(kinder=[{"number": 712, "body": marker(v), "state": "CLOSED"}])
    text = annehmen([v["id"]], gh, FakeSperre())
    assert gh.angelegt == []
    assert "existiert schon als #712" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 712


@pytest.mark.parametrize("antwort", ["fehler", "ohne-url"])
def test_gh_fehler_bleibt_in_annahme_und_wiederholbar(antwort):
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    with pytest.raises(wa.WorkerFehler, match=r"(?i)github.*nach"):
        annehmen([v["id"]], FakeGh(create=antwort), FakeSperre())
    assert wa.vorschlaege_lesen("in_annahme")[0]["id"] == v["id"]
    erneut = FakeGh(kinder=[{"number": 711, "body": marker(v), "state": "OPEN"}])
    text = annehmen([v["id"]], erneut, FakeSperre())
    assert erneut.aufrufe[0][0] == "api" and erneut.angelegt == []
    assert "711" in text


def test_zwei_gleichzeitige_annahmen_genau_eine_legt_an():
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh()
    sperre = FakeSperre()
    abgewiesen = []

    def zweiter():
        # Der Vorgaenger hat den Status schon gesetzt und haelt die Sperre.
        assert wa.vorschlaege_lesen("in_annahme")[0]["id"] == v["id"]
        with pytest.raises(wa.WorkerFehler, match="Eine andere Annahme läuft"):
            annehmen([v["id"]], gh, sperre)
        abgewiesen.append(True)

    # Deterministisch verschachtelt am gh-Rand: der zweite Aufruf startet, waehrend
    # der erste die Sperre haelt (kein Schlaf, kein Prozess).
    gh.beim_lesen = zweiter
    text = annehmen([v["id"]], gh, sperre)
    assert abgewiesen == [True]
    assert len(gh.angelegt) == 1
    assert sperre.erhalten == sperre.abgewiesen == 1
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 800
    assert "800" in text


def test_wiederaufnahme_nach_hartem_abbruch_findet_das_ticket():
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    wa.vorschlag_entscheiden(v["id"], "in_annahme")
    gh = FakeGh(kinder=[{"number": 731, "body": marker(v), "state": "OPEN"}])
    text = annehmen([v["id"]], gh, FakeSperre())
    assert gh.angelegt == [] and "731" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 731


def test_echte_sperre_belegt_bricht_laut_ab(monkeypatch):
    from filelock import FileLock
    import ablage_zustand
    import ticket_sitzung as ts

    pfad = Path(ablage_zustand.pfad("worker.sqlite")).with_name("ideen-annahme.sperre")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh()
    monkeypatch.setattr(ts, "_gh", gh)
    halter = FileLock(pfad, timeout=0, thread_local=False, is_singleton=False)
    with halter:
        assert wt.main(["idee-annehmen", str(v["id"])], jetzt=JETZT) == 1
    assert gh.aufrufe == [] and gh.angelegt == []
    assert wa.vorschlaege_lesen("offen")[0]["id"] == v["id"]


def test_ablehnen_dauerhaft_und_unbekannt_laut():
    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1")])
    a, b = wa.vorschlaege_lesen("offen")
    assert "abgelehnt" in "\n".join(wi.ablehnen([a["id"]]))
    assert [v["id"] for v in wa.vorschlaege_lesen("abgelehnt")] == [a["id"]]
    with pytest.raises(wa.WorkerFehler, match="darf nicht"):
        wi.ablehnen([a["id"]])
    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1")])
    assert [v["id"] for v in wa.vorschlaege_lesen("offen")] == [b["id"]]


@pytest.mark.parametrize("ausfall", ["kinder", "suche", "limit"])
def test_quellenausfall_oder_suchlimit_legt_nichts_an(ausfall):
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    treffer = [{"number": i, "body": "fremder Marker", "state": "CLOSED"} for i in range(1000)]
    treffer[0] = {"number": 745, "body": marker(v), "state": "CLOSED"}
    gh = FakeGh(ausfall=ausfall, kinder=[{"number": 745, "body": marker(v), "state": "CLOSED"}],
                suche=treffer if ausfall == "limit" else [])
    with pytest.raises(wa.WorkerFehler):
        annehmen([v["id"]], gh, FakeSperre())
    assert gh.angelegt == [] and wa.vorschlaege_lesen("in_annahme")[0]["id"] == v["id"]


def test_marker_nur_in_der_suche_schuetzt_vor_dem_zweiten_ticket():
    """Ablage verloren, Ticket umgewidmet: nur die Marker-Suche kennt es noch."""
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh(suche=[{"number": 745, "body": marker(v), "state": "CLOSED"}])
    text = annehmen([v["id"]], gh, FakeSperre())
    assert gh.angelegt == [] and "745" in text
    assert wa.vorschlaege_lesen("angenommen")[0]["ticket_nr"] == 745


def test_unter_ticket_grenze_ist_laut():
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    gh = FakeGh(kinder=[{"number": 1000 + i, "body": "anderes", "state": "OPEN"} for i in range(100)])
    with pytest.raises(wa.WorkerFehler, match="Unter-Tickets"):
        annehmen([v["id"]], gh, FakeSperre())
    assert gh.angelegt == []


# --------------------------------------------------------------------------- #
# Tafel
# --------------------------------------------------------------------------- #
def test_ideen_zeigt_zehn_und_den_rest(capsys):
    speichern([vorschlag("pakete:a%02d==1" % i, i) for i in range(1, 13)])
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    text = capsys.readouterr().out
    assert "… und 2 weitere" in text and "idee-annehmen" in text and "idee-ablehnen" in text
    assert "Kerninhalt 11" not in text


def test_ideen_zeigt_unterbrochene_annahme(capsys):
    speichern([vorschlag("pakete:a==1")])
    v = wa.vorschlaege_lesen("offen")[0]
    wa.vorschlag_entscheiden(v["id"], "in_annahme")
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    text = capsys.readouterr().out
    assert v["titel"] in text and "unterbrochen" in text.lower()


def test_lage_zeigt_eine_ideenzeile(capsys):
    plan = {"routinen": [], "chats": {"system": {"ticket": 1}, "newsfeed": {"ticket": 2}},
            "toleranz_min": 120}
    vorher = wt.lage(plan, jetzt=JETZT)
    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1")])
    nachher = wt.lage(plan, jetzt=JETZT)
    zeilen = [z for z in nachher.splitlines() if z.startswith("IDEEN-VORSCHLÄGE")]
    assert zeilen == ["IDEEN-VORSCHLÄGE · 2 offen · python scripts/worker_tafel.py ideen"]
    assert "\n".join(z for z in nachher.splitlines() if z not in zeilen) == vorher


def test_idee_annehmen_und_ablehnen_ueber_die_cli(capsys, monkeypatch):
    import ticket_sitzung as ts

    speichern([vorschlag("pakete:a==1"), vorschlag("pakete:b==1")])
    a, b = wa.vorschlaege_lesen("offen")
    gh = FakeGh()
    monkeypatch.setattr(ts, "_gh", gh)
    assert wt.main(["idee-annehmen", str(a["id"])], jetzt=JETZT) == 0
    assert str(a["id"]) in capsys.readouterr().out and len(gh.angelegt) == 1
    assert wt.main(["idee-ablehnen", str(b["id"])], jetzt=JETZT) == 0
    assert "abgelehnt" in capsys.readouterr().out.lower()


# --------------------------------------------------------------------------- #
# Starter und Migration
# --------------------------------------------------------------------------- #


def test_alte_ablage_schema_2_bleibt_2_und_behaelt_laeufe_und_faelle():
    ziel = Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(ziel) as db:
        db.executescript("""
            CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
              gestartet TEXT, beendet TEXT, art TEXT CHECK(art IN ('bericht','fehler')),
              exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT,
              eingeschraenkt TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE faelle(routine TEXT, schluessel TEXT, text TEXT,
              erstmals_lauf_id INTEGER, zuletzt_lauf_id INTEGER, offen INTEGER,
              PRIMARY KEY(routine,schluessel));
            PRAGMA user_version=2;
        """)
        db.execute("INSERT INTO laeufe VALUES(1,'alt','2026-11-19',?,?,'bericht',0,'ohne',1,'Bleibt','[]')",
                   (ZEIT, ZEIT))
        db.execute("INSERT INTO faelle VALUES('alt','alt','{\"kennung\":\"alt\"}',1,1,1)")
        vorher = (db.execute("SELECT * FROM laeufe").fetchall(),
                  db.execute("SELECT * FROM faelle").fetchall())
    assert wa.vorschlaege_lesen("offen") == []
    speichern([vorschlag("pakete:neu==1")])
    assert wa.SCHEMA == 2
    assert [v["schluessel"] for v in wa.vorschlaege_lesen("offen")] == ["pakete:neu==1"]
    with sqlite3.connect(ziel) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT * FROM laeufe WHERE id=1").fetchall() == vorher[0]
        assert db.execute("SELECT * FROM faelle").fetchall() == vorher[1]


def test_w13_runde4_kleinste_behebende_version_nach_versionsordnung():
    # 1.2rc1 ist nach PEP 440 kleiner als 1.2 (Zahlenvergleich allein sah beide gleich).
    assert wi._fix_ziel({"version": "1.0", "behoben_ab": ["1.2", "1.2rc1"]}) == "1.2rc1"
    assert wi._fix_ziel({"version": "12.2.0", "behoben_ab": ["13.0.0", "12.3.0"]}) == "12.3.0"
    assert wi._fix_ziel({"version": "1.0", "behoben_ab": ["2.0"]}) == "2.0"
