"""#4763 SYS-FIXDIENST-01 (Halte-Protokolle): ausfuehrbare Beispiele zur Abnahme (Beispiel 1 bis 11 des Bauplans).

Quelle: docs/vorhaben/bau-system/4763-sys-fixdienst-01-protokolle/BAUPLAN_SYS-FIXDIENST-01.md, Abschnitt
"Beispiele zur Abnahme". Geschrieben vom Test-Autor, nicht vom Bauer; der Bauer aendert diese Datei nicht.

Aufbau: der echte Ablauf. Beispiel 1 bis 7 und 11 fahren `ot.main(["ende", ...])` mit der Fake-Naht aus
tests/test_orca_ticket.py und dem GitHub-Journal aus tests/test_orca_ticket_4632_beispiele.py (Beispiel 11: der echte
Fern-Weg `fern_beenden()`, der transportierte Quelltext laeuft im Prozess gegen dieselbe Attrappe). Beispiel 8 bis 10
fahren `halte_tafel.main([...])`. Ersetzt ist nur die GitHub-Seite (Journal mit Tickets, Zustand, Marken, Kommentaren);
kein Netz, kein echtes gh, keine Schreibaufrufe an echte Tickets.

ANNAHMEN zu Schnittstellen (der Plan legt sie nicht wortgenau fest; hier festgeschrieben, der Bauer richtet sich danach):
- A1: Die Naht-Methoden `Naht.handgriffe_offen(...)`, `Naht.handgriffe_wirken(...)` und `Naht.protokoll(...)` werden mit
  der Attrappe als `self` aufgerufen (Muster aus tests/test_orca_ticket_4632_beispiele.py); ihre Signaturen legt der Bauer
  fest, die Attrappe reicht `*args, **kwargs` durch. Sie arbeiten ueber `self.gebunden()`, `self.tafel`, `self.gh(...)`.
- A2: Kopf der Abhak-Zeilen wie im Plan (a): `## Halt-Abhaken <Datum> (ticket-<nr>) — Zeile <k> · mitgeschlossen` bzw.
  `· weitergereicht an #<Z>`, Grund als Zeile `Grund: „...“`; die Ziel-Zeile traegt `Herkunft: #<Quelle> · <Link> · ...`.
- A3: Abbruch-Text bei offener `semi`-Zeile ohne Ziel nennt `Zeile <k>` und `--protokolle weiter:`; bei geschlossenem Ziel
  steht wortgleich `Ziel #<Z> ist nicht offen`; bei Teilerfolg steht `teilweise erledigt` (wie bei Handgriffen, #4632).
- A4: Die Altbestand-Liste hat Zeilen `<Ticket> <Kommentar-Nr> mit "<Grund>" | weiter:<Z> | ?`; `#`-Zeilen sind Kommentare
  (Plan E3/E4). Die Reihenfolge der Zeilen in `zaehlen --liste` ist offen, der Test baut die Entscheidungs-Datei sortiert.
- A5: Ausgabe von `zaehlen` (Plan E3 legt nur den Inhalt fest): je Gruppe eine Zeile mit Art, Schluessel, Stellung als
  eigenen Woertern (Handgriffe: nur `Handgriff`), darin `offene Tickets <n>` und `geschlossene Tickets <n>` (Zahl der
  Zeilen an Tickets dieses Zustands; Reihenfolge und Trennzeichen frei, Gruppen mit Null duerfen fehlen); eine Zeile
  `Gesamt: <n>` (alle offenen Zeilen, Zaehlweise von `offen`); eine Zeile `Geschlossene Tickets mit offenen Zeilen: <n>`.
- A6: "schreibt nichts" bei Wiederholung heisst: kein neuer Kommentar und identischer Journal-Stand.
- A7: Zustandsdatei des Schreib-Budgets (Plan: `_runtime/halte_schreibzeiten.json`) ist als `Path` in
  `halte_tafel.SCHREIBZEITEN_DATEI` ueberschreibbar; der Test legt sie in einen Temp-Ordner und prueft, dass die echte
  Datei unberuehrt bleibt und die Temp-Datei entsteht.
- A8: Die Uhr des Budgets ist `halte_tafel.jetzt()` (liefert eine zeitzonenbewusste UTC-`datetime`); der Test ersetzt sie
  durch eine Attrappen-Uhr (Plan A5: "Attrappen-Uhr") und prueft, dass sie benutzt wurde. Die Pause zwischen
  Schreibaufrufen faellt ueber `time.sleep` weg.
- A9: Die Meldung bei Budget-Ende nennt `Budget erreicht` und `weiter frühestens um HH:MM` (Wortlaut Plan, Pipeline-Werte);
  HH:MM ist UTC oder Ortszeit des fruehesten Eintrags plus 60 Minuten.
- A10: Beispiel 9, letzter Aufruf: Der Rest (7 Schreibaufrufe) passt nicht in `--schreib-limit 4`; der Aufruf nach Ablauf
  des 60-Minuten-Fensters laeuft darum mit dem Standard-Limit (400), nicht mit 4.
"""

import json
import re
import shlex
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import cockpit_quellen
import halte_tafel as ht
import pytest
from test_orca_ticket_4632_beispiele import (
    KOPF_ABHAKEN,
    EndeWelt,
    Journal,
    abhaken_von,
    ende,
    nichts_geschrieben,
    offen_ansicht,
    tafel_an_journal,
    vor_dem_schliessen,
)

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert die Fake-Naht und das Journal aus tests/test_orca_ticket_4632_beispiele.py "
    "(das seinerseits die Git-Welt aus tests/test_orca_ticket_4467_beispiele.py laedt); Beispiel 11 fuehrt den "
    "transportierten Fern-Quelltext (exec) mit umgebogenem subprocess.run aus.",
    zustaendig="ticket-4763",
)

