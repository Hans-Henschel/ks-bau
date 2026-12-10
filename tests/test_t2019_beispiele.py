"""Beispiele zur Abnahme, Ticket #2019 (Befund-Akten konfliktfrei fuer parallele Landungen).

Quelle: Archiv, `plan/MEMO_SYS-PCLAST-01_T2019-Plan.md`, Abschnitt 12 (Fassung 3, Hans-Entscheide 2026-11-16).
Einzel-Welle ohne Konzept; die Beispiele sind trotzdem verbindlich.

Alle Schreibwege treffen Wegwerf-Akten aus `test_befunde.Fall` in einem Wegwerf-Git-Repo
(`git init`, KEINE `.gitattributes`): GitHub wendet `merge=union` nicht an, die Ablage-Form muss
ohne es konfliktfrei sein. Die echte Akte im Befunde-Ordner wird nur gelesen.

Beispiel 1 laeuft hier lokal mit `git merge-tree --write-tree` (dieselbe Merge-Strategie wie GitHub,
merge-ort); der echte GitHub-/Mergify-Beleg folgt nach der Landung (Abnahme A-T2019-ECHT).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_akten_union import ROOT, _git, _ok
from test_befunde import Fall, befunde, lauf
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
BEFUNDE = _ort_wurzeln.REL_BEFUNDE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 und 2 pruefen das Merge-Verhalten zweier Zweige mit echtem git im Wegwerf-Repo; eine Attrappe belegte die Git-Grenze nicht",
    zustaendig="ticket-2019",
)

KOERPER = ("**Befund (Technik):** Station meldet Fehler `x.py:1`; Beleg `lauf.log`.\n\n"
           "**Befund (Laie):** Das Fließband hält an.\n")
NAME = re.compile(r"^(?P<teil>[a-z0-9._-]+)_(?P<zeit>\d{8}T\d{6}Z)_(?P<zufall>[0-9a-f]{6})\.md$")
GIT_ICH = ("-c", "user.name=T2019-Test", "-c", "user.email=t2019@example.invalid")

# Akte -> (Ordner der Einzeldateien, Hauptdatei-Name)
AKTEN = {
    "ausfall": ("ausfaelle", "MEMO_Pruefer-Ausfaelle.md"),
    "fehlerbilder": ("fehlerbilder", "MEMO_Bau-Fehlerbilder.md"),
    "graph": ("graph", "MEMO_Graph-Betriebsbefunde.md"),
    "ticketweg": ("ticketweg", "MEMO_Ticketweg-Befunde.md"),
    "fremdrepo": ("fremdrepo", "MEMO_Fremdrepo-Befunde.md"),
}


def _eintragen(f, akte, ticket):
    """Ein Eintrag in `akte` ueber das echte Werkzeug, als `ticket-<nr>`."""
    sid = "ticket-%d" % ticket
    if akte == "ausfall":
        argv = ["add-ausfall", "--datum", "2026-11-16", "--set", sid, "--modell", "m9",
                "--bild", "A", "--grund", "Eintrag von %s" % sid]
    elif akte == "fehlerbilder":
        argv = ["add-belegfall", "--bauart", "1", "--datum", "2026-11-16", "--set", sid,
                "--fundstelle", "s.py:%d" % ticket, "--was", "Fall von %s" % sid]
    else:
        datei = f.ausfall.parent.parent.parent / ("koerper_%d.md" % ticket)
        datei.write_text(KOERPER, encoding="utf-8")
        argv = ["add-befund", "--akte", akte, "--datum", "2026-11-16", "--set", sid,
                "--welle", "#%d" % ticket, "--typ", "A", "--titel", "Befund von %s" % sid,
                "--koerper-datei", str(datei)]
    code, out = lauf(argv)
    assert code == 0, out
    return out


def _repo(f):
    """Wegwerf-Git-Repo um die Wegwerf-Akten; Basis-Commit auf `main`, KEINE `.gitattributes`."""
    wurzel = f.ausfall.parent.parent.parent
    _ok(wurzel, "init", "--initial-branch=main")
    assert not (wurzel / ".gitattributes").exists()
    _ok(wurzel, "add", "--", BEFUNDE)
    _ok(wurzel, *GIT_ICH, "commit", "-m", "Basis")
    return wurzel


def _commit(wurzel, satz):
    _ok(wurzel, "add", "--", BEFUNDE)
    _ok(wurzel, *GIT_ICH, "commit", "-m", satz)


def _zwei_zweige(f, akte, tickets):
    """Je Zweig ein Eintrag (Ticket-Nummern aus `tickets`, beide Zweige von `main`)."""
    wurzel = _repo(f)
    for zweig, nr in zip(("a", "b"), tickets):
        _ok(wurzel, "switch", "-c", zweig, "main")
        _eintragen(f, akte, nr)
        _ok(wurzel, "add", "--", f"{BEFUNDE}/" + AKTEN[akte][0])
        _ok(wurzel, *GIT_ICH, "commit", "-m", "Eintrag " + zweig)
    return wurzel


def _merge_tree(wurzel, a="a", b="b"):
    return _git(wurzel, "merge-tree", "--write-tree", "--name-only", a, b)


@pytest.mark.parametrize("akte", sorted(AKTEN))
@pytest.mark.parametrize("gleiches_ticket", [False, True], ids=["zwei-tickets", "gleiches-ticket"])
def test_beispiel_1_zwei_zweige_je_ein_eintrag_kein_konflikt(akte, gleiches_ticket):
    """Gegeben zwei Tickets tragen in ihren Zweigen je einen Befund in dieselbe Akte ein, wenn beide PRs gleichzeitig in der Mergify-Schlange stehen, dann meldet GitHub für keinen der beiden einen Konflikt, Mergify stellt keinen zurück, und beide Befunde stehen danach auf `main`. (Nachweis nach der Landung, A-T2019-ECHT; im Bau lokal per merge-tree.)"""
    with Fall() as f:
        tickets = (9001, 9001) if gleiches_ticket else (9001, 9002)
        wurzel = _zwei_zweige(f, akte, tickets)
        probe = _merge_tree(wurzel)
        assert probe.returncode == 0, (probe.stdout, probe.stderr)
        baum = probe.stdout.splitlines()[0]
        dateien = _ok(wurzel, "ls-tree", "-r", "--name-only", baum).splitlines()
        ordner = f"{BEFUNDE}/" + AKTEN[akte][0] + "/"
        neu = [d for d in dateien if d.startswith(ordner)]
        assert len(neu) == 2, dateien  # beide Eintraege stehen im zusammengefuehrten Stand
        # Der Rebase (wie ein Set `main` hereinholt) laeuft ebenfalls ohne Konflikt.
        _ok(wurzel, "switch", "main")
        _ok(wurzel, "merge", "--ff-only", "a")
        _ok(wurzel, "switch", "b")
        rebase = _git(wurzel, *GIT_ICH, "rebase", "main")
        assert rebase.returncode == 0, (rebase.stdout, rebase.stderr)
        assert len([p for p in (wurzel / ordner).iterdir()]) == 2
        code, out = lauf(["check"])
        if gleiches_ticket and akte in ("graph", "ticketweg", "fremdrepo"):
            # Plan R2 (offen ausgewiesen): zwei Zweige DESSELBEN Tickets vergeben dieselbe Kennung;
            # die Dateien kollidieren nicht, aber `check` meldet das Kennungs-Doppel laut.
            assert code == 2 and re.search("doppelt|mehrfach", out), out
        else:
            assert code == 0, out


def test_beispiel_1_gegenprobe_gemeinsame_datei_ist_rot():
    """Gegenprobe: dieselbe Messung ist rot, wenn beide Zweige eine GEMEINSAME Datei anfassen
    (mitgepflegtes Inhaltsverzeichnis) oder dieselbe Einzeldatei anlegen (gleicher Name)."""
    with Fall() as f:
        wurzel = _repo(f)
        haupt = f"{BEFUNDE}/MEMO_Ticketweg-Befunde.md"
        gleicher_name = f"{BEFUNDE}/ticketweg/1-t9001_20261116T120000Z_aaaaaa.md"
        for zweig, nr in (("a", 9001), ("b", 9002)):
            _ok(wurzel, "switch", "-c", zweig, "main")
            _eintragen(f, "ticketweg", nr)
            # (c-mitindex) zusaetzlich eine Index-Zeile am Ende der gemeinsamen Hauptdatei
            p = wurzel / haupt
            p.write_text(p.read_text(encoding="utf-8") + "\n- Index: Befund von ticket-%d\n" % nr,
                         encoding="utf-8")
            # (c-gleichername) beide Zweige legen dieselbe Datei mit verschiedenem Inhalt an
            g = wurzel / gleicher_name
            g.write_text("Inhalt von Zweig %s\n" % zweig, encoding="utf-8")
            _commit(wurzel, "Eintrag mit Index " + zweig)
        probe = _merge_tree(wurzel)
        assert probe.returncode == 1, (probe.stdout, probe.stderr)
        konflikte = probe.stdout
        assert haupt in konflikte and gleicher_name in konflikte, konflikte


@pytest.mark.parametrize("akte", sorted(AKTEN))
def test_beispiel_2_ein_eintrag_ist_nur_eine_neue_datei(akte):
    """Gegeben ein Ticket trägt mit `befunde.py` einen Eintrag ein, wenn man den Zweig mit `main` vergleicht, dann ist nur eine neue Datei hinzugekommen, deren Name Ticket-Kennung, Zeit und Zufallsteil trägt, keine vorhandene Datei ist geändert, und `befunde.py check` meldet keinen Formfehler."""
    with Fall() as f:
        wurzel = _repo(f)
        _ok(wurzel, "switch", "-c", "ticket", "main")
        _eintragen(f, akte, 2019)
        _ok(wurzel, "add", "-A", "--", BEFUNDE)
        status = _ok(wurzel, "diff", "--cached", "--name-status", "main").splitlines()
        assert len(status) == 1, status
        art, pfad = status[0].split("\t")
        assert art == "A", status  # hinzugefuegt, nichts geaendert oder geloescht
        assert pfad.startswith(f"{BEFUNDE}/%s/" % AKTEN[akte][0]), pfad
        m = NAME.match(pfad.rsplit("/", 1)[1])
        assert m, pfad
        assert "t2019" in m.group("teil"), pfad  # Ticket-Kennung im Namen
        assert m.group("zeit") and m.group("zufall"), pfad
        code, out = lauf(["check"])
        assert code == 0 and "FORMFEHLER" not in out, out


def _live_akten():
    return {art: ROOT / "docs" / "befunde" / name for art, (_, name) in AKTEN.items()}


def test_beispiel_4_loesen_aendert_nur_den_abschnitt_des_befunds():
    """Gegeben ein alter Befund steht in der Hauptdatei, wenn ein Ticket ihn mit `loesen-befund` als gelöst markiert, dann ändert sich nur der Abschnitt dieses Befunds, und kein anderer Befund-Text ändert sich."""
    def abschnitte(text):
        teile = re.split(r"(?m)^(?=## )", text)
        return {z.split("\n", 1)[0]: z for z in teile}

    with Fall() as f:
        vorher = abschnitte(f.graph.read_text(encoding="utf-8"))
        kennung = next(k for k in vorher if re.match(r"## 1 · ", k))
        code, out = lauf(["loesen-befund", "--befund", "1", "--datum", "2026-11-16",
                          "--fundstelle", "scripts/x.py:1", "--was", "Station repariert."])
        assert code == 0, out
        nachher = abschnitte(f.graph.read_text(encoding="utf-8"))
        geaendert = [k for k in vorher if vorher[k] != nachher.get(k)]
        assert geaendert == [kennung], geaendert
        assert nachher[kennung].count("> **Gelöst 1**") == 1
        assert set(nachher) == set(vorher)
        assert not befunde.einzel_dateien("graph")  # keine neue Datei, der Befund ist Altbestand
        code, out = lauf(["check"])
        assert code == 0, out


def test_beispiel_5_zeigen_gibt_haupt_und_einzeldateien_in_zeitfolge_aus():
    """Gegeben eine Akte mit alten Befunden und neuen Einzeldateien, wenn ein Set `befunde.py zeigen --akte <akte>` aufruft, dann bekommt es Hauptdatei und alle Einzeldateien in zeitlicher Reihenfolge als einen Text, und keine Datei ändert sich."""
    with Fall() as f:
        ordner = f.ticketweg.parent / "ticketweg"
        ordner.mkdir()
        # Absichtlich NICHT in Namensreihenfolge: der Name mit dem spaeten Buchstaben ist der aelteste.
        block = ("## %s · Befund %s\n\n**Datum 2026-11-16 · Set ticket-1 · Welle #1**\n\n**Typ:** A\n\n" + KOERPER)
        dateien = [
            ("77-tzzz_20261116T090000Z_aaaaaa.md", "77-tzzz", "frueh"),
            ("78-taaa_20261116T100000Z_bbbbbb.md", "78-taaa", "mitte"),
            ("79-tmmm_20261116T110000Z_cccccc.md", "79-tmmm", "spaet"),
        ]
        for name, kennung, titel in dateien:
            (ordner / name).write_text(block % (kennung, titel), encoding="utf-8")
        vorher = {p: p.read_bytes() for p in [f.ticketweg, *ordner.iterdir()]}
        code, out = lauf(["zeigen", "--akte", "ticketweg"])
        assert code == 0, out
        haupt = f.ticketweg.read_text(encoding="utf-8").rstrip("\n")
        assert out.startswith(haupt)  # Hauptdatei zuerst, vollstaendig
        reihenfolge = [out.index("## %s · " % k) for _, k, _ in dateien]
        assert reihenfolge == sorted(reihenfolge), reihenfolge  # 09:00, 10:00, 11:00
        for name, _, _ in dateien:
            assert "<!-- Einzeldatei: " in out and name in out
        assert out.index("77-tzzz") < out.index("78-taaa") < out.index("79-tmmm")
        # lesend: keine Datei aendert sich
        assert {p: p.read_bytes() for p in vorher} == vorher
        # und der Stand ist formrichtig lesbar
        code, text = lauf(["check"])
        assert code == 0, text


def test_namensregel_und_zufall_der_einzeldateien():
    """Plan 6.1: Name `<teil>_<UTC-Zeit>_<6 hex>.md`, nur `a-z0-9-_.` im Teil; gleicher Teil in
    derselben Sekunde ergibt trotzdem verschiedene Namen (Zufallsteil)."""
    with Fall() as f:
        namen = set()
        for _ in range(8):
            _eintragen(f, "ausfall", 2019)
        for p in befunde.einzel_dateien("ausfall"):
            assert NAME.match(p.name), p.name
            namen.add(p.name)
        assert len(namen) == 8
        # Ein Auto-Eintrag mit ':' im Beleg erzeugt keinen ':' im Namen (Windows-Dateiname).
        befunde.fuege_ausfall(datum="2026-11-16", set_id="set-?", modell="m9", bild="?",
                              grund="x", beleg="auto:run-1:xyz")
        assert all(":" not in p.name for p in befunde.einzel_dateien("ausfall"))
        code, out = lauf(["check"])
        assert code == 0, out


def test_check_meldet_kennungs_doppel_ueber_haupt_und_einzeldateien():
    """R2-Hinweis (b): zwei Zweige desselben Tickets koennen dieselbe Kennung vergeben; `check` prueft
    doppelte Kennungen ueber Hauptdatei UND alle Einzeldateien und meldet sie als Formfehler."""
    with Fall() as f:
        _eintragen(f, "ticketweg", 9001)
        datei = befunde.einzel_dateien("ticketweg")[0]
        text = datei.read_text(encoding="utf-8")
        zwilling = datei.with_name("%s_20261116T235959Z_ffffff.md" % datei.name.split("_")[0])
        zwilling.write_text(text, encoding="utf-8")  # zweiter Zweig, gleiche Kennung
        code, out = lauf(["check"])
        assert code == 2 and re.search("doppelt|mehrfach", out), out
        # auch gegen die Hauptdatei: dieselbe Kennung wie ein Altbefund der Hauptdatei
        zwilling.unlink()
        datei.write_text(text.replace("## 1-t9001 ·", "## 96-t9001 ·"), encoding="utf-8")
        haupt = f.ticketweg.read_text(encoding="utf-8")
        f.ticketweg.write_text(haupt + "\n" + text.replace("## 1-t9001 ·", "## 96-t9001 ·"), encoding="utf-8")
        code, out = lauf(["check"])
        assert code == 2 and re.search("doppelt|mehrfach", out), out


def test_wiedereroeffnung_aendert_keine_vorhandene_datei():
    """R2-Hinweis (a): `add-ausfall` fuer ein bereits geloestes Bild entfernte frueher den Marker aus der
    Hauptdatei (aendert eine vorhandene Datei). Jetzt entsteht nur eine neue Einzeldatei; das Bild
    ist ueber `geloest_aktuell` wieder offen."""
    with Fall() as f:
        code, out = lauf(["loesen", "--bild", "A", "--fundstelle", "x.py:1", "--datum", "2026-08-20", "--was", "fix"])
        assert code == 0, out
        # Loesungs-Zeitpunkt festsetzen (deterministisch, ohne Wartezeit)
        f.ausfall.write_text(re.sub(r"@\d{8}T\d{6}Z", "@20200101T000000Z", f.ausfall.read_text(encoding="utf-8")),
                             encoding="utf-8")
        haupt = f.ausfall.read_bytes()
        code, out = lauf(["add-ausfall", "--datum", "2026-11-16", "--set", "ticket-9001", "--modell", "m9",
                          "--bild", "A", "--grund", "wieder da"])
        assert code == 0 and "wieder geoeffnet" in out, out
        assert f.ausfall.read_bytes() == haupt
        geloest, wieder = befunde.geloest_aktuell(befunde.lies(f.ausfall))
        assert "A" not in geloest and "A" in wieder
        assert Path(befunde.einzel_dateien("ausfall")[0]).exists()
