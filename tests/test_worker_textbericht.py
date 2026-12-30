"""W7-E3 examples 11-19: no network, model, or child process."""
import copy
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import worker_start as ws
from _worker_ablage import AblageAussen, handlungen

HEUTE = datetime.date(2026, 11, 15)
KANDIDAT = {"id": "k1", "titel": "Release", "url": "https://example.org/release",
            "bild": "https://example.org/bild.png", "datum": "2026-11-14", "quelle": "Release-Feed"}
MELDUNG = {"id": "k1", "block": "direkt", "bezug": "Repo Beispiel, Ticket #1902",
           "headline": "Werkzeuggrenzen", "zusammenfassung": "Neue Trennung.",
           "warum_ks": "Erlaubnisse bleiben eng.", "einordnung": "vergleich"}
ANTWORT = {"meldungen": [MELDUNG], "drift": [], "wenig_los": False, "auffaelligkeiten": []}
AUFTRAG = """---
routine: newsfeed
skript: scripts/worker_newsfeed.py
modell: ja
bericht: text
worker_ticket: 1963
---
Schreibe das Briefing.
"""


class Fake(AblageAussen):
    def __init__(self, root):
        super().__init__(root)
        self.daten = {"kandidaten": [copy.deepcopy(KANDIDAT)], "fehler": [], "repos": [],
                      "kontext": MELDUNG["bezug"],
                      "stand": "2026-11-15T12:00:00+00:00", "fenster_seit": "2026-11-14T12:00:00+00:00"}
        self.antwort = copy.deepcopy(ANTWORT)
        self.kand = [(c, "modell") for c in ("agy", "opencode", "pi", "claude")]
        self.calls = []
        self.auftraege = []
        self.prompt = ""
        self.auftrag = AUFTRAG
        self.status = "ok"
        self.hilfe = "Optionen: " + ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE
        self.hilfe_rc = 0
        self.abfragen = []
        self.fenster_aufrufe = []

    def git(self, *args):
        if args[0] == "show":
            return self.auftrag
        return "a" * 40

    def waehle(self, *, benutzt=()):
        from _worker_ablage import wahl_aus_testdaten
        return wahl_aus_testdaten(self.kand, benutzt=benutzt)

    def festes_skript(self, pfad, nur_pruefen, *, berichte=None, fenster_stunden=None):
        # E3 isolates the writer. E5's unavailable profiles use the repo fallback;
        # keep the artificial reference in that excerpt, not as prior AI context.
        daten = copy.deepcopy(self.daten)
        if fenster_stunden is not None:     # #2585 E8: Stufen 2 bis 4 setzen das Fenster neu
            jetzt = datetime.datetime.fromisoformat(daten["stand"])
            daten["fenster_seit"] = (jetzt - datetime.timedelta(hours=fenster_stunden)).isoformat()
        self.fenster_aufrufe.append(fenster_stunden)
        daten['repos'] = [{'name': daten['kontext']}] if 'kontext' in daten else []
        return daten

    def adapter(self, argv):
        if argv == ["run", "--help"]:
            self.abfragen.append(argv)
            return self.hilfe_rc, self.hilfe, ""
        self.auftraege.append(argv)
        self.prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        raw = self.antwort if isinstance(self.antwort, str) else json.dumps(self.antwort)
        return 0, json.dumps({"raw_output": raw, "meta": {
            "run_status": self.status, "stderr_tail": "werkzeuge: Testabweichung"}}), ""


@pytest.fixture
def umgebung(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "scripts").mkdir()
    for name in ("worker_start.py", "worker_newsfeed.py"):
        (tmp_path / "scripts" / name).write_text("# Attrappe", encoding="utf-8")
    p = tmp_path / "docs/worker/newsfeed.md"
    p.parent.mkdir(parents=True)
    p.write_text(AUFTRAG, encoding="utf-8")
    # #2759 E1: der Newsfeed-Lauf laedt die Beobachtungsliste fail-closed vor jedem Modell.
    name = "newsfeed.beobachtung.json"
    (p.parent / name).write_bytes((Path(__file__).resolve().parents[1] / "tests/fixtures/worker" / name).read_bytes())
    return tmp_path, Fake(tmp_path)


