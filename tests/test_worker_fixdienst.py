"""W-FIX-8 #4829: F01-F15, offline; Grenzen und Fehler je Test im Docstring.

Naechste Bestandstests: test_worker_start (Kopf/Klartext), test_wackler_w4_beispiele
(Meldeweg), test_herzschlag (Zustellung). Neu: wecken und dauerhafter Grundstand.
Keine echten Fremdaufrufe; die Herzschlag-Welt ersetzt gh/orca durch Attrappen.
"""
import datetime
import importlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
KOPF = """---
routine: fixdienst
skript: scripts/worker_fixdienst.py
modell: nein
meldeziel: 4565
{wecken}---
"""


@pytest.fixture
def ws():
    return importlib.import_module("worker_start")


@pytest.fixture
def fa(monkeypatch):
    # Der vorgeschriebene Adapter-Import veraendert sys.path; H4: danach zurueckbauen.
    import sys
    monkeypatch.setattr(sys, "path", list(sys.path))
    return importlib.import_module("worker_fixdienst")


@pytest.fixture
def fort(tmp_path):
    mod = importlib.import_module("test_worker_start")
    return mod.ort.__wrapped__(tmp_path)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    mod = importlib.import_module("test_herzschlag")
    return mod.Welt(tmp_path, monkeypatch)


def bericht(kennungen=("A", "B", "C")):
    def akte(k):
        return {"gesamt": len(k) + 2, "geloest": 2, "abgezogen": 0,
                "unsortiert": len(k), "unsortiert_kennungen": list(k)}
    return {
        "stand": {"origin_main": "abc123", "kopf": "def456"},
        "akten": {"graph": akte(kennungen), "ticketweg": akte([]), "fremdrepo": akte([])},
        "ausfall": {"zeilen": 27, "ohne_bild": 7, "je_tag": [
            {"tag": "2026-12-17", "zeilen": 27, "ohne_bild": 7, "doppel": 2, "bereinigt": 25}],
            "mittel_je_tag": {"roh": 27, "bereinigt": 25, "ohne_bild": 7}},
        "fix_tickets": {"anzahl": 0, "liste": [], "abgezogen": []},
        "park_treffer": [], "triage": {"ungueltig": []},
        "gesamt_unsortiert": {"akten": len(kennungen), "fix_tickets": 0,
                              "ausfall_ohne_bild": 7, "summe": len(kennungen) + 7},
        "luecken": ["andere Rechner: nicht gezaehlt"],
    }


@pytest.fixture
def laufen(ws, fa, fort):
    base = importlib.import_module("test_worker_start").Fake
    (fort / "scripts" / "worker_fixdienst.py").write_text("# x", encoding="utf-8")

    class FixFake(base):
        def __init__(self, daten, wecken, fehler):
            super().__init__(fort, modell="nein")
            self.daten, self.wecken, self.fehler = daten, wecken, fehler
            self.stand = None

        def git(self, *args):
            if args[:1] == ("show",):
                return KOPF.format(wecken="wecken: ja\n" if self.wecken else "")
            return super().git(*args)

        def festes_skript(self, skript_pfad, nur_pruefen, stand=None, **kw):
            self.stand = stand
            if self.fehler:
                raise ws.WorkerFehler("endete mit Exit 1: ABBRUCH: GitHub nicht erreichbar")
            return fa.adaptieren(self.daten, stand)

    def lauf(daten=None, *, wecken=True, tag=0, fehler=False):
        fake = FixFake(bericht() if daten is None else daten, wecken, fehler)
        chat = []
        rc = ws.starten("fixdienst", root=fort, main_root=fort, aussen=fake,
                        heute=datetime.date(2026, 12, 18) + datetime.timedelta(days=tag),
                        ausgabe=chat.append)
        return rc, "\n".join(chat), fake
    return lauf


def kommentar(laufen, wecken=True):
    assert laufen(wecken=wecken)[0] == 0
    rc, chat, f = laufen(bericht("ABCDE"), wecken=wecken, tag=1)
    assert rc == 0, chat
    assert len(f.ticket_kommentare) == 1
    assert f.ticket_kommentare[0][0] == "4565"
    return f.ticket_kommentare[0][1], f


def neue_liste(text):
    return text.split("Neue Fälle:\n", 1)[1].split("\n\n", 1)[0].splitlines()


