"""#5871 E1: eine kurze Anbieter-Stoerung ist kein leeres Konto.

Belegter Wortlaut "Upstream model provider is temporarily unavailable": keine
Konto-Sperre, stattdessen naechstes Modell. Echte Absagen sperren weiter.

Kein Netz, keine echte CLI; die Sperr-Datei liegt nur im tmp_path.
Abweichung V1: der Praxis-Test startet kleine python-Kindprozesse, weil
`praxis_lauf` Bericht und Exit nur von einem Schritt-Prozess liest.
"""
import json
import os
import sys
from pathlib import WindowsPath
from types import SimpleNamespace

import pytest

import adapter_puls as ap
import cli_adapter as ca
import eskalation
import gegencheck as gc
import pruefer_rotation as pr

import test_kontingent_agy_3839 as k

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Praxis-Schritt liest Exit und Bericht nur aus einem echten "
                         "Kindprozess; der Bau-Weiterzug faehrt die Schleife von "
                         "test_build_bauschleife.",
    zustaendig="#5871")

welt = k.welt     # Fixture der Nachbar-Datei

_STOERUNG ="Upstream model provider is temporarily unavailable"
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


# --- Audit-Nachbesserung: Mischbefunde, Endfehler, Folge-Leser ------------------- #

_MEHRZEILIG = ("statusCode: 429\ntype: rate_limit_error\nmessage: " + _STOERUNG)
_ABSAGEN = ("insufficient quota", "quota exceeded",
            "Weekly/Monthly Limit Exhausted", "usage limit")


def test_absage_neben_stoerung_gewinnt(tmp_path):
    for i, absage in enumerate(_ABSAGEN):
        faelle = [
            _finding(_STOERUNG + " - " + absage, "kontingent_erschoepft"),
            _finding(_STOERUNG, "kontingent_erschoepft",
                     stderr='level=ERROR error.error="%s"' % absage),
        ]
        for j, f in enumerate(faelle):
            pfad = str(tmp_path / ("sperren%d_%d.json" % (i, j)))
            assert gc._ist_ersetzbar(f)[:2] == (True, "konto"), f
            gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None)
            assert set(pr.lies_sperren(pfad)) == {"commandcode"}, f


def test_getypter_endfehler_schlaegt_alte_stderr_zeile():
    alt = _finding("Too many requests", "kontingent_erschoepft",
                   stderr=_STOERUNG_STDERR)
    assert gc._ist_ersetzbar(alt)[:2] == (True, "konto")
    lokal = _finding(stderr=_STOERUNG_STDERR, strukturierter_fehler_art="local",
                     strukturierter_fehler_text="tool crashed")
    notbremse = _finding(grund="notbremse", stderr=_STOERUNG_STDERR)
    klein = _finding(stderr=_STOERUNG_STDERR + " small=true")
    for f in (lokal, notbremse, klein):
        assert gc.ist_anbieter_stoerung(f) == (False, ""), f
        assert gc._ist_ersetzbar(f)[0] is False, f


def test_graph_lage_mehrzeilige_stoerung():
    def lage(stderr):
        return eskalation.classify({}, {"exit_code": gc.EX_RUN_ERROR,
                                        "findings": [_finding(stderr=stderr)]})

    assert lage(_MEHRZEILIG) != eskalation.Situation.PRUEF_INFRA_LIMIT
    assert (lage(_MEHRZEILIG + "\ninsufficient quota")
            == eskalation.Situation.PRUEF_INFRA_LIMIT)