MARKE = "halte-offen"
GEGENCHECK = "entfällt, weil kein Grund"


# ------------------------------------------------------------------ GitHub-Seite und Naht (Attrappen)
class Journal4763(Journal):
    """Journal der 4632-Beispiele plus Protokoll-Zeilen und Zaehler der schreibenden Aufrufe."""

    def __init__(self):
        super().__init__()
        self.schreibaufrufe = 0

    def protokoll(self, nr, kid, schluessel, stellung, grund=None):
        kopf = f"## Halt-Protokoll 2026-12-01 (ticket-{nr}) — {schluessel} · {stellung}"
        felder = [
            f"Frage: Frage {kid}?",
            f"Wahl: Wahl {kid}",
            f"Grund: {grund or f'Grund {kid}'}",
            f"Rückholweg: Weg {kid}",
            f"Gegencheck: {GEGENCHECK}",
            "Zustand: offen",
        ]
        return self.kommentar(nr, "\n".join([kopf, *felder]), kid)

    def zeile(self, nr, kid):
        return next(c for c in self.tickets[str(nr)]["comments"] if str(c["id"]) == str(kid))

    def felder5(self, nr, kid):
        """Die fuenf Original-Feldzeilen (Frage bis Gegencheck) einer Protokoll-Zeile."""
        return self.zeile(nr, kid)["body"].splitlines()[1:6]

    def protokolle(self, nr):
        return self.zeilen(nr, "## Halt-Protokoll")

    def ht_gh(self, args, zeit, eingabe=None):
        if list(args)[:2] in (["issue", "comment"], ["issue", "edit"]):
            self.schreibaufrufe += 1
        return super().ht_gh(args, zeit, eingabe)


class Ende4763(EndeWelt):
    """Fake-Naht fuer Ticket `nr` (Vorgabe 900) mit Journal-GitHub; Protokoll-Zeilen schreibt die ECHTE Naht-Methode."""

    def __init__(self, tmp_path, monkeypatch, nr="900"):
        super().__init__(tmp_path, monkeypatch, nr)
        self.journal = Journal4763()
        self.journal.ticket(nr, marke=True)

    def protokoll(self, *a, **k):
        return ot.Naht.protokoll(self, *a, **k)

    def gh(self, *args, zeit=None):
        a = list(args)
        if (
            a[:2] == ["issue", "comment"]
            and "--body" in a
            and a[a.index("--body") + 1].startswith("## Halt-Protokoll")
        ):
            if self.gh_fehler:
                raise ot.Abbruch("gh kaputt")
            ausgabe, grund = self.journal.ht_gh(a, zeit)
            if grund:
                raise ot.Abbruch(grund)
            self.effects.append(("gh", *args))
            return ausgabe
        return super().gh(*args, zeit=zeit)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Ende4763(tmp_path, monkeypatch)


def zeitleiste(welt):
    """Schreibende gh-Wirkungen in Reihenfolge, vereinfacht (nur was die Beispiele ordnen)."""
    z = []
    for e in welt.effects:
        if e[:3] == ("gh", "issue", "comment"):
            kopf = e[e.index("--body") + 1].splitlines()[0]
            t = KOPF_ABHAKEN.match(kopf)
            if t:
                z.append(("abhaken", e[3], t.group(2), t.group(3)))
            elif kopf.startswith("## Halt-Protokoll"):
                z.append(("protokoll", e[3]))
            else:
                z.append(("kommentar", e[3]))
        elif e[:3] == ("gh", "issue", "close"):
            z.append(("close", e[3]))
        elif e[:3] == ("gh", "issue", "edit"):
            z.append(("marke+" if "--add-label" in e else "marke-", e[3]))
    return z


def tafel_lauf(capsys, *argv):
    """`halte_tafel.main` mit Exit-Code; ein Parser-Fehler (SystemExit) zaehlt als Exit-Code."""
    try:
        rc = ht.main(list(argv))
    except SystemExit as exc:
        rc = exc.code
    o = capsys.readouterr()
    return rc, o.out, o.err


def abhak_urteile(journal, nr):
    return dict(journal.abhaken_zustaende(nr))


# ------------------------------------------------------------------ Zaehlung lesen (Annahme A5)
def zahl(text, muster):
    m = re.search(muster, text, re.IGNORECASE | re.MULTILINE)
    assert m, (muster, text)
    return int(m.group(1))


def gruppe(out, *woerter, ohne=()):
    """(offene Tickets, geschlossene Tickets) der Gruppenzeile mit allen `woerter` als eigenen Woertern; (0, 0) fehlt sie."""
    zeilen = [
        z
        for z in out.splitlines()
        if all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", z, re.IGNORECASE) for w in woerter)
        and not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", z, re.IGNORECASE) for w in ohne)
        and re.search(r"offenen? Tickets", z, re.IGNORECASE)
    ]
    assert len(zeilen) <= 1, (woerter, zeilen)
    if not zeilen:
        return (0, 0)
    return (
        zahl(zeilen[0], r"(?<!ge)(?<!\w)offenen? Tickets\D{0,5}(\d+)"),
        zahl(zeilen[0], r"geschlossenen? Tickets\D{0,5}(\d+)"),
    )


def gesamt(out):
    return zahl(out, r"^\W*gesamt\D{0,20}(\d+)")


def geschlossene_mit_offenen(out):
    return zahl(out, r"geschlossene Tickets mit offenen Zeilen\D{0,5}(\d+)")


def entscheidungen(text):
    """[(Ticket, Kommentar-Nr, Entscheid-Teile)] der Nicht-Kommentarzeilen einer Altbestand-Liste."""
    return [
        (t[0], t[1], t[2:])
        for t in (shlex.split(z) for z in text.splitlines() if z.strip() and not z.lstrip().startswith("#"))
    ]