def test_kopf_wecken_schalter(ws):
    """F01: falsche/ wirkungslose Schalter abweisen; nicht: Meldungswortlaut."""
    normal = KOPF.format(wecken="")
    assert "wecken" not in ws.auftrag_parsen(normal, "fixdienst")
    for wert in ("nein", "ja"):
        assert ws.auftrag_parsen(KOPF.format(wecken=f"wecken: {wert}\n"), "fixdienst")["wecken"] == wert
    ja = KOPF.format(wecken="wecken: ja\n")
    for kaputt in [KOPF.format(wecken="wecken: vielleicht\n"),
                   ja.replace("meldeziel: 4565\n", ""),
                   ja.replace("modell: nein", "modell: ja\nurteile: ja"),
                   ja.replace("modell: nein", "modell: ja\nbericht: text")]:
        with pytest.raises(ws.WorkerFehler):
            ws.auftrag_parsen(kaputt, "fixdienst")


def test_wecken_ja_erste_zeile_handlungsbedarf(laufen):
    """F02: falscher Kommentar-Kopf; nicht: restliches Layout."""
    text, _ = kommentar(laufen)
    assert text.splitlines()[0] == "HANDLUNGSBEDARF: 2 neue Fälle"


def test_ohne_wecken_kommentar_byte_gleich(laufen, ws):
    """F03: Bestandskommentar geaendert; nicht: Wackler-Sondertexte."""
    text, f = kommentar(laufen, False)
    body = f.laeufe[-1]["body"]
    daten = importlib.import_module("worker_fixdienst").adaptieren(bericht("ABCDE"), f.stand)
    erwartet = (ws.chat_ansicht(body, 0) + "\n\nNeue Fälle:\n- D\n- E\n\n"
                + ws.faelle_merkmal("fixdienst", daten["melden"]))
    assert text == erwartet
    assert text.startswith("fixdienst · Lauf")


def test_herzschlag_maschine_nur_ohne_wecken(laufen, ws):
    """F04: Wecktext gefiltert/Bestand geweckt; nicht: Workflow-PowerShell."""
    hz = importlib.import_module("herzschlag")
    text, f = kommentar(laufen)
    assert hz._ist_maschine(text) is False
    assert hz._ist_maschine(ws.chat_ansicht(f.laeufe[-1]["body"], 0)) is True
    rc, chat, g = laufen(bericht("ABCDEFG"), wecken=False, tag=2)
    assert rc == 0, chat
    assert hz._ist_maschine(g.ticket_kommentare[0][1]) is True
    assert hz._ist_maschine("wackler · Lauf 2026-12-18 · vorheriger Lauf keiner") is True


def test_zustellung_gesendet_mit_attrappe(laufen, welt, monkeypatch):
    """F05: nicht zugestellt trotz Sitzung; nicht: echtes Orca/Sitzungszuordnung."""
    hz = importlib.import_module("herzschlag")
    text, _ = kommentar(laufen)
    (welt.worktrees / "4565").mkdir()
    from types import SimpleNamespace
    # Prozessgrenze ersetzen, echte Sitzungswahl und Zustellung bleiben im Ablauf.
    monkeypatch.setattr(hz, "_lauf", lambda *a: SimpleNamespace(
        stdout=welt.agenten_datei.read_text(encoding="utf-8")))
    gesendet = []
    monkeypatch.setattr(hz, "_orca_senden", lambda *a: gesendet.append(a))
    args = {"ticket": "4565", "kommentar_id": "401", "url": "https://example.test/401",
            "erstellt": "2026-12-01T12:00:00Z", "autor": "chef", "text": text}
    assert hz.kommentar_zustellen(**args) == (0, "gesendet")
    assert len(gesendet) == 1
    assert welt.zeilen()[-1]["ergebnis"] == "gesendet"
    welt.agenten([])
    assert hz.kommentar_zustellen(**dict(args, kommentar_id="402")) == (0, "keine_sitzung")
    assert welt.zeilen()[-1]["ergebnis"] == "keine_sitzung"
    assert len(gesendet) == 1


def test_nur_neues_zwei_neue_kennungen(laufen):
    """F06: alte statt zwei neuer Kennungen/Gesamtzahl; nicht: Reihenfolge."""
    text, _ = kommentar(laufen)
    assert set(neue_liste(text)) == {"- D", "- E"}
    assert "summe=12" in text
    assert all("- " + alt not in text for alt in "ABC")


def test_nichts_neues_kein_kommentar_zahlen_in_ablage(laufen):
    """F07: Leerlauf kommentiert/Zahlen fehlen; nicht: Block-Kuerzung grosser Texte."""
    assert laufen()[0] == 0
    rc, chat, f = laufen(tag=1)
    assert rc == 0 and f.ticket_kommentare == []
    assert "summe=10" in f.laeufe[-1]["body"]
    assert "summe=10" in chat.split("ERGEBNIS · fixdienst", 1)[1]
    rc, _, g = laufen(bericht("ABCD"), tag=2)
    assert rc == 0 and len(g.ticket_kommentare) == 1


