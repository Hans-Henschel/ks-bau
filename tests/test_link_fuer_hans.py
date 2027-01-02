"""Tests fuer scripts/link_fuer_hans.py (RV-10, Ticket #4930, Ziel Z7).

Mocks fangen die Logik (Klassen, Sperrliste, Scan, Kollision, fail-closed, HTML-Struktur);
sie fangen NICHT echtes tailscale-/Netz-Verhalten — das prueft die Abnahme am echten Rechner.
`tailscale` und `git` laufen nie echt: die Tests ersetzen `link_fuer_hans.aufruf`.
Einziger Netzzugriff: der HTTP-200-Test spricht einen Wegwerf-Server auf 127.0.0.1 an (Schleife, kein Netz).
"""
import datetime
import http.server
import json
import os
import re
import sys
import threading
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import link_fuer_hans as lfh

DNS = "testrechner.tail1234.ts.net."
HOST = "testrechner.tail1234.ts.net"
JETZT = datetime.datetime(2026, 12, 18, 10, 0, 0)
STEMPEL = "20261218-100000"
SHA = "a" * 40
# Testmuster, kein echtes Geheimnis: aus zwei Teilen gebaut, damit die Testdatei selbst sauber bleibt.
FALSCH_SCHLUESSEL = "AKIA" + "ABCDEFGHIJKLMNOP"
_ECHTER_EIGENER_SERVER = lfh._eigener_server
_ECHTER_SERVER_STARTEN = lfh._server_starten
TEST_KENNUNG = "ab" * 16
TEST_KENNUNG_TEXT = "ks-links-dienst %s\n" % TEST_KENNUNG


def _status(peers=None, self_extra=None):
    selbst = {"DNSName": DNS, "UserID": 1, "ShareeNode": False}
    selbst.update(self_extra or {})
    if peers is None:
        peers = {"k1": {"DNSName": "a.tail1234.ts.net.", "UserID": 1, "ShareeNode": False}}
    return {"Self": selbst, "Peer": peers}


class Welt:
    """Ersatz fuer `aufruf()`: spielt tailscale- und git-Antworten vor und merkt sich jeden Aufruf."""

    def __init__(self):
        self.status = _status()
        self.status_roh = None          # ueberschreibt die Ausgabe (z. B. kaputtes JSON)
        self.status_rc = 0
        self.serve = {}
        self.serve_roh = None
        self.serve_rc = 0
        self.toplevel = None            # None = kein Repo
        self.versioniert = False
        self.geaendert = False
        self.gepusht = False
        self.remote = "https://github.com/Org/Repo.git"
        self.branch = "ticket/4930-x"
        self.aufrufe = []
        self.funnel_roh = ""            # Ausgabe von `tailscale funnel status --json` ("" = nicht verfuegbar)
        self.laeuft = False             # lauscht der Datei-Server auf dem Dienstport?
        self.eigener = True             # antwortet dort unser Server (Kennungs-Datei)?
        self.start_scheitert = False
        self.gestartet = []             # Schaufenster-Ordner, mit denen der Server gestartet wurde

    def __call__(self, args, cwd=None):
        args = list(args)
        self.aufrufe.append(args)
        if args[0] == "tailscale":
            if args[1:] == ["status", "--json"]:
                out = self.status_roh if self.status_roh is not None else json.dumps(self.status)
                return self.status_rc, out, ""
            if args[1:] == ["funnel", "status", "--json"]:
                return (0, self.funnel_roh, "") if self.funnel_roh else (1, "", "unbekannt")
            if args[1:] == ["serve", "status", "--json"]:
                out = self.serve_roh if self.serve_roh is not None else json.dumps(self.serve)
                return self.serve_rc, out, ""
            return 0, "", ""
        if args[0] == "git":
            g = [a for a in args[1:] if a != "--no-optional-locks"]  # GL26: Lese-Aufruf ohne Index-Sperre
            if g[:2] == ["rev-parse", "--show-toplevel"]:
                return (0, self.toplevel + "\n", "") if self.toplevel else (128, "", "kein Repo")
            if g[:1] == ["ls-files"]:
                return (0, "x\n", "") if self.versioniert else (1, "", "")
            if g[:2] == ["status", "--porcelain"]:
                return 0, (" M x\n" if self.geaendert else ""), ""
            if g == ["rev-parse", "HEAD"]:
                return 0, SHA + "\n", ""
            if g[:2] == ["rev-parse", "--abbrev-ref"]:
                return 0, self.branch + "\n", ""
            if g[:2] == ["branch", "-r"]:
                return 0, ("  origin/main\n" if self.gepusht else ""), ""
            if g[:3] == ["remote", "get-url", "origin"]:
                return 0, self.remote + "\n", ""
        return 1, "", "unbekannt"

    def serve_aenderungen(self):
        return [a for a in self.aufrufe
                if a[0] == "tailscale" and a[1:2] == ["serve"] and a[2:3] != ["status"]]


@pytest.fixture
def welt(monkeypatch):
    w = Welt()
    monkeypatch.setattr(lfh, "aufruf", w)
    monkeypatch.setattr(lfh, "jetzt", lambda: JETZT)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: w.laeuft)
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, schau=None: w.eigener)

    def server_starten(schau):
        if w.start_scheitert:
            raise lfh.Abbruch(1, "Datei-Server lauscht nicht (Test).")
        w.gestartet.append(schau)
        w.laeuft = True
    monkeypatch.setattr(lfh, "_server_starten", server_starten)
    return w


@pytest.fixture
def schau(tmp_path):
    return tmp_path / "schaufenster"


def lauf(capsys, schau, *argv):
    rc = lfh.main(["--schaufenster", str(schau), "--ticket", "4930", *argv])
    got = capsys.readouterr()
    return rc, got.out, got.err


def dateien(schau):
    return sorted(str(p.relative_to(schau)).replace("\\", "/")
                  for p in schau.rglob("*") if p.is_file() and p.name not in ("index.html", lfh.KENNUNG_DATEI, lfh.MANIFEST_DATEI))


def schreibe(pfad, inhalt="hallo\n", binaer=False):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    if binaer:
        pfad.write_bytes(inhalt)
    else:
        pfad.write_text(inhalt, encoding="utf-8")
    return pfad


def _symlink_simulieren(monkeypatch, zuordnung):
    """Simuliert Symlinks ueber `os.path.realpath` (echte Symlinks brauchen unter Windows ein Recht): {Linkpfad: Ziel}."""
    echt = os.path.realpath
    karte = {os.path.normcase(os.path.abspath(str(k))): str(v) for k, v in zuordnung.items()}

    def realpath(pfad, *a, **k):
        schluessel = os.path.normcase(os.path.abspath(str(pfad)))
        return echt(karte[schluessel], *a, **k) if schluessel in karte else echt(pfad, *a, **k)
    monkeypatch.setattr(os.path, "realpath", realpath)


def eigenes_schaufenster(schau, rels):
    """Legt ein Schaufenster so an, wie das Skript es anlegt (Kennung, Dateien, Manifest) -- ohne es zu starten."""
    schreibe(schau / lfh.KENNUNG_DATEI, TEST_KENNUNG_TEXT)
    for rel in rels:
        schreibe(schau / rel)
    lfh.manifest_eintragen(str(schau), rels)


def repo_datei(tmp_path, welt, rel="docs/x.md", inhalt="text\n"):
    repo = tmp_path / "repo"
    welt.toplevel = str(repo)
    return schreibe(repo / rel, inhalt)


# ---------------------------------------------------------------- Klasse ii: Datei

def test_rv10_blob_link_gepusht(tmp_path, welt, schau, capsys):
    f = repo_datei(tmp_path, welt)
    welt.versioniert, welt.gepusht = True, True
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert re.fullmatch(r"https://github\.com/Org/Repo/blob/[^/]+/docs/x\.md", out.strip())
    assert len(out.strip().splitlines()) == 1
    assert dateien(schau) == []


def test_rv10_versioniert_geaendert_kopie(tmp_path, welt, schau, capsys):
    f = repo_datei(tmp_path, welt)
    welt.versioniert, welt.gepusht, welt.geaendert = True, True, True
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert out.strip() == "https://%s/ks-links/4930/%s/x.md" % (HOST, STEMPEL)
    assert dateien(schau) == ["4930/%s/x.md" % STEMPEL]


def test_rv10_zweig_ungepusht_kopie(tmp_path, welt, schau, capsys):
    f = repo_datei(tmp_path, welt)
    welt.versioniert, welt.gepusht = True, False
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert "/ks-links/4930/" in out
    assert dateien(schau) == ["4930/%s/x.md" % STEMPEL]


def test_rv10_runtime_datei_kopie(tmp_path, welt, schau, capsys):
    f = repo_datei(tmp_path, welt, rel="_runtime/4930/notiz.md")
    welt.versioniert, welt.gepusht = True, True   # waere sonst blob-Link; _runtime/ zwingt zur Kopie
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert "github.com" not in out
    assert dateien(schau) == ["4930/%s/notiz.md" % STEMPEL]