def gute_meldung(f):
    """Eine zweite, gueltig renderbare Meldung: ohne gerenderte Meldung endet der Lauf (#2585 E8) als FEHLER."""
    f.daten["kandidaten"].append(dict(KANDIDAT, id="k9", url="https://example.org/zweite"))
    f.antwort["meldungen"].append(dict(MELDUNG, id="k9", headline="Zweite Meldung"))


def lauf(umgebung):
    root, fake = umgebung
    output = []
    rc = ws.starten("newsfeed", root=root, main_root=root, aussen=fake,
                    heute=HEUTE, ausgabe=output.append)
    # #3028 T2-I: der ERGEBNIS-Block wiederholt Berichtszeilen; diese Tests pruefen die Ansicht davor
    # (der Block selbst: tests/test_worker_start_ergebnis.py).
    return rc, "\n".join(z for z in output if not z.startswith("ERGEBNIS · "))


def marken(fake):
    return handlungen(fake)


def test_11_13_adapter_schalter_standardweg(umgebung):
    _, f = umgebung
    rc, out = lauf(umgebung)
    assert rc == 0
    argv = f.auftraege[0]
    assert argv[argv.index("--cli") + 1] == "agy"
    assert argv[argv.index("--lauf-rolle") + 1] == "worker"
    assert ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE in argv
    assert f.abfragen == [["run", "--help"]]
    assert not marken(f)
    assert "https://example.org/release" in out
    assert "https://example.org/bild.png" in out
    assert "worker-newsfeed:" not in out
    assert "worker-newsfeed:" in f.laeufe[0]["body"]


@pytest.mark.parametrize("hilfe,rc", [
    ("Optionen: --lauf-rolle worker", 0),
    (ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE + "-anders", 0),
    (ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE, 1),
])
def test_11_fehlender_adapter_schalter_kein_modell(umgebung, hilfe, rc):
    _, f = umgebung
    f.hilfe, f.hilfe_rc = hilfe, rc
    exitcode, out = lauf(umgebung)
    assert exitcode == 1
    assert "Text-Bericht wartet auf Adapter-Schalter (#2171)" in out
    assert not f.auftraege
    assert not f.prompt
    assert marken(f)


def test_11_schreiber_direkt_ohne_schalter_kein_datenkontakt(umgebung):
    _, f = umgebung
    f.hilfe = "Optionen: --lauf-rolle"
    with pytest.raises(ws.WorkerFehler, match="Text-Bericht wartet auf Adapter-Schalter"):
        ws.schreiber_text(f, "aus-routing", "aus-engine", "KS-Daten")
    assert f.abfragen == [["run", "--help"]]
    assert not f.auftraege
    assert not f.prompt


def test_11_schreiber_hat_keinen_abschaltbaren_schutz(umgebung):
    _, f = umgebung
    with pytest.raises(TypeError):
        ws.schreiber_text(f, "aus-routing", "aus-engine", "KS-Daten", ohne_werkzeuge=False)
    assert not f.auftraege
    assert not f.prompt


def test_11_textbericht_nutzt_nie_w1_modellaufruf(umgebung, monkeypatch):
    def verboten(*args, **kwargs):
        pytest.fail("Text-Bericht darf nicht den W1-Modellaufruf verwenden")

    monkeypatch.setattr(ws, "modell_text", verboten)
    assert lauf(umgebung)[0] == 0
    assert ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE in umgebung[1].auftraege[0]


@pytest.mark.parametrize("flag", ["--lauf-rolle"])
def test_11_aufgerufene_sperre_vor_send_pruefen(umgebung, monkeypatch, flag):
    original = ws.adapter_argv

    def kaputt(*args):
        argv = original(*args)
        i = argv.index(flag)
        del argv[i:i + 2]
        return argv

    monkeypatch.setattr(ws, "adapter_argv", kaputt)
    assert lauf(umgebung)[0] == 1
    assert not umgebung[1].auftraege