def test_bau_zieht_bei_stoerung_naechstes_modell(tmp_path, monkeypatch):
    import test_build_bauschleife as s
    stoerung = {"adapter_exit": 1, "returncode": None, "error": "",
                "abbruch_grund": "opencode_strukturierter_fehler",
                "raw_output": "", "strukturierter_fehler_art": "provider",
                "strukturierter_fehler_text": _STOERUNG_429}
    pool, karte = s._pool(s._k("opencode", "konto-a/m1", "konto-a"),
                          s._k("opencode", "konto-a/m2", "konto-a"))
    sperren, arten, echt = [], [], s.build._cmd_build_inner
    monkeypatch.setattr(s.build, "_cmd_build_inner", lambda args, *a, **kw: (
        arten.append(getattr(args, "bau_wechsel", None)) or echt(args, *a, **kw)))
    for i, ergebnisse in enumerate(([stoerung, s._ERFOLG_RES], [stoerung])):
        ordner = tmp_path / str(i)
        ordner.mkdir()
        code, laeufe, stderr, *_rest = s._lauf(
            monkeypatch, ordner, pool, karte, ergebnisse,
            sperre_scheitert=True, sperre_versuche=sperren)
        assert len(laeufe) == 2 and len(set(laeufe)) == 2, stderr
        assert code == (0 if i == 0 else s.build.EX_RUN_ERROR), stderr
        assert sperren == [], sperren
        assert "Anbieter-Stoerung" in stderr and "leer:" not in stderr, stderr
    assert arten == [None, "modell"] * 2     # Mitschrift: kein Konto-Wechsel
    fest = tmp_path / "fest"
    fest.mkdir()
    code, laeufe, stderr, *_rest = s._lauf(
        monkeypatch, fest, pool, karte, [stoerung], modellwahl=None,
        model="konto-a/m1", sperre_scheitert=True, sperre_versuche=sperren)
    assert code == s.build.EX_KONTINGENT and len(laeufe) == 1, stderr
    assert "Anbieter-Stoerung" in stderr and "Konto ist leer" not in stderr
    assert sperren == []


def test_stoerung_ist_nicht_pruefbar_statt_rot(monkeypatch, welt, capsys):
    from scripts import praxis_lauf as pl

    def bericht_fuer(zweiter_text):
        def adapter(cli, model):
            if cli == "claude" and zweiter_text is not None:
                return {"cli": cli, "model": model, "adapter_exit": 0,
                        "returncode": 0, "raw_output": zweiter_text, "error": ""}
            return _finding(_STOERUNG_429, "pi_assistant_error",
                            cli=cli, model=model)
        capsys.readouterr()     # Ausgabe frueherer Praxis-Laeufe verwerfen
        return k._cmd_check(monkeypatch, welt, capsys, [k._AGY, k._SONNET],
                            adapter=adapter)[1]

    def praxis(bericht):
        code = ("import sys\nsys.stdout.write(%r)\nraise SystemExit(1)\n"
                % (json.dumps(bericht, indent=2) + "\n"))
        akten = []
        ergebnis = pl.praxis_lauf(
            5871, [pl.Schritt("gegencheck", [sys.executable, "-c", code])],
            commit="a" * 40, art="code", heute="2026-12-28",
            kommentar_fn=lambda *a: None, befund_fn=lambda *a: akten.append(a))
        return ergebnis, akten

    bericht = bericht_fuer("VERDIKT: GO\n")
    assert bericht["nicht_pruefbar"] == "anbieter_stoerung", bericht
    # #5871 E2: ein echtes Ja plus belegte Stoerung ist jetzt gruen (vorher
    # "nicht pruefbar"); der gegencheck-Bericht selbst ist unveraendert.
    ergebnis, akten = praxis(bericht)
    assert ergebnis.gruen and not ergebnis.nicht_pruefbar and akten == []
    assert "gruen · Anbieter gestoert: " in ergebnis.protokoll
    rot = bericht_fuer("VERDIKT: NO-GO\n")
    assert "nicht_pruefbar" not in rot, rot
    ergebnis, akten = praxis(rot)
    assert not ergebnis.nicht_pruefbar and len(akten) == 1
    stoerung = _finding(_STOERUNG_429, "pi_assistant_error")
    assert gc._nicht_pruefbar_nach_lauf([stoerung, k._finding()]) is not None


