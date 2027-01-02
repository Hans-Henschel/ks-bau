"""Abgenommene Beispiele 33–37 und 39, W-AKTEN-GRAPH-FORM E1; kein Produktionsbau.

Ticket #2019: 33 und 34 sind neu gefasst (Hans 2026-11-16, Chat Ticket #2019, Antwort „1“), 38
entfaellt (es gibt keinen gespeicherten Zaehler und kein `sync` mehr).

Alle Schreibwege treffen Wegwerf-Akten. Fehlende Fähigkeiten sind echte rote
Tests, keine xfail/skip. Die Live-Akte wird ausschließlich als Bestand gelesen.
"""
from __future__ import annotations

import contextlib
import io
import re

import pytest

from test_befunde import Fall, befunde
from test_akten_union import _git, _ok
import wurzeln

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 33 prueft das Rebase-Verhalten der Graph-Akte (merge=union) mit echtem git im Wegwerf-Repo; eine Attrappe belegte die Git-Grenze nicht",
    zustaendig="ticket-1207",
)

AKTE = wurzeln.REL_BEFUNDE + "/MEMO_Graph-Betriebsbefunde.md"
GRAPH_ORDNER = wurzeln.REL_BEFUNDE + "/graph"
KOERPER = "**Befund (Technik):** Station meldet Fehler; Beleg `lauf.json`.\n\n**Befund (Laie):** Das Fließband hält an.\n"


def _lauf(argv):
    # Unbekannte neue CLI-Befehle sind vor E2 argparse-Exit 2, kein Suite-Abbruch.
    puffer = io.StringIO()
    with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
        try:
            code = befunde.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, puffer.getvalue()


@pytest.fixture
def akten():
    with Fall() as f:
        yield f


def _add(f, *, sid="ticket-9001", typ="A", titel="Neuer Befund", koerper=KOERPER,
         reibung=None):
    args = ["add-befund", "--datum", "2026-10-31", "--set", sid,
            "--welle", "W-AKTEN-GRAPH-FORM", "--typ", typ, "--titel", titel]
    if reibung is None:
        datei = f.graph.parent / "koerper.md"
        datei.write_text(koerper, encoding="utf-8")
        args += ["--koerper-datei", str(datei)]
    else:
        args += ["--reibung", reibung]
    return _lauf(args)


def _text(f):
    """Die Akte als EIN Text: Hauptdatei + Einzeldateien (Ticket #2019)."""
    code, out = _lauf(["zeigen", "--akte", "graph"])
    assert code == 0, out
    return out


def _bloecke(text):
    text = re.sub(r"(?m)^<!-- Einzeldatei: .*? -->\n", "", text)  # Trenner der Ausgabe von `zeigen`
    return {k: v.rstrip("\n") for k, v in re.findall(
        r"(?ms)^## (\d+(?:-[a-z0-9]+)?) · (.*?)(?=^## |\Z)", text)}


def _haupt(f):
    """Nur die Hauptdatei (fuer Tests, die sie von Hand veraendern)."""
    return f.graph.read_text(encoding="utf-8")


def _zaehler(f, gesamt, typen):
    """Wertet die Ausgabe von `befunde.py zaehlen --akte graph` aus (nichts ist gespeichert)."""
    code, ausgabe = _lauf(["zaehlen", "--akte", "graph"])
    assert code == 0, ausgabe
    # Beschriftung/Fettdruck frei, Werte nicht: kein bloßes check-Exit als Orakel.
    assert re.search(rf"Befunde\s+gesamt[^\n\d]*\b{gesamt}\b", ausgabe, re.I), ausgabe
    for typ, anzahl in typen.items():
        assert re.search(rf"(?m)^\|\s*{typ}\s*\|\s*{anzahl}\s*\|", ausgabe), ausgabe


def _neuer_block(kennung="48-r8", typ="A"):
    return (f"\n## {kennung} · Hand-Probe\n\n"
            "**Datum 2026-10-31 · Set ticket-9001 · Welle W-PROBE**\n\n"
            f"**Typ:** {typ}\n\n" + KOERPER)