@pytest.mark.parametrize("cli", ["agy", "opencode", "pi", "claude"])
def test_13_alle_routing_traeger_standardweg(umgebung, cli):
    f = umgebung[1]
    f.kand = [(cli, "aus-engine")]
    assert lauf(umgebung)[0] == 0
    argv = f.auftraege[0]
    assert argv[argv.index("--cli") + 1] == cli
    assert argv[argv.index("--model") + 1] == "aus-engine"
    assert ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE in argv
    assert "--claude-werkzeuge" not in argv
    assert argv == ["run", "--cli", cli, "--model", "aus-engine",
                    "--prompt-file", argv[argv.index("--prompt-file") + 1],
                    "--lauf-rolle", "worker", ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE,
                    "--wahl-grund", f.wahl_grund]
    assert f.wahl_grund.startswith("Wahl worker: " + cli + "/aus-engine")
    assert "sperre" not in ws.auftrag_parsen(AUFTRAG, "newsfeed")


@pytest.mark.parametrize("cli", ["agy", "opencode", "pi", "claude"])
def test_11_direkter_schreiber_ohne_w1_werkzeugschalter(umgebung, cli):
    _, f = umgebung
    ws.schreiber_text(f, cli, "aus-engine", "KS-Daten")
    argv, = f.auftraege
    assert ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE in argv
    assert "--claude-werkzeuge" not in argv
    assert "" not in argv  # auch der Wert des entfernten Schalters fehlt
    assert argv[argv.index("--lauf-rolle") + 1] == "worker"
    assert f.prompt == "KS-Daten"


def test_13_kein_traeger_laut(umgebung):
    _, f = umgebung
    f.kand = []
    assert lauf(umgebung)[0] == 1
    assert not f.auftraege
    assert marken(f)


@pytest.mark.parametrize("aenderung", [
    {"id": "fremd"}, {"headline": "https://fremd.invalid/a"},
    {"zusammenfassung": "![Bild](https://fremd.invalid/a)"},
    {"block": "fremd"}, {"einordnung": "beliebig"},
])
def test_14_15_schema_laut(umgebung, aenderung):
    _, f = umgebung
    f.antwort["meldungen"][0].update(aenderung)
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "worker-newsfeed:" not in out
    assert not any("fremd.invalid" in str(c) for c in f.calls)
    assert marken(f)


@pytest.mark.parametrize("antwort", ["kein JSON", "Vortext\n```json\nkaputt\n```", "{kaputt}"])
def test_15_kein_json(umgebung, antwort):
    umgebung[1].antwort = antwort
    assert lauf(umgebung)[0] == 1


@pytest.mark.parametrize("ebene", ["antwort", "meldung", "drift"])
@pytest.mark.parametrize("zusatzwert", ["unerwartet", None, {"text": "verschachtelt"}])
def test_15_zusaetzliche_felder_kein_bericht(umgebung, ebene, zusatzwert):
    f = umgebung[1]
    f.antwort["drift"] = [{"text": "Widerspruch", "handlung": ""}]
    objekte = {"antwort": f.antwort, "meldung": f.antwort["meldungen"][0],
               "drift": f.antwort["drift"][0]}
    objekte[ebene]["unerlaubtes_feld"] = zusatzwert
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "Schreiber:" in out
    assert "worker-newsfeed:" not in out
    assert all("worker-newsfeed:" not in str(c) for c in f.calls)
    assert marken(f)


@pytest.mark.parametrize("ebene,feld", [
    *[("antwort", f) for f in ANTWORT],
    *[("meldung", f) for f in MELDUNG],
    ("drift", "text"), ("drift", "handlung"),
])
def test_15_pflichtfelder_fehlen_kein_bericht(umgebung, ebene, feld):
    f = umgebung[1]
    f.antwort["drift"] = [{"text": "Widerspruch", "handlung": ""}]
    objekte = {"antwort": f.antwort, "meldung": f.antwort["meldungen"][0],
               "drift": f.antwort["drift"][0]}
    del objekte[ebene][feld]
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "worker-newsfeed:" not in out
    assert all("worker-newsfeed:" not in str(c) for c in f.calls)
    assert marken(f)


def test_15_sechzehn_meldungen_keine_kuerzung(umgebung):
    f = umgebung[1]
    f.antwort["meldungen"] *= 16
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "mehr als 15" in out


def test_15_zaun_und_zwischentext(umgebung):
    f = umgebung[1]
    f.antwort = "Vortext\n```json\n" + json.dumps(ANTWORT) + "\n```\nNachtext"
    assert lauf(umgebung)[0] == 0