# ------------------------------------------------------------------ Beispiel 1
def test_bsp1(welt, capsys, monkeypatch):
    # Fehler, den nur dieser Test faengt: `ende` laesst offene Protokoll-Zeilen der Stellung aus liegen (heute der Fall).
    j = welt.journal
    j.protokoll("900", 21, "h4", "aus")
    j.protokoll("900", 22, "beispiele", "aus")
    j.protokoll("900", 23, "h5", "aus")
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 0, out
    assert welt.state == "CLOSED"
    z = zeitleiste(welt)
    # Reihenfolge-unabhaengig (Beispiel 1 nennt nur "drei Kommentare vor gh issue close"): Menge {21, 22, 23}, je genau einmal
    assert sorted(abhaken_von(z, "900")) == [
        ("21", "mitgeschlossen"),
        ("22", "mitgeschlossen"),
        ("23", "mitgeschlossen"),
    ], z
    # Automatik-Grund wortgleich nach Plan (b) in jedem der drei Kommentare (N = Ticketnummer)
    abhak = [c for c in j.tickets["900"]["comments"] if c["body"].startswith("## Halt-Abhaken")]
    assert len(abhak) == 3
    grund = "Ticket #900 geschlossen (ende); Stellung aus, Entscheid steht im Protokoll, kein Abhaken erwartet"
    for c in abhak:
        assert f"Grund: „{grund}“" in c["body"].splitlines(), c["body"]
    # alle drei Kommentare und der Marken-Wechsel liegen vor `gh issue close`
    for e in [x for x in z if x[0] == "abhaken"] + [("marke-", "900")]:
        assert vor_dem_schliessen(z, e), (e, z)
    assert ("close", "900") in z
    assert MARKE not in j.tickets["900"]["labels"]
    assert not any(x[0] == "protokoll" for x in z), "keine weitere Zeile (Tafel abschluss=an)"
    out_offen = offen_ansicht(monkeypatch, capsys, j)
    assert "Offen in der Abhak-Ansicht: 0" in out_offen and "#900" not in out_offen, out_offen


# ------------------------------------------------------------------ Beispiel 2
def test_bsp2(welt, capsys):
    # Fehler, den nur dieser Test faengt: `ende` schliesst ein Ticket mit offener semi-Zeile (Hans' Abhaken wartet) still
    # oder erledigt sie per `mit`.
    j = welt.journal
    j.protokoll("900", 21, "h5", "semi")
    j.protokoll("900", 22, "h4", "aus")
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 1, out
    assert re.search(r"(?<!\d)21(?!\d)", out), out
    assert "--protokolle" in out and "weiter:" in out, out
    assert welt.state == "OPEN"
    nichts_geschrieben(welt)  # kein Kommentar, kein Schliessen, auch die aus-Zeile 22 bleibt unberuehrt
    assert not any(c[0] == "orca" and c[1:3] == ("worktree", "rm") for c in welt.calls)
    assert welt.target.is_dir()

    # Ebenso mit `--protokolle mit`: nie per mit erledigt, Exit 1 ohne Schreibwirkung
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--protokolle", "mit")
    assert rc == 1, out
    assert welt.state == "OPEN"
    nichts_geschrieben(welt)
    assert j.abhaken_zustaende("900") == []


# ------------------------------------------------------------------ Beispiel 3
def test_bsp3(welt, capsys, monkeypatch):
    j = welt.journal
    j.protokoll("900", 21, "h5", "semi")
    j.protokoll("900", 22, "h4", "aus")
    j.ticket("910", state="CLOSED")
    original = j.felder5("900", 21)

    # Ziel geschlossen: Abbruch vor jeder Wirkung
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--protokolle", "weiter:910")
    assert rc == 1, out
    assert "Ziel #910 ist nicht offen" in out, out
    assert welt.state == "OPEN"
    nichts_geschrieben(welt)

    # Ziel offen: Zeile am Ziel, Vermerk an der Quelle, Ticket zu
    j.tickets["910"]["state"] = "OPEN"
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--protokolle", "weiter:910")
    assert rc == 0, out
    assert welt.state == "CLOSED"
    neu = [c for c in j.protokolle("910") if "— h5 · semi" in c["body"].splitlines()[0]]
    assert len(neu) == 1, j.protokolle("910")
    zeilen = neu[0]["body"].splitlines()
    assert re.match(
        r"^## Halt-Protokoll \d{4}-\d{2}-\d{2} \(ticket-910\) — h5 · semi$", zeilen[0]
    ), zeilen[0]
    assert all(f in zeilen for f in original), (original, zeilen)  # die fuenf Felder von Zeile 21 unveraendert
    assert "Zustand: offen" in zeilen
    herkunft = next(z for z in zeilen if z.startswith("Herkunft:"))
    assert "#900" in herkunft and j.url("900", 21) in herkunft, herkunft
    urteile = abhak_urteile(j, "900")
    assert urteile["21"] == "weitergereicht an #910", urteile
    # Router-Entscheid D3 (Plan (b)): `--protokolle weiter:Z` wirkt pauschal nur auf semi-Zeilen; die aus-Zeile 22 geht
    # per Voreinstellung `mit` (Weiterreichen einer aus-Zeile nur einzeln ueber `--protokoll K=weiter:Z`).
    assert urteile["22"] == "mitgeschlossen", urteile
    assert j.protokolle("910") == neu, "an #910 steht nur die semi-Zeile, nicht die aus-Zeile 22"
    assert MARKE in j.tickets["910"]["labels"]
    assert MARKE not in j.tickets["900"]["labels"]
    z = zeitleiste(welt)
    assert z.index(("protokoll", "910")) < z.index(("abhaken", "900", "21", "weitergereicht an #910")), "Ziel vor Quelle"
    for e in [("protokoll", "910"), ("marke+", "910"), ("abhaken", "900", "21", "weitergereicht an #910")]:
        assert vor_dem_schliessen(z, e), (e, z)
    out_offen = offen_ansicht(monkeypatch, capsys, j)
    assert "Offen in der Abhak-Ansicht: 1" in out_offen and "#910" in out_offen and "#900" not in out_offen, out_offen


