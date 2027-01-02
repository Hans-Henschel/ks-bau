"""Beispiel-Tests W-ZG-1 (SYS-ZEITGEFUEHL-01, Ticket #1556, Beispiele 1 bis 5).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer, WFB-BEISPIELE-01). Heute rot:
`scripts/tempo_ableitung.py` existiert noch nicht. Die Tests legen den Vertrag fest,
den der Bauer erfuellen muss; der Bauer aendert diese Datei nicht.

Festgelegte Schnittstelle (der Bauer muss sie so nennen):
  - Das Modul wird per `importlib` aus `scripts/tempo_ableitung.py` geladen.
  - `main(argv: list[str]) -> int` liefert den Exit-Code (kein `sys.exit` im Aufruf).
    Unterbefehle: `messen`, `datum --von JJJJ-MM-TT`, `pruefen --datum JJJJ-MM-TT`,
    `stand [--seit JJJJ-MM-TT]`. Globaler Schalter `--heute JJJJ-MM-TT` setzt den
    Stichtag (Standard: heutiges Datum); er steht VOR dem Unterbefehl, z. B.
    `main(["--heute", "2026-11-08", "messen"])`.
  - ALLE `gh`-Aufrufe des Werkzeugs selbst laufen ueber genau eine Modul-Funktion
    `_gh_json(args: list[str])`. `args` sind die gh-Argumente OHNE fuehrendes "gh"
    (z. B. ["issue", "list", "--state", "closed", "--search", "closed:>=2026-10-11",
    "--limit", "1000", "--json", "number,createdAt,closedAt"]). Rueckgabe: geparstes
    JSON (Liste); bei gh-Fehler wirft sie eine Ausnahme (RuntimeError oder Unterklasse).
    Der Test ersetzt sie per monkeypatch. Das Werkzeug ruft `_gh_json` zur Laufzeit ueber
    den Modulnamen auf (nicht in einer vorab gebundenen Kopie).
  - Park-Daten (`## Review-Datum` im Ticket-Text) liest das Werkzeug ueber den bestehenden
    Leser `park_wiedervorlage.gh_abruf_standard` (importiert, Datei unveraendert). Dieser
    ruft `subprocess.run(["gh","issue","list","--label","geparkt",...,"--json",
    "number,title,body,url,labels"])` selbst. Stub-Weg im Test: `subprocess.run` (im
    Modul `park_wiedervorlage` und global dasselbe Objekt) wird per monkeypatch durch eine
    Attrappe ersetzt, die genau diesen Aufruf mit Park-Tickets beantwortet und jeden
    anderen Aufruf als Fehler wirft. Der zweite Park-Abruf (Bezugstag:
    `--json number,createdAt,comments`) laeuft ueber `_gh_json` und wird dort beantwortet.
  - Ausgabe auf stdout, Fehlermeldungen duerfen auf stdout oder stderr stehen (die Tests
    lesen beide). Exit 0 = Ergebnis, Exit 1 = keine Messbasis / gh-Fehler / Limit erreicht.

Festgelegte Werte (Hauptplan, Technik): Fenster 28 Tage rollend vor dem Stichtag;
Mindest-Stichprobe 100 geschlossene Tickets; Quantil nearest rank, Rang = aufgerundet(0,8*n),
Ergebnis auf ganze Tage aufgerundet; Limits 1000 (Tickets) und 3000 (PRs).
"""
import datetime
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
SCRIPTS = WURZEL / "scripts"
MODUL = SCRIPTS / "tempo_ableitung.py"

HEUTE = datetime.date(2026, 11, 8)
FENSTER_START = HEUTE - datetime.timedelta(days=28)  # 2026-10-11


# ---------------------------------------------------------------------------
# Fixture-Bau
# ---------------------------------------------------------------------------
def _iso(d, stunde=12):
    return f"{d.isoformat()}T{stunde:02d}:00:00Z"