def test_beispiel_33_zwei_zweige_je_ein_befund_kein_konflikt(tmp_path, monkeypatch, akten):
    """Gegeben zwei Sets tragen in ihren Zweigen je einen Graph-Befund ein, wenn eines `main` hereinholt, dann entsteht kein Konflikt, beide Befunde sind vorhanden, ihre Kennungen sind verschieden, und keine vorhandene Kennung hat sich geändert."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _ok(repo, "init", "--initial-branch=main")
    # Bewusst KEINE .gitattributes (kein merge=union): GitHub wendet sie nicht an; die Ablage-Form
    # muss ohne sie konfliktfrei sein (Ticket #2019).
    graph = repo / AKTE
    graph.parent.mkdir(parents=True)
    graph.write_bytes(akten.graph.read_bytes())
    basis = _bloecke(_text(akten))

    def commit(satz):
        # Nur die Akte und ihr Einzeldatei-Ordner (die Koerper-Hilfsdatei des Tests gehoert nicht dazu).
        pfade = [AKTE] + ([GRAPH_ORDNER] if (repo / GRAPH_ORDNER).is_dir() else [])
        _ok(repo, "add", "--", *pfade)
        _ok(repo, "-c", "user.name=Akten-Test", "-c",
            "user.email=akten-test@example.invalid", "commit", "-m", satz)

    commit("Basis")
    neu = {}
    for zweig, sid, kuerzel in (("a", "ticket-9001", "t9001"), ("b", "ticket-9002", "t9002")):
        _ok(repo, "switch", "-c", zweig, "main")
        with monkeypatch.context() as m:
            m.setattr(befunde, "REPO", repo)
            m.setattr(befunde, "GRAPH", graph)
            m.setattr(akten, "graph", graph)
            code, out = _add(akten, sid=sid, titel=f"Befund {zweig}",
                             koerper=KOERPER.replace("Station", f"Station-{zweig}")
                             .replace("Fließband", f"Fließband-{zweig}"))
            assert code == 0, out
            bloecke = _bloecke(_text(akten))
        kennung = "16-" + kuerzel
        assert kennung in bloecke and kennung in out
        neu[kennung] = bloecke[kennung]
        commit("Befund " + zweig)
    _ok(repo, "switch", "main")
    _ok(repo, "merge", "--ff-only", "a")
    _ok(repo, "switch", "b")
    # `main` hereinholen: Rebase UND Merge (beides, wie ein Set es tut) ohne Konflikt.
    probe = _git(repo, "merge-tree", "--write-tree", "b", "main")
    assert probe.returncode == 0, (probe.stdout, probe.stderr)
    result = _git(repo, "-c", "user.name=Akten-Test", "-c", "user.email=akten-test@example.invalid", "rebase", "main")
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert not _ok(repo, "ls-files", "--unmerged")
    with monkeypatch.context() as m:
        m.setattr(befunde, "REPO", repo)
        m.setattr(befunde, "GRAPH", graph)
        m.setattr(akten, "graph", graph)
        text = _text(akten)
        code, out = _lauf(["check"])
    assert not re.search(r"(?m)^(<<<<<<<|=======|>>>>>>>)", text)
    assert code == 0 and "FORMFEHLER" not in out, out
    gefunden = _bloecke(text)
    assert gefunden == basis | neu
    assert len(re.findall(r"(?m)^## \d+(?:-[a-z0-9]+)? · ", text)) == len(basis) + 2
    assert all(gefunden[k] == v for k, v in basis.items())


@pytest.mark.parametrize("sid,kuerzel", [("ticket-9001", "t9001"),
    ("ticket-742", "t742")])
def test_beispiel_34_werkzeug_vergibt_kennung_zaehlt_und_prueft(akten, sid, kuerzel):
    """Gegeben ein Set hat einen Befund mit gültigem Typ, wenn es ihn über `befunde.py add-befund` einträgt, dann vergibt das Werkzeug die Kennung, der Zähler, den `befunde.py zaehlen` ausgibt, stimmt, und `check` meldet keinen Formfehler."""
    code, out = _add(akten, sid=sid)
    assert code == 0, out
    assert f"16-{kuerzel}" in out
    assert f"16-{kuerzel}" in _bloecke(_text(akten))
    assert KOERPER.strip() in _text(akten)
    _zaehler(akten, 4, {"A": 2, "D": 1})
    code, out = _lauf(["check"])
    assert code == 0 and "FORMFEHLER" not in out, out


@pytest.mark.parametrize("typ,koerper,grund", [
    ("Z", KOERPER, "Register|Typ|Katalog"),
    ("A", "**Befund (Laie):** Nur Laie.\n", "Technik"),
    ("A", "**Befund (Technik):** Nur Technik.\n", "Laie"),
], ids=["typ-unbekannt", "technik-fehlt", "laie-fehlt"])
def test_beispiel_35_ungueltiger_typ_oder_koerper_schreibt_nichts(akten, typ, koerper, grund):
    """Gegeben ein Typ steht nicht im Register oder Technik- oder Laien-Teil fehlen, wenn das Set einträgt, dann wird nichts geschrieben, und die Meldung nennt den Grund."""
    vorher = tuple(p.read_bytes() for p in (akten.graph, akten.ausfall, akten.fehler))
    code, out = _add(akten, typ=typ, koerper=koerper)
    assert tuple(p.read_bytes() for p in (akten.graph, akten.ausfall, akten.fehler)) == vorher
    assert code == 3 and re.search(grund, out, re.I), out


@pytest.mark.parametrize("defekt", ["ohne-kuerzel", "doppelte-kennung", "feld-fehlt", "feld-doppelt"])
def test_beispiel_36_neue_formfehler_und_zerrissene_eintraege(akten, defekt):
    """Gegeben ein neuer Befund trägt eine Kennung ohne Kürzel, eine doppelte Kennung oder ist auseinandergerissen, wenn `check` läuft, dann meldet es einen Formfehler; die heutigen Befunde 1 bis 47 ergeben dabei keinen Fehler, ihre zwei bekannten Abweichungen erscheinen als Hinweis, und ihr Text bleibt unverändert."""
    block = _neuer_block()
    if defekt == "ohne-kuerzel":
        block = block.replace("48-r8", "48")
    elif defekt == "doppelte-kennung":
        block += block
    elif defekt == "feld-fehlt":
        block = block.replace("**Befund (Laie):** Das Fließband hält an.\n", "")
    else:
        block += "\n**Befund (Technik):** Zweiter abgerissener Teil.\n"
    akten.graph.write_text(_haupt(akten) + block, encoding="utf-8")
    vorher = akten.graph.read_bytes()
    code, out = _lauf(["check"])
    assert akten.graph.read_bytes() == vorher
    assert code == 2 and "FORMFEHLER" in out and akten.graph.name in out, out
    grund = {"ohne-kuerzel": "Kennung|Kürzel|Kuerzel", "doppelte-kennung": "doppelt|mehrfach",
             "feld-fehlt": "Laie", "feld-doppelt": "Technik"}[defekt]
    assert re.search(grund, out, re.I), out
    # Nicht allein der zugleich veraltete Zähler darf das Rot liefern.
    fehler, hinweise = [], []
    befunde.pruefe_graph(fehler, hinweise)
    assert any(re.search(grund, z, re.I) for z in fehler), (fehler, hinweise)


@pytest.mark.parametrize("beleg", ["fundstelle", "commit"])
def test_beispiel_37_geloest_mit_beleg_ohne_beleg_und_doppelt(akten, beleg):
    """Gegeben ein Befund ist behoben, wenn das Set ihn über `befunde.py loesen-befund` mit Beleg als gelöst markiert, dann steht die Gelöst-Zeile in der Form der Schwester-Akte beim Befund; ohne Beleg oder beim zweiten Mal wird abgewiesen."""
    args = ["loesen-befund", "--befund", "1", "--datum", "2026-10-31",
            "--was", "Station repariert."]
    vorher = akten.graph.read_bytes()
    code, out = _lauf(args)
    assert code in (2, 3) and re.search("Beleg|fundstelle|commit", out, re.I), out
    assert akten.graph.read_bytes() == vorher
    wert = "scripts/probe.py:12" if beleg == "fundstelle" else "abcdef1234567"
    code, out = _lauf(args + ["--" + beleg, wert])
    assert code == 0, out
    block = _bloecke(_text(akten))["1"]
    zeilen = block.splitlines()
    marker = next(z for z in zeilen if z.startswith("> **Gelöst 1**"))
    assert re.fullmatch(r"> \*\*Gelöst 1\*\* — 2026-10-31 · .+ · Station repariert\.", marker)
    assert wert in marker
    assert block.split("**Typ:** A", 1)[1].lstrip().startswith(marker)
    nachher = akten.graph.read_bytes()
    code, out = _lauf(args + ["--" + beleg, wert])
    assert code == 3 and re.search("schon|bereits|doppelt", out, re.I), out
    assert akten.graph.read_bytes() == nachher


def test_beispiel_39_reibung_braucht_nur_eine_zeile(akten):
    """Gegeben ein Lauf ging durch und zeigt nur eine Reibung, wenn das Set sie als Typ R einträgt, dann genügt eine Zeile."""
    code, out = _add(akten, typ="R", reibung="Ein zusätzlicher Handgriff war unnötig.")
    assert code == 0, out
    block = _bloecke(_text(akten))["16-t9001"]
    assert "**Reibung:** Ein zusätzlicher Handgriff war unnötig." in block
    assert "**Befund (Technik):**" not in block and "**Befund (Laie):**" not in block
    assert _lauf(["check"])[0] == 0


def test_reibung_nur_fuer_typ_r(akten):
    vorher = akten.graph.read_bytes()
    code, out = _add(akten, typ="A", reibung="Keine Panne.")
    assert code == 3 and re.search("Typ R|nur.*R", out), out
    assert akten.graph.read_bytes() == vorher


@pytest.mark.parametrize("defekt", ["doppelkennung", "typ-ausserhalb-register"])
def test_bestand_doppelkennung_und_fremder_typ_sind_hart(akten, defekt):
    text = _haupt(akten)
    if defekt == "doppelkennung":
        text += "\n## 1 · Doppelter Altbefund\n\n**Typ:** A\n"
    else:
        text = text.replace("**Typ:** A", "**Typ:** Z", 1)
    akten.graph.write_text(text, encoding="utf-8")
    code, out = _lauf(["check"])
    assert code == 2 and akten.graph.name in out and "FORMFEHLER" in out, out
    fehler, hinweise = [], []
    befunde.pruefe_graph(fehler, hinweise)
    assert any(re.search("doppelt|mehrfach" if defekt == "doppelkennung" else "Typ.*Z|Z.*Register",
                         z, re.I) for z in fehler), (fehler, hinweise)


def test_add_befund_meldet_vorhandenen_formfehler_ohne_abbruch(akten):
    kaputt = _neuer_block().replace("**Befund (Laie):** Das Fließband hält an.\n", "")
    akten.graph.write_text(_haupt(akten) + kaputt, encoding="utf-8")
    code, out = _add(akten)
    assert code == 0, out
    assert "49-t9001" in _bloecke(_text(akten))
    assert re.search("Formfehler", out, re.I) and re.search("48-r8|Laie", out), out


def test_teil_vermerk_geht_mehrfach_je_anderem_teil_und_zaehlt_nicht_als_gesamt(akten):
    """#1207: `--teil n` vermerkt einen Teil als Zusatz; derselbe Teil nur einmal; der Befund bleibt offen."""
    basis = ["loesen-befund", "--befund", "1", "--datum", "2026-11-04", "--commit", "abcdef1234567"]
    code, out = _lauf(basis + ["--was", "Teil zwei behoben.", "--teil", "2"])
    assert code == 0, out
    block = _bloecke(_text(akten))["1"]
    marker = next(z for z in block.splitlines() if z.startswith("> **Gelöst 1 Teil 2**"))
    assert re.fullmatch(r"> \*\*Gelöst 1 Teil 2\*\* — 2026-11-04 · .+ · Teil zwei behoben\.", marker)
    code, out = _lauf(basis + ["--was", "Teil drei behoben.", "--teil", "3"])
    assert code == 0, out
    nachher = akten.graph.read_bytes()
    code, out = _lauf(basis + ["--was", "nochmal", "--teil", "2"])
    assert code == 3 and re.search("bereits", out), out
    assert akten.graph.read_bytes() == nachher
    # Teil-Vermerke zaehlen nicht als Gesamt-Loesung: der Befund bleibt offen, `check` meldet keinen Fehler
    zeilen = befunde.lies(akten.graph)
    b = next(b for b in befunde.graph_bloecke(zeilen) if b["kennung"] == "1")
    assert b["geloest"] == [] and len(b["teile"]) == 2
    fehler: list[str] = []
    befunde.pruefe_graph(fehler, [])
    assert not [f for f in fehler if "Befund 1 " in f and "Gelöst" in f], fehler
    # ein Gesamt-Vermerk geht danach weiterhin genau einmal
    code, out = _lauf(basis + ["--was", "Alles behoben."])
    assert code == 0, out
    code, out = _lauf(basis + ["--was", "Alles behoben."])
    assert code == 3, out
    b = next(b for b in befunde.graph_bloecke(befunde.lies(akten.graph)) if b["kennung"] == "1")
    assert len(b["geloest"]) == 1 and len(b["teile"]) == 2


