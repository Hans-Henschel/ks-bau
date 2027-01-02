"""RV-4-W2-3 (#4646): Fern-Weg des Rechner-Abgleichs (ist_fern) mit Ersatz-Orca.

Der Ersatz spielt `orca` nach den Messungen von Bau-Schritt 0 (docs/belege/rechnerverbund/rv4_w2/bau_schritt0_w2-3.md):
`mcp list`, `repo list`, `terminal create|read|close` als JSON mit ok/result/error.code; Cursor sind Text; die
Endmarke kommt als ganze Zeile, `status` bleibt `running`; das Echo des langen Befehls kommt vorne abgeschnitten.
Kein echtes orca, winget oder powershell wird gestartet. Gezaehlt werden Leseaufrufe, nie gewartet (time.sleep ist
ersetzt, der Ersatz bricht nach MAX_LESUNGEN laut ab).
"""
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import ks_abgleich_rechner as kar
from scripts.start_hilfe import verborgen_kwargs
import orca_ticket  # noqa: E402  (scripts/ liegt nach dem Import oben auf sys.path)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein Test fuehrt den mitgesendeten Quelltext als echten python -c Prozess aus (subprocess.run); die uebrigen laufen mit Ersatz-Orca im Speicher",
    zustaendig="#4646",
)

WURZEL = Path(__file__).resolve().parents[1]
# Der Test mit dem echten Quelltext-Lauf nimmt den Ersatz vorher mit monkeypatch.undo() zurueck (kein Alias auf subprocess.run).
ENV = "testmini"
KLON = "C:/ks/Test_Klon"
GEHEIM = "GEHEIM-PLATZHALTER-4646"
MAX_LESUNGEN = 12
ABGELEHNT = "remote_runtime_unavailable"

SOLL = {
    "schichten": {
        "grund": {"programme": [{"id": "programm:Git.Git", "soll": "vorhanden", "quelle": "q"}], "pfade": []},
        "verbund": {"mcp": [{"id": "mcp:fal", "soll": "vorhanden", "quelle": "q"}],
                    "routinen": [{"id": "routine:KS-A", "soll": "vorhanden", "quelle": "q"}],
                    "anmeldungen": [{"id": "anmeldung:gh", "soll": "vorhanden", "quelle": "q"}]},
    },
    "rechner": {ENV: {
        "pfade": [{"id": "pfad:klon", "art": "ordner", "soll": KLON, "quelle": "q"}],
        "einstellungen": [{"id": "einstellung:autoCompactWindow", "soll": 1, "quelle": "q"}],  # ohne ort: keine Frage moeglich
    }},
}
IDS = ["programm:Git.Git", "mcp:fal", "routine:KS-A", "anmeldung:gh", "pfad:klon", "einstellung:autoCompactWindow"]
IST_ZEILEN = [
    {"id": "programm:Git.Git", "ist": "vorhanden", "lage": "gemessen", "hinweis": None},
    {"id": "routine:KS-A", "ist": "fehlt", "lage": "gemessen", "hinweis": None},
    {"id": "anmeldung:gh", "ist": "Anmeldung offen", "lage": "gemessen", "hinweis": "gh: nicht angemeldet oder nicht pruefbar"},
    {"id": "pfad:klon", "ist": None, "lage": "nicht_messbar", "hinweis": "Pfad nicht pruefbar"},
]


def ok(result):
    return 0, {"id": "x", "ok": True, "result": result, "_meta": {"runtimeId": GEHEIM}}


def fehler(code=ABGELEHNT, exit_=1):
    return exit_, {"id": "x", "ok": False, "error": {"code": code, "message": "Fremdtext " + GEHEIM}, "_meta": {"runtimeId": None}}


def term(tail, status="running", cursor="1"):
    return {"handle": "term-1", "status": status, "tail": tail, "truncated": False, "limited": False,
            "oldestCursor": "0", "nextCursor": cursor, "latestCursor": cursor, "returnedLineCount": len(tail),
            "source": "stream", "title": GEHEIM}


def ist_zeile(eintraege=None):
    return kar.IST_MARKE + " " + json.dumps(IST_ZEILEN if eintraege is None else eintraege)


def echo(o):
    return ["PS C:\\ks\\Test_Klon> " + o.befehl, o.befehl]