def test_16_wenig_los_ohne_marke(umgebung):
    # #2585 E8: der Trockenlauf kennt keine Stufen 2 bis 4 und keinen FEHLER wegen fehlender Meldung;
    # "Wenig los" bleibt dort die Ausgabe ohne gerenderte Meldung (im echten Lauf siehe Test 16b).
    root, f = umgebung
    f.daten["kandidaten"] = []
    f.antwort["meldungen"] = []
    output = []
    rc = ws.starten("newsfeed", True, root=root, main_root=root, aussen=f, heute=HEUTE, ausgabe=output.append)
    out = "\n".join(output)
    assert rc == 0
    assert "Wenig los" in out and "tritt auf der Stelle" in out
    assert not marken(f)
    assert len(f.auftraege) == 1                                   # kein zusaetzlicher Modell-Aufruf


def test_16b_ohne_meldung_echter_lauf_endet_als_fehler(umgebung):
    # #2585 E8 Beispiel 3/5: kein "Wenig los"-Bericht im echten Lauf, Exit 1 und art='fehler'.
    f = umgebung[1]
    f.daten["kandidaten"] = []
    f.antwort["meldungen"] = []
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "Newsfeed: keine relevante Meldung nach Stufen 1–4" in out
    for teil in ("Stufe 1: 24 Stunden", "Stufe 2: 3 Tage, Suchliste leer", "Stufe 3: 7 Tage", "Stufe 4: 14 Tage"):
        assert teil in out
    assert f.fenster_aufrufe == [None, 72, 168, 336]
    assert [e["art"] for e in f.laeufe] == ["fehler"]
    assert f.laeufe[0]["exit_code"] == 1


@pytest.mark.parametrize("handlung,erwartet", [("", False), ("  ", False), ("Bitte entscheiden", True)])
def test_17_drift_marke_nur_handlung(umgebung, handlung, erwartet):
    f = umgebung[1]
    f.antwort["drift"] = [{"text": "Widerspruch", "handlung": handlung}]
    assert lauf(umgebung)[0] == 0
    assert bool(marken(f)) is erwartet


def test_17_adapterfehler_keinen_bericht(umgebung):
    f = umgebung[1]
    f.status = "run_error"
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "werkzeuge:" in out and "worker-newsfeed:" not in out
    assert marken(f)


def test_18_fehler_aus_skript_ohne_notion_satz(umgebung):
    # Notion ist ausgebaut (#2585): Skript-Fehler erscheinen im Bericht, aber nie ein "Notion nicht gelesen"-Satz.
    f = umgebung[1]
    f.daten["kontext"] = MELDUNG["bezug"] + ": Repo wurde gelesen."
    f.daten["fehler"] = [{"quelle": "Ideen-Tickets", "grund": "Lesung ausgefallen",
                          "auswirkung": "Ideen fehlen in diesem Lauf"}]
    rc, out = lauf(umgebung)
    assert rc == 0
    # #2759 E1: "Notion API" steht jetzt als Beobachtungs-Name im Prompt; geprueft wird der Satz, nicht das Wort.
    assert "Notion" not in f.prompt.replace("Notion API", "")
    assert "## Offene Fehler" in out and "Lesung ausgefallen" in out
    assert not marken(f)


def test_19_ohne_quell_url_zaehlen(umgebung):
    f = umgebung[1]
    f.daten["kandidaten"][0]["url"] = ""
    gute_meldung(f)
    rc, out = lauf(umgebung)
    assert rc == 0
    assert "### Werkzeuggrenzen" not in out
    assert "1 Meldung nicht gerendert" in out


@pytest.mark.parametrize("bezug", ["", "  ", "Repo ohne Kontext", "Unbekannte Idee"])
def test_19_bezug_ohne_kontext_zaehlen(umgebung, bezug):
    f = umgebung[1]
    f.antwort["meldungen"][0]["bezug"] = bezug
    gute_meldung(f)
    rc, out = lauf(umgebung)
    assert rc == 0
    assert "### Werkzeuggrenzen" not in out
    assert "Meldung ohne tragenden Bezug im Kontext" in out
    assert "1 Meldung nicht gerendert" in out
    assert not marken(f)