# ------------------------------------------------------------------ Beispiel 4
def test_bsp4(welt, capsys, tmp_path, monkeypatch):
    # Fehler, den nur dieser Test faengt: die von `ende` selbst geschriebene Zeile `abschluss` bleibt offen (neuer Altfall).
    welt.st = "aus"
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 0, out
    assert welt.state == "CLOSED"
    j = welt.journal
    abschluss = [c for c in j.protokolle("900") if "— abschluss · aus" in c["body"].splitlines()[0]]
    assert len(abschluss) == 1, j.tickets["900"]["comments"]
    kid = str(abschluss[0]["id"])
    z = zeitleiste(welt)
    assert abhaken_von(z, "900") == [(kid, "mitgeschlossen")], z
    assert z.index(("protokoll", "900")) < next(i for i, x in enumerate(z) if x[0] == "abhaken"), z
    assert vor_dem_schliessen(z, ("abhaken", "900", kid, "mitgeschlossen")), z
    # an dem geschlossenen Ticket zaehlt `zaehlen` null offene Zeilen
    tafel_an_journal(monkeypatch, j)
    rc, out, err = tafel_lauf(capsys, "zaehlen")
    assert rc == 0, err
    assert gesamt(out) == 0 and geschlossene_mit_offenen(out) == 0, out

    # Tafel abschluss=semi: ohne Ziel Halt vor jeder Wirkung, `naht.protokoll()` wird nicht gerufen
    (tmp_path / "semi").mkdir()
    s = Ende4763(tmp_path / "semi", monkeypatch)
    s.st = "semi"
    rc, out = ende(s, capsys, "--hans-wort", "ja")
    assert rc == 1, out
    assert s.state == "OPEN"
    nichts_geschrieben(s)
    # mit Ziel: die abschluss-Zeile wandert an das offene Ticket, an der Quelle steht der Vermerk
    s.journal.ticket("910")
    rc, out = ende(s, capsys, "--hans-wort", "ja", "--protokolle", "weiter:910")
    assert rc == 0, out
    assert s.state == "CLOSED"
    am_ziel = [c for c in s.journal.protokolle("910") if "— abschluss · semi" in c["body"].splitlines()[0]]
    assert len(am_ziel) == 1, s.journal.protokolle("910")
    quelle = [c for c in s.journal.protokolle("900") if "— abschluss · semi" in c["body"].splitlines()[0]]
    assert len(quelle) == 1
    assert abhak_urteile(s.journal, "900") == {str(quelle[0]["id"]): "weitergereicht an #910"}
    assert MARKE in s.journal.tickets["910"]["labels"] and MARKE not in s.journal.tickets["900"]["labels"]


# ------------------------------------------------------------------ Beispiel 5
def test_bsp5(welt, capsys):
    # Absicherung (Verhalten von #4632 bleibt): die Voreinstellung fuer aus-Zeilen darf den Handgriff-Halt nie ueberstimmen.
    j = welt.journal
    j.handgriff("900", 11)
    j.protokoll("900", 21, "h4", "aus")
    j.protokoll("900", 22, "beispiele", "aus")
    j.protokoll("900", 23, "h5", "aus")
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 1, out
    assert "Zeile 11" in out and "--handgriffe" in out, out
    assert welt.state == "OPEN"
    nichts_geschrieben(welt)  # auch die aus-Zeilen bleiben unberuehrt
    assert j.abhaken_zustaende("900") == []
    assert MARKE in j.tickets["900"]["labels"]


# ------------------------------------------------------------------ Beispiel 6
def test_bsp6(welt, capsys):
    j = welt.journal
    j.protokoll("900", 21, "h4", "aus")
    j.protokoll("900", 22, "beispiele", "aus")
    j.protokoll("900", 23, "h5", "semi")
    j.ticket("910")
    # Der Abhak-Kommentar der dritten Zeile scheitert (die Ziel-Zeile an #910 steht dann schon).
    j.fehler.append(
        lambda nr, body: nr == "900"
        and body.splitlines()[0].startswith("## Halt-Abhaken")
        and "Zeile 23 " in body.splitlines()[0]
    )
    args = ("--hans-wort", "ja", "--protokolle", "weiter:910")
    rc, out = ende(welt, capsys, *args)
    assert rc != 0, out
    assert "teilweise erledigt" in out, out
    assert welt.state == "OPEN", "Ticket bleibt offen"
    assert set(abhak_urteile(j, "900")) == {"21", "22"}
    assert MARKE in j.tickets["900"]["labels"], "Marke bleibt, solange eine Zeile offen ist"
    assert len(j.protokolle("910")) == 1

    # derselbe Befehl nochmals: Rest erledigt, keine Doppelzeilen, Ticket zu
    rc, out = ende(welt, capsys, *args)
    assert rc == 0, out
    assert welt.state == "CLOSED"
    kommentare = [c["body"].splitlines()[0] for c in j.tickets["900"]["comments"]]
    zeilen = [KOPF_ABHAKEN.match(k).group(2) for k in kommentare if KOPF_ABHAKEN.match(k)]
    assert sorted(zeilen) == ["21", "22", "23"], "jede Zeile genau einmal erledigt"
    assert abhak_urteile(j, "900")["23"] == "weitergereicht an #910"
    assert len(j.protokolle("910")) == 1, "keine Doppelzeile am Ziel"
    assert MARKE in j.tickets["910"]["labels"] and MARKE not in j.tickets["900"]["labels"]


