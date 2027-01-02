"""Legacy seit E7.10e: direkte Tests der frueheren W-HT-7-Abschluss-Funktionen.

`landen` liest den Schalter `abschluss` nicht mehr und ruft diese Abfolge nicht auf.
Die folgenden Aufbau-Hinweise beschreiben den historischen W-HT-7-Teststand.

Betroffen: nur diese neue Datei; Produkt-Abhaengigkeit: scripts/ticket_sitzung.py (`_abschluss_stellung`,
`_abschluss_protokoll`, `_pr_text(..., abschluss=)`) und scripts/halte_tafel.py (`stellung`,
`protokoll_schreiben`), alle noch nicht vorhanden. Weitere geaenderte Abhaengigkeiten: leer.
V1-Abweichung (eine Zeile): In-process mit Fake an der einzigen gh-Naht `halte_tafel._gh` (Vorbild
tests/test_ticketweg_e2.py), weil nur die Abfolge der drei Schritte abgenommen wird, keine echte Landung.
V5: Kein Lastlauf vor dem Bau: die fehlenden Funktionen machen jeden Test einzeln rot.

Historische Abfolge (nur direkte Legacy-Aufrufe): `_abschluss_stellung(nr)` -> `_pr_text(..., abschluss=<stellung>)` ->
`_abschluss_protokoll(nr, <stellung>)` (keine echte Landung, kein Netz, kein Kindprozess).

Fake-`_gh` (Vertrag): `issue view <nr> --json body,comments` liefert body und comments (createdAt, body) der
Tafel (Ticket 1894) bzw. des Tickets; `api repos/.../issues/<nr>/comments` liefert `[[]]` (keine offenen
Halte-Zeilen); `issue comment <nr> --body-file -` und `issue edit <nr> --add-label L` werden aufgezeichnet.
Nicht lesbar: `view` einer Seite antwortet mit Grund. Schreiben scheitert: nur `issue comment` antwortet mit Grund.
"""
import json
from pathlib import Path
import sys
import types

import pytest
from _gh_kommentar_seiten import seiten_gh  # #5423: REST-Seiten aus bisherigen Kommentar-Daten.

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "scripts"))
import ticket_sitzung as ts  # noqa: E402

NR = "42"
TAFEL = "1894"
UEBERGABE = "## Was und warum\nx\n"


def _zeile(stellung):
    return {"createdAt": "2026-11-14T10:00:00Z", "body": "Halte-Tafel: abschluss=%s" % stellung}


class Welt:
    """Zustand des Fake-GitHub: Kommentare je Ticket, Aufzeichnung der schreibenden Aufrufe."""

    def __init__(self):
        self.kommentare = {TAFEL: [], NR: []}
        self.unlesbar = set()
        self.schreiben_scheitert = False
        self.comments = []   # (nr, text)
        self.labels = []     # (nr, label)

    def gh(self, args, zeit, eingabe=None):
        a = list(args)
        if a[:2] == ["issue", "view"]:
            nr = a[2]
            if nr in self.unlesbar:
                return None, "gh endete mit Exit 1: Fake nicht lesbar (#%s)" % nr
            return json.dumps({"body": "", "comments": self.kommentare.get(nr, [])}), None
        if a[:1] == ["api"]:
            return "[[]]", None
        if a[:2] == ["issue", "comment"]:
            if self.schreiben_scheitert:
                return None, "gh endete mit Exit 1: Fake Schreiben scheitert"
            self.comments.append((a[2], eingabe or ""))
            return "https://github.com/x/y/issues/%s#issuecomment-1\n" % a[2], None
        if a[:2] == ["issue", "edit"] and "--add-label" in a:
            self.labels.append((a[2], a[a.index("--add-label") + 1]))
            return "", None
        return None, "Fake kennt den Aufruf nicht: %s" % " ".join(a)


@pytest.fixture
def welt(monkeypatch):
    w = Welt()
    monkeypatch.delenv("KS_HALTE_TAFEL_TICKET", raising=False)
    monkeypatch.setattr(ts.halte_tafel, "_gh", seiten_gh(w.gh))  # #5423
    monkeypatch.setattr(ts, "git", lambda *a, **k: types.SimpleNamespace(stdout=""))
    return w


def _landen(tmp_path):
    """Die drei Schritte von `landen` in der abgenommenen Reihenfolge: (stellung, pr_text, protokoll_ok)."""
    stellung = ts._abschluss_stellung(NR)
    text = ts._pr_text(tmp_path, NR, uebergabe=UEBERGABE, abschluss=stellung)
    ok = ts._abschluss_protokoll(NR, stellung)
    return stellung, text, ok