@pytest.mark.parametrize("bezug", ["Repo Beispiel", "Ticket #1902", "Ideen-Ticket Werkzeuggrenzen"])
def test_19_kontextbezug_auffindbar(umgebung, bezug):
    f = umgebung[1]
    f.daten["kontext"] = "Gelesen: " + bezug + "."
    f.antwort["meldungen"][0]["bezug"] = bezug
    rc, out = lauf(umgebung)
    assert rc == 0
    assert "### Werkzeuggrenzen" in out
    assert "1 Meldung nicht gerendert" not in out


def test_19_bezug_und_quelle_je_meldung_gezaehlt(umgebung):
    f = umgebung[1]
    f.daten["kandidaten"].append(dict(KANDIDAT, id="k2", url=""))
    f.antwort["meldungen"].append(dict(MELDUNG, id="k2"))
    f.antwort["meldungen"][0]["bezug"] = ""
    gute_meldung(f)
    rc, out = lauf(umgebung)
    assert rc == 0
    # S5: dieselben zwei Auslassungen stehen vor dem unveraenderten Bericht
    # zusaetzlich als EINGESCHRAENKT. Beide Ansichten muessen sie je einmal nennen.
    hinweise, bericht = out.split("newsfeed · Lauf", 1)
    assert hinweise.count("1 Meldung nicht gerendert") == 2
    assert bericht.count("1 Meldung nicht gerendert") == 2
    assert hinweise.count("EINGESCHRÄNKT · newsfeed · Renderer:") == 2
    assert "### Werkzeuggrenzen" not in out
    assert not marken(f)


@pytest.mark.schwer(warum_nicht_leichter="Prueft den echten Adapter-Help-Parser als Kindprozess ohne Modellaufruf",
                    zustaendig="Ticket #1902 W7-E5")
def test_11_echter_adapter_smoke_kein_modell(umgebung, monkeypatch, capsys):
    f = umgebung[1]
    echt = ws.Aussen(umgebung[0])
    original_lauf = ws._lauf
    aufrufe = []

    def nur_hilfe(argv, cwd, eingabe=None, *, env=None):
        aufrufe.append((argv, env))
        if argv[2:] != ["run", "--help"]:
            # Schalter ist da (#2171): der Weg geht weiter bis zum Modellaufruf;
            # der echte Lauf wird hier abgefangen und scheitert absichtlich.
            return subprocess.CompletedProcess(argv, 1, "", "kein Modelllauf im Smoke")
        return original_lauf(argv, cwd, eingabe, env=env)

    monkeypatch.setattr(ws, "_lauf", nur_hilfe)
    monkeypatch.setattr(f, "adapter", echt.adapter)
    rc, out = lauf(umgebung)
    assert rc == 1
    assert "Text-Bericht wartet auf Adapter-Schalter (#2171)" not in out
    hilfe = [a for a in aufrufe if a[0][2:] == ["run", "--help"]]
    assert len(hilfe) == 1
    lauf_aufrufe = [a for a in aufrufe if a[0][2:] != ["run", "--help"]]
    assert lauf_aufrufe and all(a[1] is not None for a in lauf_aufrufe), "env wird durchgereicht"
    assert ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE in ws.adapter_profile(echt)
    assert marken(f)
    print("Smoke echter Adapter: " + out)


def test_renderer_markdown_inert():
    a = copy.deepcopy(ANTWORT)
    a["meldungen"][0]["headline"] = '<img src=x> [link](//fremd.invalid) <!--'
    text = ws.render_textbericht(a, {"kandidaten": [KANDIDAT], "fehler": [],
                                    "kontext": MELDUNG["bezug"]}, HEUTE)
    assert '<img' not in text and '[link](' not in text


def test_prompt_budget_explizit():
    daten = {"kandidaten": [dict(KANDIDAT, auszug="x" * 120000)], "fehler": []}
    prompt, gelesen = ws.text_prompt("Auftrag", daten)
    assert len(prompt) <= 120000 and gelesen == []
    assert daten["fehler"][0]["auswirkung"] == "1 Kandidaten nicht gelesen"
    assert '"kandidaten_nicht_gelesen": 1' in prompt


def test_chat_bericht_kein_github_limit():
    original = "a" * 40000 + "\n\n" + "b" * 40000
    assert ws.chat_ansicht(original, 0) == original