# ------------------------------------------------------------------ Beispiel 7
def test_bsp7(welt, capsys, monkeypatch):
    j = welt.journal
    j.protokoll("900", 41, "beispiele", "aus", grund="Sitzung-Abnahme, Pruefziffer 77421")
    j.protokoll("900", 42, "beispiele", "aus", grund="Sitzung-Abnahme, Pruefziffer 77421")
    j.abhaken("900", 42, urteil="zurückgeholt")
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 0, out
    # Voraussetzung: die Zeile 41 wurde beim Schliessen mitgeschlossen (heute bleibt sie offen)
    assert abhak_urteile(j, "900").get("41") == "mitgeschlossen", j.abhaken_zustaende("900")
    tafel_an_journal(monkeypatch, j)
    assert ht.protokoll_zeile_pruefen("900", "41", "beispiele", "aus", "77421") == (True, None)
    # eine zurueckgeholte Zeile bleibt ungueltig
    ok, grund = ht.protokoll_zeile_pruefen("900", "42", "beispiele", "aus", "77421")
    assert ok is False and "zurückgeholt" in grund, grund


# ------------------------------------------------------------------ Beispiel 8
def zaehl_welt(monkeypatch):
    """801/802 zu mit je offenen aus-Zeilen, 900 (Protokolle) und 901 (Handgriff) offen; alle mit Marke."""
    j = Journal4763()
    for nr, state in (("801", "CLOSED"), ("802", "CLOSED"), ("900", "OPEN"), ("901", "OPEN")):
        j.ticket(nr, state=state, marke=True)
    j.protokoll("801", 31, "h4", "aus")
    j.protokoll("801", 32, "beispiele", "aus")
    j.protokoll("802", 33, "h4", "aus")
    j.protokoll("900", 21, "h5", "semi")
    j.protokoll("900", 22, "h4", "aus")
    j.protokoll("900", 23, "beispiele", "aus")
    j.handgriff("901", 11)
    tafel_an_journal(monkeypatch, j)
    return j


def eintrag(nr, kid, halt, stellung):
    return (
        f"- #{nr} · Halt {halt} · Stellung {stellung} · ALTER · Frage: Frage {kid}? · Wahl: Wahl {kid} · "
        f"Rückholweg: Weg {kid} · [Link](https://github.com/t/r/issues/{nr}#issuecomment-{kid})"
    )


def test_bsp8(monkeypatch, capsys):
    zaehl_welt(monkeypatch)
    rc, vorher, err = tafel_lauf(capsys, "offen")
    assert rc == 0, err
    rc, z_out, z_err = tafel_lauf(capsys, "zaehlen")
    assert rc == 0, (z_out, z_err)
    # Gesamtzahl = Kopfzahl von `offen`, ohne laute Abweichungsmeldung
    assert gesamt(z_out) == zahl(vorher, r"Offen in der Abhak-Ansicht: (\d+)") == 7, (z_out, vorher)
    assert "abweich" not in (z_out + z_err).lower(), (z_out, z_err)
    # je Art/Schluessel/Stellung die Zahl an offenen und geschlossenen Tickets
    assert gruppe(z_out, "protokoll", "h4", "aus") == (1, 2), z_out
    assert gruppe(z_out, "protokoll", "beispiele", "aus") == (1, 1), z_out
    assert gruppe(z_out, "protokoll", "h5", "semi") == (1, 0), z_out
    assert gruppe(z_out, "handgriff", ohne=("protokoll",)) == (1, 0), z_out
    assert geschlossene_mit_offenen(z_out) == 2, z_out
    # `offen` bleibt Zeichen fuer Zeichen gleich (Alter normiert) und das Cockpit liest jede Zeile
    rc, nachher, err = tafel_lauf(capsys, "offen")
    assert rc == 0, err
    assert nachher == vorher
    normiert = re.sub(r"\d+ Tage alt", "ALTER", vorher).splitlines()
    assert normiert == [
        "Offen in der Abhak-Ansicht: 7",
        eintrag("801", 31, "h4", "aus"),
        eintrag("801", 32, "beispiele", "aus"),
        eintrag("802", 33, "h4", "aus"),
        eintrag("900", 21, "h5", "semi"),
        eintrag("900", 22, "h4", "aus"),
        eintrag("900", 23, "beispiele", "aus"),
        "- #901 · Handgriff: Konto 11 pruefen · Befehl: `python scripts/x.py --k 11` · Warum nur Hans: Anmeldung 11"
        " · ALTER · [Link](https://github.com/t/r/issues/901#issuecomment-11)",
    ], normiert
    daten = cockpit_quellen.halte_parse(vorher)
    assert daten["nicht_lesbar"] == [] and daten["offen_gesamt"] == 7, daten["nicht_lesbar"]


# ------------------------------------------------------------------ Beispiel 9
class Uhr:
    """Attrappen-Uhr (Annahme A8): fest, bis der Test sie vorstellt."""

    def __init__(self, start):
        self.jetzt = start
        self.aufrufe = 0

    def __call__(self):
        self.aufrufe += 1
        return self.jetzt

    def weiter(self, minuten):
        self.jetzt += timedelta(minutes=minuten)


