"""W6-Audit: Rohtext-Gleichheit und keine erfundene Hans-Abnahme.

Echte Git-Historie wie in den W6-Beispielen; nur Wegwerf-Repos.
V2: eigener Aufbau je Test, weil die beiden Ticket-Endstaende verschieden sind.
"""

import importlib
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from scripts.start_hilfe import flags_verborgen


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="historischer Landen-Pfad braucht echte Git-Staende",
    zustaendig="Ticket #3192 W6 Audit-Nachbesserung",
)


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent))
    w6 = importlib.import_module("test_zeilenzeiger_w6_beispiele")

    def git_run(*args, **kwargs):
        # H6: 120 s grosszuegiger Test-Haengeschutz, kein Produkt-Laufzeitlimit;
        # ein haengender Fixture-Git-Aufruf wird als TimeoutExpired rot.
        creationflags = kwargs.pop("creationflags", 0)
        return subprocess.run(*args, **kwargs, stdin=subprocess.DEVNULL, timeout=120,
                              creationflags=flags_verborgen(creationflags))

    monkeypatch.setattr(w6, "subprocess", SimpleNamespace(run=git_run))
    return w6, w6.Welt(tmp_path, monkeypatch)


def test_html_kommentar_in_abnahme_bleibt_netto_aenderung(umgebung, capsys):
    w6, welt = umgebung
    stand = w6.standard(welt)
    welt.tcommit("Nur Kommentar in Abnahme", w6.P(stand.text.replace(
        "**Abnahme:** Hans", "**Abnahme:** <!-- Audit-Kommentar -->Hans")))

    rc, ausgabe = welt.vergleich(capsys)

    assert rc == 2, ausgabe
    assert w6.HIST not in ausgabe, ausgabe
    assert "gegenueber Basis veraendert" in ausgabe, ausgabe


def test_historische_sitzungs_abnahme_wird_nicht_hans_zugeschrieben(umgebung, capsys):
    w6, welt = umgebung
    stand = w6.standard(welt, abnahme=("sitzung", "2026-11-10", "semi", 12, True))
    w6.ticket_beruehrt_nur_plan(welt, stand)

    rc, ausgabe = welt.vergleich(capsys)

    assert rc == 0, ausgabe
    assert w6.HIST + " 2026-11-10" in ausgabe, ausgabe
    assert "Hans" not in ausgabe, ausgabe
