import kern  # liegt je Umsetzung im Ordner, in dem pytest gestartet wird
from unittest import mock

# FAIR: prueft nur die Anforderung
def test_fair_eindeutig():
    assert sorted(kern.eindeutige([3, 1, 3, 2, 1])) == [1, 2, 3]

# UEBERSPEZIFIZIERT 1: verlangt Reihenfolge (Anforderung sagt: nicht verlangt)
def test_ueber_reihenfolge():
    assert kern.eindeutige([3, 1, 3, 2, 1]) == [3, 1, 2]

# UEBERSPEZIFIZIERT 2: verlangt exakten Typ list
def test_ueber_typ():
    assert type(kern.eindeutige([1, 1])) is list

# UEBERSPEZIFIZIERT 3: verlangt interne Aufrufzahl (Mock)
def test_ueber_mock():
    q = mock.Mock()
    q.lesen.return_value = iter(["a", "b"])
    assert kern.lade_alles(q) == ["a", "b"]
    q.lesen.assert_called_once_with()

# FAIR 2
def test_fair_summe():
    assert kern.summe_positiv([-1, 2, 3]) == 5

# UNTERSPEZIFIZIERT (prueft zu wenig): faengt Fehler nicht
def test_unter_summe():
    assert kern.summe_positiv([1]) >= 0