def test_bench_wertet_stoerung_nicht_gegen_das_modell(monkeypatch):
    import langstack_probe
    from bench.gobias import gobias_messung as gm
    from bench.review import review_bench2 as rb

    meta = _finding(_STOERUNG_429, "opencode_strukturierter_fehler")
    assert gm.pr2_betriebs_grund(meta) == "anbieter_stoerung"
    monkeypatch.setattr(gm, "startangabe", lambda m, e: (m, e))
    monkeypatch.setattr(rb, "pruefe_modell", lambda m: tuple(m.split(":", 1)))
    monkeypatch.setattr(rb, "pruefe_effort", lambda c, e: None)
    monkeypatch.setattr(gm, "pr2_richte_arbeitsordner_ein", lambda *a, **kw: None)
    monkeypatch.setattr(gm, "pr2_sitzung_lesen", lambda *a: ({}, None))
    monkeypatch.setattr(langstack_probe, "rufe_modell",
                        lambda *a, **kw: ("", {"meta": meta}))
    ergebnis = rb.messe("opencode:commandcode/x", wiederholungen=1)
    assert ergebnis["konto_ausfaelle"] == 1 and ergebnis["ausfaelle"] == 0
    assert ergebnis["recall"] == []


def test_bench_konto_ausfall_zaehlt_stoerung(tmp_path, monkeypatch):
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    # Der Import braucht einen Papier-Ordner; der Test haengt nicht am echten.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    import test_gobias_messung as g
    gm = g.gm     # die Nachbar-Datei laedt das Skript unter eigenem Modulnamen

    lauf_fehler = {"adapter_exit": 1, "returncode": None,
                   "abbruch_grund": "opencode_strukturierter_fehler"}
    stoerung = dict(lauf_fehler, strukturierter_fehler_art="provider",
                    strukturierter_fehler_text=_STOERUNG_429)
    gewoehnlich = dict(lauf_fehler, strukturierter_fehler_art="local",
                       strukturierter_fehler_text="tool crashed")
    faelle = (("r1-f01", stoerung, True), ("r1-f13", gewoehnlich, False))
    fall = {"id": "f1", "prompt": "p", "art": "plan", "gruppe": 1, "typ": "t",
            "pid": "p1", "soll": "GO", "regel": "r", "cli": "opencode",
            "model": "x/m"}

    for fid, meta, soll in faelle:
        ziel = tmp_path / (fid + ".jsonl")
        gm.Laeufer("opencode", "x/m", ziel, "s", 1,
                   lambda *a, **kw: ("", {"meta": meta}),
                   tmp_path / "f.jsonl", tmp_path / "a.jsonl").ein_fall(fall)
        assert gm.lese_jsonl(ziel)[0]["konto_ausfall"] is soll, meta

    if os.name != "nt":
        pytest.skip("Gobias-Pruefreihe: Laufwerks-Sperre, L9")
    monkeypatch.setattr(gm, "pr2_harness_version", lambda cli: ["test"])
    # Repo-Laufwerk != Temp-Laufwerk, wie `_pr2_fremd_repo` der Nachbar-Datei.
    lw = next(b for b in "ZYXWV" if b != tmp_path.resolve().drive[:1].upper())
    monkeypatch.setattr(gm, "_REPO", WindowsPath("%s:/fake_repo" % lw))
    pruefgut, rolle = g._pr2_pruefgut(tmp_path)
    fehler = {fid: meta for fid, meta, _soll in faelle}
    rufe = g._pr2_rufe(lambda p, o: ("", fehler[g._fall_id(p)])
                       if g._fall_id(p) in fehler else ("VERDIKT: GO", {}))
    _ende, ziel = g._pr2_lauf(tmp_path, pruefgut, rolle, rufe)
    saetze = [s for s in gm.lese_jsonl(ziel) if s["satz"] == "aufruf"]
    for fid, _meta, soll in faelle:
        werte = [s["konto_ausfall"] for s in saetze if s["fall"] == fid]
        assert werte and all(w is soll for w in werte), (fid, werte)