def test_rv10_ausserhalb_repo_kopie_meldung(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "irgendwo" / "bericht.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert out.strip() == "https://%s/ks-links/4930/%s/bericht.md" % (HOST, STEMPEL)
    assert "Kopie, Stand 2026-12-18 10:00:00" in err


def test_rv10_umlaut_leerzeichen_kodiert(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "Prüfung Ärger.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert out.strip().endswith("/Pr%C3%BCfung%20%C3%84rger.md")
    assert dateien(schau) == ["4930/%s/Prüfung Ärger.md" % STEMPEL]


def test_rv10_punktpunkt_symlink_abgelehnt(tmp_path, welt, schau, capsys, monkeypatch):
    ziel = schreibe(tmp_path / "draussen" / "a.txt")
    roh = os.path.join(str(tmp_path / "o"), "..", "draussen", "a.txt")
    (tmp_path / "o").mkdir()
    rc, out, err = lauf(capsys, schau, roh)
    assert rc == 2 and out == ""
    assert dateien(schau) == []
    # Symlink aus dem Quellbereich hinaus: realpath wird simuliert (ein echter Symlink braucht unter Windows Rechte),
    # damit die Ablehnung immer laeuft.
    bereich = tmp_path / "bereich"
    bereich.mkdir()
    link = schreibe(bereich / "ln.txt", "x\n")
    _symlink_simulieren(monkeypatch, {link: ziel})
    assert lfh.quellbereich_ok(os.path.realpath(ziel), os.path.realpath(bereich)) is False
    assert lfh.quellbereich_ok(os.path.realpath(bereich / "ok.txt"), os.path.realpath(bereich)) is True
    rc, out, err = lauf(capsys, schau, str(link))
    assert rc == 2 and out == "" and "Quellbereich" in err
    assert dateien(schau) == []


@pytest.mark.parametrize("name", [".env", "server.key", "id.pem", "cert.pfx", "my_credentials.txt",
                                  "config.txt", ".hidden", "id_rsa"])
def test_rv10_sperrliste_kein_link(tmp_path, welt, schau, capsys, name):
    f = schreibe(tmp_path / "o" / name, "harmlos\n")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert "Halt 2" in err
    assert dateien(schau) == []


def test_rv10_inhalt_geheimnis_keine_kopie(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "notiz.md", "Zugang: %s\n" % FALSCH_SCHLUESSEL)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert "Halt 2" in err
    assert FALSCH_SCHLUESSEL not in err        # Meldung nennt das Geheimnis nie im Klartext
    assert dateien(schau) == []


def test_rv10_binaer_keine_kopie(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "daten.bin", b"\x00\x01\x02\xff\xfe\x00", binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []


def test_rv10_binaer_ohne_nul_keine_kopie(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Zeile „Tests (Bau-Ticket, mindestens)“: Binaerdatei ausser Bild/PDF -> keine Kopie.
    # Faengt: Binaerdatei OHNE NUL-Byte (01 02 03 04 FF FE) wurde als CP1252-Text angenommen.
    f = schreibe(tmp_path / "o" / "daten.bin", b"\x01\x02\x03\x04\xff\xfe", binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []
    # Absicherung: normaler CP1252-Text (Umlaut, kein Steuerzeichen) und UTF-16 mit BOM bleiben Text.
    assert lfh._als_text("Grüße\r\n".encode("cp1252")) == "Grüße\r\n"
    assert lfh._als_text("hallo".encode("utf-16")) == "hallo"


def test_rv10_utf8_steuerzeichen_keine_kopie(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Zeile „Tests (Bau-Ticket, mindestens)“: Binaerdatei ausser Bild/PDF -> keine Kopie.
    # Faengt: gueltiges UTF-8 mit Steuerzeichen (01 02 03) wurde als Text akzeptiert (Pruefung nur bei CP1252).
    f = schreibe(tmp_path / "o" / "daten.bin", b"\x01\x02\x03", binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []
    assert lfh._als_text(b"\x01\x02\x03") is None
    assert lfh._als_text("a\u0001b".encode("utf-16")) is None
    assert lfh._als_text("Grüße\t\r\n\x0c".encode("utf-8")) == "Grüße\t\r\n\x0c"


def test_rv10_bild_mit_geheimnis_anhang_keine_kopie(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Inhalts-Scan: Inhalts-Scan vor jeder Kopie.
    # Faengt: PNG-Signatur + angehaengte Zugangsdaten umging den Scan (Bildkopf genuegte).
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\n" + ("key=%s\n" % FALSCH_SCHLUESSEL).encode("ascii")
    f = schreibe(tmp_path / "o" / "foto.png", png, binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "Halt 2" in err
    assert FALSCH_SCHLUESSEL not in err
    assert dateien(schau) == []


def test_rv10_stop_fremdes_verzeichnis_nicht_beendet(welt, schau, capsys, monkeypatch, tmp_path):
    # Rueckverfolgung: BAUPLAN RV-10, Zeile „Datei-Dienst je Rechner“: nur das Schaufenster wird ausgeliefert.
    # Faengt: Port und bind stimmen, `--directory` zeigt aber auf ein anderes Verzeichnis -> darf nicht beendet werden.
    fremd = "python -m http.server %d --bind 127.0.0.1 --directory %s" % (lfh.PORT_DATEI_DIENST, tmp_path / "anderes")
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, fremd)
    assert rc == 0 and beendet == [] and "nichts beendet" in err
    ohne = "python -m http.server %d --bind 127.0.0.1" % lfh.PORT_DATEI_DIENST
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, ohne)
    assert rc == 0 and beendet == []
    # Absicherung: nicht normalisierte Schreibweise desselben Schaufensters zaehlt als unseres.
    krumm = "python -m http.server %d --bind 127.0.0.1 --directory %s" % (
        lfh.PORT_DATEI_DIENST, str(schau.parent / "x" / ".." / schau.name))
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, krumm)
    assert beendet == [4242]


def test_rv10_kennung_zufall_je_start(tmp_path, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Zeile „Datei-Dienst je Rechner“: nur das Schaufenster wird ausgeliefert.
    # Faengt: feste, oeffentlich lesbare Kennung; ein Server galt ohne Kennungs-Bindung an Lauf und PID als unserer.
    schau = tmp_path / "schaufenster"
    schau.mkdir()

    class P:
        pid = 777
    lauscht = {"ja": False}   # der Port lauscht erst nach dem Start (der Start prueft ihn vorher unter der Sperre)

    def popen(*a, **k):
        lauscht["ja"] = True
        return P()
    monkeypatch.setattr(lfh.subprocess, "Popen", popen)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: lauscht["ja"])
    kennungen = []
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: True)   # Nach-Start-Pruefung: eigener Test (s. u.)
    for _ in range(2):
        lauscht["ja"] = False
        lfh._server_starten(str(schau))
        pid, kennung = lfh._zustand_lesen(str(schau))
        assert pid == 777 and re.fullmatch(r"[0-9a-f]{32}", kennung)
        assert (schau / lfh.KENNUNG_DATEI).read_text(encoding="utf-8") == lfh.kennung_text(kennung)
        kennungen.append(kennung)
    assert kennungen[0] != kennungen[1]
    assert Path(lfh._pid_datei(str(schau))).parent == schau.parent       # Zustand liegt ausserhalb des ausgelieferten Baums
    assert not any(p.name.endswith(".pid") for p in schau.rglob("*"))

    # Server gilt nur mit genau dieser Kennung UND passender PID-Befehlszeile.
    monkeypatch.setattr(lfh, "_eigener_server", _ECHTER_EIGENER_SERVER)
    antwort = {"text": lfh.kennung_text(kennungen[1])}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return antwort["text"].encode("utf-8")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: R())
    zeile = "python -m http.server %d --bind 127.0.0.1 --directory %s" % (lfh.PORT_DATEI_DIENST, schau)
    monkeypatch.setattr(lfh, "_prozess_befehlszeile", lambda pid: zeile)
    assert lfh._eigener_server(lfh.PORT_DATEI_DIENST, str(schau)) is True
    antwort["text"] = lfh.kennung_text(kennungen[0])                      # Kennung eines frueheren Starts
    assert lfh._eigener_server(lfh.PORT_DATEI_DIENST, str(schau)) is False
    antwort["text"] = lfh.kennung_text(kennungen[1])
    monkeypatch.setattr(lfh, "_prozess_befehlszeile", lambda pid: "python -m http.server 1 --bind 127.0.0.1")
    assert lfh._eigener_server(lfh.PORT_DATEI_DIENST, str(schau)) is False  # richtige Kennung, falsche PID


def test_server_starten_erbt_nicht_den_ordner_des_aufrufers(tmp_path, monkeypatch):
    # Rueckverfolgung: Auftrag #5245, Ziel „andere Dauerprozesse, die ohne cwd gestartet werden“.
    # Faengt: der Datei-Server erbt den Ticket-Ordner des Aufrufers als Arbeitsordner und blockiert so
    # dessen Loeschung (Windows). Erwartet wird das dauerhafte Dach des Schaufensters, nicht das Schaufenster selbst.
    aufrufer = tmp_path / "aufrufer"
    aufrufer.mkdir()
    schau = tmp_path / "schaufenster"
    schau.mkdir()
    lauscht = {"ja": False}
    aufrufe = []

    class P:
        pid = 777

    def popen(*args, **kwargs):
        aufrufe.append((args, kwargs))
        lauscht["ja"] = True
        return P()
    monkeypatch.chdir(aufrufer)
    monkeypatch.setattr(lfh.subprocess, "Popen", popen)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: lauscht["ja"])
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: True)

    lfh._server_starten(str(schau))

    assert len(aufrufe) == 1
    _args, kwargs = aufrufe[0]
    cwd = kwargs.get("cwd")
    assert cwd, "cwd muss gesetzt sein"
    assert Path(cwd).is_dir()
    assert Path(cwd).resolve() != aufrufer.resolve()
    assert Path(cwd).resolve() == schau.parent.resolve()
    assert Path(cwd).resolve() != schau.resolve()


def test_rv10_sperrdatei_kein_fremdeintrag(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“: nur das Schaufenster wird ausgeliefert.
    # Faengt: die eigene Sperrdatei im Baum wurde bei gehaltener Sperre als Fremdeintrag erkannt (Abbruch 2).
    eigenes_schaufenster(schau, ["4930/" + STEMPEL + "/a.md"])
    sperre = lfh._sperre_nehmen(str(schau))
    try:
        assert not os.path.abspath(sperre).startswith(os.path.abspath(str(schau)) + os.sep)
        assert lfh._schaufenster_pruefen(str(schau)) is True
    finally:
        os.remove(sperre)


def test_rv10_kopie_kommt_ueber_staging_und_manifest(tmp_path, welt, schau, capsys):
    # Absicherung: nach dem Lauf ist jede Datei im Baum im Manifest, die Zwischenablage ist leer.
    f = schreibe(tmp_path / "o" / "a.md", "hallo\n")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert lfh._schaufenster_pruefen(str(schau)) is True
    assert os.listdir(lfh.staging_wurzel(str(schau))) == []


def test_rv10_html_nachbarn_kopiert(tmp_path, welt, schau, capsys):
    q = tmp_path / "seite"
    schreibe(q / "page.html", '<html><link href="style.css"><img src="bild/x.png"></html>')
    schreibe(q / "style.css", "body{}\n")
    schreibe(q / "bild" / "x.png", b"\x89PNG\r\n\x1a\n\x00\x00", binaer=True)
    rc, out, err = lauf(capsys, schau, str(q / "page.html"))
    assert rc == 0
    assert out.strip() == "https://%s/ks-links/4930/%s/page.html" % (HOST, STEMPEL)
    assert dateien(schau) == ["4930/%s/bild/x.png" % STEMPEL, "4930/%s/page.html" % STEMPEL,
                              "4930/%s/style.css" % STEMPEL]
    assert "LÜCKE" not in err


def test_rv10_html_nachbar_hinaus_gemeldet(tmp_path, welt, schau, capsys):
    q = tmp_path / "seite"
    schreibe(q / "page.html",
             '<a href="../aussen.txt">a</a><a href="/abs.png">b</a><img src="geheim.txt">'
             '<img src="fehlt.png"><a href="https://example.org/x">w</a>')
    schreibe(tmp_path / "aussen.txt")
    schreibe(q / "geheim.txt", "k=%s\n" % FALSCH_SCHLUESSEL)
    rc, out, err = lauf(capsys, schau, str(q / "page.html"))
    assert rc == 0 and "page.html" in out
    assert dateien(schau) == ["4930/%s/page.html" % STEMPEL]
    assert err.count("LÜCKE") >= 4
    assert "../aussen.txt" in err and "geheim.txt" in err and "fehlt.png" in err and "/abs.png" in err
    assert "example.org" not in err        # Web-Link ist keine Luecke


def test_rv10_stand_groesse_zahl(tmp_path, welt, schau, capsys):
    schreibe(schau / "4930" / "t1" / "a.txt", "12345")
    schreibe(schau / "4930" / "t1" / "b.txt", "123")
    rc = lfh.main(["--schaufenster", str(schau), "--stand"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "2 Dateien" in out and "8 Bytes" in out
    assert len(out.strip().splitlines()) == 1


def test_rv10_bild_kopie(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "foto.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00", binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert out.strip().endswith("/foto.png")
    assert dateien(schau) == ["4930/%s/foto.png" % STEMPEL]
    assert "Bild-Inhalt wird nur als Bytes" in err


def test_rv10_pdf_treffer_oder_extraktion_keine_kopie(tmp_path, welt, schau, capsys, monkeypatch):
    f = schreibe(tmp_path / "o" / "a.pdf", b"%PDF-1.4\n\x00", binaer=True)
    monkeypatch.setattr(lfh, "pdf_text", lambda pfad: "Schluessel %s" % FALSCH_SCHLUESSEL)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "Halt 2" in err
    assert dateien(schau) == []

    def kaputt(pfad):
        raise RuntimeError("Extraktion gescheitert")
    monkeypatch.setattr(lfh, "pdf_text", kaputt)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []

    monkeypatch.setattr(lfh, "pdf_text", lambda pfad: "harmloser Text")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0 and out.strip().endswith("/a.pdf")
    assert dateien(schau) == ["4930/%s/a.pdf" % STEMPEL]


def test_rv10_html_struktur_bild_200(tmp_path, welt, schau, capsys):
    q = tmp_path / "seite"
    schreibe(q / "page.html", '<html><img src="bild/x.png"></html>')
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    schreibe(q / "bild" / "x.png", png, binaer=True)
    rc, out, err = lauf(capsys, schau, str(q / "page.html"))
    assert rc == 0
    pfad = out.strip().split("/ks-links/", 1)[1]            # 4930/<stempel>/page.html
    assert (schau / pfad).is_file()
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(schau), **k)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        basis = "http://127.0.0.1:%d/" % server.server_address[1]
        bild = pfad.rsplit("/", 1)[0] + "/bild/x.png"
        with urllib.request.urlopen(basis + bild, timeout=5) as r:
            assert r.status == 200
            assert r.read() == png
        with urllib.request.urlopen(basis + pfad, timeout=5) as r:
            assert r.status == 200
    finally:
        server.shutdown()
        server.server_close()


def test_rv10_kopie_legt_leere_index_html_an(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    for ordner in (schau, schau / "4930", schau / "4930" / STEMPEL):
        assert (ordner / "index.html").read_text(encoding="utf-8") == ""


# ---------------------------------------------------------------- Klassen i, iii, iv

def test_rv10_klasse_i_durchgereicht(welt, schau, capsys):
    rc, out, err = lauf(capsys, schau, "https://github.com/Org/Repo/issues/1")
    assert rc == 0
    assert out.strip() == "https://github.com/Org/Repo/issues/1"
    assert welt.aufrufe == []


def test_rv10_klasse_iii_praefix_pfad(welt, schau, capsys):
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/dash?x=1")
    assert rc == 0
    assert out.strip() == "https://%s/p3000/dash?x=1" % HOST
    assert ["tailscale", "serve", "--bg", "--set-path", "/p3000", "http://127.0.0.1:3000"] in welt.serve_aenderungen()


def test_rv10_klasse_iii_eigener_port(welt, schau, capsys):
    rc, out, err = lauf(capsys, schau, "--eigener-port", "http://127.0.0.1:3000/dash")
    assert rc == 0
    assert out.strip() == "https://%s:3000/dash" % HOST
    assert ["tailscale", "serve", "--bg", "--https=3000", "http://127.0.0.1:3000"] in welt.serve_aenderungen()


def test_rv10_klasse_iv_abgelehnt(welt, schau, capsys):
    rc, out, err = lauf(capsys, schau, "file:///C:/ks/x.md")
    assert rc == 2 and out == ""
    assert "link_fuer_hans" in err or "Pfad" in err
    rc, out, err = lauf(capsys, schau, "Z:\\gibt\\es\\nicht.md")
    assert rc == 1 and out == "" and "nicht gefunden" in err   # Pfad-Argument: Klasse (ii), Datei fehlt
    assert welt.serve_aenderungen() == []


# ---------------------------------------------------------------- fail-closed, Kollision

@pytest.mark.parametrize("rc_, roh", [(1, "{}"), (0, "kein json"), (0, ""), (0, "[1]")])
def test_rv10_serve_status_unlesbar_abbruch(welt, schau, capsys, rc_, roh):
    welt.serve_rc, welt.serve_roh = rc_, roh
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 1 and out == ""
    assert welt.serve_aenderungen() == []


def test_rv10_geteilter_knoten_abbruch(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "a.md")
    welt.status = _status(peers={"k9": {"DNSName": "fremd.ts.net.", "UserID": 1, "ShareeNode": True}})
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []
    welt.status = _status(peers={"k9": {"DNSName": "fremd.ts.net.", "UserID": 7, "ShareeNode": False}})
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 2 and out == ""
    assert welt.serve_aenderungen() == []
    welt.status_roh = "kaputt"
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 1 and out == ""


def test_rv10_funnel_abbruch(tmp_path, welt, schau, capsys):
    welt.serve = {"AllowFunnel": {HOST + ":443": True}}
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 2 and out == ""
    assert welt.serve_aenderungen() == []
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert dateien(schau) == []


def test_rv10_freier_pfad_neben_fremdem_root(welt, schau, capsys):
    welt.serve = {"TCP": {"443": {"HTTPS": True}},
                  "Web": {HOST + ":443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3200"}}}}}
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 0
    assert out.strip() == "https://%s/p3000/" % HOST
    assert len(welt.serve_aenderungen()) == 1
    for a in welt.aufrufe:
        assert "reset" not in a and "--https=443" not in a and "off" not in a


def test_rv10_kollision_ks_links_abbruch(welt, schau, capsys):
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {"/ks-links": {"Proxy": "http://127.0.0.1:9999"}}}}}
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and got.out == ""
    assert "/ks-links" in got.err
    assert welt.serve_aenderungen() == []
    assert not schau.exists() and welt.gestartet == []     # nichts angelegt, nichts gestartet
    # /p<port> mit fremdem Ziel
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {"/p3000": {"Proxy": "http://127.0.0.1:9999"}}}}}
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 2 and out == "" and "/p3000" in err
    assert welt.serve_aenderungen() == []


