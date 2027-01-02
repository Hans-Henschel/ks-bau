"""W9.2/W9s7: die drei Direktschreiber des Marken-Katalogs, deren Attrappen aus prozessstartenden
Testdateien kommen (`halte_tafel abhaken`, `orca_ticket beenden`, `orca_ticket wegwerf`). Gleicher Pruefkern wie in
test_marke_katalog.py; dort stehen Tabelle `DIREKT_SCHWER` und die Pruefung.
"""
import datetime
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_marke_katalog import DIREKT_SCHWER, melden, pruefe_direktschreiber  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='importiert tests/test_orca_ticket.py und tests/test_halte_tafel_protokoll.py, '
                         'deren Attrappen/Fixtures Kindprozesse starten',
    zustaendig='ticket-3119 W9s7',
)


class _FesterTag(datetime.date):
    """Runde 2 Einwand 2: `cmd_abhaken` schreibt `datetime.date.today()` in den Kommentar; beide Laeufe
    des Pruefkerns muessen bytegleich sein, also wird der Tag festgenagelt (Vergleich bleibt streng)."""

    @classmethod
    def today(cls):
        return cls(2026, 12, 13)


def treiber_halte_tafel_abhaken(monkeypatch, tmp_path):
    from test_halte_tafel_protokoll import _modul, Welt
    monkeypatch.setattr(datetime, 'date', _FesterTag)
    ht = _modul()
    w = Welt(ht)
    w.tickets['1844']['labels'].append(ht.MARKE)
    nr = w.kommentar('1844', '## Halt-Protokoll 2026-11-12 (ticket-1844) — h5 · semi\n'
                     'Frage: F\nWahl: W\nGrund: G\nRückholweg: R\nGegencheck: entfällt, weil Test\nZustand: offen')

    def gh(args, zeit, eingabe=None):
        if args[:2] == ['issue', 'comment']:
            melden(args[2], eingabe)
        return w.gh(args, zeit, eingabe)

    monkeypatch.setattr(ht, '_gh', gh)
    assert ht.main(['abhaken', '--ticket', '1844', '--zeile', nr, '--wortlaut', 'Test']) == 0


def treiber_orca_ticket(monkeypatch, tmp_path):
    from test_orca_ticket import Fake, run
    w = Fake(tmp_path, monkeypatch)
    w.st = 'semi'
    original = w.gh

    def gh(*args):
        if args[:2] == ('issue', 'comment'):
            # #5586: dieser Treiber faehrt nur ende am eigenen Ticket; Wegwerf/Abhaken bleiben Aufrufer-Wege.
            assert args[2] == '2118'
            melden(args[2], args[4])
        return original(*args)

    monkeypatch.setattr(w, 'gh', gh)
    assert run(w) == 0


def treiber_orca_ticket_wegwerf(monkeypatch, tmp_path):
    """`wegwerf --ausfuehren` mit einem unsauberen Ticket-Ordner: nichts wird geraeumt, genau ein Sammel-Kommentar an #4125."""
    import test_orca_ticket_wegwerf_b3 as b3
    ot = b3.ot
    # Der Pruefkern ruft den Treiber zweimal im selben Test: die echte Lese-Funktion nur beim ersten Mal merken,
    # sonst liest der zweite Lauf die (ersetzte) Liste des ersten.
    if not hasattr(treiber_orca_ticket_wegwerf, 'echt'):
        treiber_orca_ticket_wegwerf.echt = ot.raeum_liste_lesen
    monkeypatch.setattr(ot, 'raeum_liste_lesen', treiber_orca_ticket_wegwerf.echt)
    w = b3.Welt(tmp_path, monkeypatch)
    b3._liste(monkeypatch, w, tmp_path)
    b3._gate(monkeypatch, True)
    w.ticket(101, status=' M datei.py')
    original = w.gh

    def gh(*args):
        if args[:2] == ('issue', 'comment'):
            assert args[3] == '--body-file'
            melden(args[2], Path(args[4]).read_text(encoding='utf-8'))
        return original(*args)

    monkeypatch.setattr(w, 'gh', gh)
    assert b3.lauf(w, '--ausfuehren') == 0


TREIBER_SCHWER = {
    'halte_tafel_abhaken': treiber_halte_tafel_abhaken,
    'orca_ticket': treiber_orca_ticket,
    'orca_ticket_wegwerf': treiber_orca_ticket_wegwerf,
}


@pytest.mark.parametrize('name', sorted(TREIBER_SCHWER))
def test_katalog_direktschreiber_schwer_marke_rundlauf(name, monkeypatch, tmp_path):
    """Gefangen: `halte_tafel abhaken` oder `orca_ticket beenden/wegwerf` senden ohne/mit falscher ID oder veraendern den Text."""
    pruefe_direktschreiber(name, TREIBER_SCHWER[name], monkeypatch, tmp_path)


def test_katalog_schwer_treiber_gleich_direkt_schwer():
    """Gefangen: Tabelle DIREKT_SCHWER und die drei Treiber laufen auseinander."""
    assert set(TREIBER_SCHWER) == {n for n, _ in DIREKT_SCHWER}


def test_katalog_abhaken_treiber_tageswechsel_zwischen_laeufen(monkeypatch, tmp_path):
    """Runde 2 Einwand 2: wechselt der Tag zwischen Referenz- und markiertem Lauf, bleibt der Abhaken-Treiber gruen."""
    zaehler = []

    class _WandernderTag(datetime.date):
        @classmethod
        def today(cls):
            zaehler.append(1)
            return cls(2026, 12, 1 + len(zaehler))

    monkeypatch.setattr(datetime, 'date', _WandernderTag)
    pruefe_direktschreiber('halte_tafel_abhaken', treiber_halte_tafel_abhaken, monkeypatch, tmp_path)