def test_beispiel_1_an_refs_keine_protokoll_zeile(welt, tmp_path):
    """Gegeben `abschluss` steht auf „an“, wenn `landen` landet, dann beginnt der PR-Text mit `Refs #<nr>`,
    und am Ticket entsteht keine Protokoll-Zeile."""
    welt.kommentare[TAFEL] = [_zeile("an")]
    stellung, text, ok = _landen(tmp_path)
    assert stellung == "an"
    assert text.startswith("Refs #%s\n" % NR) and "Closes" not in text
    assert ok is True
    assert welt.comments == [] and welt.labels == []


def test_beispiel_2_aus_closes_und_protokoll_mit_rueckholweg(welt, tmp_path):
    """Gegeben `abschluss` steht auf „aus“, wenn `landen` landet, dann beginnt der PR-Text mit `Closes #<nr>`,
    und nach der Landung steht am Ticket eine Protokoll-Zeile mit dem Rückholweg „Ticket wieder öffnen“."""
    welt.kommentare[NR] = [_zeile("aus")]   # Ticket-Abweichung
    stellung, text, ok = _landen(tmp_path)
    assert stellung == "aus"
    assert text.startswith("Closes #%s\n" % NR)
    assert ok is True
    assert len(welt.comments) == 1
    nr, body = welt.comments[0]
    assert nr == NR
    assert body.splitlines()[0].startswith("## Halt-Protokoll ") and "abschluss \u00b7 aus" in body.splitlines()[0]
    assert "Frage: Ticket #%s mit der Landung schlie\u00dfen?" % NR in body
    assert "R\u00fcckholweg: Ticket wieder \u00f6ffnen" in body


def test_beispiel_3_tafel_nicht_lesbar_refs_warnung_keine_zeile(welt, tmp_path, capsys):
    """Gegeben die Tafel ist nicht lesbar, wenn `landen` landet, dann beginnt der PR-Text mit `Refs #<nr>`,
    es erscheint die Warnung „Tafel nicht lesbar, alle an“, und es entsteht keine Protokoll-Zeile."""
    welt.unlesbar.add(TAFEL)
    stellung, text, ok = _landen(tmp_path)
    assert stellung == "an"
    assert text.startswith("Refs #%s\n" % NR)
    assert ok is True
    assert "Tafel nicht lesbar, alle an" in capsys.readouterr().err
    assert welt.comments == [] and welt.labels == []


def test_beispiel_4_semi_refs_protokoll_zustand_offen_marke(welt, tmp_path):
    """Gegeben `abschluss` steht auf „semi“, wenn `landen` landet, dann beginnt der PR-Text mit `Refs #<nr>`;
    nach der Landung bleibt das Ticket offen, trägt eine Protokoll-Zeile mit „Zustand: offen“ und die Marke `halte-offen`."""
    welt.kommentare[TAFEL] = [_zeile("semi")]   # globale Tafel
    stellung, text, ok = _landen(tmp_path)
    assert stellung == "semi"
    assert text.startswith("Refs #%s\n" % NR) and "Closes" not in text
    assert ok is True
    assert len(welt.comments) == 1
    nr, body = welt.comments[0]
    assert nr == NR and "abschluss \u00b7 semi" in body.splitlines()[0]
    assert "Zustand: offen" in body.splitlines()
    assert welt.labels == [(NR, "halte-offen")]


@pytest.mark.parametrize("stellung_soll, kopf", [("aus", "Closes #%s\n" % NR), ("semi", "Refs #%s\n" % NR)])
def test_beispiel_5_schreiben_scheitert_landung_bleibt_warnung(welt, tmp_path, capsys, stellung_soll, kopf):
    """Gegeben `abschluss` steht auf „aus“ oder „semi“ und das Schreiben der Protokoll-Zeile scheitert,
    wenn `landen` landet, dann bleibt die Landung bestehen, und die Ausgabe nennt mit „WARNUNG“ die fehlende Zeile
    und den Befehl `halte_tafel.py protokoll …` zum Nachholen."""
    welt.kommentare[NR] = [_zeile(stellung_soll)]
    welt.schreiben_scheitert = True
    stellung, text, ok = _landen(tmp_path)          # kein Abbruch, keine Ausnahme
    assert stellung == stellung_soll
    assert text.startswith(kopf)
    assert ok is False
    assert welt.comments == []
    ausgabe = capsys.readouterr()
    gesamt = ausgabe.out + ausgabe.err
    assert "WARNUNG" in gesamt
    assert "halte_tafel.py protokoll" in gesamt