def test_rv10_kollision_port_abbruch(welt, schau, capsys):
    welt.serve = {"TCP": {"3000": {"HTTPS": True}},
                  "Web": {HOST + ":3000": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9999"}}}}}
    rc, out, err = lauf(capsys, schau, "--eigener-port", "http://localhost:3000/")
    assert rc == 2 and out == "" and "3000" in err
    assert welt.serve_aenderungen() == []


def test_rv10_eigener_eintrag_wird_nicht_doppelt_angelegt(welt, schau, capsys):
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {"/p3000": {"Proxy": "http://127.0.0.1:3000"}}}}}
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/a")
    assert rc == 0 and out.strip() == "https://%s/p3000/a" % HOST
    assert welt.serve_aenderungen() == []


def test_rv10_rechnername_aus_dnsname(tmp_path, welt, schau, capsys):
    welt.status = _status(self_extra={"DNSName": "ganzanders.tail9.ts.net."})
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert out.startswith("https://ganzanders.tail9.ts.net/ks-links/")
    quelle = (REPO / "scripts" / "link_fuer_hans.py").read_text(encoding="utf-8").lower()
    for name in ("hans02", "hans-mini", "razer"):
        assert name not in quelle


# ---------------------------------------------------------------- Dienst (zusaetzlich zur Mindestliste)