def test_zaehlfehler_laut_kein_kommentar(fa, laufen, capsys):
    """F08: halbe Zahlen/stiller Fehler; nicht: echter gh-Ausfall."""
    zf = importlib.import_module("fixdienst_zaehlen").ZaehlFehler

    def kaputt():
        raise zf("GitHub nicht erreichbar")
    assert fa.main(["--json"], zaehlen=kaputt) == 1
    out = capsys.readouterr()
    assert out.out == "" and out.err.startswith("ABBRUCH:")
    rc, chat, f = laufen(fehler=True)
    assert rc == 1 and chat.startswith("FEHLER · fixdienst")
    assert f.ticket_kommentare == [] and [x["art"] for x in f.laeufe] == ["fehler"]
    assert "ABBRUCH:" in f.laeufe[-1]["body"]


def test_adapter_melden_form(fa, ws):
    """F09: Kennungen, Abzug, Duplikate, Sortierung falsch; nicht: Text-Wortlaut."""
    b = bericht()
    b["akten"]["ticketweg"]["unsortiert_kennungen"] = ["A"]
    b["fix_tickets"].update(liste=[{"nummer": 42, "titel": "Neu"}, {"nummer": 43, "titel": "Alt"}],
                            abgezogen=[43], anzahl=2)
    b["park_treffer"] = [{"gruppe": "park", "altbestand": 9,
                           "treffer": [{"datei": "a.md", "wort": "Fix", "zeilen": [8]},
                                       {"datei": "a.md", "wort": "Bug", "zeilen": [9]}]}]
    d = fa.adaptieren(b, {"grundstand": "[]"})
    assert [f["kennung"] for f in d["melden"]] == ["#42", "A", "B", "C", "park · a.md"]
    assert all(set(f) == {"kennung", "art", "text"} for f in d["melden"])
    assert {f["art"] for f in d["melden"]} == {"akte", "fix_ticket", "park"}
    assert all(name in d["melden"][1]["text"] for name in ("graph", "ticketweg"))
    assert "Neu" in d["melden"][0]["text"]
    assert all(t in d["melden"][-1]["text"] for t in ("Fix", "Bug", "8", "9"))
    ws.pruefe_ergebnis(d)


def test_adapter_warnungen_luecken_klartext(fa):
    """F10: Warnung/Luecke/Zahlen fehlen; nicht: Wortlaut."""
    b = bericht()
    b["triage"]["ungueltig"] = [{"kommentar": 123, "zeile": "Triage kaputt"}]
    b["akten"]["graph"]["unsortiert"] = 5
    d = fa.adaptieren(b)
    assert d["warnungen"] == [{"text": "Triage-Zeile ungueltig (Kommentar 123): Triage kaputt"}]
    text = d["klartext"]
    assert "summe=10" in text and "unsortiert=5" in text
    assert "LUECKE: andere Rechner: nicht gezaehlt" in text
    assert "LUECKE: Akte graph: 2 unsortierte Bloecke ohne Kennung, nicht einzeln gemeldet" in text
    assert all(w in text for w in ("abc123", "def456", "aelter", "2026-12-17", "mittel", "27", "25"))
    assert "A, B, C" not in text


def test_adapter_cli_json_nur_lesend(fa, capsys, monkeypatch):
    """F11: eigenes IO/CLI-Form; nicht: gh. Grundstand-Vertrag praezisiert alte F11-Zeile:
    fuenf Schluessel, --stand wird angenommen (F15); nicht vier/abgewiesen.
    """
    import builtins
    import subprocess
    original = builtins.open

    def offen(file, mode="r", *a, **kw):
        assert not any(c in mode for c in "wax+")
        return original(file, mode, *a, **kw)

    def verboten(*a, **kw):
        pytest.fail("Adapter darf keinen Prozess starten")
    monkeypatch.setattr(builtins, "open", offen)
    monkeypatch.setattr(subprocess, "run", verboten)
    for args in (["--json"], ["--json", "--nur-pruefen"],
                 ["--json", "--stand", '{"grundstand":"[]"}']):
        assert fa.main(args, zaehlen=lambda: bericht()) == 0
        out = capsys.readouterr()
        assert out.err == "" and out.out.isascii()
        assert set(json.loads(out.out)) == {"melden", "uebersprungen", "warnungen", "klartext", "staende"}
    for args in (["--unbekannt"], ["--stand"]):
        with pytest.raises(SystemExit) as exc:
            fa.main(args, zaehlen=verboten)
        assert exc.value.code == 2


