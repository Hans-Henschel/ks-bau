"""Wegwerf-Pruefobjekt der Schlussprobe #5181 (E19b); darf entfernt werden."""


def quersumme(n: int) -> int:
    """Summe der Dezimalziffern von n (n >= 0, kein bool)."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n muss ein int sein (kein bool)")
    if n < 0:
        raise ValueError("n darf nicht negativ sein")
    return sum(int(z) for z in str(n))