def test_merkmal_e2_roundtrip_mit_suchbegriffen():
    import worker_newsfeed as wn

    daten = {"kandidaten": [KANDIDAT], "fehler": [], "kontext": MELDUNG["bezug"], "suchbegriffe": [
        {"suchbegriff": "Agent orchestration", "bekannt": False},
        {"suchbegriff": "Tool permissions", "bekannt": True},
    ]}
    text = ws.render_textbericht(ANTWORT, daten, HEUTE)
    berichtstag = datetime.datetime.combine(HEUTE, datetime.time()).astimezone()
    jetzt = berichtstag.astimezone(datetime.timezone.utc)
    befund = {"fehler": []}
    urls, begriffe, seit = wn.gedaechtnis([{"body": text}], jetzt, befund)
    assert urls == {KANDIDAT["url"]}
    assert begriffe == {"agent orchestration", "tool permissions"}
    assert seit == jetzt - datetime.timedelta(hours=wn.MIN_FENSTER_STUNDEN)    # #2585 E8: Stufe 1 mindestens 24 Stunden
    assert befund["fehler"] == []


def test_merkmal_ueberlauf_laut():
    daten = {"kandidaten": [KANDIDAT], "fehler": [], "kontext": MELDUNG["bezug"],
             "suchbegriffe": [{"suchbegriff": "x" * 1000, "bekannt": False}] * 8}
    text = ws.render_textbericht(ANTWORT, daten, HEUTE)
    assert "Einträge nicht gespeichert" in text
    merkmal = text.split("<!-- worker-newsfeed: ", 1)[1].split(" -->", 1)[0]
    assert len(merkmal) <= 4000
    assert json.loads(merkmal)["urls"] == [KANDIDAT["url"]]


def test_chat_kopfzeile_textbericht_ohne_neue_faelle(umgebung):
    f = umgebung[1]
    f.antwort["drift"] = [{"text": "Widerspruch", "handlung": "Bitte entscheiden"}]
    rc, out = lauf(umgebung)
    assert rc == 0
    assert "HANDLUNGSBEDARF: siehe Bericht" in out and "neue Fälle" not in out
    assert ws.chat_ansicht("x", 1, gezaehlt=False) == "HANDLUNGSBEDARF: siehe Bericht\nx"
    assert ws.chat_ansicht("x", 2) == "HANDLUNGSBEDARF: 2 neue Fälle\nx"

# W11 (#2124): test_github_teile_kein_stilles_limit entfiel, Berichte gehen seit E2 nicht mehr als GitHub-Kommentar.


# ---- #2585 E7: Fehlerzeile gekappt, Apostroph ohne Muell ----

def _fehlerzeilen(out, quelle=None):
    """Zeilen unter "Offene Fehler"; die Attrappen-Umgebung ergaenzt eigene Stufen-Zeilen, daher Filter."""
    teil = out.split("## Offene Fehler", 1)[1].split("<!--", 1)[0]
    zeilen = [z for z in teil.splitlines() if z.startswith("- ")]
    return [z for z in zeilen if quelle is None or z.startswith("- " + quelle)]


MARKE_ENDE = re.compile(r"…\(gekürzt, (\d+) Zeichen\)$")


def test_e7_md_apostroph_und_neutralisierung():
    assert ws._md("Hans's x") == "Hans's x"
    roh = ws._md("<a>&b")
    assert "<a>" not in roh and "&b" not in roh and "&lt;a&gt;&amp;b" in roh.replace("\\", "")
    assert "&#x27;" not in ws._md("it's") and ws._md('"q"') == '"q"'


def test_e7_lange_fehlerzeile_hoechstens_300_zeichen_mit_marke(umgebung):
    f = umgebung[1]
    frei = "Zeile eins\nZeile zwei\r\n\tHans's Modelltext <b>&</b> " + "x" * 400 + "\x07"
    f.daten["fehler"] = [{"quelle": "Langtest", "grund": frei, "auswirkung": frei}]
    rc, out = lauf(umgebung)
    assert rc == 0
    zeilen = _fehlerzeilen(out, "Langtest")
    assert len(zeilen) == 1
    z = zeilen[0]
    assert len(z) <= 300 and z.startswith("- Langtest")
    treffer = MARKE_ENDE.search(z)
    assert treffer and int(treffer.group(1)) > 300
    assert not any(ord(c) < 32 for c in z)
    assert "&#x27;" not in out and "&\\#x27;" not in out