def test_wertung_zaehlt_stoerung_nicht_als_modell_ausfall(monkeypatch):
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    sb = gc.spuren_backend
    stoerungen = _formen()
    fehler = _finding("tool crashed", strukturierter_fehler_art="local")
    runs = []
    for platz, f in enumerate(stoerungen + [fehler]):
        f[sb.MERKMAL_PRUEF_PLATZ] = platz
        f[sb.MERKMAL_PRUEF_VERSUCH] = 0
        meta = dict([(sb.MERKMAL_PRUEFUNG, "p"), (sb.MERKMAL_PRUEF_PLATZ, platz),
                     (sb.MERKMAL_PRUEF_VERSUCH, 0)])
        runs.append(dict(extra=dict(metadata=meta)))
    angehaengt = []
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lambda *a, **kw: runs)
    monkeypatch.setattr(sb, "urteil_anhaengen",
                        lambda run, *a, **kw: angehaengt.append(run))

    assert gc.ausfall_statistik(stoerungen) == dict(
        limit_ausfaelle=3, s5_zaehler=0, s5_nenner=0, ausfallanteil=None)
    gc._urteil_anhaengen_mit(stoerungen[:2], stoerungen[2:], "p")
    assert angehaengt == []

    assert gc.ausfall_statistik(stoerungen + [fehler]) == dict(
        limit_ausfaelle=3, s5_zaehler=1, s5_nenner=1, ausfallanteil=1.0)
    gc._urteil_anhaengen_mit(stoerungen + [fehler], [], "p")
    assert angehaengt == runs[-1:]


# --- Audit Runde 2: eine Stelle entscheidet -------------------------------------- #

_429_ZEILE = 'level=ERROR error.error="429 Too many requests" statusCode=429'


def _lage(finding):
    return eskalation.classify(
        {}, {"exit_code": gc.EX_RUN_ERROR, "findings": [finding]})


def test_status_402_neben_stoerung_sperrt(tmp_path):
    """Ticket #5871, issuecomment-8157351500: "Status 402"."""
    formen = ("402: " + _STOERUNG, _STOERUNG + " statusCode=402",
              '{"status":402,"message":"%s"}' % _STOERUNG)
    for i, text in enumerate(formen):
        f = _finding(text, "kontingent_erschoepft")
        assert gc._ist_ersetzbar(f)[:2] == (True, "konto"), text
        pfad = str(tmp_path / ("sperren%d.json" % i))
        gc._merke_kontingent_sperren([f], pfad=pfad, melder=lambda t: None)
        assert set(pr.lies_sperren(pfad)) == {"commandcode"}, text
    # Eine 402 in Zeitstempel oder Kennung ist kein Status.
    for zusatz in ("timestamp=2026-12-28T19:13:00.402Z ", "id=req-402 ",
                   "402ms spaeter: "):
        f = _finding(stderr=zusatz + _STOERUNG_STDERR)
        assert gc.ist_anbieter_stoerung(f)[0], zusatz


def test_eigene_limit_zeile_neben_stoerung_zaehlt():
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    f = _finding(stderr=_STOERUNG_STDERR + "\n" + _429_ZEILE)
    assert gc.ist_anbieter_stoerung(f) == (False, "")
    assert gc._ist_ersetzbar(f)[1] != "modell"
    assert _lage(f) == eskalation.Situation.PRUEF_INFRA_LIMIT
    f = _finding(grund="kontingent_erschoepft",
                 stderr=_STOERUNG_STDERR + "\n" + _429_ZEILE)
    assert gc._ist_ersetzbar(f)[:2] == (True, "konto")
    assert _lage(f) == eskalation.Situation.PRUEF_INFRA_LIMIT
    assert gc.ist_anbieter_stoerung(_finding(stderr=_MEHRZEILIG))[0]


def test_graph_und_gegencheck_urteilen_gleich():
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    faelle = (
        (_finding(_STOERUNG, stderr=_429_ZEILE), True),
        (_finding("Rate limit exceeded", "opencode_strukturierter_fehler",
                  stderr=_STOERUNG_STDERR + "\n" + _429_ZEILE), False),
        (_finding(stderr=_STOERUNG_STDERR), True),
        (_finding("insufficient quota", "kontingent_erschoepft"), False),
    )
    for f, stoerung in faelle:
        assert gc.ist_anbieter_stoerung(f)[0] is stoerung, f
        assert ((_lage(f) != eskalation.Situation.PRUEF_INFRA_LIMIT)
                is stoerung), f