@pytest.fixture
def budget(tmp_path, monkeypatch):
    echte = Path(ht.__file__).resolve().parents[1] / "_runtime" / "halte_schreibzeiten.json"
    vorher = echte.read_bytes() if echte.exists() else None
    datei = tmp_path / "zustand" / "halte_schreibzeiten.json"
    datei.parent.mkdir()
    uhr = Uhr(datetime(2026, 12, 18, 10, 0, 0, tzinfo=UTC))
    monkeypatch.setattr(ht, "SCHREIBZEITEN_DATEI", datei, raising=False)
    monkeypatch.setattr(ht, "jetzt", uhr, raising=False)
    monkeypatch.setattr(time, "sleep", lambda s: None)  # Pause 1 s je Schreibaufruf faellt im Test weg
    yield SimpleNamespace(datei=datei, uhr=uhr)
    nachher = echte.read_bytes() if echte.exists() else None
    assert nachher == vorher, "der Test hat die echte Zustandsdatei _runtime/halte_schreibzeiten.json beruehrt"


def altbestand_welt(monkeypatch):
    """Drei geschlossene Tickets mit je zwei aus-Zeilen (beispiele: 31/33/35, h4: 32/34/36), #867 offen."""
    j = Journal4763()
    for nr in ("801", "802", "803"):
        j.ticket(nr, state="CLOSED", marke=True)
    j.ticket("867")
    for nr, (kb, kh) in (("801", (31, 32)), ("802", (33, 34)), ("803", (35, 36))):
        j.protokoll(nr, kb, "beispiele", "aus")
        j.protokoll(nr, kh, "h4", "aus")
    tafel_an_journal(monkeypatch, j)
    return j


def test_bsp9(tmp_path, monkeypatch, capsys, budget):
    j = altbestand_welt(monkeypatch)
    liste = tmp_path / "liste.txt"

    # zaehlen --liste: je offene Zeile an geschlossenen Tickets eine Zeile, beispiele -> mit, h4 -> ?
    rc, out, err = tafel_lauf(capsys, "zaehlen", "--liste", str(liste))
    assert rc == 0, (out, err)
    text = liste.read_text(encoding="utf-8")
    zeilen = entscheidungen(text)
    assert sorted((t, k) for t, k, _ in zeilen) == [
        ("801", "31"), ("801", "32"), ("802", "33"), ("802", "34"), ("803", "35"), ("803", "36"),
    ], text
    assert {k: e[0] for _, k, e in zeilen} == {
        "31": "mit", "33": "mit", "35": "mit", "32": "?", "34": "?", "36": "?",
    }, text
    assert "Frage 32?" in text, "die #-Zeilen nennen die Frage, damit der Helfer sie lesen kann"

    # Altbestand-Lauf mit einer `?`-Zeile: Formfehler ohne Schreibaufruf
    argv = ["handgriffe-altbestand", "--liste", str(liste), "--arten", "alle", "--ausfuehren", "--schreib-limit", "4"]
    vorher = j.stand()
    rc, out, err = tafel_lauf(capsys, *argv)
    assert rc == 2, (out, err)
    assert j.schreibaufrufe == 0 and j.stand() == vorher

    # Entscheidung: zwei h4 -> mit, eine h4 -> weiter:867 (sortiert, die #-Zeilen bleiben stehen)
    kommentare = [z for z in text.splitlines() if z.lstrip().startswith("#")]
    wahl = {"32": 'mit "überholt"', "34": 'mit "überholt"', "36": "weiter:867"}
    zeilen_neu = [
        f'{t} {k} mit "überholt, Ticket abgeschlossen"' if e[0] == "mit" else f"{t} {k} {wahl[k]}"
        for t, k, e in sorted(zeilen)
    ]
    liste.write_text("\n".join([*kommentare, *zeilen_neu]) + "\n", encoding="utf-8")

    # Trockenlauf schreibt nichts
    rc, out, err = tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(liste), "--arten", "alle")
    assert rc == 0, (out, err)
    assert j.schreibaufrufe == 0 and j.stand() == vorher

    # Lauf 1: Budget 4 -> Ende (Exit 4) vor dem fuenften Schreibaufruf, auch mitten in einem Ticket. Die Verarbeitungsreihenfolge
    # der Tickets legt Beispiel 9 nicht fest: geprueft wird reihenfolge-unabhaengig (Zahl, Konsistenz, Marken-Regel).
    rc, out, err = tafel_lauf(capsys, *argv)
    assert rc == 4, (out, err)
    assert j.schreibaufrufe == 4, "genau Limit-viele Schreibaufrufe"
    erledigt = sum(len(abhak_urteile(j, n)) for n in ("801", "802", "803"))
    assert 1 <= erledigt <= 4 and all(set(abhak_urteile(j, n).values()) <= {"mitgeschlossen", "weitergereicht an #867"}
                                      for n in ("801", "802", "803"))
    for n in ("801", "802", "803"):
        assert len(j.abhaken_zustaende(n)) == len(abhak_urteile(j, n)), "keine Zeile doppelt erledigt"
        if MARKE not in j.tickets[n]["labels"]:
            assert len(abhak_urteile(j, n)) == 2, f"Marke nur an vollstaendig erledigten Tickets entfernt: #{n}"
    assert any(MARKE in j.tickets[n]["labels"] for n in ("801", "802", "803")), "mindestens ein Ticket bleibt unfertig"
    # Gesamtzahl erledigter und offener Zeilen konsistent: 6 Zeilen, erledigte fallen weg, weitergereichte Zeilen an #867 zaehlen offen
    rc, z_out, z_err = tafel_lauf(capsys, "zaehlen")
    assert rc == 0, (z_out, z_err)
    assert gesamt(z_out) == 6 - erledigt + len(j.protokolle("867")), (z_out, erledigt)
    meldung = out + err
    assert "Budget erreicht" in meldung, meldung
    uhrzeit = re.search(r"weiter frühestens um (\d{2}):(\d{2})", meldung)
    assert uhrzeit, meldung
    frueh = budget.uhr.jetzt + timedelta(minutes=60)
    erlaubt = {frueh.strftime("%H:%M"), frueh.astimezone().strftime("%H:%M")}
    assert f"{uhrzeit.group(1)}:{uhrzeit.group(2)}" in erlaubt, (uhrzeit.group(0), erlaubt)
    assert budget.uhr.aufrufe > 0 and budget.datei.exists(), "Budget laeuft ueber die Zustandsdatei und die Uhr (A7/A8)"
    json.loads(budget.datei.read_text(encoding="utf-8"))

    # ein sofortiger zweiter Aufruf (eine Minute spaeter) schreibt nichts und nennt den Zeitpunkt
    stand = j.stand()
    budget.uhr.weiter(1)
    rc, out, err = tafel_lauf(capsys, *argv)
    assert rc == 4, (out, err)
    assert j.schreibaufrufe == 4 and j.stand() == stand
    assert re.search(r"weiter frühestens um \d{2}:\d{2}", out + err), (out, err)

    # nach Ablauf des 60-Minuten-Fensters erledigt ein Aufruf den Rest (Annahme A10: Standard-Limit)
    budget.uhr.weiter(60)
    rc, out, err = tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(liste), "--arten", "alle", "--ausfuehren")
    assert rc == 0, (out, err)
    assert abhak_urteile(j, "801") == {"31": "mitgeschlossen", "32": "mitgeschlossen"}
    assert abhak_urteile(j, "802") == {"33": "mitgeschlossen", "34": "mitgeschlossen"}
    assert abhak_urteile(j, "803") == {"35": "mitgeschlossen", "36": "weitergereicht an #867"}
    assert sum(len(j.abhaken_zustaende(n)) for n in ("801", "802", "803")) == 6, "jede Zeile genau einmal erledigt, keine Doppelzeilen"
    assert [m for m in ("801", "802", "803") if MARKE in j.tickets[m]["labels"]] == []
    am_ziel = j.protokolle("867")
    assert len(am_ziel) == 1, am_ziel
    assert all(f in am_ziel[0]["body"].splitlines() for f in j.felder5("803", 36))
    assert any(z.startswith("Herkunft: #803") and j.url("803", 36) in z for z in am_ziel[0]["body"].splitlines())
    assert MARKE in j.tickets["867"]["labels"]

    # ein weiterer Aufruf schreibt nichts (Router-Entscheid D2: ein Ticket ohne offene Zeilen der gewaehlten Arten wird
    # vollstaendig uebersprungen, auch ohne Marken-Aufruf; streng: `schreibaufrufe` bleibt gleich)
    stand, anzahl = j.stand(), j.schreibaufrufe
    budget.uhr.weiter(1)
    rc, out, err = tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(liste), "--arten", "alle", "--ausfuehren")
    assert rc == 0, (out, err)
    assert j.schreibaufrufe == anzahl and j.stand() == stand

    # zaehlen: null an geschlossenen Tickets, die weitergereichte Zeile einmal an #867
    rc, out, err = tafel_lauf(capsys, "zaehlen")
    assert rc == 0, err
    assert geschlossene_mit_offenen(out) == 0 and gesamt(out) == 1, out
    assert gruppe(out, "protokoll", "h4", "aus") == (1, 0), out
    rc, out, err = tafel_lauf(capsys, "offen")
    assert "Offen in der Abhak-Ansicht: 1" in out and out.count("#867") == 1, out