def test_e7_kurze_zeile_bleibt_unveraendert(umgebung):
    f = umgebung[1]
    f.daten["fehler"] = [{"quelle": "Quelle", "grund": "kurz", "auswirkung": "auch kurz"}]
    rc, out = lauf(umgebung)
    assert _fehlerzeilen(out, "Quelle") == ["- Quelle: kurz — auch kurz"]


@pytest.mark.parametrize("vorlauf", range(0, 8))
def test_e7_kuerzung_schneidet_keine_entitaet_durch(vorlauf):
    # "&" wird zu "&amp;"; die Kappgrenze wandert ueber die Entitaet.
    grenze = 300 - len("…(gekürzt, 999 Zeichen)")
    fuell = "a" * (grenze - len("- Q: ") - 8 + vorlauf)
    zeile = ws._fehlerzeile({"quelle": "Q", "grund": fuell + "&" * 40, "auswirkung": "x"})
    assert len(zeile) <= 300
    ohne_marke = MARKE_ENDE.sub("", zeile)
    assert not re.search(r"&[a-z]*$", ohne_marke)              # keine halbe Entitaet am Ende
    assert re.fullmatch(r"[^&]*(?:&amp;)*", ohne_marke)


def test_e7_kuerzung_laesst_keinen_verwaisten_backslash():
    for vorlauf in range(0, 6):
        zeile = ws._fehlerzeile({"quelle": "Q", "grund": "a" * (250 + vorlauf) + ".-" * 60, "auswirkung": "x"})
        ohne_marke = MARKE_ENDE.sub("", zeile)
        assert len(zeile) <= 300 and MARKE_ENDE.search(zeile)
        assert (len(ohne_marke) - len(ohne_marke.rstrip("\\"))) % 2 == 0


# ---- #2759 E4 / Beispiel 4: Relevanz nach Nutzen (Bezug im Kontext ODER Beobachtungs-Name im Quelltext) ----

BEOBACHTUNG = [{"name": "Claude Code", "aliasse": ["Claude-Code"]}, {"name": "Ollama", "aliasse": []}]


def render_daten(titel="Claude Code 2.1.319 Release", auszug="", url="https://example.org/release"):
    return {"kandidaten": [dict(KANDIDAT, titel=titel, auszug=auszug, url=url)], "fehler": [],
            "kontext": "Repo Beispiel, Ticket #1902", "beobachtung": BEOBACHTUNG}


def render_meldung(bezug, headline="Werkzeuggrenzen", block="direkt", warum_ks=MELDUNG["warum_ks"]):
    return {"meldungen": [dict(MELDUNG, bezug=bezug, headline=headline, block=block, warum_ks=warum_ks)],
            "drift": [], "wenig_los": False, "auffaelligkeiten": []}


@pytest.mark.parametrize("titel,auszug,url", [
    ("Claude Code 2.1.319 Release", "", "https://example.org/release"),
    ("Neue Version", "Claude Code bekommt Hooks.", "https://example.org/release"),
    ("Neue Version", "", "https://example.org/claude-code/releases"),
])
def test_beispiel_4_bezug_mit_beobachtungs_namen_im_quelltext_wird_gerendert(titel, auszug, url):
    daten = render_daten(titel, auszug, url)
    text = ws.render_textbericht(render_meldung("Claude Code"), daten, HEUTE)
    assert "### Werkzeuggrenzen" in text and daten["gerendert"] == 1
    assert "Meldung ohne tragenden Bezug" not in text


def test_beispiel_4_name_nur_in_der_headline_wird_verworfen():
    daten = render_daten(titel="Allgemeine KI-Neuigkeiten", auszug="Nichts Konkretes.")
    text = ws.render_textbericht(render_meldung("Claude Code", headline="Claude Code"), daten, HEUTE)
    assert "### Claude Code" not in text and daten["gerendert"] == 0
    assert "Meldung ohne tragenden Bezug im Kontext" in text


def test_beispiel_4_erfundener_bezug_ohne_treffer_wird_verworfen():
    daten = render_daten()
    text = ws.render_textbericht(render_meldung("Erfundenes Werkzeug"), daten, HEUTE)
    assert daten["gerendert"] == 0 and "Meldung ohne tragenden Bezug im Kontext" in text