def test_erholter_lauf_mit_anderem_ende_ist_keine_stoerung(
        tmp_path, monkeypatch):
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    for grund in ("still", "kreist", "pi_antwort_zu_lang", "notbremse",
                  "opencode_unbekanntes_ereignis",
                  "claude_unbekanntes_ereignis"):
        f = _finding(grund=grund, stderr=_STOERUNG_STDERR)
        assert gc.ist_anbieter_stoerung(f) == (False, ""), grund
    # Der Import braucht einen Papier-Ordner; der Test haengt nicht am echten.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    import test_build_bauschleife as s
    still = {"adapter_exit": 1, "returncode": None, "error": "",
             "abbruch_grund": "still", "raw_output": "",
             "stderr_tail": _STOERUNG_STDERR}
    pool, karte = s._pool(s._k("opencode", "konto-a/m1", "konto-a"))
    code, laeufe, stderr, stdout, *_rest = s._lauf(
        monkeypatch, tmp_path, pool, karte, [still], modellwahl=None,
        model="konto-a/m1")
    assert code == s.build.EX_RUN_ERROR and len(laeufe) == 1, stderr
    assert "Anbieter-Stoerung" not in stderr, stderr
    assert '"abbruch_grund": "still"' in stdout, stdout


# --- Audit Runde 3: im Zweifel keine Stoerung ------------------------------------ #

def test_im_zweifel_keine_stoerung():
    """Ticket #5871, issuecomment-8157351500: "„insufficient credits“, Status 402
    und „quota reached“ sperren weiter"."""
    mehrzeilig = ("level=ERROR error.error=provider refusal:\n"
                  "statusCode: 402\nmessage: quota reached")
    danach_trace = (_STOERUNG_STDERR + "\nTraceback (most recent call last):\n"
                    '  File "x.py", line 1, in <module>\nRuntimeError: boom')
    faelle = {
        "getypt+mehrzeilig": _finding(_STOERUNG, stderr=mehrzeilig),
        "getypt+kanal402": _finding(
            _STOERUNG, stderr='level=ERROR error.error="402 Payment Required"'),
        "kanal402+wortlaut": _finding(
            stderr='level=ERROR error.error="402: %s"' % _STOERUNG),
        "kanal402 ohne anfuehrung": _finding(
            stderr="level=ERROR error.error=402: " + _STOERUNG),
        "danach traceback": _finding(stderr=danach_trace),
        "danach error-zeile": _finding(
            stderr=_STOERUNG_STDERR + '\nlevel=ERROR message="tool failed"'),
    }
    falsch = [name for name, f in faelle.items()
              if gc.ist_anbieter_stoerung(f) != (False, "")]
    assert falsch == []


def test_ereignis_provider_quota_behaelt_etikett():
    """Ticket #5871, issuecomment-8157351500: "sperren weiter"."""
    def befund(status, exit_code):
        puls = ap.Puls()
        puls.notiere_ereignis(ap.LaufEreignis(
            kind=ap.KIND_PROVIDER_ERROR, source=ap.SOURCE_PROVIDER,
            text=_STOERUNG, status=status, exit_code=exit_code))
        t = puls.pruefe()
        return _finding(_STOERUNG, t.grund_code if t else "",
                        abbruch_beleg=t.belegzeile if t else "")

    for fall in (("provider.quota", None), ("provider.quota", 429),
                 ("provider.rate_limit", 402)):
        f = befund(*fall)
        assert f["abbruch_grund"] == "kontingent_erschoepft", fall
        # Das Etikett muss auch bei der Sperr-Entscheidung ankommen.
        assert gc._ist_ersetzbar(f)[:2] == (True, "konto"), fall
        assert gc.ist_anbieter_absage(f)[0], fall
    for fall in (("provider.rate_limit", None), ("provider.rate_limit", 429),
                 ("provider.unknown", 429)):
        f = befund(*fall)
        assert f["abbruch_grund"] == "", fall
        assert gc.ist_anbieter_stoerung(f)[0], fall


