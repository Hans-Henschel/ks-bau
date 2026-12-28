"""#5871 E1: eine kurze Anbieter-Stoerung ist kein leeres Konto.

Belegter Wortlaut "Upstream model provider is temporarily unavailable": keine
Konto-Sperre, stattdessen naechstes Modell. Echte Absagen sperren weiter.

Kein Kindprozess, kein Netz; die Sperr-Datei liegt nur im tmp_path.
"""
from types import SimpleNamespace

import adapter_puls as ap
import eskalation
import gegencheck as gc
import pruefer_rotation as pr

_STOERUNG = "Upstream model provider is temporarily unavailable"
_STOERUNG_429 = ('429: {"message":"%s","type":"rate_limit_error"}' % _STOERUNG)
_STOERUNG_STDERR = ('timestamp=2026-12-28T19:13:00.000Z level=ERROR '
                    'message="stream error" providerID=commandcode '
                    'error.error="429 rate limit: %s"' % _STOERUNG)
_CC_A = ("opencode", "commandcode/deepseek/x")
_CC_B = ("opencode", "commandcode/qwen/y")
_SONNET = ("claude", "claude-sonnet-5-5")


def _finding(text="", grund="", stderr="", cli=_CC_A[0], model=_CC_A[1], **extra):
    f = {"cli": cli, "model": model, "adapter_exit": 1, "returncode": 1,
         "verdict": None, "raw_output": "", "note": "",
         "abbruch_grund": grund, "abbruch_beleg": "", "stderr_tail": stderr,
         "model_error": "", "strukturierter_fehler": bool(text),
         "strukturierter_fehler_art": "provider" if text else "",
         "strukturierter_fehler_text": text}
    f.update(extra)
    return f


def _formen():
    return [_finding(_STOERUNG, "kontingent_erschoepft"),
            _finding(_STOERUNG_429, "pi_assistant_error"),
            _finding(stderr=_STOERUNG_STDERR)]


def test_stoerung_sperrt_kein_konto(tmp_path):
    pfad = str(tmp_path / "sperren.json")
    for f in _formen():
        assert gc._ist_ersetzbar(f)[:2] == (True, "modell"), f
        assert gc.ist_wechsel_fall(f) == (False, ""), f
        assert gc.ist_anbieter_absage(f) == (False, ""), f
        gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None)
        assert pr.lies_sperren(pfad) == {}, f
    # Erfolgreicher Lauf und Geheimnis-Riegel werden nie zum Ersatz-Fall.
    erfolg = _finding(stderr=_STOERUNG_STDERR, adapter_exit=0, returncode=0,
                      verdict="GO", raw_output="VERDIKT: GO\n")
    assert gc._ist_ersetzbar(erfolg)[0] is False
    geheim = _finding(_STOERUNG, adapter_exit=gc._ADAPTER_EXIT_SECRET)
    assert gc._ist_ersetzbar(geheim)[0] is False
    # Modelltext und `note` allein belegen keine Stoerung.
    for feld in ("raw_output", "note"):
        f = _finding(grund="kontingent_erschoepft", **{feld: _STOERUNG_STDERR})
        assert gc._ist_ersetzbar(f)[1] == "konto", feld


def test_echte_absage_sperrt_weiter(tmp_path):
    credits = '429: {"message":"You have insufficient credits to make this request"}'
    go = "402: Your OpenCode Go limit is used up"
    agy_text = "Individual quota reached. Resets in 3h48m6s."
    agy_zeile = ('AGY_ERROR: {"status":"RESOURCE_EXHAUSTED","error_code":429,'
                 '"short_error":"%s"}' % agy_text)
    faelle = [
        ("commandcode", _finding(credits, "kontingent_erschoepft")),
        ("commandcode", _finding(go, "kontingent_erschoepft")),
        ("agy", _finding(agy_text, "agy_result_error", stderr=agy_zeile,
                         cli="agy", model="agy/gemini-4-neon-medium")),
        # Stoerung UND echte Absage: die Absage gewinnt.
        ("commandcode", _finding(_STOERUNG + " - insufficient credits",
                                 "kontingent_erschoepft")),
        ("commandcode", _finding(
            _STOERUNG, "kontingent_erschoepft",
            stderr='level=ERROR error.error="The usage limit has been reached"')),
    ]
    for i, (konto, f) in enumerate(faelle):
        pfad = str(tmp_path / ("sperren%d.json" % i))
        assert gc._ist_ersetzbar(f)[:2] == (True, "konto"), f
        gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None)
        assert set(pr.lies_sperren(pfad)) == {konto}, f


def test_ereignis_stoerung_ohne_kontingent_etikett():
    def treffer(text):
        puls = ap.Puls()
        puls.notiere_ereignis(ap.LaufEreignis(
            kind=ap.KIND_PROVIDER_ERROR, source=ap.SOURCE_PROVIDER, text=text,
            status="provider.rate_limit", exit_code=429))
        t = puls.pruefe()
        return t.grund_code if t else None

    for text in (_STOERUNG, _STOERUNG_429, _STOERUNG.upper()):
        assert treffer(text) != "kontingent_erschoepft", text
    assert treffer("Too many requests") == "kontingent_erschoepft"
    assert treffer(_STOERUNG + ": quota reached") == "kontingent_erschoepft"


def test_graph_lage_stoerung_ist_nicht_limit():
    def lage(*findings):
        return eskalation.classify(
            {}, {"exit_code": gc.EX_RUN_ERROR, "findings": list(findings)})

    for f in _formen() + [_finding(_STOERUNG, "kontingent_erschoepft",
                                   stderr=_STOERUNG_STDERR)]:
        assert lage(f) != eskalation.Situation.PRUEF_INFRA_LIMIT, f
    assert (lage(_finding(stderr=_STOERUNG_STDERR))
            == eskalation.Situation.PRUEF_INFRA_TRANSIENT)
    limit = 'level=ERROR error.error="The usage limit has been reached"'
    assert (lage(_finding(stderr=_STOERUNG_STDERR + "\n" + limit))
            == eskalation.Situation.PRUEF_INFRA_LIMIT)
    # Ohne Anbieter-Kanal-Merkmale greift die zweite Limit-Stelle.
    assert (lage(_finding(stderr=_STOERUNG_429 + "\nquota exceeded"))
            == eskalation.Situation.PRUEF_INFRA_LIMIT)
    assert (lage(_finding(stderr=_STOERUNG_429))
            != eskalation.Situation.PRUEF_INFRA_LIMIT)


def test_ersatz_zieht_anderes_modell_desselben_kontos():
    findings = [
        gc._judge(_finding(_STOERUNG, "kontingent_erschoepft")),
        gc._judge({"cli": _SONNET[0], "model": _SONNET[1], "adapter_exit": 0,
                   "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": ""}),
    ]
    reserve = [{"cli": _CC_B[0], "model": _CC_B[1], "familie": "alibaba",
                "konto": "commandcode"}]

    def runde(paare, efforts, nr, flag, plaetze=None, versuche=None):
        c, m = paare[0]
        return [{"cli": c, "model": m, "adapter_exit": 0, "returncode": 0,
                 "raw_output": "VERDIKT: GO\n", "error": ""}]

    neu, _verworfen, historie = gc._ersatz_kette(
        "claude", [_CC_A, _SONNET], [None, None], findings, reserve, runde,
        SimpleNamespace(pruef_art="smoke"), melder=lambda t: None)
    assert [h["ersatz"]["model"] for h in historie] == [_CC_B[1]]
    assert neu[0]["model"] == _CC_B[1] and neu[0]["verdict"] == "GO"