# ------------------------------------------------------------------ Beispiel 10
def test_bsp10(monkeypatch, capsys):
    j = Journal4763()
    j.ticket("801", state="CLOSED")
    j.ticket("867")
    j.ticket("868", state="CLOSED")
    j.protokoll("801", 31, "h4", "aus")
    j.abhaken("801", 31, urteil="mitgeschlossen")
    tafel_an_journal(monkeypatch, j)
    original = j.felder5("801", 31)
    altes_ticket = json.dumps(j.tickets["801"], sort_keys=True)
    argv = ("handgriff-wiederherstellen", "--ticket", "801", "--zeile", "31", "--ziel")

    rc, out, err = tafel_lauf(capsys, *argv, "867")
    assert rc == 0, (out, err)
    neu = j.protokolle("867")
    assert len(neu) == 1, neu
    zeilen = neu[0]["body"].splitlines()
    assert re.match(r"^## Halt-Protokoll \d{4}-\d{2}-\d{2} \(ticket-867\) — h4 · aus$", zeilen[0]), zeilen[0]
    assert all(f in zeilen for f in original) and "Zustand: offen" in zeilen, zeilen
    herkunft = [z for z in zeilen if z.startswith("Herkunft:")]
    assert herkunft and "#801" in herkunft[0] and j.url("801", 31) in herkunft[0], herkunft
    assert json.dumps(j.tickets["801"], sort_keys=True) == altes_ticket, "altes Ticket unveraendert"
    assert MARKE in j.tickets["867"]["labels"]
    rc, out, err = tafel_lauf(capsys, "offen")
    assert "Offen in der Abhak-Ansicht: 1" in out and out.count("Frage 31?") == 1, out

    # zweiter Aufruf schreibt nichts (Router-Entscheid D1: die Marke am Ziel wird nur gesetzt, wenn sie fehlt; streng:
    # kein Kommentar und kein Label-Aufruf, `schreibaufrufe` bleibt gleich)
    stand, anzahl = j.stand(), j.schreibaufrufe
    rc, out, err = tafel_lauf(capsys, *argv, "867")
    assert rc == 0, (out, err)
    assert j.schreibaufrufe == anzahl and j.stand() == stand

    # geschlossenes Ziel: Abbruch, nichts geschrieben
    rc, out, err = tafel_lauf(capsys, *argv, "868")
    assert rc not in (0, None), (out, err)
    assert j.schreibaufrufe == anzahl and j.stand() == stand