def test_bau_stoerung_mit_geaenderten_dateien_zaehlt_nicht_als_ausfall(
        tmp_path, monkeypatch):
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    # Der Import braucht einen Papier-Ordner; der Test haengt nicht am echten.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    import test_build_bauschleife as s
    stoerung = {"adapter_exit": 1, "returncode": None, "error": "",
                "abbruch_grund": "opencode_strukturierter_fehler",
                "raw_output": "", "strukturierter_fehler_art": "provider",
                "strukturierter_fehler_text": _STOERUNG_429,
                "schreibe": ["halb.txt"]}
    pool, karte = s._pool(s._k("opencode", "konto-a/m1", "konto-a"))
    ziel = tmp_path / "ziel"
    ziel.mkdir()
    s._git(ziel, "init", "-q")
    code, _laeufe, stderr, _stdout, _berichte, ausfall = s._lauf(
        monkeypatch, tmp_path, pool, karte, [stoerung], modellwahl=None,
        model="konto-a/m1", out_dir=ziel)
    assert code == s.build.EX_KONTINGENT, stderr
    assert "git-Stand unter --out-dir" in stderr, stderr
    assert ausfall == [], ausfall


# --- Audit Runde 4: geliefertes Urteil, anderes Ende, 402 ------------------------ #

_SOL = ("pi", "openai/gpt-6.1-sol")


def test_geliefertes_urteil_wird_nie_ersetzt():
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    formen = (dict(stderr=_STOERUNG_STDERR), dict(text=_STOERUNG),
              dict(text=_STOERUNG_429))
    # Reserve im selben Konto: wie vor E1 wird auch bei getyptem 429 nichts ersetzt.
    reserve = [{"cli": _CC_B[0], "model": _CC_B[1], "familie": "alibaba",
                "konto": "commandcode"}]

    def runde(paare, *a, **kw):
        return [{"cli": paare[0][0], "model": paare[0][1], "adapter_exit": 0,
                 "returncode": 0, "raw_output": "VERDIKT: GO\n", "error": ""}]

    for urteil in ("NO-GO", "GO"):
        for form in formen:
            roh = _finding(adapter_exit=0, error="",
                           raw_output="EINWAND: a.py:1 - kaputt\nVERDIKT: %s\n"
                           % urteil, **form)
            f = gc._judge(roh)
            fall = (urteil, form)
            assert gc.ist_anbieter_stoerung(f) == (False, ""), fall
            zwei = gc._judge(runde([_SOL])[0])
            neu, verworfen, _historie = gc._ersatz_kette(
                "claude", [_CC_A, _SOL], [None, None], [f, zwei], reserve,
                runde, SimpleNamespace(pruef_art="audit"),
                melder=lambda t: None)
            assert verworfen == [] and neu[0] is f, fall
            assert gc.EXIT_VERDICT_LABEL[gc.exit_verdict(neu)] == "LAUF-FEHLER", fall


def test_getypte_alte_stoerung_mit_anderem_ende():
    """Ticket #5871, issuecomment-8157351500: "Diese Meldung ist voruebergehend"."""
    for grund in ("still", "kreist", "notbremse", "pi_antwort_zu_lang"):
        f = _finding(_STOERUNG, grund)
        assert gc.ist_anbieter_stoerung(f) == (False, ""), grund
    for grund in ("pi_assistant_error", "opencode_strukturierter_fehler",
                  "claude_result_is_error", "agy_result_error",
                  "kontingent_erschoepft", ""):
        assert gc.ist_anbieter_stoerung(_finding(_STOERUNG, grund))[0], grund


def test_status_402_in_jeder_ereignisform_ist_absage():
    """Ticket #5871, issuecomment-8157351500: "Status 402"."""
    def befunde(meldung):
        for fehler in (
                {"type": "provider.http", "status": 402, "message": meldung},
                {"name": "APIError",
                 "data": {"statusCode": 402, "message": meldung}}):
            puls = ap.Puls()
            puls.notiere_ereignis(ca._opencode_ereignis_aus_zeile(
                json.dumps({"type": "error", "error": fehler})))
            yield fehler, puls.pruefe()

    for fehler, t in befunde(_STOERUNG):
        assert t and t.grund_code == "kontingent_erschoepft", fehler
        assert "402" in t.belegzeile, fehler
        f = _finding(_STOERUNG, t.grund_code, abbruch_beleg=t.belegzeile)
        assert gc._ist_ersetzbar(f)[:2] == (True, "konto"), fehler
        assert gc.ist_anbieter_absage(f)[0], fehler
    for fehler, t in befunde("Payment Required"):
        assert t is None, fehler