def _ticket(nr, closed_tag, dauer_tage):
    """Geschlossenes Ticket: closedAt = closed_tag 12:00, createdAt = closedAt - dauer."""
    closed = datetime.datetime.combine(closed_tag, datetime.time(12, 0))
    created = closed - datetime.timedelta(days=dauer_tage)
    return {"number": nr,
            "createdAt": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closedAt": closed.strftime("%Y-%m-%dT%H:%M:%SZ")}


# Nachrechenbare Durchlaufzeiten, n = 121 (sortiert):
#   Rang   1..61  : 0,5 Tage   -> Median = Rang 61 = 0,5 Tage
#   Rang  62..96  : 1,2 Tage
#   Rang  97      : 3,0 Tage   -> nearest rank: aufgerundet(0,8*121 = 96,8) = 97 -> 3,0 -> 3 Tage
#   Rang  98..121 : 5,0 Tage
# Abgrenzung: Rang abgerundet (96) ergaebe 1,2 -> 2 Tage; Interpolation ergaebe etwas anderes.
DAUERN_121 = [0.5] * 61 + [1.2] * 35 + [3.0] + [5.0] * 24
assert len(DAUERN_121) == 121
ERW_MEDIAN = 0.5
ERW_QUANTIL_TAGE = 3

SEIT = datetime.date(2026, 11, 1)
N_NACH_SEIT = 17


def _tickets(dauern):
    """Tickets zu den Dauern. Die ersten N_NACH_SEIT (soweit vorhanden) schliessen am
    2026-11-03 (nach SEIT), alle anderen vor dem 2026-10-27 (vor SEIT); alle im Fenster."""
    out = []
    for i, d in enumerate(dauern):
        if i < N_NACH_SEIT:
            tag = datetime.date(2026, 11, 3)
        else:
            tag = datetime.date(2026, 10, 12) + datetime.timedelta(days=i % 15)
        out.append(_ticket(1000 + i, tag, d))
    return out


# Gelandete Aenderungen je Woche (Mittwoch jedes 7-Tage-Blocks, damit Block- und
# Kalenderwochen-Zaehlung dasselbe ergeben): 7, 13, 29, 41 = 90.
PR_WOCHEN = [(datetime.date(2026, 10, 14), 7), (datetime.date(2026, 10, 21), 13),
             (datetime.date(2026, 10, 28), 29), (datetime.date(2026, 11, 4), 41)]


def _prs():
    out = []
    for tag, anzahl in PR_WOCHEN:
        out += [{"mergedAt": _iso(tag, 8 + (i % 10))} for i in range(anzahl)]
    return out


def _park_ticket(nr, review_text, created):
    return {"number": nr, "title": f"Park {nr}", "url": f"https://example.invalid/{nr}",
            "labels": [{"name": "geparkt"}],
            "body": f"## Auslöser\nirgendwann\n\n## Review-Datum\n{review_text}\n",
            "_created": created}


def _neutaktung(bezug, comment_created):
    return {"body": (f"Neutaktung SYS-ZEITGEFUEHL-01 · Bezugstag: {bezug} · "
                     "altes Review-Datum: 2026-12-01 · neues Review-Datum: 2026-11-08"),
            "createdAt": comment_created}


# Park-Bestand fuer `stand` (Abstand = Review-Datum minus Bezugstag):
#   #1 Neutaktung (juengster Kommentar Bezugstag 2026-11-05, aelterer 2026-10-15) -> Review 11-08: 3
#   #2 ohne Kommentar, createdAt 2026-10-20, Review 2026-11-19                    -> 30
#   #3 ohne Kommentar, createdAt 2026-11-01, Review 2026-11-11                    -> 10
#   #6 ohne Kommentar, createdAt 2026-10-25, Review 2026-11-08                    -> 14
#   #7 ohne Kommentar, createdAt 2026-10-20, Review 2026-11-10                    -> 21
#   #4 Review-Datum unlesbar                                                      -> nicht lesbar
#   #5 Neutaktung mit unlesbarem Bezugstag                                        -> nicht lesbar
# lesbar: 5 (Abstaende 3, 10, 14, 21, 30 -> Median 14), nicht lesbar: 2.
# Wuerde der AELTERE Neutaktungs-Kommentar von #1 gelten: 24 -> Median 21; ab createdAt: 38 -> 21.
PARK_MEDIAN = 14
PARK_LESBAR = 5
PARK_UNLESBAR = 2
PARKS = [
    (_park_ticket(1, "2026-11-08", "2026-10-01"),
     [_neutaktung("2026-10-15", "2026-10-16T09:00:00Z"),
      _neutaktung("2026-11-05", "2026-11-05T09:00:00Z")]),
    (_park_ticket(2, "2026-11-19", "2026-10-20"), []),
    (_park_ticket(3, "2026-11-11", "2026-11-01"), []),
    (_park_ticket(4, "bald", "2026-10-22"), []),
    (_park_ticket(5, "2026-11-30", "2026-10-22"),
     [_neutaktung("irgendwann", "2026-11-02T09:00:00Z")]),
    (_park_ticket(6, "2026-11-08", "2026-10-25"), []),
    (_park_ticket(7, "2026-11-10", "2026-10-20"), []),
]


# ---------------------------------------------------------------------------
# Test-Infrastruktur: Modul laden, gh und Park-Leser attrappen
# ---------------------------------------------------------------------------
@pytest.fixture
def tool():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("tempo_ableitung", MODUL)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)  # FileNotFoundError, solange das Werkzeug fehlt (rot)
    return modul


