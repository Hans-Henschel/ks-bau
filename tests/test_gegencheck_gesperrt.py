"""#575 in der Pruefer-Wahl: eine bewusst gesperrte CLI wird nie gezogen.

Gefangener Fehler: `waehle_pairing` nahm einen `opencode`-Kandidaten ins Paar,
obwohl dessen Startdatei als `opencode.cmd.gesperrt-575` im PATH liegt; der Lauf
endete mit LAUF-FEHLER (Binary nicht gefunden). Kein Modell-Aufruf: PATH ist
tmp_path, Kandidaten und Karte sind Doubles.
"""
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_smoke  # noqa: E402
import gegencheck as gc  # noqa: E402
import model_registry as mr  # noqa: E402

#: #3839: die Sperr-Erkennung hat EINE Quelle (`model_registry`); `gegencheck`
#: greift per Modulzugriff darauf zu. Conftest stubbt sie suite-weit auf None —
#: die echte Funktion wird deshalb zur Import-Zeit festgehalten.
_ECHTE_GESPERRT_GRUND = getattr(mr, "_gesperrt_grund", None) or adapter_smoke._gesperrt_grund

_GPT = "openai/gpt-6.1-sol"
_TERRA = "openai/gpt-6.1-terra"
_DSF = "opencode-go/deepseek-v4.1-flash"
_KAND = (("opencode", _GPT), ("opencode", _DSF), ("pi", _TERRA), ("pi", _DSF))


def _karte():
    return {k: {"freigabe": frozenset({"pruefung"})} for k in _KAND}


def _path(monkeypatch, tmp_path, dateien):
    # conftest stellt die Sperr-Erkennung hermetisch aus; hier die echte zurueck
    monkeypatch.setattr(mr, "_gesperrt_grund", _ECHTE_GESPERRT_GRUND, raising=False)
    ordner = tmp_path / "bin"
    ordner.mkdir(exist_ok=True)
    for d in dateien:
        (ordner / d).write_text("")
    monkeypatch.setenv("PATH", str(ordner))


def _wahl(tmp_path, meldungen, kandidaten=_KAND, **kw):
    return gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in kandidaten],
        karte_fn=_karte, rotation_pfad=str(tmp_path / "rotation.json"),
        melder=meldungen.append, **kw)


def _alle(paar, reserve):
    return {c for c, _ in paar} | {k["cli"] for k in reserve}


def test_gesperrte_cli_uebersprungen(monkeypatch, tmp_path):
    _path(monkeypatch, tmp_path, ("opencode.cmd.gesperrt-575", "opencode.gesperrt-575"))
    meldungen = []
    paar, _quelle, reserve = _wahl(tmp_path, meldungen)
    assert len(paar) == 2
    assert "opencode" not in _alle(paar, reserve)
    zeilen = [m for m in meldungen if "übersprungen: opencode gesperrt (#575)" in m]
    assert len(zeilen) == 1


def test_ungesperrt_unveraendert(monkeypatch, tmp_path):
    # keine Sperrdatei: ein fehlendes Programm bleibt Sache des Laufs (LAUF-FEHLER)
    _path(monkeypatch, tmp_path, ("opencode.cmd",))
    meldungen = []
    paar, _quelle, reserve = _wahl(tmp_path, meldungen)
    erhalten = set(paar) | {(k["cli"], k["model"]) for k in reserve}
    assert erhalten == set(_KAND)
    assert not any("übersprungen" in m for m in meldungen)


def test_override_gesperrt_laut(monkeypatch, tmp_path):
    _path(monkeypatch, tmp_path, ("opencode.cmd.gesperrt-575",))
    with pytest.raises(ValueError, match=r"opencode gesperrt \(#575\)"):
        _wahl(tmp_path, [], pruefer_override={1: ("opencode", _GPT)})


def test_ersatzkette_ohne_gesperrte(monkeypatch, tmp_path):
    # Die Reserve (Quelle der Ersatzkette) enthaelt nie eine gesperrte CLI.
    _path(monkeypatch, tmp_path, ("opencode.cmd.gesperrt-575",))
    paar, _q, reserve = _wahl(
        tmp_path, [], kandidaten=(("opencode", _GPT), ("pi", _TERRA), ("pi", _DSF)))
    assert "opencode" not in _alle(paar, reserve)