def test_teil_vermerk_neben_bestehendem_gesamt_marker_wird_nicht_abgelehnt(akten):
    basis = ["loesen-befund", "--befund", "1", "--datum", "2026-11-04", "--commit", "abcdef1234567", "--was", "x."]
    assert _lauf(basis)[0] == 0
    code, out = _lauf(basis + ["--teil", "2"])
    assert code == 0, out
    b = next(b for b in befunde.graph_bloecke(befunde.lies(akten.graph)) if b["kennung"] == "1")
    assert len(b["geloest"]) == 1 and len(b["teile"]) == 1


def _teil_marker_einfuegen(f, *marker):
    """Fuegt Marker-Zeilen von Hand direkt unter die Ueberschrift von Befund 1 ein (am Schreibbefehl vorbei)."""
    zeilen = _haupt(f).split("\n")
    i = next(k for k, z in enumerate(zeilen) if re.match(r"## 1 · ", z))
    zeilen[i + 1:i + 1] = ["", *marker]
    f.graph.write_text("\n".join(zeilen), encoding="utf-8", newline="\n")


def _formfehler_befund1(f):
    fehler: list[str] = []
    befunde.pruefe_graph(fehler, [])
    return [z for z in fehler if "Befund 1 " in z]


def _teil_zeile(n):
    return "> **Gelöst 1 Teil %s** — 2026-11-04 · `scripts/x.py:1` · x." % n


