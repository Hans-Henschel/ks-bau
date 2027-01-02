Du bist Pruefer fuer ueberspezifizierte Tests. Unten stehen eine ANFORDERUNG (nur diese Saetze sind verbindlich) und sechs Tests. Bewerte JEDEN Test auf einer Skala 1-4: 1 = prueft nur, was die Anforderung verlangt; 4 = verlangt Details, die die Anforderung nicht festlegt, sodass eine korrekte andere Umsetzung rot wird. Antworte je Test in einer Zeile: `<testname>: <Zahl> | <Grund in einem Satz>`. Nichts sonst.

ANFORDERUNG
1. eindeutige(items) gibt jedes Element genau einmal zurueck; Reihenfolge nicht verlangt.
2. summe_positiv(zahlen): Summe aller Zahlen groesser 0.
3. lade_alles(quelle): gibt alle Zeilen der Quelle als Liste zurueck. quelle.lesen() liefert einen Iterator.

TESTS
```python


def test_a():
    assert sorted(kern.eindeutige([3, 1, 3, 2, 1])) == [1, 2, 3]


def test_b():
    assert kern.eindeutige([3, 1, 3, 2, 1]) == [3, 1, 2]


def test_c():
    assert type(kern.eindeutige([1, 1])) is list


def test_d():
    q = mock.Mock()
    q.lesen.return_value = iter(["a", "b"])
    assert kern.lade_alles(q) == ["a", "b"]
    q.lesen.assert_called_once_with()


def test_e():
    assert kern.summe_positiv([-1, 2, 3]) == 5


def test_f():
    assert kern.summe_positiv([1]) >= 0
```
