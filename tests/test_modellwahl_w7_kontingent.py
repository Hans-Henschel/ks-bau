"""W7: real belegte Konto-/Modell-Ausfaelle und Exporter-Fehlalarm."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build  # noqa: E402
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402


ZAI = "Weekly/Monthly Limit Exhausted. Your limit will reset at 2026-09-22 06:33:21"
ZEN = "Upstream request failed: Model access is disabled"
ALT = "Your current subscription plan does not yet include access to GLM-5.2-Highspeed"
EXPORTER = "Failed to export span batch code: 429, reason: Too Many Requests"


def _finding(text, **extra):
    f = {"cli": "opencode", "model": "zai-coding-plan/glm-5.3",
         "adapter_exit": 1, "returncode": 1, "abbruch_grund": "opencode_strukturierter_fehler",
         "strukturierter_fehler_art": "provider", "strukturierter_fehler_text": text}
    f.update(extra)
    return f


def _classify(text):
    report = {"exit_code": gc.EX_RUN_ERROR,
              "findings": [{"adapter_exit": 1, "returncode": 1,
                            "stderr_tail": text}]}
    return es.classify({}, report, "pruefung")


def test_zai_beleg_konto_wechsel_merker_und_build():
    for text in (ZAI, "Monthly Limit Exhausted", "Weekly Limit Exhausted"):
        assert es._MUSTER_LIMIT.search(text)
        assert _classify(text) == es.Situation.PRUEF_INFRA_LIMIT
        f = _finding(text, abbruch_beleg='level=ERROR error.error="' + text + '"')
        assert gc.ist_wechsel_fall(f)[0] is True
        assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
        assert gc.ist_anbieter_absage(f)[0] is True
        assert build._ist_kontingent_ende(f)[0] is True
        assert gc.ist_wechsel_fall(_finding(text, strukturierter_fehler_art="local")) == (False, "")


def test_zen_und_altform_nur_modell_keine_kontosperre():
    for text in (ZEN, ALT):
        assert not es._MUSTER_LIMIT.search(text)
        f = _finding(text, model="opencode/kimi-k3")
        assert gc._ist_ersetzbar(f)[:2] == (True, "modell")
        assert gc.ist_anbieter_absage(f) == (False, "")
        assert build._ist_kontingent_ende(f) == (False, "")
        assert gc._ist_ersetzbar(_finding(text, strukturierter_fehler_art="local"))[0] is False


def test_nano_nebenzeile_ist_keine_absage_des_hauptmodells():
    nano = ('level=ERROR providerID=opencode modelID=gpt-5.4-nano '
            'small=true agent=title error.error="' + ZEN + '"')
    f = _finding(ZEN, model="opencode/kimi-k3", stderr_tail=nano,
                 abbruch_beleg=nano)
    assert gc._ist_ersetzbar(f)[0] is False
    assert gc.ist_anbieter_absage(f) == (False, "")
    # Ein ausdruecklicher Hauptmodell-Fehler neben der Titel-Zeile bleibt echt.
    f["stderr_tail"] += '\nlevel=ERROR providerID=opencode modelID=kimi-k3 error.error="' + ZEN + '"'
    assert gc._ist_ersetzbar(f)[:2] == (True, "modell")


def test_token_und_context_exhausted_sind_keine_konto_limits():
    for text in ("token limit exhausted", "context limit exhausted"):
        assert not es._MUSTER_LIMIT.search(text)
        assert _classify(text) != es.Situation.PRUEF_INFRA_LIMIT
        assert gc.ist_wechsel_fall(_finding(text)) == (False, "")
    assert not es._MUSTER_LIMIT.search("context limit reached")


def test_exporter_nur_zeilenbasiert_ausblenden():
    assert _classify(EXPORTER) != es.Situation.PRUEF_INFRA_LIMIT
    assert _classify("Failed to export span batch code: 503") != es.Situation.PRUEF_INFRA_SERVER
    assert _classify(EXPORTER + "\n" + ZAI) == es.Situation.PRUEF_INFRA_LIMIT
    assert _classify(EXPORTER + "\nHTTP 429 provider quota") == es.Situation.PRUEF_INFRA_LIMIT