def _suchdatum(args):
    """Datum aus `--search "closed:>=JJJJ-MM-TT"` bzw. `merged:>=...`, sonst None."""
    for i, a in enumerate(args):
        if a == "--search" and i + 1 < len(args):
            m = re.search(r">=(\d{4}-\d{2}-\d{2})", args[i + 1])
            if m:
                return datetime.date.fromisoformat(m.group(1))
    return None


class GhAttrappe:
    """Ersetzt `tool._gh_json` und `subprocess.run` des Park-Lesers. Zeichnet Aufrufe auf."""

    def __init__(self, tickets, prs, parks=(), fehler=None, park_fehler=False,
                 ticket_fehler=False):
        self.tickets = tickets
        self.prs = prs
        self.parks = list(parks)
        self.fehler = fehler            # Ausnahme fuer JEDEN _gh_json-Aufruf
        self.ticket_fehler = ticket_fehler
        self.park_fehler = park_fehler  # Park-Leser (subprocess) scheitert
        self.aufrufe = []

    # -- _gh_json -----------------------------------------------------------
    def gh_json(self, args):
        args = list(args)
        self.aufrufe.append(args)
        if self.fehler is not None:
            raise self.fehler
        if "pr" in args:
            ab = _suchdatum(args)
            return [p for p in self.prs
                    if ab is None or datetime.date.fromisoformat(p["mergedAt"][:10]) >= ab]
        if "issue" in args and "geparkt" in args:
            return [{"number": t["number"], "createdAt": _created(t),
                     "comments": kommentare} for t, kommentare in self.parks]
        if "issue" in args:
            if self.ticket_fehler:
                raise RuntimeError("gh issue list: Exit 1")
            ab = _suchdatum(args)
            return [t for t in self.tickets
                    if ab is None or datetime.date.fromisoformat(t["closedAt"][:10]) >= ab]
        raise AssertionError(f"unerwarteter gh-Aufruf: {args}")

    # -- subprocess.run (nur der Park-Leser darf ihn rufen) -----------------
    def run(self, cmd, *a, **kw):
        self.aufrufe.append(list(cmd))
        if self.park_fehler:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="gh: kaputt")
        assert cmd[:3] == ["gh", "issue", "list"] and "geparkt" in cmd, cmd
        daten = [{k: v for k, v in t.items() if not k.startswith("_")}
                 for t, _k in self.parks]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(daten), stderr="")


def _created(park_ticket):
    return _iso(datetime.date.fromisoformat(park_ticket["_created"]), 9)


def _einhaengen(monkeypatch, tool, attrappe):
    monkeypatch.setattr(tool, "_gh_json", attrappe.gh_json)
    import park_wiedervorlage  # noqa: F401  (Park-Leser muss importierbar sein)
    monkeypatch.setattr(park_wiedervorlage.subprocess, "run", attrappe.run)


def _lauf(tool, capsys, *argv):
    """Ruft main mit festem Stichtag; liefert (exit, stdout, stderr)."""
    code = tool.main(["--heute", HEUTE.isoformat(), *argv])
    erst = capsys.readouterr()
    return code, erst.out, erst.err