def lesungen_gut(zusatz=()):
    """Erste Lesung ohne Zeilen, zweite mit Echo, Ist-Zeile und Endmarke; status bleibt running (Bau-Schritt 0)."""
    return [term([], cursor="7"),
            lambda o: term(echo(o) + list(zusatz) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"], cursor="12")]


class Prozess:
    """Attrappe fuer subprocess.Popen: fester Exit-Code, stdout nur bei PIPE (als BytesIO)."""

    def __init__(self, argv, code, roh, kw):
        self.args = argv
        self.returncode = code
        self.stdout = io.BytesIO(roh or b"") if kw.get("stdout") == subprocess.PIPE else None

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        pass


class Orca:
    """Ersatz fuer subprocess.Popen. Jeder Handler: Tupel (exit, Objekt oder Text), Ausnahme (wird geworfen) oder
    Funktion f(orca, args) -> eines von beiden. `lesungen`: Liste je Lesung (Term-Dict, Funktion f(orca), Tupel
    oder Ausnahme); eine Lesung ueber die Liste hinaus bricht laut ab."""

    def __init__(self, monkeypatch, mcp=None, repo=None, create=None, lesungen=None, close=None):
        self.aufrufe = []
        self.befehl = None
        self.lesungen = 0
        self.liste = lesungen_gut() if lesungen is None else list(lesungen)
        gutes_repo = ok({"repos": [
            {"id": "r0", "path": "C:/fremd/" + GEHEIM, "gitRemoteIdentity": {"canonicalKey": "github.com/anderer/" + GEHEIM}},
            {"id": "r1", "path": KLON, "gitRemoteIdentity": {"canonicalKey": orca_ticket.KS_KENNUNG}, "extra": GEHEIM}]})
        self.handler = {
            ("mcp", "list"): ok({"servers": [{"id": GEHEIM, "name": "fal", "transport": GEHEIM, "pluginKey": GEHEIM,
                                              "agentsOff": [GEHEIM]}]}) if mcp is None else mcp,
            ("repo", "list"): gutes_repo if repo is None else repo,
            ("terminal", "create"): ok({"terminal": {"handle": "term-1", "title": GEHEIM, "ptyId": GEHEIM}}) if create is None else create,
            ("terminal", "close"): ok({"close": {"handle": "term-1", "ptyKilled": True, "x": GEHEIM}}) if close is None else close,
        }
        monkeypatch.setattr(subprocess, "Popen", self)

    def __call__(self, argv, **kw):
        args = list(argv)
        assert args[0] == "orca" and args[-1] == "--json", args
        args = args[1:-1]
        self.aufrufe.append((args, kw))
        art = tuple(args[:2])
        if art == ("terminal", "create"):
            self.befehl = args[args.index("--command") + 1]
        if art == ("terminal", "read"):
            n = self.lesungen
            self.lesungen += 1
            assert n < MAX_LESUNGEN, "Ersatz: zu viele Lesungen (endlose Schleife)"
            assert n < len(self.liste), "Ersatz: keine weitere Lesung vorgesehen"
            antwort = self.liste[n]
            if callable(antwort):
                antwort = antwort(self)
            if isinstance(antwort, dict):
                antwort = ok({"terminal": antwort})
        else:
            antwort = self.handler[art]
            if callable(antwort):
                antwort = antwort(self, args)
        if isinstance(antwort, BaseException):
            raise antwort
        code, obj = antwort
        text = obj if isinstance(obj, str) else json.dumps(obj)
        return Prozess(argv, code, text.encode("utf-8"), kw)

    def arten(self):
        return [tuple(a[:2]) for a, _ in self.aufrufe]

    def schliessen(self):
        return [a for a, _ in self.aufrufe if a[:2] == ["terminal", "close"]]

    def cursor(self):
        return [a[a.index("--cursor") + 1] for a, _ in self.aufrufe if a[:2] == ["terminal", "read"]]


@pytest.fixture(autouse=True)
def welt(monkeypatch):
    """Keine echte Pause, kein echtes config/rechner.json (klon_pfad() liest es); gibt die Liste der Pausen zurueck."""
    pausen = []
    monkeypatch.setattr(kar.time, "sleep", lambda s: pausen.append(s))
    monkeypatch.setattr(orca_ticket, "lade_rechner", lambda *a, **k: {})
    return pausen


def lauf():
    return kar.ist_fern(SOLL, ENV, orca_befehl=["orca"])


def ist(erg):
    return {z["id"]: z["ist"] for z in erg["ist"]}


def lagen(erg):
    return {z["id"]: z["lage"] for z in erg["ist"]}


def nur_mcp_gemessen(erg):
    """Scheitert der Terminal-Teil: MCP-Zeile bleibt gemessen, alle uebrigen sind nicht messbar, nie fehlt/gleich."""
    assert erg["zustand"] == "nicht_messbar"
    assert ist(erg) == {"mcp:fal": "vorhanden", **{i: None for i in IDS if i != "mcp:fal"}}
    assert lagen(erg) == {"mcp:fal": "gemessen", **{i: "nicht_messbar" for i in IDS if i != "mcp:fal"}}


def test_fern_nicht_erreichbar_vor_terminal(monkeypatch):
    # Faengt: razer ohne Antwort als "nicht messbar" oder gar "gleich"; Terminal-Anlage trotz unerreichbarem Rechner;
    # Fehlercode aus dem Text statt aus error.code (Exit 0 mit ok:false zaehlt ebenso).
    for mcp in (fehler(), fehler(exit_=0)):
        orca = Orca(monkeypatch, mcp=mcp)
        erg = lauf()
        assert erg["zustand"] == "nicht_erreichbar" and erg["befehl_laenge"] is None
        assert set(lagen(erg).values()) == {"nicht_erreichbar"} and set(ist(erg).values()) == {None}
        assert sorted(z["id"] for z in erg["ist"]) == sorted(IDS)
        assert orca.arten() == [("mcp", "list")]  # kein Klon, kein Terminal
        assert orca.aufrufe[0][0] == ["mcp", "list", "--environment", ENV]
        assert erg["warnungen"] == []


def test_fern_mcp_fehler_nicht_messbar(monkeypatch):
    # Faengt: jeder andere Fehler als remote_runtime_unavailable als "nicht erreichbar"; Suche des Codes im Meldungstext;
    # nicht startbares orca oder kein JSON als Urteil.
    in_text = (1, {"ok": False, "error": {"code": "andere_ursache", "message": ABGELEHNT}})
    for mcp in ((0, "kein json"), in_text, OSError("orca weg"), ok({}), ok({"servers": [{"id": "ohne name"}]}), fehler("x", exit_=0)):
        orca = Orca(monkeypatch, mcp=mcp)
        erg = lauf()
        assert erg["zustand"] == "nicht_messbar", mcp
        assert set(ist(erg).values()) == {None} and set(lagen(erg).values()) == {"nicht_messbar"}
        assert erg["hinweis"] is None or GEHEIM not in erg["hinweis"]
        assert ("terminal", "create") not in orca.arten()


def test_fern_marke_und_ist_zeile_ergibt_ist(monkeypatch, welt):
    # Faengt: Urteil ohne die Ist-Zeile des Zielrechners; MCP-Zeile nicht aus mcp list; Reihenfolge Erreichbarkeit,
    # Klon, Terminal, Lesen, Schliessen; Cursor nicht als Text weitergereicht; Schleife ohne Pause oder mit Zeitkappe.
    orca = Orca(monkeypatch)
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["hinweis"] is None and erg["warnungen"] == []
    assert ist(erg) == {"programm:Git.Git": "vorhanden", "mcp:fal": "vorhanden", "routine:KS-A": "fehlt",
                        "anmeldung:gh": "Anmeldung offen", "pfad:klon": None, "einstellung:autoCompactWindow": None}
    assert lagen(erg)["programm:Git.Git"] == "gemessen" and lagen(erg)["pfad:klon"] == "nicht_messbar"
    assert lagen(erg)["einstellung:autoCompactWindow"] == "nicht_messbar"  # keine Frage moeglich: nie "nicht erhoben" als Wert
    assert erg["befehl_laenge"] == len(orca.befehl)
    assert orca.arten() == [("mcp", "list"), ("repo", "list"), ("terminal", "create"), ("terminal", "read"),
                            ("terminal", "read"), ("terminal", "close")]
    assert orca.aufrufe[0][0] == ["mcp", "list", "--environment", ENV]
    create = orca.aufrufe[2][0]
    assert create[:8] == ["terminal", "create", "--environment", ENV, "--worktree", "path:" + KLON, "--shell", "powershell.exe"]
    assert orca.cursor() == ["0", "7"]  # nextCursor der ersten Lesung wird als Text weitergereicht
    assert orca.schliessen() == [["terminal", "close", "--environment", ENV, "--terminal", "term-1"]]
    assert welt == [kar.FERN_LESEPAUSE_S] == [0.5]  # genau eine Pause zwischen zwei Lesungen
    for _, kw in orca.aufrufe:
        assert kw["stdin"] is subprocess.DEVNULL and "timeout" not in kw
        assert kw.get("creationflags") == verborgen_kwargs().get("creationflags")


@pytest.mark.parametrize("tail,grund", [
    ([ist_zeile(), "KS_ABGLEICH_EXIT 1"], "Exit 1 mit Ist-Zeile"),
    (["KS_ABGLEICH_EXIT 0"], "Exit 0 ohne Ist-Zeile"),
    ([ist_zeile(), ist_zeile(), "KS_ABGLEICH_EXIT 0"], "zwei Ist-Zeilen"),
    ([ist_zeile()], "Ist-Zeile ohne Marke (beendet)"),
])
def test_fern_nur_exit_null_und_genau_eine_ist_zeile(monkeypatch, tail, grund):
    # Faengt: Ergebnis aus einer Ist-Zeile trotz Exit != 0, ohne Marke, ohne oder mit mehreren Ist-Zeilen.
    status = "exited" if "ohne Marke" in grund else "running"
    orca = Orca(monkeypatch, lesungen=[term(tail, status=status)])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert len(orca.schliessen()) == 1, grund


def test_fern_sammler_scheitert_terminal_laeuft(monkeypatch, welt):
    # Faengt: Warten auf das Ende des Terminals statt auf die Marke (der Terminal bleibt running); Sammler-Fehler als
    # "fehlt"/"gleich"; mehr als die letzten 4 Ausgabe-Zeilen im Hinweis; Marke im Hinweis; nicht geschlossenes Terminal.
    zeilen = ["Traceback (most recent call last):"] + ["Zeile %d" % i for i in range(1, 6)] + ["ImportError: kein Modul"]
    orca = Orca(monkeypatch, lesungen=[term(zeilen + ["KS_ABGLEICH_EXIT 2"], status="running")])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert orca.lesungen == 1 and welt == []  # die Schleife endet an der Marke, ohne weitere Lesung oder Pause
    # Fremdtext-Verbot: der Hinweis nennt nur Fall, Exit-Code und Zahl der Ausgabe-Zeilen (7 ohne Marke), nie eine Zeile daraus.
    assert erg["hinweis"] == "Sammler ohne Ergebnis (Exit 2, 7 Zeilen Ausgabe)"
    assert len(orca.schliessen()) == 1 and erg["warnungen"] == []


def test_fern_terminal_beendet_ohne_marke(monkeypatch, welt):
    # Faengt: Ende des Terminals ohne Marke als Ergebnis; endlose Schleife bei status != running.
    orca = Orca(monkeypatch, lesungen=[term([], cursor="0"), term(["irgendeine Zeile"], status="exited", cursor="3")])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert "Endmarke" in erg["hinweis"] and orca.lesungen == 2 and len(welt) == 1
    assert len(orca.schliessen()) == 1


def test_fern_echo_zaehlt_nicht(monkeypatch):
    # Faengt: Echo des Befehls als Marke, als Ist-Zeile oder im Fehler-Hinweis; Marke, die nicht die ganze Zeile ist.
    stoer = ['finally { Write-Output ("KS_ABGLEICH_EXIT " + $ksExit) } }', "x KS_ABGLEICH_EXIT 0",
             "PS C:\\ks\\Test_Klon> KS_ABGLEICH_EXIT 0", "KS_ABGLEICH_EXIT 0 und mehr"]
    # (a) nur Echo und Stoerzeilen, Terminal endet: keine Marke gilt
    orca = Orca(monkeypatch, lesungen=[lambda o: term(echo(o) + stoer, status="exited")])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert "Endmarke" in erg["hinweis"]
    # (b) echte Marke Exit 0, aber keine Ist-Zeile: das Echo erscheint nicht im Hinweis
    orca = Orca(monkeypatch, lesungen=[lambda o: term(echo(o) + ["echte Ausgabe", "KS_ABGLEICH_EXIT 0"])])
    erg = lauf()
    nur_mcp_gemessen(erg)
    # Fremdtext-Verbot: nur die Zahl (1 echte Zeile, das Echo zaehlt nicht), nie der Text der Zeile.
    assert erg["hinweis"] == "Sammler ohne Ergebnis (0 Ist-Zeilen, 1 Zeilen Ausgabe)"
    assert "ksExit" not in erg["hinweis"] and "PS C:" not in erg["hinweis"] and orca.befehl[:30] not in erg["hinweis"]


def test_fern_abgeschnittenes_echo_zaehlt_nicht(monkeypatch):
    # Faengt (Bau-Schritt 0, lange Probe): Orca liefert das Echo vorne abgeschnitten; es beginnt weder mit "PS " noch
    # enthaelt es den Huellen-Anfang. Es darf nie im Hinweis stehen und nie als Ist-Zeile oder Marke gelesen werden.
    def abgeschnitten(o):
        rest = o.befehl[40:]
        assert not rest.startswith("PS ") and kar.HUELLEN_ANFANG not in rest and len(rest) > 1000
        return rest

    for ende in ("KS_ABGLEICH_EXIT 0", "KS_ABGLEICH_EXIT 2"):
        orca = Orca(monkeypatch, lesungen=[lambda o, e=ende: term([abgeschnitten(o), "echte Ausgabe", e])])
        erg = lauf()
        nur_mcp_gemessen(erg)
        # Fremdtext-Verbot: nur die Zahl der Zeilen (das abgeschnittene Echo zaehlt nicht mit), nie Zeilentext.
        assert erg["hinweis"].endswith(", 1 Zeilen Ausgabe)") and "echte Ausgabe" not in erg["hinweis"]
        assert orca.befehl[100:140] not in json.dumps(erg)


def test_fern_create_abgelehnt_oder_ohne_handle(monkeypatch):
    # Faengt: Terminal-Anlage ohne handle als Erfolg; Schliessen eines nie angelegten Terminals; abgelehnte Anlage mit
    # remote_runtime_unavailable als "nicht messbar".
    for create in (fehler("befehl_abgelehnt"), (0, "kein json"), ok({"terminal": {}}), ok({"terminal": {"handle": ""}}),
                   ok({"terminal": {"handle": 5}}), ok({"nichts": 1}), ok([])):
        orca = Orca(monkeypatch, create=create)
        erg = lauf()
        nur_mcp_gemessen(erg)
        assert orca.lesungen == 0 and orca.schliessen() == [], create
        assert erg["befehl_laenge"] == len(orca.befehl)
    orca = Orca(monkeypatch, create=fehler())
    erg = lauf()
    assert erg["zustand"] == "nicht_erreichbar" and set(lagen(erg).values()) == {"nicht_erreichbar"}
    assert set(ist(erg).values()) == {None} and orca.schliessen() == []


def test_fern_read_scheitert(monkeypatch):
    # Faengt: Lesefehler als Ergebnis; remote_runtime_unavailable beim Lesen als "nicht messbar"; fehlendes Schliessen
    # nach dem Abbruch der Leseschleife; tail oder nextCursor ausserhalb des Vertrags.
    bruch = [term([], cursor="0")]
    faelle = [(fehler("andere"), "nicht_messbar"), ((0, "kein json"), "nicht_messbar"), (OSError("weg"), "nicht_messbar"),
              (ok({"terminal": {"status": "running", "tail": None, "nextCursor": "1"}}), "nicht_messbar"),
              (ok({"terminal": {"status": "running", "tail": [], "nextCursor": None}}), "nicht_messbar"),
              (ok({"terminal": {"status": "running", "tail": [1], "nextCursor": "1"}}), "nicht_messbar"),
              (fehler(ABGELEHNT), "nicht_erreichbar")]
    for zweite, zustand in faelle:
        orca = Orca(monkeypatch, lesungen=bruch + [zweite])
        erg = lauf()
        assert erg["zustand"] == zustand, zweite
        assert len(orca.schliessen()) == 1 and orca.lesungen == 2
        if zustand == "nicht_erreichbar":
            assert set(lagen(erg).values()) == {"nicht_erreichbar"} and set(ist(erg).values()) == {None}
        else:
            nur_mcp_gemessen(erg)


def test_fern_close_scheitert_ist_bleibt(monkeypatch):
    # Faengt: Verlust eines vollstaendig gemessenen Ist-Stands, weil das Schliessen scheitert (Abweichung vom Vorbild);
    # Warnung ohne Handgriff; Warten oder zweiter Versuch.
    for close in (fehler("close_kaputt"), OSError("weg"), (0, "kein json")):
        orca = Orca(monkeypatch, close=close)
        erg = lauf()
        assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden"
        assert erg["warnungen"] == ["Terminal nicht geschlossen; von Hand: orca terminal close --environment %s --terminal term-1" % ENV]
        assert len(orca.schliessen()) == 1


@pytest.mark.parametrize("zeile", [
    kar.IST_MARKE + " {kaputt",
    kar.IST_MARKE + " {}",
    kar.IST_MARKE + " [1]",
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": "vorhanden", "lage": "gemessen"}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": None, "lage": "gemessen", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": "vorhanden", "lage": "nicht_messbar", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": "vorhanden", "lage": "nicht_erreichbar", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": ["x"], "lage": "gemessen", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": 1.5, "lage": "gemessen", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": 7, "ist": "vorhanden", "lage": "gemessen", "hinweis": None}]),
    kar.IST_MARKE + " " + json.dumps([{"id": "programm:Git.Git", "ist": "vorhanden", "lage": "gemessen", "hinweis": 5}]),
    kar.IST_MARKE + " " + json.dumps(IST_ZEILEN + IST_ZEILEN[:1]),
])
def test_fern_ist_zeile_unlesbar(monkeypatch, zeile):
    # Faengt: unlesbares oder formfalsches JSON der Gegenseite als Messwert oder als "fehlt"; doppelte Ids.
    orca = Orca(monkeypatch, lesungen=[term([zeile, "KS_ABGLEICH_EXIT 0"])])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert GEHEIM not in json.dumps(erg) and len(orca.schliessen()) == 1


def test_fern_befehl_traegt_quelltext(monkeypatch, tmp_path):
    # Faengt: Aufruf einer Skript-Datei des Klons statt des mitgesendeten Quelltexts; Marke im Sammler statt in der
    # Huelle; Klon-Pfad mit Apostroph ohne Verdopplung; Huelle, die den Exit-Code nicht im finally meldet.
    orca = Orca(monkeypatch, repo=ok({"repos": [{"id": "r", "path": "C:/ks/O'Brien",
                                                 "gitRemoteIdentity": {"canonicalKey": orca_ticket.KS_KENNUNG}}]}))
    lauf()
    befehl = orca.befehl
    fragen, _ = kar.fragen_aus_soll(SOLL, ENV)
    assert befehl.startswith(kar.HUELLEN_ANFANG) and "Set-Location -LiteralPath 'C:/ks/O''Brien' -ErrorAction Stop; " in befehl
    assert "python -c '" in befehl and "ks_abgleich_rechner" not in befehl and ".py" not in befehl
    assert befehl.endswith('finally { Write-Output ("KS_ABGLEICH_EXIT " + $ksExit) } }') and "$ksExit = $LASTEXITCODE" in befehl
    kodiert = re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", befehl)
    # T6109 E2: der Quelltext geht zlib-gepackt mit; darum vor dem Vergleich entpacken (Aussage unveraendert).
    quelltext = __import__("zlib").decompress(__import__("base64").b64decode(kodiert.group(1))).decode("utf-8")
    assert quelltext == kar.sammler_quelltext(fragen)
    assert "def sammle(" in quelltext and "Git.Git" in quelltext and "KS_ABGLEICH_EXIT" not in quelltext
    # der gesendete python-Text laeuft wirklich (nur Pfad-Frage, damit kein Fremdprogramm startet)
    (tmp_path / "ordner").mkdir()
    nur_pfad = kar.fragen_aus_soll({"schichten": {"grund": {}, "verbund": {}}, "rechner": {"x": {"pfade": [
        {"id": "pfad:o", "art": "ordner", "soll": str(tmp_path / "ordner").replace("\\", "/"), "quelle": "q"}]}}}, "x")[0]
    python = re.search(r"python -c '(.*)'; \$ksExit", kar._fern_befehl(str(WURZEL), nur_pfad)).group(1).replace("''", "'")
    monkeypatch.undo()  # der Ersatz-Orca ist ab hier nicht mehr gebraucht; subprocess.run ist wieder das echte
    lauf_ = subprocess.run([sys.executable, "-c", python], cwd=WURZEL, capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=120, **verborgen_kwargs())  # H6: Haenger endet als roter Test
    zeilen = lauf_.stdout.decode("utf-8").splitlines()
    assert lauf_.returncode == 0 and len(zeilen) == 1 and zeilen[0].startswith("KS_ABGLEICH_IST ")
    assert json.loads(zeilen[0][len("KS_ABGLEICH_IST "):])[0]["ist"] == "vorhanden"


@pytest.mark.parametrize("ort", ["lesen", "pause"])
def test_fern_schliesst_bei_abbruch(monkeypatch, ort):
    # Faengt: Strg-C (KeyboardInterrupt) ohne Schliessen des Terminals; Abbruch als Traceback oder als Ergebnis.
    if ort == "lesen":
        orca = Orca(monkeypatch, lesungen=[term([], cursor="0"), KeyboardInterrupt()])
    else:
        orca = Orca(monkeypatch, lesungen=[term([], cursor="0")])

        def unterbrechen(sekunden):
            raise KeyboardInterrupt

        monkeypatch.setattr(kar.time, "sleep", unterbrechen)
    erg = lauf()
    assert erg["zustand"] == "nicht_messbar" and erg["hinweis"] == "abgebrochen"
    assert len(orca.schliessen()) == 1
    assert ist(erg)["mcp:fal"] == "vorhanden" and ist(erg)["programm:Git.Git"] is None
    # vor der Terminal-Anlage kein Schliessen
    orca = Orca(monkeypatch, mcp=KeyboardInterrupt())
    erg = lauf()
    assert erg["hinweis"] == "abgebrochen" and orca.schliessen() == [] and set(ist(erg).values()) == {None}


def test_fern_klon_nicht_bestimmbar(monkeypatch):
    # Faengt (Fallstrick Fehlercode): Verlust des error.code in klon_pfad() (Abbruch `from` Ursache); mehrdeutiger Klon
    # als Messwert; Klon-Fehlertext (Fremdinhalt) im Ergebnis.
    orca = Orca(monkeypatch, repo=fehler())
    erg = lauf()
    assert erg["zustand"] == "nicht_erreichbar" and orca.arten() == [("mcp", "list"), ("repo", "list")]
    orca = Orca(monkeypatch, repo=fehler("andere"))
    erg = lauf()
    assert erg["zustand"] == "nicht_messbar" and set(ist(erg).values()) <= {None, "vorhanden"} and GEHEIM not in json.dumps(erg)
    zwei = {"id": "a", "path": "C:/a", "gitRemoteIdentity": {"canonicalKey": orca_ticket.KS_KENNUNG}}
    orca = Orca(monkeypatch, repo=ok({"repos": [zwei, dict(zwei, path="C:/b")]}))
    erg = lauf()
    assert erg["zustand"] == "nicht_messbar" and ("terminal", "create") not in orca.arten()
    assert "C:/a" not in json.dumps(erg) and "C:/b" not in json.dumps(erg)


def test_fern_fremdausgabe_erscheint_nicht(monkeypatch, capsys):
    # Faengt: Durchreichen von Fremdinhalt aus orca (Felder ausser den gelesenen, error.message, stderr, Titel, Pfade
    # fremder Repos) und aus der Ist-Zeile (zusaetzliche Felder, fremde Ids) in Ergebnis, Hinweis, Warnung oder Ausgabe.
    ist_voll = [dict(z, extra=GEHEIM) for z in IST_ZEILEN] + [{"id": "fremd:" + GEHEIM, "ist": GEHEIM, "lage": "gemessen", "hinweis": GEHEIM}]
    gut = [term([], cursor="0"), lambda o: term(echo(o) + ["Plauderei " + GEHEIM, ist_zeile(ist_voll), "KS_ABGLEICH_EXIT 0"], cursor="5")]
    varianten = [
        {"lesungen": gut},
        {"mcp": fehler()}, {"mcp": fehler("andere")},
        {"repo": fehler()}, {"repo": fehler("andere")},
        {"create": fehler()}, {"create": fehler("andere")},
        {"lesungen": [term([], cursor="0"), fehler("andere")]}, {"lesungen": [fehler()]},
        {"lesungen": gut, "close": fehler("andere")},
        {"lesungen": [term(["KS_ABGLEICH_IST " + GEHEIM, "KS_ABGLEICH_EXIT 0"])]},
    ]
    for var in varianten:
        Orca(monkeypatch, **var)
        erg = lauf()
        gesehen = capsys.readouterr()
        assert GEHEIM not in json.dumps(erg) + gesehen.out + gesehen.err, var.keys()
    # Erfolg: genau die gelesenen Felder
    Orca(monkeypatch, lesungen=gut)
    erg = lauf()
    assert ist(erg)["programm:Git.Git"] == "vorhanden" and all(set(z) == {"id", "ist", "lage", "hinweis"} for z in erg["ist"])
    assert "fremd:" + GEHEIM not in ist(erg)


def test_fern_hinweis_ohne_fremdtext(monkeypatch):
    # Faengt (Audit i): Zeilen der Terminal-Ausgabe (etwa eine Ausnahme-Zeile des Zielrechners) im Hinweis; Hinweistext
    # aus der Ist-Zeile des Zielrechners statt aus dem bekannten Zustand. Platzhalter steht in Ausgabe und in jedem
    # Hinweis-Feld der Ist-Zeile; Fremdtext-Verbot: der Hinweis besteht nur aus festen Texten und Zahlen.
    Orca(monkeypatch, lesungen=[term(["Traceback", "RuntimeError: " + GEHEIM, "KS_ABGLEICH_EXIT 1"])])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert GEHEIM not in json.dumps(erg) and erg["hinweis"] == "Sammler ohne Ergebnis (Exit 1, 2 Zeilen Ausgabe)"
    voll = [dict(z, hinweis=GEHEIM) for z in IST_ZEILEN]
    Orca(monkeypatch, lesungen=[term([ist_zeile(voll), "KS_ABGLEICH_EXIT 0"])])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and GEHEIM not in json.dumps(erg)
    hinweise = {z["id"]: z["hinweis"] for z in erg["ist"]}
    assert hinweise["pfad:klon"] == "am Rechner nicht messbar"
    # RV-6-W4 E1 (Plan E1): der feste Hinweis fuer offene Anmeldungen heisst "nicht angemeldet".
    assert hinweise["anmeldung:gh"] == "nicht angemeldet"
    assert hinweise["programm:Git.Git"] is None and hinweise["routine:KS-A"] is None


def test_fern_abbruch_beim_schliessen(monkeypatch):
    # Faengt (Audit j): Strg-C waehrend `terminal close` als Traceback; Verlust des vollstaendig gemessenen Ist; fehlende
    # Warnung mit Handgriff; Ergebnis "erhoben" nach einem Abbruch, der die Messung unvollstaendig liess.
    warnung = ["Terminal nicht geschlossen; von Hand: orca terminal close --environment %s --terminal term-1" % ENV]
    orca = Orca(monkeypatch, close=KeyboardInterrupt())
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden" and erg["warnungen"] == warnung
    assert len(orca.schliessen()) == 1
    orca = Orca(monkeypatch, lesungen=[term([], cursor="0"), KeyboardInterrupt()], close=KeyboardInterrupt())
    erg = lauf()
    assert erg["zustand"] == "nicht_messbar" and erg["hinweis"] == "abgebrochen" and erg["warnungen"] == warnung
    assert ist(erg)["mcp:fal"] == "vorhanden" and ist(erg)["programm:Git.Git"] is None


def test_fern_create_ohne_handle_warnt(monkeypatch):
    # Faengt (Audit k): ein abgebrochenes oder unlesbar beantwortetes `terminal create`, das womoeglich einen Tab am
    # Zielrechner hinterliess, ohne Warnung; Warnung ohne Handgriff; Warnung im Normalfall.
    handgriff = ["Terminal am %s womoeglich offen; von Hand pruefen: orca terminal list --environment %s" % (ENV, ENV)]
    for create in (KeyboardInterrupt(), (0, "kein json"), ok({"terminal": {}}), ok({"nichts": 1})):
        orca = Orca(monkeypatch, create=create)
        erg = lauf()
        assert erg["warnungen"] == handgriff, create
        assert orca.schliessen() == [] and orca.lesungen == 0
        assert erg["zustand"] == "nicht_messbar"
    Orca(monkeypatch)
    assert lauf()["warnungen"] == []


def test_fern_mcp_zeile_traegt_grund(monkeypatch):
    # Faengt (Audit l): MCP-Zeile ohne Grund (ist None, hinweis None), wenn der Fehler schon vor `mcp list` entstand
    # (orca-Suchweg nicht bestimmbar); Fremdtext der Ausnahme im Hinweis.
    def kaputt():
        raise RuntimeError(GEHEIM)

    monkeypatch.setattr(kar, "orca_befehl_bestand", kaputt)
    erg = kar.ist_fern(SOLL, ENV)
    assert erg["zustand"] == "nicht_messbar" and erg["hinweis"] == "orca-Suchweg nicht bestimmbar"
    mcp = [z for z in erg["ist"] if z["id"] == "mcp:fal"][0]
    assert mcp["ist"] is None and mcp["lage"] == "nicht_messbar" and mcp["hinweis"] == "orca-Suchweg nicht bestimmbar"
    assert GEHEIM not in json.dumps(erg)


def test_fern_fortschritt_beim_lesen(monkeypatch, capsys):
    # Faengt (Audit m): einen Haenger ohne sichtbares Lebenszeichen; eine Fortschrittszeile je leerer Lesung (Flut);
    # Fremdtext aus der Terminal-Ausgabe in der Fortschrittszeile. 31 leere Lesungen, dann Ergebnis mit Platzhalter-Ausgabe.
    # Abweichung (V7): MAX_LESUNGEN des Ersatzes wird fuer diesen Test angehoben, damit er 32 Lesungen zulaesst; der
    # Ersatz bricht weiter laut ab, es wird nichts gewartet.
    monkeypatch.setattr(sys.modules[__name__], "MAX_LESUNGEN", 40)
    leer = [term([], cursor=str(i)) for i in range(31)]
    orca = Orca(monkeypatch, lesungen=leer + [lambda o: term(echo(o) + ["Plauderei " + GEHEIM, ist_zeile(), "KS_ABGLEICH_EXIT 0"], cursor="99")])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and orca.lesungen == 32
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if z.startswith("KS_ABGLEICH_SCHRITT orca terminal read:")]
    assert zeilen == ["KS_ABGLEICH_SCHRITT orca terminal read: Lesung 30, noch keine neue Ausgabe",
                      "KS_ABGLEICH_SCHRITT orca terminal read: Lesung 32, neue Ausgabe"]
    assert GEHEIM not in err


def test_fern_prompt_vor_marke_zaehlt_nicht(monkeypatch):
    # Faengt (Router-Berichtigung zu n): eine blanke Eingabeaufforderung "PS <Klon>>" vor Ist-Zeile und Endmarke
    # (Vorbild tests/test_orca_ticket.py:2274-2276), die die Schleife vorzeitig mit "nicht messbar" beendet; Marke
    # nach der Eingabeaufforderung muss weiter gelten; gekuerzte Ausgabe (truncated/limited) ohne Warnung.
    orca = Orca(monkeypatch, lesungen=[lambda o: term(echo(o) + ["PS C:\\ks\\Test_Klon> ", ist_zeile(), "KS_ABGLEICH_EXIT 0"])])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden" and orca.lesungen == 1
    assert len(orca.schliessen()) == 1
    Orca(monkeypatch, lesungen=[lambda o: term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0", "PS C:\\ks\\Test_Klon> "])])
    assert lauf()["zustand"] == "erhoben"
    # Abweichung (angeordnet, Park-Zeile W2-3 -> W2-4, Bau-Schritt 0 W2-4): `limited` heisst nur "weiterlesen mit
    # nextCursor" und ergibt keine Warnung mehr; nur `truncated` warnt (siehe test_fern_limited_ohne_warnung).
    Orca(monkeypatch, lesungen=[lambda o: dict(term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"]), truncated=True)])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == [kar.HINWEIS_GEKUERZT]
    assert GEHEIM not in json.dumps(erg) and "limited" not in kar.HINWEIS_GEKUERZT


def test_fern_schliessen_trotz_stderr_fehler(monkeypatch):
    # Faengt (Audit o): einen Fehler beim Schreiben der Fortschrittszeile (stderr kaputt), der das Schliessen des
    # Terminals ueberspringt oder die Messung mit einem Traceback beendet.
    class KaputterStrom:
        def write(self, text):
            raise OSError("stderr kaputt")

        def flush(self):
            raise OSError("stderr kaputt")

    orca = Orca(monkeypatch)
    monkeypatch.setattr(sys, "stderr", KaputterStrom())
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden"
    assert len(orca.schliessen()) == 1 and erg["warnungen"] == []


def test_fern_abbruch_bei_fortschritt_vor_schliessen(monkeypatch):
    # Faengt (Audit p): Strg-C in der Fortschrittszeile "orca terminal close", die das Schliessen oder die Warnung mit dem
    # Handgriff ueberspringt oder als Traceback endet. Der Ersatz fuer _schritt wirft nur bei dieser Zeile.
    def schritt(text):
        if text == "orca terminal close":
            raise KeyboardInterrupt

    warnung = ["Terminal nicht geschlossen; von Hand: orca terminal close --environment %s --terminal term-1" % ENV]
    monkeypatch.setattr(kar, "_schritt", schritt)
    orca = Orca(monkeypatch)
    erg = lauf()
    assert len(orca.schliessen()) == 1 and erg["zustand"] == "erhoben" and erg["warnungen"] == []  # geschlossen, Ist bleibt
    orca = Orca(monkeypatch, close=fehler("close_kaputt"))
    erg = lauf()
    assert len(orca.schliessen()) == 1 and erg["warnungen"] == warnung  # Handgriff trotz Abbruch der Anzeige
    orca = Orca(monkeypatch, lesungen=[term([], cursor="0"), KeyboardInterrupt()])
    erg = lauf()
    assert len(orca.schliessen()) == 1 and erg["zustand"] == "nicht_messbar" and erg["hinweis"] == "abgebrochen"


def test_fern_beendet_marke_im_rest(monkeypatch, welt):
    # Faengt (Audit q): "Terminal ohne Endmarke beendet", obwohl Ist-Zeile und Marke noch ungelesen im Rest stehen
    # (status schon exited, nextCursor noch vor latestCursor); endloses Lesen, wenn der Cursor nicht mehr weiterlaeuft.
    def rest(o):
        return term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"], status="exited", cursor="9")

    erste = dict(term(["Vorlauf"], status="exited", cursor="3"), latestCursor="9")
    orca = Orca(monkeypatch, lesungen=[erste, rest])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden"
    assert orca.lesungen == 2 and orca.cursor() == ["0", "3"] and welt == []  # Rest sofort gelesen, ohne Pause
    assert len(orca.schliessen()) == 1
    # Rest ohne Marke: erst nach dem Lesen bis latestCursor gilt "ohne Endmarke beendet"
    orca = Orca(monkeypatch, lesungen=[erste, term(["noch eine Zeile"], status="exited", cursor="9")])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert "Endmarke" in erg["hinweis"] and orca.lesungen == 2
    # Cursor ohne Fortschritt trotz latestCursor davor: kein Endlos-Lesen
    haengt = dict(term([], status="exited", cursor="3"), latestCursor="9")
    orca = Orca(monkeypatch, lesungen=[haengt, haengt])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert orca.lesungen == 2 and len(orca.schliessen()) == 1


@pytest.mark.parametrize("status", ["unknown", None, "seltsam", 7])
def test_fern_unknown_liest_weiter(monkeypatch, welt, status):
    # Faengt (Erster Punkt 1): `status` unknown (auch fehlend oder fremd) beendet die Schleife faelschlich als "ohne
    # Endmarke beendet"; oder liest ohne Pause weiter. Nur `exited` ist das Ende.
    def ohne_status(t):
        t = dict(t)
        if status is None:
            del t["status"]
        else:
            t["status"] = status
        return t

    orca = Orca(monkeypatch, lesungen=[ohne_status(term([], cursor="0")), ohne_status(term([], cursor="0")),
                                       lambda o: ohne_status(term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"], cursor="5"))])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden" and orca.lesungen == 3
    assert welt == [kar.FERN_LESEPAUSE_S] * 2  # je Lesung ohne Ende eine Pause, nie ohne Pause
    assert len(orca.schliessen()) == 1


def test_fern_limited_ohne_warnung(monkeypatch, welt):
    # Faengt (Erster Punkt 1): `limited` erzeugt eine Warnung oder beendet das Lesen; `truncated` warnt nicht mehr.
    # Beendetes Terminal mit `limited`: weitergelesen, solange der Cursor waechst und nextCursor von latestCursor abweicht.
    def seite(zeilen, cursor, **felder):
        return dict(term(zeilen, status="exited", cursor="9"), nextCursor=cursor, latestCursor="9", **felder)

    orca = Orca(monkeypatch, lesungen=[seite(["Vorlauf"], "3", limited=True),
                                       lambda o: seite(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"], "9", limited=True)])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == [] and orca.lesungen == 2
    assert orca.cursor() == ["0", "3"] and welt == []  # Rest ohne Pause
    # limited bei laufendem Terminal: kein Abbruch, keine Warnung
    Orca(monkeypatch, lesungen=[lambda o: dict(term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"]), limited=True)])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == []
    # truncated warnt weiter, mit festem Text ohne das Wort limited
    Orca(monkeypatch, lesungen=[lambda o: dict(term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"]), truncated=True)])
    erg = lauf()
    assert erg["warnungen"] == [kar.HINWEIS_GEKUERZT] and "limited" not in kar.HINWEIS_GEKUERZT


@pytest.mark.parametrize("cursor_folge,grund", [
    (["3", "4", "3", "4", "3"], "pendelnder Cursor"),
    (["3", "3"], "stehender Cursor"),
    (["abc"], "Cursor ohne Zahl"),
    (["3", "x"], "Cursor wird zu Text"),
])
def test_fern_springender_cursor_endet(monkeypatch, welt, cursor_folge, grund):
    # Faengt (Erster Punkt 3): beendetes Terminal mit pendelndem Cursor liest endlos ohne Pause (der Ersatz bricht bei
    # MAX_LESUNGEN laut ab); ein nicht als Zahl lesbarer Cursor bei `exited` beendet ebenfalls.
    seiten = [dict(term(["Zeile"], status="exited", cursor=c), latestCursor="99") for c in cursor_folge]
    orca = Orca(monkeypatch, lesungen=seiten)
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert "Endmarke" in erg["hinweis"] and welt == [], grund
    assert orca.lesungen <= len(seiten) and len(orca.schliessen()) == 1


def test_fern_aufraeumen_ausnahme_behaelt_ergebnis(monkeypatch):
    # Faengt (Erster Punkt 2): eine andere Ausnahme als Strg-C beim Schliessen (auch RecursionError aus der Antwort) oder
    # bei der Fortschrittszeile verliert Ergebnis oder Handgriff-Warnung (Proben E bis G in verify_red.md).
    warnung = ["Terminal nicht geschlossen; von Hand: orca terminal close --environment %s --terminal term-1" % ENV]
    for close in (RuntimeError(GEHEIM), RecursionError(GEHEIM), ValueError(GEHEIM)):
        orca = Orca(monkeypatch, close=close)
        erg = lauf()
        assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden", close
        assert erg["warnungen"] == warnung and len(orca.schliessen()) == 1 and GEHEIM not in json.dumps(erg)
        assert erg["abgebrochen"] is False
    # Fortschrittszeile wirft etwas anderes als Strg-C (stderr ersetzt): _schritt() darf nie werfen
    class WerfenderStrom:
        def write(self, text):
            raise RuntimeError(GEHEIM)

        def flush(self):
            raise RuntimeError(GEHEIM)

    monkeypatch.setattr(sys, "stderr", WerfenderStrom())
    orca = Orca(monkeypatch)
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == [] and len(orca.schliessen()) == 1
    orca = Orca(monkeypatch, close=fehler("close_kaputt"))
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == warnung and len(orca.schliessen()) == 1
    # Schliessen wirft und die Fortschrittszeile wirft: beides zugleich
    orca = Orca(monkeypatch, close=RuntimeError(GEHEIM))
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["warnungen"] == warnung and len(orca.schliessen()) == 1


def test_fern_abgebrochen_feld(monkeypatch):
    # Faengt (Router-Entscheid): Strg-C ohne Feld `abgebrochen`, auch wenn das Ist vollstaendig war (Strg-C beim Schliessen).
    Orca(monkeypatch)
    assert lauf()["abgebrochen"] is False
    Orca(monkeypatch, close=KeyboardInterrupt())
    erg = lauf()
    assert erg["zustand"] == "erhoben" and erg["abgebrochen"] is True
    Orca(monkeypatch, lesungen=[term([], cursor="0"), KeyboardInterrupt()])
    erg = lauf()
    assert erg["zustand"] == "nicht_messbar" and erg["abgebrochen"] is True
    Orca(monkeypatch, mcp=KeyboardInterrupt())
    assert lauf()["abgebrochen"] is True


def test_fern_beendet_ohne_latest_cursor_liest_rest(monkeypatch, welt):
    # Faengt (Nachtrag a): beendetes Terminal ohne latestCursor (laut Hilfe darf er fehlen) endet nach der ersten Lesung mit
    # "ohne Endmarke", obwohl Ist-Zeile und Marke noch im Rest stehen; oder liest ohne neue Zeilen endlos weiter.
    def ohne_letzten(t):
        t = dict(t)
        del t["latestCursor"]
        return t

    def rest(o):
        return ohne_letzten(term(echo(o) + [ist_zeile(), "KS_ABGLEICH_EXIT 0"], status="exited", cursor="9"))

    orca = Orca(monkeypatch, lesungen=[ohne_letzten(term(["Vorlauf"], status="exited", cursor="3")), rest])
    erg = lauf()
    assert erg["zustand"] == "erhoben" and ist(erg)["programm:Git.Git"] == "vorhanden"
    assert orca.lesungen == 2 and orca.cursor() == ["0", "3"] and welt == [] and len(orca.schliessen()) == 1
    # Rest ohne Marke und ohne neue Zeilen: Schluss nach dieser Lesung, auch wenn der Cursor noch waechst
    orca = Orca(monkeypatch, lesungen=[ohne_letzten(term(["Vorlauf"], status="exited", cursor="3")),
                                       ohne_letzten(term([], status="exited", cursor="7"))])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert "Endmarke" in erg["hinweis"] and orca.lesungen == 2 and welt == [] and len(orca.schliessen()) == 1
    # Cursor ohne Fortschritt trotz neuer Zeilen: kein Endlos-Lesen
    orca = Orca(monkeypatch, lesungen=[ohne_letzten(term(["a"], status="exited", cursor="3")),
                                       ohne_letzten(term(["b"], status="exited", cursor="3"))])
    erg = lauf()
    nur_mcp_gemessen(erg)
    assert orca.lesungen == 2 and welt == []


def test_fern_befehl_unter_windows_grenze():
    # Faengt: der Fern-Befehl eines Rechners der echten Soll-Datei ueberschreitet die Windows-Grenze 32766 Zeichen
    # (WinError 206, #5329) und bricht den Abgleich erst am Zielrechner ab. Durchlaufen wird jeder Rechner der Datei;
    # mindestens einer muss vorhanden sein.
    soll, fehler = kar.lade_soll()
    assert fehler == []
    assert soll["rechner"], "kein Rechner in der Soll-Datei"
    for rechner in soll["rechner"]:
        fragen, _ = kar.fragen_aus_soll(soll, rechner)
        befehl = kar._fern_befehl(r"C:\ks\Bau_System", fragen)
        assert len(befehl) < 32766, (rechner, len(befehl))


def test_fern_befehl_gepackt_laeuft(tmp_path):
    import site

    # Faengt: kaputte Huelle (Packen und Entpacken passen nicht) oder ein mitgesendeter Text, dem am Ziel ein Name
    # der Haken-Pruefung fehlt (codex_dateien, _haken_teile). Alle gelesenen Dateien liegen unter tmp_path.
    system = tmp_path / "system" / "hooks.json"
    soll = {"schichten": {"grund": {}, "verbund": {"haken": [
        {"id": "haken:codex", "soll": "vorhanden", "ort": system.as_posix(), "auch_suchen_in": "codex_dateien",
         "erwartet_aus": "scripts/codex_haken_einrichten.py:ks_gruppen", "quelle": "q"}]}}, "rechner": {"x": {}}}
    befehl = kar._fern_befehl(str(WURZEL), kar.fragen_aus_soll(soll, "x")[0])
    python = re.search(r"python -c '(.*)'; \$ksExit", befehl).group(1).replace("''", "'")
    assert "zlib.decompress(" in python
    benutzer = tmp_path / "heim" / ".codex" / "hooks.json"
    benutzer.parent.mkdir(parents=True)
    benutzer.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"command": 'python "x/scripts/hooks/codex_user_einstieg.py" gate'}]}]}}), encoding="utf-8")
    # Das Test-Home darf installierte Python-Abhaengigkeiten (z.B. psutil) nicht verstecken.
    # Nur die Paketbasis bleibt echt; Codex-Dateien und Fremd-Ablage bleiben unter tmp_path.
    umgebung = dict(os.environ, USERPROFILE=str(tmp_path / "heim"), HOME=str(tmp_path / "heim"),
                    PYTHONUSERBASE=site.getuserbase(),
                    APPDATA=str(tmp_path / "appdata"), KS_FREMD_ABLAGE=str(tmp_path / "fremd"))
    lauf_ = subprocess.run([sys.executable, "-c", python], cwd=WURZEL, env=umgebung, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())  # H6
    zeilen = lauf_.stdout.decode("utf-8").splitlines()
    assert lauf_.returncode == 0 and len(zeilen) == 1, lauf_.stderr
    ist = json.loads(zeilen[0][len(kar.IST_MARKE) + 1:])[0]["ist"]
    assert ist.startswith("fehlt: helferstart, ") and ist.endswith("(Datei fehlt); anders: gate (Ort)")


def test_fern_befehl_unter_grenze_je_rechner():
    # Faengt, ueber test_fern_befehl_unter_windows_grenze hinaus: der Befehl reisst die Windows-Grenze, sobald die
    # zwei Claude-Haken-Zeilen dazukommen (E4), also vor deren Eintrag in die echte Soll-Datei.
    soll, fehler = kar.lade_soll()
    assert fehler == []
    for zid, ort in (("haken:claude-papier", ".claude/settings.json"),
                     ("haken:claude-code", "werkzeug:.claude/settings.json")):
        soll["schichten"]["verbund"]["haken"].append(
            {"id": zid, "soll": "vorhanden", "ort": ort, "erwartet_aus": ".claude/settings.json:nachzug_melder.sh",
             "quelle": "q"})
    for rechner in soll["rechner"]:
        fragen, _ = kar.fragen_aus_soll(soll, rechner)
        assert [f["id"] for f in fragen["haken"]] == ["haken:codex", "haken:claude-papier", "haken:claude-code"]
        befehl = kar._fern_befehl(r"C:\ks\Bau_System", fragen)
        assert len(befehl) < 32766, (rechner, len(befehl))


def test_fern_anmeldung_eigene_hinweise():
    # RV-6-W4 E1 (Plan Abschnitt d): Faengt: Fremdtext kommt durch, oder "Programm nicht gefunden" geht fern verloren.
    daten = [
        {"id": "anmeldung:claude", "ist": "Anmeldung offen", "lage": "gemessen", "hinweis": "fremd " + GEHEIM},
        {"id": "anmeldung:pi", "ist": None, "lage": "nicht_messbar", "hinweis": "Programm nicht gefunden"},
        {"id": "anmeldung:codex", "ist": None, "lage": "nicht_messbar", "hinweis": "Programm nicht gefunden: " + GEHEIM},
    ]
    roh = kar._fern_ist_form(daten)
    assert roh["anmeldung:claude"]["hinweis"] == "nicht angemeldet"
    assert roh["anmeldung:pi"]["hinweis"] == "Programm nicht gefunden"
    assert roh["anmeldung:codex"]["hinweis"] == "am Rechner nicht messbar"
    assert GEHEIM not in json.dumps(roh)