def test_beispiel_4_bezug_nennt_anderes_werkzeug_als_der_quelltext_wird_verworfen():
    daten = render_daten()          # Quelltext nennt Claude Code, Bezug nennt Ollama
    text = ws.render_textbericht(render_meldung("Ollama"), daten, HEUTE)
    assert daten["gerendert"] == 0 and "Meldung ohne tragenden Bezug im Kontext" in text


def test_beispiel_4_kontext_treffer_gilt_weiter_ohne_beobachtung_im_quelltext():
    daten = render_daten(titel="Allgemein")
    text = ws.render_textbericht(render_meldung("Repo Beispiel"), daten, HEUTE)
    assert daten["gerendert"] == 1 and "### Werkzeuggrenzen" in text


def test_beispiel_4_idee_ohne_listen_bezug_wird_gerendert():
    # #2759 F2: "Neue Idee" braucht keinen tragenden Bezug; der Kandidat nennt keinen Listen-Namen.
    for bezug in ("", "Fremder Bezug ohne Deckung"):
        daten = render_daten(titel="Allgemein", auszug="Nichts Konkretes.")
        text = ws.render_textbericht(render_meldung(bezug, headline="Freie Idee", block="idee"), daten, HEUTE)
        assert "## Neue Idee" in text and "### Freie Idee" in text
        assert daten["gerendert"] == 1
        if bezug:
            assert "**Bezug:** Fremder Bezug ohne Deckung" in text
        else:
            assert "**Bezug:**" not in text
        assert "**Hinweis:** Idee, nicht geprüft" in text
        assert "Meldung ohne tragenden Bezug" not in text


@pytest.mark.parametrize("block", ["direkt", "indirekt"])
def test_beispiel_4_hinweis_nur_bei_idee(block):
    daten = render_daten()
    text = ws.render_textbericht(render_meldung("Claude Code", block=block), daten, HEUTE)
    assert "### Werkzeuggrenzen" in text and daten["gerendert"] == 1
    assert "Idee, nicht geprüft" not in text


def test_beispiel_5_idee_ohne_begruendung_zaehlt_als_fehler():
    # #2759 F2: ein nichtleeres warum_ks ohne Buchstabe/Ziffer wird nicht gerendert.
    daten = render_daten(titel="Allgemein", auszug="Nichts Konkretes.")
    text = ws.render_textbericht(render_meldung("", headline="Freie Idee", block="idee", warum_ks="-"), daten, HEUTE)
    assert "### Freie Idee" not in text and daten["gerendert"] == 0
    assert "Idee ohne Begründung" in text and "1 Meldung nicht gerendert: k1" in text


def test_beispiel_5_leere_begruendung_bricht_schema_laut_ab():
    # #2759 F2: das leere Feld weist die bestehende Schema-Pruefung ab, kein neuer Code.
    antwort = dict(ANTWORT, meldungen=[dict(MELDUNG, block="idee", bezug="", warum_ks="")])
    with pytest.raises(ws.WorkerFehler, match="Meldung ohne Pflichtfeld \\(inklusive bezug\\)"):
        ws.pruefe_textantwort(json.dumps(antwort), [dict(KANDIDAT)])


def test_beispiel_5_idee_mit_ungueltiger_quelle_bleibt_verworfen():
    daten = render_daten(titel="Allgemein", auszug="Nichts Konkretes.")
    daten["kandidaten"][0]["url"] = ""
    text = ws.render_textbericht(render_meldung("", headline="Freie Idee", block="idee"), daten, HEUTE)
    assert daten["gerendert"] == 0 and "Meldung ohne gueltige Quelle/Link" in text


def test_e4_text_prompt_traegt_beobachtung_und_neue_bezug_regel():
    prompt, _ = ws.text_prompt("Auftrag", render_daten())
    assert '"beobachtung": ["Claude Code", "Ollama"]' in prompt
    assert "oder der Name eines beobachteten Werkzeugs" in prompt and "uebernimm ihn woertlich" not in prompt
    assert "Fuer block idee ist bezug frei" in prompt
    assert "warum_ks nennt, warum der Fund KS" in prompt