def test_rv10_dienst_stop_nur_eigener_pfad(welt, schau, capsys):
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {
        "/": {"Proxy": "http://127.0.0.1:3200"},
        "/ks-links": {"Proxy": "http://127.0.0.1:%d" % lfh.PORT_DATEI_DIENST}}}}}
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "stop"])
    capsys.readouterr()
    assert rc == 0
    assert welt.serve_aenderungen() == [["tailscale", "serve", "--set-path", "/ks-links", "off"]]


def test_rv10_dienst_einrichten_ohne_ja_fuehrt_nichts_aus(welt, schau, capsys, monkeypatch):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "einrichten"])
    got = capsys.readouterr()
    assert rc == 0
    assert welt.aufrufe == []
    assert "schtasks" in got.err
    assert "testkonto" not in got.out + got.err
    assert "TESTRECHNER" not in got.out + got.err


def test_rv10_dienst_einrichten_ausloeser_nur_eigener_benutzer(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.setattr(lfh.tempfile, "tempdir", str(tmp_path))
    aufrufe = []
    def fake(args, cwd=None):
        aufrufe.append((list(args), Path(args[5]).read_text(encoding="utf-16") if "/XML" in args else ""))
        return 0, "", ""
    monkeypatch.setattr(lfh, "aufruf", fake)
    rc = lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten", "--ja"])
    capsys.readouterr()
    assert len(aufrufe) == 1
    args, xml = aufrufe[0]
    assert args[:5] == ["schtasks", "/Create", "/TN", "KS-Links-Dienst", "/XML"]
    assert args[6:] == ["/F"]
    assert rc == 0
    assert not Path(args[5]).exists()
    root = ET.fromstring(xml)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    def wert(pfad):
        return root.find("t:" + pfad.replace("/", "/t:"), ns).text
    assert wert("Triggers/LogonTrigger/UserId") == r"TESTRECHNER\testkonto"
    assert wert("Principals/Principal/UserId") == r"TESTRECHNER\testkonto"
    assert wert("Principals/Principal/LogonType") == "InteractiveToken"
    assert wert("Principals/Principal/RunLevel") == "LeastPrivilege"
    assert wert("Triggers/LogonTrigger/Enabled") == "true"
    assert wert("Settings/Enabled") == "true"
    assert wert("Settings/MultipleInstancesPolicy") == "IgnoreNew"
    assert wert("Settings/DisallowStartIfOnBatteries") == "false"
    assert wert("Settings/StopIfGoingOnBatteries") == "false"
    assert wert("Settings/StartWhenAvailable") == "true"
    assert wert("Settings/ExecutionTimeLimit") == "PT10M"
    assert wert("Actions/Exec/Command") == sys.executable
    assert wert("Actions/Exec/Arguments") == '"%s" dienst start' % os.path.abspath(lfh.__file__)


def test_rv10_dienst_einrichten_ersetzt_und_nennt_kein_konto(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\testkonto")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    monkeypatch.setattr(sys, "executable", r"C:\Users\testkonto\Python\python.exe")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    monkeypatch.setattr(lfh.tempfile, "tempdir", str(tmp_path))
    aufrufe = []
    def fake(args, cwd=None):
        aufrufe.append((list(args), Path(args[5]).read_text(encoding="utf-16")))
        return 1, "", r"Fehler TESTRECHNER\testkonto C:\Users\testkonto"
    monkeypatch.setattr(lfh, "aufruf", fake)
    basis = ["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten"]
    assert lfh.main(basis) == 0
    ausgabe = capsys.readouterr()
    assert "%USERPROFILE%" in ausgabe.err
    assert "testkonto" not in ausgabe.out + ausgabe.err
    assert "TESTRECHNER" not in ausgabe.out + ausgabe.err
    assert aufrufe == [] and list(tmp_path.iterdir()) == []
    assert lfh.main(basis + ["--ja"]) == 1
    ausgabe = capsys.readouterr()
    assert "testkonto" not in ausgabe.out + ausgabe.err
    assert "TESTRECHNER" not in ausgabe.out + ausgabe.err
    assert len(aufrufe) == 1 and aufrufe[0][0][-1] == "/F"
    assert not Path(aufrufe[0][0][5]).exists()
    root = ET.fromstring(aufrufe[0][1])
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.find("t:Actions/t:Exec/t:Command", ns).text == sys.executable


def test_rv10_dienst_einrichten_fehlergrund_ohne_konto(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\testkonto")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    monkeypatch.setattr(lfh.tempfile, "tempdir", str(tmp_path))
    pfade = []
    def fake(args, cwd=None):
        pfade.append(args[5])
        return 1, "", r"FEHLER: Zugriff verweigert TESTRECHNER\testkonto " + args[5]
    monkeypatch.setattr(lfh, "aufruf", fake)
    assert lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten", "--ja"]) == 1
    ausgabe = capsys.readouterr().err
    assert "Zugriff verweigert" in ausgabe
    assert "Exit 1" in ausgabe
    assert "testkonto" not in ausgabe and "TESTRECHNER" not in ausgabe
    assert pfade[0] not in ausgabe
    monkeypatch.setenv("USERNAME", "user")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\user")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    monkeypatch.setattr(sys, "executable", r"C:\Users\user\python.exe")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    assert lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten"]) == 0
    assert "%USERPROFILE%" in capsys.readouterr().err


def test_rv10_dienst_einrichten_dateifehler_ohne_konto(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\testkonto")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    aufrufe = []
    def fehler(*args, **kwargs):
        raise PermissionError(r"Zugriff C:\Users\testkonto\datei.xml TESTRECHNER")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    monkeypatch.setattr(lfh.tempfile, "NamedTemporaryFile", fehler)
    monkeypatch.setattr(lfh, "aufruf", lambda *a, **k: aufrufe.append(a))
    assert lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten", "--ja"]) == 1
    ausgabe = capsys.readouterr().err
    assert "PermissionError" in ausgabe
    assert "testkonto" not in ausgabe and "TESTRECHNER" not in ausgabe
    assert not aufrufe


def test_rv10_dienst_einrichten_loeschfehler_aendert_ergebnis_nicht(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\testkonto")  # benutzerpfad-ok: erfundener Pfad, kein Dateizugriff
    class Datei:
        name = str(tmp_path / "datei.xml")
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def write(self, text):
            pass
    monkeypatch.setattr(lfh.tempfile, "NamedTemporaryFile", lambda **kwargs: Datei())
    versuche, pausen = [], []
    def loeschen(pfad):
        versuche.append(pfad)
        raise PermissionError("testkonto")
    monkeypatch.setattr(lfh.os, "remove", loeschen)
    monkeypatch.setattr(lfh.time, "sleep", pausen.append)
    for code in (0, 1):
        monkeypatch.setattr(lfh, "aufruf", lambda *args, **kwargs: (code, "", "Zugriff verweigert"))
        assert lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten", "--ja"]) == code
        ausgabe = capsys.readouterr()
        text = ausgabe.out + ausgabe.err
        assert "Warnung" in text and "datei.xml" in text
        assert "testkonto" not in text and "TESTRECHNER" not in text
        assert str(tmp_path) not in text
        if code:
            assert "Zugriff verweigert" in text
    assert len(versuche) == 6 and pausen == [0.2] * 4


def test_rv10_dienst_einrichten_ohne_benutzername_legt_nichts_an(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "testkonto")
    monkeypatch.setenv("USERDOMAIN", "TESTRECHNER")
    monkeypatch.delenv("USERNAME")
    monkeypatch.setattr(lfh.tempfile, "tempdir", str(tmp_path))
    aufrufe = []
    monkeypatch.setattr(lfh, "aufruf", lambda *a, **k: aufrufe.append(a))
    assert lfh.main(["--schaufenster", str(tmp_path / "schau"), "dienst", "einrichten", "--ja"]) == 1
    assert "USERNAME" in capsys.readouterr().err
    assert not aufrufe and list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------- Nachbesserung Runde 1 (Pruefbefunde)
# Rueckverfolgung: Pruefbefund Runde 1 (Einwaende zu Dienstport, Sperrliste, Bildtyp, blob, origin).

def test_rv10_dienst_start_fremder_port_abbruch(welt, schau, capsys, monkeypatch):
    monkeypatch.setattr(lfh, "_port_lauscht", lambda p: True)
    monkeypatch.setattr(lfh, "_eigener_server", lambda p, s=None: False)
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and got.out == "" and "fremden Prozess" in got.err
    assert welt.serve_aenderungen() == []


def _stop_mit_pid(welt, schau, capsys, monkeypatch, befehlszeile):
    schau.parent.mkdir(parents=True, exist_ok=True)
    Path(lfh._pid_datei(str(schau))).write_text(json.dumps({"pid": 4242}), encoding="utf-8")
    beendet = []
    zeile = befehlszeile.replace("{S}", str(schau)) if befehlszeile else befehlszeile
    monkeypatch.setattr(lfh, "_prozess_befehlszeile", lambda pid: zeile)
    monkeypatch.setattr(lfh, "_prozess_beenden", lambda pid: beendet.append(pid))
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "stop"])
    got = capsys.readouterr()
    return rc, got.err, beendet


def test_rv10_dienst_stop_beendet_fremden_prozess_nicht(welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (stop beendet nur den eigenen Server);
    # PID wiederverwendet: Befehlszeile ohne http.server/Port, unlesbar, oder anderer Port.
    for zeile in ("C:\\Programme\\fremd.exe --x", None, "python -m http.server 8000"):
        rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, zeile)
        assert rc == 0 and beendet == []
        assert "nichts beendet" in err


def test_rv10_dienst_stop_beendet_eigenen_server(welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (stop beendet den eigenen Server).
    zeile = "python -m http.server %d --bind 127.0.0.1 --directory {S}" % lfh.PORT_DATEI_DIENST
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, zeile)
    assert rc == 0 and beendet == [4242]
    assert not any(a[0] == "taskkill" for a in welt.aufrufe)    # `_prozess_beenden` ist ersetzt: kein echter Kill


def test_rv10_datei_startet_dienst_selbst(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (ein Link ohne Dienst waere tot).
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0 and out.strip().endswith("/a.md")
    assert welt.gestartet == [str(schau)]
    assert ["tailscale", "serve", "--bg", "--set-path", "/ks-links",
            "http://127.0.0.1:%d" % lfh.PORT_DATEI_DIENST] in welt.serve_aenderungen()
    assert "WARNUNG" not in err


def test_rv10_dienst_start_scheitert_kein_link(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (kein toter Link mit Exit 0).
    welt.start_scheitert = True
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 1 and out == ""
    assert "keinen Link" in err
    assert welt.serve_aenderungen() == []


def test_rv10_laufender_dienst_wird_nicht_neu_gestartet(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“.
    welt.laeuft = True
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {
        "/ks-links": {"Proxy": "http://127.0.0.1:%d" % lfh.PORT_DATEI_DIENST}}}}}
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0 and welt.gestartet == [] and welt.serve_aenderungen() == []


def test_rv10_fremder_port_bei_datei_nichts_angelegt(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Kollisionsprüfung“ (Fremd-Port wird geprueft, BEVOR etwas angelegt wird).
    welt.laeuft, welt.eigener = True, False
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "fremden Prozess" in err
    assert not schau.exists() and welt.serve_aenderungen() == []


def test_rv10_dienst_start_fremdes_schaufenster_abbruch(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (nur ein vom Skript angelegtes Schaufenster).
    schreibe(schau / "privat.txt", "nicht fuers Tailnet\n")
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and got.out == "" and "nicht von diesem Skript" in got.err
    assert welt.gestartet == [] and welt.serve_aenderungen() == []
    assert not (schau / lfh.KENNUNG_DATEI).exists()
    # Kennung vorhanden, aber ein fremder Ordner darin: ebenfalls Abbruch
    eigenes_schaufenster(schau, [])
    (schau / "privat.txt").unlink()
    schreibe(schau / "4930" / "meine-notizen" / "a.txt")
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and "fremder Eintrag" in got.err and welt.gestartet == []


def test_rv10_dienst_start_eigenes_schaufenster_ok(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“.
    eigenes_schaufenster(schau, ["4930/%s/a.md" % STEMPEL])
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 0 and got.out.strip() == "https://%s/ks-links/" % HOST
    assert welt.gestartet == [str(schau)]


def test_rv10_peer_feld_fehlt_abbruch(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „fail-closed bei unlesbarem tailscale status“ (Peer fehlt = nicht belegt).
    f = schreibe(tmp_path / "o" / "a.md")
    welt.status = {"Self": {"DNSName": DNS, "UserID": 1, "ShareeNode": False}}
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 1 and out == "" and not schau.exists()
    welt.status = {"Self": {"DNSName": DNS, "UserID": 1}, "Peer": None}     # Feld da, keine Peers: zulaessig
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    welt.status = {"Peer": {}}                                               # Self fehlt
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 1 and out == ""


def test_rv10_funnel_status_befehl_abbruch(welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „AllowFunnel → Abbruch“ (zweite Quelle: `tailscale funnel status --json`).
    welt.funnel_roh = json.dumps({"AllowFunnel": {HOST + ":443": True}})
    rc, out, err = lauf(capsys, schau, "http://localhost:3000/")
    assert rc == 2 and out == "" and welt.serve_aenderungen() == []


def test_rv10_html_nachbar_symlink_auf_gesperrtes_ziel(tmp_path, welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10 „Nachbar … mit Treffer → nicht kopiert, Lücke gemeldet“ (Sperrliste auch am Ziel).
    q = tmp_path / "seite"
    schreibe(q / "page.html", '<img src="bild.txt">')
    schreibe(q / "bild.txt", "harmlos\n")
    schreibe(q / "server.key", "harmlos\n")
    _symlink_simulieren(monkeypatch, {q / "bild.txt": q / "server.key"})
    rc, out, err = lauf(capsys, schau, str(q / "page.html"))
    assert rc == 0
    assert dateien(schau) == ["4930/%s/page.html" % STEMPEL]
    assert "LÜCKE" in err and "bild.txt" in err


def test_rv10_punktordner_ausserhalb_repo_gesperrt(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / ".ssh" / "config", "Host x\n")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "Halt 2" in err
    assert dateien(schau) == []


def test_rv10_symlink_mit_gesperrtem_namen_abgelehnt(tmp_path, welt, schau, capsys, monkeypatch):
    ziel = schreibe(tmp_path / "o" / "harmlos.md")
    link = schreibe(tmp_path / "o" / "x.pem", "harmlos\n")
    _symlink_simulieren(monkeypatch, {link: ziel})     # Link x.pem zeigt auf harmlos.md (simuliert)
    rc, out, err = lauf(capsys, schau, str(link))
    assert rc == 2 and out == ""
    assert dateien(schau) == []


def test_rv10_gesperrte_datei_kein_blob_link(tmp_path, welt, schau, capsys):
    f = repo_datei(tmp_path, welt, rel="cfg/id_rsa")
    welt.versioniert, welt.gepusht = True, True
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""


def test_rv10_textdatei_als_png_wird_gescannt(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "notiz.png", "Zugang: %s\n" % FALSCH_SCHLUESSEL)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "Halt 2" in err
    assert dateien(schau) == []


def test_rv10_nur_origin_zweig_als_push_nachweis(tmp_path, welt, schau, capsys, monkeypatch):
    f = repo_datei(tmp_path, welt)
    welt.versioniert = True
    orig = welt.__call__

    def andere_remote(args, cwd=None):
        if list(args)[1:3] == ["branch", "-r"]:
            return 0, "  upstream/main\n  fork/x\n", ""
        return orig(args, cwd)
    monkeypatch.setattr(lfh, "aufruf", andere_remote)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0 and "github.com" not in out


# ---------------------------------------------------------------- Nachbesserung Runde 2+3 (Pruefbefunde)
WAVE = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00" + FALSCH_SCHLUESSEL.encode() + b"\x00" * 64


@pytest.mark.parametrize("endung", [".png", ".webp"])
def test_rv10_wave_unter_bildendung_keine_kopie(tmp_path, welt, schau, capsys, endung):
    # Rueckverfolgung: BAUPLAN RV-10 „Binärdatei außer Bild/PDF → keine Kopie“ (Bild nur mit echter Magie je Format).
    f = schreibe(tmp_path / "o" / ("notiz" + endung), WAVE, binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""
    assert not schau.exists() or dateien(schau) == []


def test_rv10_echtes_webp_und_bmp_werden_kopiert(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „**Bild** → Kopie“ (WEBP mit WEBP-Kennung, BMP mit plausiblem Kopf).
    webp = schreibe(tmp_path / "o" / "a.webp", b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * 16, binaer=True)
    kopf = b"BM" + (54 + 16).to_bytes(4, "little") + b"\x00\x00\x00\x00" + (54).to_bytes(4, "little")
    bmp = schreibe(tmp_path / "o" / "a.bmp", kopf + (40).to_bytes(4, "little") + b"\x00" * 36 + b"\x00" * 16, binaer=True)
    for f in (webp, bmp):
        rc, out, err = lauf(capsys, schau, str(f))
        assert rc == 0 and out.strip().endswith("/" + f.name)


def test_rv10_bmp_mit_unplausiblem_kopf_keine_kopie(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Binärdatei außer Bild/PDF → keine Kopie“ (BM ohne plausible Kopf-Größe).
    f = schreibe(tmp_path / "o" / "a.bmp", b"BM" + b"\xff" * 30 + b"\x00" * 40, binaer=True)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == ""


def _kopie_anlegen(tmp_path, welt, schau, capsys):
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    welt.aufrufe.clear()
    welt.gestartet.clear()


def test_rv10_dienst_start_nach_eigener_kopie_ok(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (Manifest passt zu dem, was das Skript anlegte).
    _kopie_anlegen(tmp_path, welt, schau, capsys)
    welt.laeuft = False
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    assert rc == 0 and welt.gestartet == [str(schau)]


def test_rv10_dienst_start_fremde_datei_im_zeitstempelordner_abbruch(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (nur Skript-Inhalt; Manifest vergleicht den ganzen Baum).
    _kopie_anlegen(tmp_path, welt, schau, capsys)
    ordner = next(p for p in (schau / "4930").iterdir())
    schreibe(ordner / "fremd.txt", "nicht vom Skript\n")
    welt.laeuft = False
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and got.out == "" and "fremder Eintrag" in got.err
    assert welt.gestartet == [] and welt.serve_aenderungen() == []


def test_rv10_dienst_start_veraenderte_kopie_abbruch(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (veraenderter Eintrag = Abbruch, nichts freigegeben).
    _kopie_anlegen(tmp_path, welt, schau, capsys)
    kopie = next(p for p in (schau / "4930").rglob("a.md"))
    kopie.write_text("nachtraeglich veraendert\n", encoding="utf-8")
    welt.laeuft = False
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and "veraendert" in got.err and welt.gestartet == []


def test_rv10_dienst_start_symlink_im_schaufenster_abbruch(tmp_path, welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (nachtraeglich eingefuegter Symlink wird nicht ausgeliefert).
    _kopie_anlegen(tmp_path, welt, schau, capsys)
    ordner = next(p for p in (schau / "4930").iterdir())
    schreibe(ordner / "link.txt", "tarnung\n")        # Platzhalter, als Symlink simuliert
    echt = os.path.islink
    monkeypatch.setattr(os.path, "islink",
                        lambda p: os.path.basename(str(p)) == "link.txt" or echt(p))
    welt.laeuft = False
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and "fremder Eintrag" in got.err and welt.gestartet == []


def test_rv10_dienst_start_ohne_manifest_abbruch(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (Kennung allein genuegt nicht; Manifest fehlt = fremd).
    schreibe(schau / lfh.KENNUNG_DATEI, TEST_KENNUNG_TEXT)
    schreibe(schau / "4930" / STEMPEL / "a.md")
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "start"])
    got = capsys.readouterr()
    assert rc == 2 and welt.gestartet == [] and "nicht von diesem Skript" in got.err


@pytest.mark.parametrize("zeile", [
    "python -m http.server 8000 --bind 127.0.0.1 --directory C:/archiv/47930",
    "python -m http.server 47930 --directory X",                       # ohne --bind 127.0.0.1
    "python -m http.server 8000 47930 --bind 127.0.0.1",               # Port-Argument ist nicht das folgende
])
def test_rv10_dienst_stop_pid_argumente_fremd_nicht_beendet(welt, schau, capsys, monkeypatch, zeile):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (stop beendet nur den eigenen Server; Argumente, nicht Teilstring).
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, zeile)
    assert rc == 0 and beendet == [] and "nichts beendet" in err


def test_rv10_dienst_stop_pid_mit_leerzeichen_im_verzeichnis_beendet(welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (stop beendet den eigenen Server auch bei Leerzeichen im Pfad).
    zeile = 'python -m http.server %d --bind 127.0.0.1 --directory "{S}"' % lfh.PORT_DATEI_DIENST
    rc, err, beendet = _stop_mit_pid(welt, schau, capsys, monkeypatch, zeile)
    assert rc == 0 and beendet == [4242]


def test_rv10_manifest_eintragen_zwei_gleichzeitige_beide_drin(tmp_path, monkeypatch):
    """Fundstelle: BAUPLAN RV-10 „Datei-Dienst je Rechner“ (Schaufenster nur Skript-Inhalt); Runde-4-Urteil: gegenseitiger Ausschluss.
    Eintragung A haelt die Sperre (blockiert im Hashen), B startet mit demselben Altstand -> B muss warten, beide Eintraege am Ende."""
    import threading
    schau = tmp_path / "schau"
    schreibe(schau / "A" / "a.md", "a\n")
    schreibe(schau / "B" / "b.md", "b\n")
    drin, weiter = threading.Event(), threading.Event()
    echt = lfh._sha

    def langsam(pfad):
        if pfad.endswith("a.md"):
            drin.set()
            assert weiter.wait(10)
        return echt(pfad)
    monkeypatch.setattr(lfh, "_sha", langsam)
    monkeypatch.setattr(lfh, "SPERRE_SCHRITT_SEKUNDEN", 0.01)
    ta = threading.Thread(target=lfh.manifest_eintragen, args=(str(schau), ["A/a.md"]))
    tb = threading.Thread(target=lfh.manifest_eintragen, args=(str(schau), ["B/b.md"]))
    ta.start()
    assert drin.wait(10)
    tb.start()
    tb.join(0.3)
    assert tb.is_alive()   # B wartet auf die Sperre
    weiter.set()
    ta.join(10)
    tb.join(10)
    assert set(lfh._manifest_lesen(str(schau))) == set(["A/a.md", "B/b.md"])
    assert not os.path.exists(lfh.sperr_pfad(str(schau)))


def test_rv10_manifest_verwaiste_sperre_abbruch_nicht_geloescht(tmp_path, monkeypatch):
    """Fundstelle: Runde-4-Urteil: verwaiste Sperre -> Meldung, nicht still loeschen."""
    schau = tmp_path / "schau"
    schreibe(schau / "A" / "a.md", "a\n")
    sperre = schreibe(Path(lfh.sperr_pfad(str(schau))), "")
    monkeypatch.setattr(lfh, "SPERRE_VERWAIST_SEKUNDEN", -1)
    with pytest.raises(lfh.Abbruch) as e:
        lfh.manifest_eintragen(str(schau), ["A/a.md"])
    assert e.value.rc == 1 and "verwaiste Sperre" in e.value.text
    assert sperre.exists()


# ---------------------------------------------------------------- Nachbesserung Runde 2 (Hand-Audit 2)

def test_rv10_html_gepusht_trotzdem_kopie(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Umfang (ii): „Sonst (ungepusht, geaendert, `_runtime/`, Bilder, HTML, ausserhalb jedes Repos)“.
    # Faengt: eine versionierte, gepushte HTML-Datei bekam einen GitHub-blob-Link (zeigt den Quelltext, nicht die Seite).
    f = repo_datei(tmp_path, welt, rel="docs/seite.html", inhalt="<p>hallo</p>\n")
    welt.versioniert, welt.gepusht = True, True
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    assert "github.com" not in out and out.strip().endswith("/seite.html")
    assert dateien(schau) == ["4930/%s/seite.html" % STEMPEL]


def test_rv10_nach_start_kennung_pruefen(tmp_path, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, „Datei-Dienst je Rechner“: nur das Schaufenster wird ausgeliefert.
    # Faengt: der Start meldete Erfolg, sobald irgendein Prozess den Port belegte (Kennung/PID ungeprueft).
    schau = tmp_path / "schaufenster"
    schau.mkdir()

    class P:
        pid = 778
    lauscht = {"ja": False}   # Port lauscht erst nach dem Start (Vorab-Pruefung unter der Sperre)

    def popen(*a, **k):
        lauscht["ja"] = True
        return P()
    monkeypatch.setattr(lfh.subprocess, "Popen", popen)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: lauscht["ja"])
    # Abweichung (V7/V8): Startfrist 0 nur, damit der Fehlerfall sofort endet; die Pruefung selbst bleibt unveraendert.
    monkeypatch.setattr(lfh, "SERVER_START_SEKUNDEN", 0)
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: False)    # Port belegt, aber falsche Kennung/PID
    with pytest.raises(lfh.Abbruch) as e:
        lfh._server_starten(str(schau))
    assert e.value.rc == 1
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: True)
    lauscht["ja"] = False
    lfh._server_starten(str(schau))                                            # richtige Kennung + PID: kein Abbruch


@pytest.mark.parametrize("meta", [lfh.KENNUNG_DATEI, lfh.MANIFEST_DATEI])
def test_rv10_metadatei_als_verweis_abbruch(tmp_path, welt, schau, monkeypatch, meta):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „Pfad mit `..` oder Symlink aus dem Quellbereich hinaus → abgelehnt“.
    # Faengt: Kennungsdatei/Manifest wurden vor der Symlink-/Junction-Pruefung uebersprungen.
    eigenes_schaufenster(schau, ["4930/" + STEMPEL + "/a.md"])
    assert lfh._schaufenster_pruefen(str(schau)) is True
    echt = lfh._ist_verweis
    monkeypatch.setattr(lfh, "_ist_verweis", lambda p: os.path.basename(p) == meta or echt(p))
    with pytest.raises(lfh.Abbruch) as e:
        lfh._schaufenster_pruefen(str(schau))
    assert e.value.rc == 2


def test_rv10_cmdline_liste_mit_leerzeichen(tmp_path, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, „Datei-Dienst je Rechner“: nur das Schaufenster wird ausgeliefert.
    # Faengt: `" ".join(cmdline())` verwarf die Argumentgrenzen (Pfad mit Leerzeichen, Befehl als ein Argument).
    import types
    schau = tmp_path / "mit leerzeichen" / "schaufenster"
    port = str(lfh.PORT_DATEI_DIENST)
    liste = ["python", "-m", "http.server", port, "--bind", "127.0.0.1", "--directory", str(schau)]
    fake = types.SimpleNamespace(Process=lambda pid: types.SimpleNamespace(cmdline=lambda: list(liste)))
    monkeypatch.setitem(sys.modules, "psutil", fake)
    assert lfh._prozess_befehlszeile(1) == liste                      # Argumentliste, nicht ein verbundener Text
    assert lfh._ist_unser_server(lfh._prozess_befehlszeile(1), str(schau)) is True
    # Ein einziges Argument, das nur wie unsere Befehlszeile aussieht, zaehlt nicht.
    einzeln = ["python", "-m http.server %s --bind 127.0.0.1 --directory %s" % (port, schau)]
    assert lfh._ist_unser_server(einzeln, str(schau)) is False
    # Text-Befehlszeile (ohne psutil) wird mit den Regeln der Plattform in Argumente zerlegt.
    zeile = 'python -m http.server %s --bind 127.0.0.1 --directory "%s"' % (port, schau)
    assert lfh._ist_unser_server(zeile, str(schau)) is True


def test_rv10_nutzdatei_namens_basis_index(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Umfang (ii): „Kopie“ (die Kopie traegt die geprueften Bytes der Nutzdatei).
    # Faengt: die interne Hilfsdatei `_basis_index.html` lag im selben Staging-Ordner und leerte die gleichnamige Nutzdatei.
    f = schreibe(tmp_path / "o" / "_basis_index.html", "<p>Inhalt der Nutzdatei</p>\n")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 0
    kopie = schau / "4930" / STEMPEL / "_basis_index.html"
    assert kopie.read_text(encoding="utf-8") == "<p>Inhalt der Nutzdatei</p>\n"
    assert (schau / "4930" / "index.html").is_file()                    # die Hilfsdatei selbst wird weiter angelegt


@pytest.mark.parametrize("peer", [[], "", 0, False, [1], "x"])
def test_rv10_peer_falscher_typ_abbruch(tmp_path, welt, schau, capsys, peer):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „`tailscale status --json` mit geteiltem/fremdem Knoten“ (nur dict oder null).
    # Faengt: `d["Peer"] or {}` machte leere, falsch typisierte Werte zu „keine Peers“.
    f = schreibe(tmp_path / "o" / "a.md")
    welt.status = {"Self": {"DNSName": DNS, "UserID": 1, "ShareeNode": False}, "Peer": peer}
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 1 and out == "" and not schau.exists()


# ---------------------------------------------------------------- Nachbesserung Runde 3 (Hand-Audit 3)

def test_rv10_blob_nach_inhalts_scan(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Umfang (ii): „prueft der Befehl (1) den Namen gegen die Sperrliste“ (und den Inhalt).
    # Faengt: der GitHub-blob-Link wurde vor dem Inhalts-Scan zurueckgegeben (Geheimnis im Text, Link trotzdem genannt).
    f = repo_datei(tmp_path, welt, inhalt="k=%s\n" % FALSCH_SCHLUESSEL)
    welt.versioniert, welt.gepusht = True, True
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "GitHub" in err and "Halt 2" in err
    assert FALSCH_SCHLUESSEL not in err


@pytest.mark.parametrize("wer", ["schaufenster", "dach"])
def test_rv10_schaufenster_selbst_verweis_abbruch(tmp_path, welt, schau, capsys, monkeypatch, wer):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „Pfad mit `..` oder Symlink aus dem Quellbereich hinaus → abgelehnt“.
    # Faengt: der Schaufenster-Ordner selbst (oder das Dach darueber) als Symlink/Junction wurde nicht geprueft.
    eigenes_schaufenster(schau, ["4930/" + STEMPEL + "/a.md"])
    ziel = os.path.normcase(os.path.abspath(str(schau if wer == "schaufenster" else schau.parent)))
    echt = lfh._ist_verweis
    monkeypatch.setattr(lfh, "_ist_verweis", lambda p: os.path.normcase(os.path.abspath(p)) == ziel or echt(p))
    f = schreibe(tmp_path / "o" / "a.md")
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "Symlink" in err
    assert welt.gestartet == [] and welt.serve_aenderungen() == []


def test_rv10_manifest_tmp_ausserhalb_baum(tmp_path, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Datei-Dienst je Rechner: „nur das Schaufenster wird ausgeliefert“.
    # Faengt: die Manifest-Temp-Datei lag im ausgelieferten Baum (kurz als Fremdeintrag, am Server erreichbar).
    schau = tmp_path / "schau"
    schreibe(schau / "A" / "a.md", "a\n")
    ersetzt = []
    echt = os.replace

    def merke(s, d):
        ersetzt.append((str(s), str(d)))
        return echt(s, d)
    monkeypatch.setattr(os, "replace", merke)
    lfh.manifest_eintragen(str(schau), ["A/a.md"])
    manifest = [(s, d) for s, d in ersetzt if d.endswith(lfh.MANIFEST_DATEI)]
    assert len(manifest) == 1
    wurzel = os.path.normcase(os.path.abspath(str(schau))) + os.sep
    assert not os.path.normcase(os.path.abspath(manifest[0][0])).startswith(wurzel)
    assert not any(p.name.endswith(".tmp") for p in schau.rglob("*"))


def test_rv10_stop_nur_mit_eigener_kennung(welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Kollisionspruefung: „Abgeschaltet wird nur der eigene Pfad“.
    # Faengt: Pfad und Ziel stimmten -> abgeschaltet, obwohl auf dem Port ein Server ohne unsere Kennung antwortet.
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {
        "/ks-links": {"Proxy": "http://127.0.0.1:%d" % lfh.PORT_DATEI_DIENST}}}}}
    welt.eigener = False
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "stop"])
    got = capsys.readouterr()
    assert rc == 2 and "Kennung" in got.err and "nichts abgeschaltet" in got.err
    assert welt.serve_aenderungen() == []
    welt.eigener = True                                        # Absicherung: mit Kennung wird abgeschaltet
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "stop"])
    capsys.readouterr()
    assert rc == 0 and welt.serve_aenderungen() == [["tailscale", "serve", "--set-path", "/ks-links", "off"]]


def test_rv10_start_unter_sperre(tmp_path, welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Datei-Dienst je Rechner: „nur das Schaufenster wird ausgeliefert“.
    # Faengt: (a) der Server-Start schrieb Kennung/Zustand ohne Sperre und ohne Port-Neupruefung; (b) der Link wurde
    # genannt, ohne den Baum vor der Ausgabe erneut gegen das Manifest zu pruefen (Gegenposition zu Einwand 8).
    schau.mkdir()
    zustand = {"gesperrt": None, "lauscht": False}

    class P:
        pid = 779

    def popen(*a, **k):
        zustand["gesperrt"] = os.path.exists(lfh.sperr_pfad(str(schau)))
        zustand["lauscht"] = True
        return P()
    monkeypatch.setattr(lfh.subprocess, "Popen", popen)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: zustand["lauscht"])
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: True)
    _ECHTER_SERVER_STARTEN(str(schau))
    assert zustand["gesperrt"] is True
    assert not os.path.exists(lfh.sperr_pfad(str(schau)))                    # Sperre danach frei
    assert not Path(lfh._pid_datei(str(schau)) + ".tmp").exists()            # Zustandsdatei atomar ersetzt
    # Fremder Port unter der Sperre: kein zweiter Start, Abbruch 2.
    zustand["lauscht"] = True
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: False)
    with pytest.raises(lfh.Abbruch) as e:
        _ECHTER_SERVER_STARTEN(str(schau))
    assert e.value.rc == 2 and not os.path.exists(lfh.sperr_pfad(str(schau)))

    # (b) Baum nach dem Start veraendert: kein Link, Dienst-Stopp wird versucht.
    f = schreibe(tmp_path / "o" / "a.md")
    welt.eigener, welt.laeuft = True, False
    schau = tmp_path / "schaufenster2"      # frisches Schaufenster (das erste traegt nur die Kennung des Test-Starts)

    def server_mit_fremddatei(s):
        welt.laeuft = True
        schreibe(Path(s) / "4930" / "fremd.txt", "eingeschmuggelt\n")
    monkeypatch.setattr(lfh, "_server_starten", server_mit_fremddatei)
    monkeypatch.setattr(lfh, "_port_lauscht", lambda port: welt.laeuft)
    monkeypatch.setattr(lfh, "_eigener_server", lambda port, s=None: welt.eigener)
    rc, out, err = lauf(capsys, schau, str(f))
    assert rc == 2 and out == "" and "fremder Eintrag" in err and "kein Link" in err


def test_rv10_html_alias_eigene_kopie(tmp_path, welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „HTML mit relativen `src`/`href` → Nachbardateien mitkopiert“.
    # Faengt: zwei Verweisnamen auf dieselbe Datei (Symlink b.css -> a.css) ergaben nur eine Kopie; b.css fehlte.
    q = tmp_path / "seite"
    schreibe(q / "page.html", '<link href="a.css"><link href="b.css">')
    schreibe(q / "a.css", "body{}\n")
    schreibe(q / "b.css", "body{}\n")
    _symlink_simulieren(monkeypatch, {q / "b.css": q / "a.css"})
    rc, out, err = lauf(capsys, schau, str(q / "page.html"))
    assert rc == 0
    assert dateien(schau) == ["4930/%s/a.css" % STEMPEL, "4930/%s/b.css" % STEMPEL, "4930/%s/page.html" % STEMPEL]
    assert "LÜCKE" not in err


def test_rv10_eindeutiger_name_gleicher_stempel(tmp_path, welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „eindeutiger Name“.
    # Faengt: zwei Kopien im selben Zeitstempel (Uhr fest) duerfen sich nicht ueberschreiben (Zaehler-Suffix).
    a = schreibe(tmp_path / "o1" / "x.md", "erste\n")
    b = schreibe(tmp_path / "o2" / "x.md", "zweite\n")
    rc1, out1, _ = lauf(capsys, schau, str(a))
    rc2, out2, _ = lauf(capsys, schau, str(b))
    assert rc1 == 0 and rc2 == 0 and out1 != out2
    assert out1.strip().endswith("/%s/x.md" % STEMPEL) and out2.strip().endswith("/%s-1/x.md" % STEMPEL)
    assert (schau / "4930" / STEMPEL / "x.md").read_text(encoding="utf-8") == "erste\n"
    assert (schau / "4930" / (STEMPEL + "-1") / "x.md").read_text(encoding="utf-8") == "zweite\n"


def test_rv10_localhost_ohne_schema_dienst(welt, schau, capsys):
    # Rueckverfolgung: BAUPLAN RV-10, Tests: „Klasse (iii) `localhost:<port>` → Tailnet-Link mit `/p<port>`“.
    # Faengt: `localhost:3000` ohne Schema wurde als Datei (Klasse ii) eingeordnet statt als lokaler Dienst.
    for z in ("localhost:3000", "localhost:3000/dash?x=1", "127.0.0.1:3000/dash?x=1"):
        assert lfh.klassifiziere(z) == "iii"
    rc, out, err = lauf(capsys, schau, "localhost:3000/dash?x=1")
    assert rc == 0 and out.strip() == "https://%s/p3000/dash?x=1" % HOST
    assert ["tailscale", "serve", "--bg", "--set-path", "/p3000", "http://127.0.0.1:3000"] in welt.serve_aenderungen()
    assert lfh.klassifiziere("localhost") == "ii" and lfh.klassifiziere("localhost.md") == "ii"   # Absicherung


def test_rv10_erstinit_unter_sperre(tmp_path, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Datei-Dienst je Rechner: „nur das Schaufenster wird ausgeliefert“.
    # Faengt: Pruefung, Platzhalter-Kennung und index.html liefen ausserhalb der Sperre (nur das Manifest war gesperrt).
    schau = str(tmp_path / "schau")
    sp = lfh.sperr_pfad(schau)
    gesehen = {}

    def wrap(name):
        echt = getattr(lfh, name)

        def f(*a, **k):
            gesehen[name] = os.path.exists(sp)
            return echt(*a, **k)
        monkeypatch.setattr(lfh, name, f)
    for n in ("_schaufenster_pruefen", "_kennung_schreiben", "_index_anlegen"):
        wrap(n)
    lfh.schaufenster_bereit(schau)
    assert gesehen == {"_schaufenster_pruefen": True, "_kennung_schreiben": True, "_index_anlegen": True}
    assert not os.path.exists(sp)                                  # Sperre danach frei
    assert os.path.exists(os.path.join(schau, lfh.MANIFEST_DATEI))


def test_rv10_stop_unter_sperre(welt, schau, capsys, monkeypatch):
    # Rueckverfolgung: BAUPLAN RV-10, Kollisionspruefung: „Abgeschaltet wird nur der eigene Pfad“.
    # Faengt: `dienst stop` aenderte Serve-Eintrag, Prozess und Zustandsdatei ohne die Sperre.
    welt.serve = {"Web": {HOST + ":443": {"Handlers": {
        "/ks-links": {"Proxy": "http://127.0.0.1:%d" % lfh.PORT_DATEI_DIENST}}}}}
    welt.eigener = True
    sp = lfh.sperr_pfad(str(schau))
    gesehen = {}
    echt_aufruf = lfh.aufruf

    def aufruf(cmd, *a, **k):
        if cmd[:3] == ["tailscale", "serve", "--set-path"] and cmd[-1] == "off":
            gesehen["off"] = os.path.exists(sp)
        return echt_aufruf(cmd, *a, **k)
    monkeypatch.setattr(lfh, "aufruf", aufruf)
    monkeypatch.setattr(lfh, "_zustand_lesen", lambda s: (4242, None))
    monkeypatch.setattr(lfh, "_prozess_befehlszeile", lambda pid: [
        "python", "-m", "http.server", str(lfh.PORT_DATEI_DIENST), "--bind", "127.0.0.1", "--directory", str(schau)])
    monkeypatch.setattr(lfh, "_prozess_beenden", lambda pid: gesehen.__setitem__("kill", os.path.exists(sp)))
    monkeypatch.setattr(lfh, "_zustand_schreiben", lambda s, p, k: gesehen.__setitem__("zustand", os.path.exists(sp)))
    rc = lfh.main(["--schaufenster", str(schau), "dienst", "stop"])
    capsys.readouterr()
    assert rc == 0 and gesehen == {"off": True, "kill": True, "zustand": True}
    assert not os.path.exists(sp)                                  # Sperre danach frei


def test_rv10_kennung_crlf_windows(tmp_path, monkeypatch):
    """Kennungsdatei ohne CR auf Platte; echter lokaler http.server liefert sie so, dass _eigener_server True ergibt
    (faengt: Windows-Textmodus schrieb CRLF, Vergleich mit LF schlug fehl)."""
    schau = tmp_path / "schau"
    schau.mkdir()
    kennung = "ab" * 16
    lfh._kennung_schreiben(str(schau), kennung)
    assert b"\r" not in (schau / lfh.KENNUNG_DATEI).read_bytes()
    lfh._zustand_schreiben(str(schau), 4242, kennung)
    assert b"\r" not in Path(lfh._pid_datei(str(schau))).read_bytes()

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(schau), **k)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        zeile = "python -m http.server %d --bind 127.0.0.1 --directory %s" % (lfh.PORT_DATEI_DIENST, schau)
        monkeypatch.setattr(lfh, "_prozess_befehlszeile", lambda pid: zeile)
        assert lfh._eigener_server(srv.server_address[1], str(schau)) is True
        # Auch eine CRLF-Antwort (fremd geschriebene Kennung) gilt nach strip als gleich.
        (schau / lfh.KENNUNG_DATEI).write_bytes(lfh.kennung_text(kennung).replace("\n", "\r\n").encode())
        assert lfh._eigener_server(srv.server_address[1], str(schau)) is True
    finally:
        srv.shutdown()
        srv.server_close()
