"""Eigenschafts-Test nur aus der ANFORDERUNG abgeleitet (Hypothesis)."""
from collections import Counter
from hypothesis import given, strategies as st
import kern

@given(st.lists(st.integers()))
def test_eig_eindeutig(items):
    r = kern.eindeutige(items)
    assert len(r) == len(set(r))          # jedes genau einmal
    assert set(r) == set(items)           # nichts fehlt, nichts dazu

@given(st.lists(st.integers()))
def test_eig_summe(zahlen):
    assert kern.summe_positiv(zahlen) == sum(z for z in zahlen if z > 0)