def test_klartext_zweig_nur_mit_feld(ws):
    """F12: neuer Text ignoriert/Bestand veraendert; nicht: alle Routinen-Texte."""
    d = {"geraeumt": [], "uebersprungen": [], "warnungen": [], "melden": []}
    assert ws.klartext_bericht(d, [], 0) == "Nichts geräumt."
    assert ws.klartext_bericht(dict(d, klartext="Nur Zahlen"), [], 0) == "Nur Zahlen"
    assert ws.klartext_bericht(dict(d, klartext=None), [], 0) == "Nichts geräumt."
    alt = dict(d)
    del alt["geraeumt"]
    assert ws.klartext_bericht(alt, [], 0) == json.dumps(
        dict(alt, neu=[], bereits_gemeldet=0), ensure_ascii=False, indent=2)


def test_echte_dateien_fixdienst(ws):
    """F13: Auftrag/Zeitplan unverdrahtet; nicht: installierte Windows-Aufgabe."""
    kopf = ws.auftrag_parsen((REPO / "docs/worker/fixdienst.md").read_text(encoding="utf-8"), "fixdienst")
    assert kopf["routine"] == "fixdienst" and kopf["skript"] == "scripts/worker_fixdienst.py"
    assert (REPO / kopf["skript"]).is_file()
    assert [kopf[k] for k in ("modell", "meldeziel", "wecken")] == ["nein", "4565", "ja"]
    assert "bot" not in kopf
    wt = importlib.import_module("worker_tafel")
    plan = wt.zeitplan_lesen(REPO / "docs/worker/zeitplan.json")
    r = next(r for r in plan["routinen"] if r["routine"] == "fixdienst")
    assert r["cron"] == "30 6 * * *" and r["gruppe"] == "system" and r["aktiv"] is True
    # #5064: Orca-Bot statt Windows-Aufgabe; Zuordnung jetzt explizit pruefen.
    assert r["bot"] == "ks-waechter" and r["befehl"].endswith('worker_start.py" fixdienst')


def test_task_xml_fixdienst():
    """F14: XML/Trigger/Pfad falsch; nicht: schtasks-Annahme."""
    text = (REPO / "docs/worker/fixdienst.task.xml").read_text(encoding="utf-8")
    task = ET.fromstring(text)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert task.findtext(".//t:ScheduleByDay/t:DaysInterval", namespaces=ns) == "1"
    assert task.findtext(".//t:StartBoundary", namespaces=ns).endswith("T06:30:00")
    assert task.findtext(".//t:Arguments", namespaces=ns) == "scripts/worker_start.py fixdienst"
    assert task.findtext(".//t:ExecutionTimeLimit", namespaces=ns) == "PT0S"
    assert text.count("<WorkingDirectory>{KS_SYSTEM_ORT}\\Bau_System</WorkingDirectory>") == 1
    assert "KS-Worker-fixdienst" in text
    import re
    # V7: Laufwerksgrenze ergaenzt: XML-Namespace http:// ist kein Laufwerk.
    assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", text)


def test_erstlauf_grundstand_dann_nur_neues(laufen, fa, capsys):
    """F15: Erstlauf meldet/Stand kaputt wird neu gesetzt; nicht: reale Merkzettelgroesse."""
    rc, chat, f = laufen()
    assert rc == 0 and f.ticket_kommentare == []
    wa = importlib.import_module("worker_ablage")
    assert wa.faelle_lesen("fixdienst") == []
    assert f.laeufe[-1]["art"] == "bericht"
    assert "Erstlauf: Grundstand 3 unsortiert, nicht einzeln gemeldet" in chat
    assert "worker-stand: fixdienst" in f.laeufe[-1]["body"]
    rc, chat, g = laufen(bericht("ABCDE"), tag=1)
    assert rc == 0 and len(g.ticket_kommentare) == 1
    assert neue_liste(g.ticket_kommentare[0][1]) == ["- D", "- E"]
    assert g.ticket_kommentare[0][1].startswith("HANDLUNGSBEDARF: 2 neue Fälle\n")
    rc, chat, h = laufen(bericht("ABCDE"), tag=2)
    assert rc == 0 and h.ticket_kommentare == [] and h.stand == g.stand
    assert "Erstlauf:" not in chat
    for stand in ("kaputt", "[]", "null", "{}", '{"grundstand":null}',
                  '{"grundstand":"{}"}', '{"grundstand":"[1]"}', '{"grundstand":"kaputt"}'):
        capsys.readouterr()
        assert fa.main(["--json", "--stand", stand], zaehlen=lambda: bericht()) == 1
        out = capsys.readouterr()
        assert out.out == "" and out.err.strip() == "ABBRUCH: Grundstand unlesbar"