# ------------------------------------------------------------------ Beispiel 11 (Fern-Weg)
class FernWelt(Ende4763):
    """Der Fern-Rechner als Attrappe: die Orca-Aufrufe mit `--environment` bedient diese Klasse; das Terminal fuehrt den
    transportierten Quelltext in diesem Prozess aus (Muster `fern_ende_3202` in tests/test_orca_ticket.py), gegen DIESELBE
    Naht-Attrappe, `subprocess.run` fuer die zwei Git-Lesungen auf die Fake-Git-Welt umgebogen."""

    befehl = None

    def grundkopie_pfad(self, projekt):
        # #6080: Ziel-Code-Klon und Grundkopie muessen dieselbe synthetische Herkunft belegen.
        return self.caller.parent

    def orca(self, *args):
        if "--environment" not in args:
            return super().orca(*args)
        art = args[:2]
        if art == ("repo", "list"):
            # #6080: Beide Klone an der Orca-Grenze; kein Beispiel-Assert wird geaendert.
            return {"repos": [
                {"id": "remote-repo", "path": str(self.caller.parent),
                 "gitRemoteIdentity": {"canonicalKey": ot.KS_BAU_KENNUNG}},
                {"id": "alt-repo", "path": "D:/test/alt",
                 "gitRemoteIdentity": {"canonicalKey": ot.KS_KENNUNG}}]}
        if art == ("worktree", "list"):
            return {
                "worktrees": [
                    {
                        "id": "remote-wt",
                        "path": str(self.target),
                        "branch": "refs/heads/" + self.zweig,
                        "repoId": "remote-repo",
                        "hostId": "local",  # #6080: Herkunft am abgefragten Ziel belegen.
                        "childWorktreeIds": [],
                        "parentWorktreeId": None,
                    }
                ],
                "truncated": False,
                "hostScope": {"omittedHostIds": []},
            }
        if art == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        if art == ("terminal", "create"):
            self.befehl = args[args.index("--command") + 1]
            return {"terminal": {"handle": "test-ende"}}
        if art == ("terminal", "close"):
            return {}
        if art == ("terminal", "read"):
            return {"terminal": {"tail": self.fern_ausfuehren(), "nextCursor": 1, "status": "running"}}
        raise AssertionError(args)

    def fern_ausfuehren(self):
        import base64
        import contextlib
        import io
        import subprocess

        kodiert = re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", self.befehl).group(1)
        # Ziel-Modul-Import: dieselbe Bibliothek, nur `Naht()` liefert die Attrappe
        modul = ModuleType("orca_ticket")
        # V7 E7: Ziel-Funktionen binden an ot, die Attrappe liefert nur Naht().
        modul.__dict__.update(vars(ot))
        modul.Naht = lambda: self
        original_run = subprocess.run

        def fern_run(argv, **kwargs):
            # E1: Die Commit-Lesung gehoert zur Fake-Git-Welt, nicht zum echten Klon.
            if argv[0] == "git" and argv[1:3] == ["merge-base", "--is-ancestor"]:
                return self.git(*argv[1:])
            if argv[0] != "git" or argv[1:3] not in (["branch", "--list"], ["worktree", "list"]):
                return original_run(argv, **kwargs)
            ergebnis = self.git(*argv[1:])
            if "--porcelain" in argv:
                ergebnis.stdout = ergebnis.stdout.replace("\0", "\n")
            return ergebnis

        aus = io.StringIO()
        exitcode = 0
        with (
            contextlib.redirect_stdout(aus),
            contextlib.redirect_stderr(aus),
            patch.dict(sys.modules, {"orca_ticket": modul}),
            patch("subprocess.run", side_effect=fern_run),
        ):
            try:
                exec(base64.b64decode(kodiert), {})
            except SystemExit as exc:
                exitcode = exc.code if isinstance(exc.code, int) else 1
        return aus.getvalue().splitlines() + [f"KS_ENDE_EXIT {exitcode}"]


def test_bsp11(tmp_path, monkeypatch, capsys):
    w = FernWelt(tmp_path, monkeypatch)
    j = w.journal
    j.protokoll("900", 21, "h5", "semi")
    j.ticket("910")
    original = j.felder5("900", 21)

    # ohne --protokolle haelt der Fern-Weg vor jeder Wirkung an
    rc, out = ende(w, capsys, "--rechner", "razer", "--hans-wort", "ja")
    assert rc == 1, out
    assert w.state == "OPEN"
    nichts_geschrieben(w)
    assert j.protokolle("910") == []

    # mit --protokolle weiter:910 erreicht die Zeile das offene Ziel und das Ticket schliesst
    rc, out = ende(w, capsys, "--rechner", "razer", "--hans-wort", "ja", "--protokolle", "weiter:910")
    assert rc == 0, out
    assert w.state == "CLOSED"
    am_ziel = [c for c in j.protokolle("910") if "— h5 · semi" in c["body"].splitlines()[0]]
    assert len(am_ziel) == 1, j.protokolle("910")
    zeilen = am_ziel[0]["body"].splitlines()
    assert all(f in zeilen for f in original), (original, zeilen)
    herkunft = next(z for z in zeilen if z.startswith("Herkunft:"))
    assert "#900" in herkunft and j.url("900", 21) in herkunft, herkunft
    assert abhak_urteile(j, "900") == {"21": "weitergereicht an #910"}
    assert MARKE in j.tickets["910"]["labels"] and MARKE not in j.tickets["900"]["labels"]
    z = zeitleiste(w)
    assert z.index(("protokoll", "910")) < z.index(("abhaken", "900", "21", "weitergereicht an #910")) < z.index(("close", "900"))