def _zeile(text, wort):
    return [z for z in text.splitlines() if wort.lower() in z.lower()]


def _erste_zahl_nach(text, wort):
    """Erste Dezimalzahl hinter dem Wort in derselben Zeile, sonst None."""
    for z in _zeile(text, wort):
        m = re.search(re.escape(wort) + r"\D*?(\d+(?:[.,]\d+)?)", z, re.IGNORECASE)
        if m:
            return float(m.group(1).replace(",", "."))
    return None


@pytest.fixture
def normal(monkeypatch, tool):
    """Normalfall: 121 Tickets, 90 PRs, 7 Parks."""
    a = GhAttrappe(_tickets(DAUERN_121), _prs(), PARKS)
    _einhaengen(monkeypatch, tool, a)
    return a


# ---------------------------------------------------------------------------
# Beispiel 1: messen
# ---------------------------------------------------------------------------
def test_b1_messen_nennt_median_und_quantil_nachrechenbar(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    median = _erste_zahl_nach(out, "Median")
    assert median is not None, out
    assert median == pytest.approx(ERW_MEDIAN, abs=0.011), out
    quantil = _erste_zahl_nach(out, "Quantil")
    # "80 %-Quantil": die erste Zahl in der Zeile waere 80; die Antwort steht dahinter.
    zeilen = _zeile(out, "Quantil")
    assert zeilen, out
    zahlen = [float(x.replace(",", ".")) for z in zeilen
              for x in re.findall(r"\d+(?:[.,]\d+)?", z)]
    assert 80.0 in zahlen or quantil == 80.0, out  # Quantilstufe ist genannt
    assert float(ERW_QUANTIL_TAGE) in zahlen, f"80 %-Quantil nearest rank = 3 Tage erwartet: {out}"
    assert not any(z == 2.0 for z in zahlen), f"Rang abgerundet (2 Tage) ist falsch: {out}"


def test_b1_messen_median_liegt_im_stundenbereich_bis_wenige_tage(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    median = _erste_zahl_nach(out, "Median")
    assert median is not None and 0 < median < 5, out


def test_b1_messen_nennt_fenster_n_und_wochenwerte(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    assert FENSTER_START.isoformat() in out, "Fenster-Start (Stichtag minus 28 Tage) fehlt"
    assert HEUTE.isoformat() in out, "Stichtag fehlt"
    assert re.search(r"\b28\b", out), "Fensterlaenge 28 Tage fehlt"
    assert re.search(r"\b121\b", out), "Zaehler n=121 fehlt"
    for erwartet in (7, 13, 29, 41):
        assert re.search(rf"\b{erwartet}\b", out), f"Wochenwert {erwartet} fehlt: {out}"
    assert re.search(r"\b90\b", out), "Summe gelandeter Aenderungen (90) fehlt"


def test_b1_messen_nennt_abfragebefehle_und_ruft_sie_nach_vertrag(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    assert "gh issue list" in out and "gh pr list" in out, out
    assert f"closed:>={FENSTER_START.isoformat()}" in out, out
    assert f"merged:>={FENSTER_START.isoformat()}" in out, out
    issue = [a for a in normal.aufrufe if "issue" in a and "geparkt" not in a]
    pr = [a for a in normal.aufrufe if "pr" in a]
    assert issue and pr, normal.aufrufe
    assert "closed" in issue[0] and "1000" in issue[0]
    assert "createdAt" in " ".join(issue[0]) and "closedAt" in " ".join(issue[0])
    assert "merged" in pr[0] and "3000" in pr[0] and "mergedAt" in " ".join(pr[0])


def test_b1_messen_wochenwerte_stammen_aus_den_pr_daten_nicht_den_tickets(
        monkeypatch, tool, capsys):
    """Gleiche Tickets, andere PRs -> andere Wochenwerte."""
    prs = [{"mergedAt": _iso(datetime.date(2026, 10, 14), 8 + i % 10)} for i in range(17)]
    a = GhAttrappe(_tickets(DAUERN_121), prs, PARKS)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    assert re.search(r"\b17\b", out), out
    assert not re.search(r"\b41\b", out), out


def test_b1_mindest_stichprobe_100_reicht(monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets([0.5] * 100), _prs(), PARKS)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 0, (out, err)
    assert re.search(r"\b100\b", out)


# ---------------------------------------------------------------------------
# Beispiel 2: datum --von X
# ---------------------------------------------------------------------------
def test_b2_datum_nennt_datum_und_herkunft(tool, normal, capsys):
    von = datetime.date(2026, 11, 2)
    erwartet = von + datetime.timedelta(days=ERW_QUANTIL_TAGE)  # 2026-11-05
    code, out, err = _lauf(tool, capsys, "datum", "--von", von.isoformat())
    assert code == 0, (out, err)
    assert erwartet.isoformat() in out, f"{erwartet} (= X + 3 Tage) fehlt: {out}"
    assert "Quantil" in out, "Herkunft 'aus Median/Quantil' fehlt"
    assert "Median" in out, "Herkunft 'aus Median/Quantil' fehlt"
    assert HEUTE.isoformat() in out, "Stand (Stichtag) fehlt"
    assert "n=121" in out.replace(" ", ""), "Herkunft ohne 'n=121'"


# ---------------------------------------------------------------------------
# Beispiel 3: pruefen --datum
# ---------------------------------------------------------------------------
def test_b3_pruefen_vier_wochen_ist_zu_weit_mit_vergleich(tool, normal, capsys):
    ziel = HEUTE + datetime.timedelta(days=28)
    code, out, err = _lauf(tool, capsys, "pruefen", "--datum", ziel.isoformat())
    assert "zu weit" in out.lower(), (code, out, err)
    assert re.search(r"\b28\b", out), f"genannter Abstand (28 Tage) fehlt: {out}"
    assert re.search(r"\b3\b", out), f"abgeleiteter Abstand (3 Tage) fehlt: {out}"


def test_b3_pruefen_kleiner_abstand_passt(tool, normal, capsys):
    ziel = HEUTE + datetime.timedelta(days=1)
    code, out, err = _lauf(tool, capsys, "pruefen", "--datum", ziel.isoformat())
    assert code == 0, (out, err)
    assert "passt" in out.lower(), out
    assert "zu weit" not in out.lower(), out


# ---------------------------------------------------------------------------
# Beispiel 4: stand
# ---------------------------------------------------------------------------
def test_b4_stand_mit_seit_nennt_alle_groessen(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "stand", "--seit", SEIT.isoformat())
    assert code == 0, (out, err)
    park = " ".join(_zeile(out, "Park"))
    assert re.search(rf"\b{PARK_MEDIAN}\b", park), \
        f"Park-Median {PARK_MEDIAN} (juengster Neutaktungs-Kommentar, Bezugstag-Regel) fehlt: {out}"
    assert re.search(rf"\b{PARK_LESBAR}\b", out), "Zahl lesbarer Review-Daten (5) fehlt"
    assert re.search(rf"\b{PARK_UNLESBAR}\b", out), "Zahl nicht lesbarer (2) fehlt"
    assert "lesbar" in out.lower()
    durchlauf = " ".join(_zeile(out, "Durchlauf"))
    assert re.search(r"0[.,]5", durchlauf), f"Durchlauf-Median 0,5 fehlt: {out}"
    assert re.search(r"Messgr(ö|oe)ße|Messgr(ö|oe)sse|Messgr(ö|oe)ße", out, re.IGNORECASE) \
        or "Messgr" in out, f"Messgroesse fehlt: {out}"
    assert f"geschlossene Tickets seit Landen: {N_NACH_SEIT} von 20" in out, out


def test_b4_stand_ohne_seit_meldet_zaehlstand_nicht_berechnet(tool, normal, capsys):
    code, out, err = _lauf(tool, capsys, "stand")
    assert code == 0, (out, err)
    assert "Zählstand nicht berechnet: --seit fehlt" in out, out
    assert "von 20" not in out, f"ohne --seit darf kein Zaehlstand erscheinen: {out}"
    park = " ".join(_zeile(out, "Park"))
    assert re.search(rf"\b{PARK_MEDIAN}\b", park), out
    assert "Messgr" in out, out


def test_b4_stand_zaehlt_nur_tickets_ab_seit(monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets(DAUERN_121), _prs(), PARKS)
    _einhaengen(monkeypatch, tool, a)
    spaeter = datetime.date(2026, 11, 4)  # nach allen Schliessungen vom 2026-11-03
    code, out, err = _lauf(tool, capsys, "stand", "--seit", spaeter.isoformat())
    assert code == 0, (out, err)
    assert "geschlossene Tickets seit Landen: 0 von 20" in out, out


# ---------------------------------------------------------------------------
# Beispiel 5: zu wenig Daten / gh-Fehler -> laut, Exit 1, nie eine Zahl
# ---------------------------------------------------------------------------
UNTERBEFEHLE = {
    "messen": ["messen"],
    "datum": ["datum", "--von", "2026-11-02"],
    "pruefen": ["pruefen", "--datum", "2026-12-06"],
    "stand": ["stand", "--seit", "2026-11-01"],
}


def _keine_zahl(out, ausgeschlossen=()):
    for z in out.splitlines():
        if "median" in z.lower() or "quantil" in z.lower():
            assert not re.search(r"\d+(?:[.,]\d+)?\s*(Tag|Std|h\b)", z), f"Zahl trotz Fehler: {z!r}"
    for s in ausgeschlossen:
        assert s not in out, f"{s!r} darf nicht erscheinen: {out}"


@pytest.mark.parametrize("name", sorted(UNTERBEFEHLE))
def test_b5_zu_wenig_daten_keine_messbasis(name, monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets([0.5] * 99), _prs(), PARKS)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, *UNTERBEFEHLE[name])
    assert code == 1, (out, err)
    assert "keine messbasis" in (out + err).lower(), (out, err)
    _keine_zahl(out + err, ausgeschlossen=("2026-11-05",))  # kein vorgeschlagenes Datum
    assert "zu weit" not in (out + err).lower() and "passt" not in (out + err).lower()


@pytest.mark.parametrize("name", sorted(UNTERBEFEHLE))
def test_b5_gh_fehler_laut_exit_1(name, monkeypatch, tool, capsys):
    a = GhAttrappe([], [], PARKS, fehler=RuntimeError("gh kaputt: kein Netz"))
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, *UNTERBEFEHLE[name])
    assert code == 1, (out, err)
    assert (out + err).strip(), "Fehler muss laut gemeldet werden"
    assert "gh" in (out + err).lower()
    _keine_zahl(out + err, ausgeschlossen=("2026-11-05",))


def test_b5_pr_abfrage_scheitert_messen_exit_1(monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets(DAUERN_121), None, PARKS)  # prs=None -> TypeError in der Attrappe
    a.prs = _PrFehler()
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 1, (out, err)
    _keine_zahl(out + err)


class _PrFehler:
    """Iterieren schlaegt fehl -> die PR-Abfrage der Attrappe wirft eine Ausnahme."""
    def __iter__(self):
        raise RuntimeError("gh pr list: Exit 1")


def test_b5_park_leser_scheitert_stand_exit_1(monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets(DAUERN_121), _prs(), PARKS, park_fehler=True)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "stand", "--seit", SEIT.isoformat())
    assert code == 1, (out, err)
    assert (out + err).strip()
    assert "von 20" not in out, "Zaehlstand trotz gh-Fehler"


def test_b5_ticket_limit_erreicht_exit_1(monkeypatch, tool, capsys):
    a = GhAttrappe(_tickets([0.5] * 1000), _prs(), PARKS)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 1, (out, err)
    assert "limit" in (out + err).lower(), (out, err)
    _keine_zahl(out + err)


def test_b5_pr_limit_erreicht_exit_1(monkeypatch, tool, capsys):
    prs = [{"mergedAt": _iso(datetime.date(2026, 10, 20), 8)} for _ in range(3000)]
    a = GhAttrappe(_tickets(DAUERN_121), prs, PARKS)
    _einhaengen(monkeypatch, tool, a)
    code, out, err = _lauf(tool, capsys, "messen")
    assert code == 1, (out, err)
    assert "limit" in (out + err).lower(), (out, err)