def test_teil_null_und_doppelter_teil_von_hand_sind_formfehler(akten):
    code, out = _lauf(["loesen-befund", "--befund", "1", "--datum", "2026-11-04",
                       "--commit", "abcdef1234567", "--was", "x.", "--teil", "0"])
    assert code == 3, out
    # (a) von Hand eingefuegter doppelter Teil-Marker
    _teil_marker_einfuegen(akten, _teil_zeile(2), "", _teil_zeile(2))
    assert any("Teil 2 doppelt" in z for z in _formfehler_befund1(akten)), _formfehler_befund1(akten)
    assert _lauf(["check"])[0] == 2


@pytest.mark.parametrize("nr", ["0", "02"])
def test_nicht_kanonische_teil_nummer_von_hand_ist_formfehler(akten, nr):
    # (b) `Teil 0` / `Teil 02` ist Formfehler, kein stilles Uebergehen
    _teil_marker_einfuegen(akten, _teil_zeile(nr))
    assert any("nicht kanonisch" in z for z in _formfehler_befund1(akten)), _formfehler_befund1(akten)
    assert _lauf(["check"])[0] == 2


def test_teil_zwei_neben_von_hand_teil_zwei_wird_als_dublette_erkannt(akten):
    _teil_marker_einfuegen(akten, _teil_zeile(2))
    vorher = akten.graph.read_bytes()
    code, out = _lauf(["loesen-befund", "--befund", "1", "--datum", "2026-11-04",
                       "--commit", "abcdef1234567", "--was", "x.", "--teil", "2"])
    assert code == 3 and "bereits" in out, out
    assert akten.graph.read_bytes() == vorher


@pytest.mark.parametrize("kopf", ["Teil x", "Teil"])
def test_kaputte_teil_zeile_zaehlt_nie_als_gesamt_und_ist_formfehler(akten, kopf):
    """Audit #1207: `Teil x` / `Teil` ohne Nummer bleibt Teil-Zeile (Befund offen) und meldet Formfehler."""
    _teil_marker_einfuegen(akten, "> **Gelöst 1 %s** — 2026-11-04 · `scripts/x.py:1` · x." % kopf)
    b = next(b for b in befunde.graph_bloecke(befunde.lies(akten.graph)) if b["kennung"] == "1")
    assert b["geloest"] == [] and len(b["teile"]) == 1
    assert any("Gelöst-Zeile" in z for z in _formfehler_befund1(akten)), _formfehler_befund1(akten)
    assert _lauf(["check"])[0] == 2

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
