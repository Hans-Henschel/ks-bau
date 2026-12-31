"""#5871 E2-E5: Praxis-Lauf bei leeren Pruefer-Konten.

Gruen, wenn ein Pruefer echt Ja sagt und jeder Ausfall belegt ist; das Echo
weicht der Reihe nach auf Ersatz-Konten aus; die Meldung nennt Konto und Rat.
Ein kaputter Pruefweg bleibt rot.

Kein Netz, kein Modell: die Huellen stammen in Form und Wortlaut aus den
gemessenen Laeufen (Kennungen und Links durch Platzhalter ersetzt), die
Kindprozesse sind kleine python-Attrappen im tmp_path.
"""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from scripts import praxis_lauf as pl
from scripts import schliessen_gegenprobe as sg
from scripts.start_hilfe import flags_verborgen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Exit, stdout-Huelle und PONG-Pruefung liest praxis_lauf nur "
                         "aus einem echten Kindprozess; die Ersatz-Reihenfolge zeigt "
                         "sich nur im echten Ablauf.",
    zustaendig="#5871")

_SHA = "a" * 40
_CLAUDE = ("claude", "claude-haiku-5-5")
_OPENAI = ("pi", "openai/gpt-6.1-terra")
_CC = ("pi", "commandcode/z-ai/glm-5.3-flash")
_GO_KONTO = ("pi", "opencode-go/glm-5.3-flash")

_T402 = ('402: {"type":"invalid_request_error","message":"Your OpenCode Go limit is used up. '
         'Use balance is on, but the workspace balance is empty."}')
_ABO = ("The ChatGPT user has reached their Subscription Sharing usage limit. Ask the user "
        "to try again after their usage limit resets or use an API key instead.")
_STOERUNG = "Upstream model provider is temporarily unavailable"
_HART = "rate_limit_event status=rejected (hartes Limit erreicht)"
_WOCHE = "You've hit your weekly limit · resets 8am (Europe/Berlin) · out of usage credits"
_ROH_WOCHE = "You've hit your weekly limit · resets Jan 2, 2027, 10am (Europe/Berlin)"


def _befund(wer=_GO_KONTO, text="", grund="pi_assistant_error", art="provider", **extra):
    """Gescheiterter Befund in der Form des gegencheck-Berichts."""
    f = {"cli": wer[0], "model": wer[1], "adapter_exit": 1, "returncode": 0,
         "verdict": None, "raw_output": "", "note": "", "blockers": [],
         "abbruch_grund": grund, "abbruch_beleg": "", "stderr_tail": "",
         "strukturierter_fehler": bool(text),
         "strukturierter_fehler_art": art if text else "",
         "strukturierter_fehler_text": text}
    f.update(extra)
    return f


def _gut(verdict="GO", wer=("opencode", "commandcode/z-ai/glm-5.3-flash")):
    return {"cli": wer[0], "model": wer[1], "adapter_exit": 0, "returncode": 0,
            "verdict": verdict, "raw_output": f"VERDIKT: {verdict}", "note": "",
            "blockers": []}


def _claude_hart(**extra):
    return _befund(("claude", "claude-sonnet-5-6"), _HART, "kontingent_erschoepft",
                   returncode=1, raw_output=_ROH_WOCHE, **extra)


def _claude_5209(**extra):
    return _befund(("claude", "claude-sonnet-5-6"), _WOCHE, "claude_result_is_error",
                   returncode=1, **extra)


def _lauf(schritt):
    kommentare, befunde = [], []
    ergebnis = pl.praxis_lauf(
        5871, [schritt], commit=_SHA, art="code", heute="2026-12-29",
        kommentar_fn=lambda *a: kommentare.append(a),
        befund_fn=lambda *a: befunde.append(a))
    return ergebnis, ergebnis.schritte[0], befunde


def _gegencheck(*findings, code=1, verworfen=(), **extra):
    bericht = {"findings": list(findings), "verworfene_befunde": list(verworfen),
               "exit_verdict": "GO" if code == 0 else "LAUF-FEHLER", **extra}
    skript = ("import sys\nsys.stdout.write(%r)\nraise SystemExit(%d)\n"
              % (json.dumps(bericht, indent=2) + "\n", code))
    return _lauf(pl.Schritt("gegencheck", [sys.executable, "-c", skript]))


# --- E2: ein echtes Ja reicht ----------------------------------------------------- #

@pytest.mark.parametrize("ausfall,zeile", [
    (_befund(text=_T402), "gruen · Konto leer: opencode-go (frei unbekannt)"),
    (_befund(("pi", "openai/gpt-6.1-sol"), _ABO),
     "gruen · Konto leer: openai (frei unbekannt)"),
    (_claude_hart(), "gruen · Konto leer: claude (frei unbekannt)"),
    (_claude_5209(), "gruen · Konto leer: claude (frei 8am Europe/Berlin)"),
    (_befund(text=_STOERUNG), "gruen · Anbieter gestoert: opencode-go"),
    (_befund(text=_T402, fenster_ende="2027-01-02 10:00"),
     "gruen · Konto leer: opencode-go (frei 2027-01-02 10:00)"),
], ids=["402", "abo", "claude-hart", "claude-5209", "stoerung", "anbieterzeit"])
def test_ja_plus_belegter_ausfall_ist_gruen(ausfall, zeile):
    ergebnis, schritt, befunde = _gegencheck(ausfall, _gut())
    assert ergebnis.gruen and befunde == []
    assert schritt.grund == zeile
    assert f"s · {zeile}" in ergebnis.protokoll


@pytest.mark.parametrize("feld", [None, "kontingent", "anbieter_stoerung"])
@pytest.mark.parametrize("zweiter", [
    _befund(text="401 Unauthorized"),
    _gut("NO-GO"),
    _gut(None),
    _befund(text=_T402, verdict="NO-GO"),
], ids=["unbelegt", "nein", "unparsbar", "nein-mit-limit"])
def test_unbelegt_oder_nein_ist_rot(zweiter, feld):
    extra = {"nicht_pruefbar": feld} if feld else {}
    for paar in ((zweiter, _gut()), (_befund(text=_T402), zweiter)):
        ergebnis, _schritt, befunde = _gegencheck(*paar, **extra)
        assert not ergebnis.gruen and not ergebnis.nicht_pruefbar, paar
        assert len(befunde) == 1
    # Ein ersetztes Nein bleibt auch bei Exit 1 ein Nein.
    ergebnis, _schritt, _ = _gegencheck(
        _befund(text=_T402), _gut(), verworfen=[_gut("NO-GO")], **extra)
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar
    # Leere findings sind nie gruen; nur das Feld macht daraus "nicht pruefbar".
    ergebnis, _schritt, _ = _gegencheck(**extra)
    assert not ergebnis.gruen
    assert ergebnis.nicht_pruefbar is bool(feld)


def test_belegter_ausfall_schliesst_anmeldung_aus():
    for text in ("401 Unauthorized", "403 Forbidden", "401: insufficient authentication scopes",
                 "invalid api key", "not logged in", "model not found",
                 "insufficient permissions", "does not have access; check billing",
                 "429 Too Many Requests"):
        assert not pl._belegter_ausfall(_befund(text=text)), text
    for wortlaut in (_T402, _ABO, _WOCHE):
        for feld in ("raw_output", "note"):
            f = _befund(grund="claude_result_is_error", **{feld: wortlaut},
                        wer=("claude", "claude-sonnet-5-6"))
            assert not pl._belegter_ausfall(f), (feld, wortlaut)
    kanal = 'level=ERROR error.error="429 insufficient credits"'
    assert not pl._belegter_ausfall(_befund(note=kanal))
    for text, grund in ((_T402, "kontingent_erschoepft"), (_ABO, "pi_assistant_error"),
                        (_WOCHE, "claude_result_is_error"), (_STOERUNG, "pi_assistant_error")):
        f = _befund(("claude", "claude-sonnet-5-6"), text, grund, art="local")
        assert not pl._belegter_ausfall(f), text
    # Gegenprobe: derselbe Aufbau mit Anbieter-Beleg ist belegt; ein Erfolg nie.
    assert pl._belegter_ausfall(_befund(text=_T402))
    assert not pl._belegter_ausfall(_befund(text=_T402, adapter_exit=0, returncode=0))
    assert not pl._belegter_ausfall(_befund(text=_T402, verdict="NO-GO"))
    # Modellbezogenes Limit (nicht gemessen) bleibt unbelegt.
    assert not pl._belegter_ausfall(_befund(("claude", "claude-sonnet-5-6"), _HART,
                                            "claude_result_is_error", returncode=1))


def test_kein_ja_alles_belegt_ist_nicht_pruefbar():
    # #6084: Hans laedt nicht nach; Go wartet auf die Anbieterzeit, nicht 24 h.
    ergebnis, schritt, befunde = _gegencheck(_befund(text=_T402), _claude_5209())
    assert not ergebnis.gruen and ergebnis.nicht_pruefbar and befunde == []
    assert schritt.grund == (
        "nicht pruefbar: Kontingent · Konto leer: opencode-go (frei unbekannt), "
        "claude (frei 8am Europe/Berlin) · neuer Versuch: ab 8am Europe/Berlin, "
        "Wiederwahl nach Anbieterzeit oder anderen freigegebenen Weg nutzen")
    ergebnis, schritt, befunde = _gegencheck(
        _befund(text=_STOERUNG), _befund(("pi", "openai/gpt-6.1-sol"), _ABO))
    assert ergebnis.nicht_pruefbar and befunde == []
    assert schritt.grund == (
        "nicht pruefbar: Anbieter-Stoerung · Konto leer: openai (frei unbekannt) · "
        "Anbieter gestoert: opencode-go · neuer Versuch: Freigabezeit unbekannt")
    # Leere findings: die Konten kommen aus `keine_zweite_familie`; unsere eigene
    # Zurueckstellzeit ist keine Freigabezeit.
    ergebnis, schritt, _ = _gegencheck(nicht_pruefbar="kontingent", keine_zweite_familie=[
        {"modell": "pi/openai/gpt-6.1-sol", "grund": "Kontingent bis 2026-12-29 03:00"},
        {"modell": "opencode/x/y", "grund": "CLI gesperrt (#575)"}])
    assert ergebnis.nicht_pruefbar
    assert schritt.grund == (
        "nicht pruefbar: Kontingent · Konto leer: openai (frei unbekannt) · "
        "neuer Versuch: Freigabezeit unbekannt")


def test_ersetztes_nein_ist_auch_bei_exit_0_rot():
    nein = _gut("NO-GO", _GO_KONTO)
    nein.update(adapter_exit=1, returncode=1)
    ergebnis, schritt, befunde = _gegencheck(_gut(), _gut(), code=0, verworfen=[nein])
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    assert schritt.grund == "NO-GO ersetzt: pi/opencode-go/glm-5.3-flash"
    ergebnis, schritt, _ = _gegencheck(_gut(), _gut(), code=0,
                                       verworfen=[_befund(text=_T402)])
    assert ergebnis.gruen and schritt.grund == ""


def test_probe_frage_gibt_kein_zweites_urteilsformat():
    """Das Urteils-Format gibt allein gegencheck.py vor (am 2026-12-29 ergab die
    zweite Vorgabe "URTEIL: GO", das als UNPARSBAR rot wurde)."""
    for wort in ("GO", "VERDIKT", "URTEIL", "Antworte"):
        assert wort not in pl.GEGENCHECK_PROMPT, wort


# --- E3/E5: Echo mit Ersatz-Kette ------------------------------------------------- #

_ATTRAPPE = '''import json, sys
from pathlib import Path
hier = Path(__file__).parent
args = sys.argv
cli, model = args[args.index("--cli") + 1], args[args.index("--model") + 1]
with open(hier / "aufrufe.log", "a", encoding="utf-8") as log:
    log.write(model + "\\n")
huelle = json.loads((hier / "huellen.json").read_text(encoding="utf-8"))[model]
print(json.dumps({"cli": cli, "model": model, "raw_output": huelle["raw"],
                  "meta": huelle["meta"]}))
sys.exit(huelle["exit"])
'''


def _pong(wort="PONG"):
    return {"exit": 0, "raw": wort, "meta": {"returncode": 0}}


def _aus(text, grund="pi_assistant_error", art="provider", returncode=0, raw=""):
    return {"exit": 1, "raw": raw, "meta": {
        "returncode": returncode, "abbruch_grund": grund, "abbruch_beleg": "",
        "stderr_tail": "", "strukturierter_fehler": True,
        "strukturierter_fehler_art": art, "strukturierter_fehler_text": text}}


def _hart():
    return _aus(_HART, "kontingent_erschoepft", returncode=1, raw=_ROH_WOCHE)


def _woche():
    return _aus(_WOCHE, "claude_result_is_error", returncode=1)


def _echo(tmp_path, claude, openai=None, commandcode=None):
    """Der echte Schritt `cli_pong` aus `schritte_fuer()` gegen eine Adapter-Attrappe."""
    klon = tmp_path / "klon"
    (klon / "scripts").mkdir(parents=True, exist_ok=True)
    (klon / "scripts" / "cli_adapter.py").write_text(_ATTRAPPE, encoding="utf-8")
    huellen = {_CLAUDE[1]: claude, _OPENAI[1]: openai or _pong(),
               _CC[1]: commandcode or _pong()}
    (klon / "scripts" / "huellen.json").write_text(json.dumps(huellen), encoding="utf-8")
    (tmp_path / "pong.txt").write_text("PONG?", encoding="utf-8")
    log = klon / "scripts" / "aufrufe.log"
    log.unlink(missing_ok=True)
    schritt = next(s for s in pl.schritte_fuer("code", 5871, klon, tmp_path)
                   if s.name == "cli_pong")
    ergebnis, zeile, befunde = _lauf(schritt)
    return ergebnis, zeile, befunde, log.read_text(encoding="utf-8").split()


@pytest.mark.parametrize("claude,frei", [(_hart(), "unbekannt"),
                                         (_woche(), "8am Europe/Berlin")],
                         ids=["kontingent_erschoepft", "result_is_error"])
def test_echo_ersatz_bei_leerem_claude(tmp_path, claude, frei):
    ergebnis, zeile, befunde, aufrufe = _echo(tmp_path, claude)
    assert ergebnis.gruen and befunde == []
    assert zeile.grund == f"gruen · Konto leer: claude (frei {frei})"
    assert aufrufe == [_CLAUDE[1], _OPENAI[1]]
    ergebnis, zeile, befunde, aufrufe = _echo(tmp_path, claude, openai=_pong("NEIN"))
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    assert aufrufe == [_CLAUDE[1], _OPENAI[1]]


@pytest.mark.parametrize("claude", [
    _aus("not logged in", "claude_result_is_error", returncode=1),
    _aus("model not found", "claude_result_is_error", returncode=1),
    _aus(_WOCHE, "claude_result_is_error", art="local", returncode=1),
    _aus(_HART, "claude_result_is_error", returncode=1),
    _aus("unbekannter Fehler", "claude_result_is_error", returncode=1, raw=_ROH_WOCHE),
    _aus(_WOCHE, "claude_result_is_error", returncode=0),
    _pong("NEIN"),
], ids=["anmeldung", "modellname", "local", "modell-limit", "nur-rohtext",
        "returncode-0", "falsche-antwort"])
def test_echo_kein_ersatz_bei_echtem_fehler(tmp_path, claude):
    ergebnis, _zeile, befunde, aufrufe = _echo(tmp_path, claude)
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    assert aufrufe == [_CLAUDE[1]]


@pytest.mark.parametrize("openai,zeile", [
    (_aus(_ABO), "gruen · Konto leer: claude (frei unbekannt), openai (frei unbekannt)"),
    (_aus(_STOERUNG),
     "gruen · Konto leer: claude (frei unbekannt) · Anbieter gestoert: openai"),
], ids=["abo", "stoerung"])
def test_echo_kette_zweite_stufe(tmp_path, openai, zeile):
    ergebnis, schritt, befunde, aufrufe = _echo(tmp_path, _hart(), openai=openai)
    assert ergebnis.gruen and befunde == []
    assert schritt.grund == zeile
    assert aufrufe == [_CLAUDE[1], _OPENAI[1], _CC[1]]


def test_echo_kette_endet_richtig(tmp_path):
    # #6084: Hans laedt nicht nach; balance is empty bleibt Anbieterzeit.
    ergebnis, schritt, befunde, aufrufe = _echo(
        tmp_path, _hart(), openai=_aus(_ABO), commandcode=_aus(_T402))
    assert not ergebnis.gruen and ergebnis.nicht_pruefbar and befunde == []
    assert schritt.grund == (
        "nicht pruefbar: Kontingent · Konto leer: claude (frei unbekannt), "
        "openai (frei unbekannt), commandcode (frei unbekannt) · "
        "neuer Versuch: Freigabezeit unbekannt, Wiederwahl nach Anbieterzeit "
        "oder anderen freigegebenen Weg nutzen")
    assert aufrufe == [_CLAUDE[1], _OPENAI[1], _CC[1]]
    for fehler in (_aus("401 Unauthorized"), _aus("model not found"),
                   _aus(_T402, art="local"), _pong("NEIN")):
        ergebnis, _schritt, befunde, aufrufe = _echo(tmp_path, _hart(), openai=fehler)
        assert not ergebnis.gruen and not ergebnis.nicht_pruefbar, fehler
        assert len(befunde) == 1 and aufrufe == [_CLAUDE[1], _OPENAI[1]], fehler


# --- E4: Leser der neuen Zeilen --------------------------------------------------- #

def _freigabe(text, *, ungelandet=False):
    # V7: #5826 E1, Hans 2026-12-29: Git liefert Zweig-Belege, keine Marke ersetzt deren Pruefung.
    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"
        assert args[:3] == ("issue", "view", 5871), args
        if args[-1] == "labels":
            return '{"labels": []}'
        assert args[-1] == "comments", args
        return json.dumps({"comments": [
            {"body": text, "createdAt": "2026-12-29T12:00:00Z"}]})

    def git(*args, **kw):
        # W17-1 wie main: log liefert keine sichtbare Abnahme-Landung.
        if args[0] == "log" or args == ("fetch", "origin", "main") or args == ("ls-remote", "--heads", "origin", "ticket/5871-*"):
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("branch", "--list", "ticket/5871-*", "--format=%(refname:short)"):
            return SimpleNamespace(stdout="ticket/5871-rest" if ungelandet else "", returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor"):
            assert args[2] in (_SHA, "ticket/5871-rest") and args[3] == "origin/main", args
            return SimpleNamespace(stdout="", returncode=int(args[2] == "ticket/5871-rest"))
        pytest.fail(f"Unerwarteter Git-Aufruf: {args}")

    naht = SimpleNamespace(gh=gh, git=git, werkstuecke=lambda nr: [],
                           grundkopie_pfad=lambda projekt: "nicht-vorhandener-test-klon")
    return ot.praxis_freigabe(naht, 5871)


def test_freigabe_und_gegenprobe_lesen_neue_zeilen():
    # V7: #5826 E1, Hans 2026-12-29: nicht pruefbar meldet mit gleichem Rat und gibt frei.
    ergebnis, schritt, _ = _gegencheck(_befund(text=_T402), _claude_5209())
    frei, grund = _freigabe(ergebnis.protokoll)
    assert frei is True and "Hinweis" in grund, grund
    assert "Praxis-Lauf nicht pruefbar (Kontingent)" in grund and "Lauf wiederholen" in grund
    assert schritt.grund.removeprefix("nicht pruefbar: Kontingent") in grund
    kopf = ergebnis.protokoll.splitlines()[0]
    for fremd in (
            "Konto leer: https://example.invalid/x (frei unbekannt) · neuer Versuch: "
            "Freigabezeit unbekannt",
            "Konto leer: openai (frei morgen, siehe https://example.invalid) · neuer "
            "Versuch: Freigabezeit unbekannt",
            "Konto leer: openai (frei unbekannt) · neuer Versuch: Freigabezeit unbekannt "
            "https://example.invalid"):
        frei, grund = _freigabe(
            f"{kopf}\n- cli_pong · exit 1 · 1.000 s · nicht pruefbar: Kontingent · {fremd}")
        # V7: #5826 E1, Hans 2026-12-29: Hinweis statt Halt, fremde Konto-Texte bleiben ausgeschlossen.
        assert frei is True and "Hinweis" in grund and "example" not in grund and "openai" not in grund, fremd

    for gruen in (_gegencheck(_claude_5209(), _gut()),
                  _gegencheck(_befund(text=_STOERUNG), _claude_hart(), _gut())):
        text = gruen[0].protokoll
        assert sg._praxis_gruen(text), text
        for zusatz in (" · bitte noch X erledigen", " und X"):
            zeilen = text.splitlines()
            zeilen[1] += zusatz
            assert not sg._praxis_gruen("\n".join(zeilen)), zusatz
    assert not sg._praxis_gruen(
        f"PRAXIS-LAUF GRUEN commit={_SHA} datum=2026-12-29 art=code\n"
        "- gegencheck · exit 1 · 1.000 s · gruen · Konto leer: openai (frei wenn Hans will)\n"
        "Gesamtdauer: 1.000 s")


@pytest.mark.parametrize("status", ["NICHT-PRUEFBAR", "ROT"])
def test_freigabe_mit_marken_hinweis_und_ungelandetem_zweig_sperrt(status):
    # V7: #5826 E1, Hans 2026-12-29: derselbe Konto-/Marken-Zustand verdeckt keinen Landungs-Fund.
    ergebnis, _, _ = _gegencheck(_befund(text=_T402), _claude_5209())
    text = ergebnis.protokoll.replace("PRAXIS-LAUF NICHT-PRUEFBAR", f"PRAXIS-LAUF {status}", 1)
    frei, grund = _freigabe(text, ungelandet=True)
    assert frei is False, grund
    assert "ticket/5871-rest" in grund and "traegt einen ungelandeten Commit" in grund, grund
    meldung = "Praxis-Lauf nicht pruefbar (Kontingent)" if status == "NICHT-PRUEFBAR" else "Marke rot"
    assert meldung in grund, grund


# --- Nachbesserung nach Audit: drei Wege zu falschem Gruen ------------------------- #

def _kanal(wortlaut):
    return f'level=ERROR message="stream error" error.error="{wortlaut}"'


# Zeile der Claude-CLI, die bei jedem Lauf im stderr steht.
_CLAUDE_HINWEIS = "Ignoring 1 permissions.allow entry"


def test_anmeldefehler_mit_anbieterzeile_ist_nicht_belegt(tmp_path):
    rechte = ("403: insufficient permissions",
              "401: insufficient authentication scopes")
    for text in rechte:
        assert not pl._belegter_ausfall(_befund(text=text, stderr_tail=_kanal(text))), text
        # Auch wenn nur die Belegzeile den Rechte-Fehler nennt.
        assert not pl._belegter_ausfall(
            _befund(text="insufficient quota", stderr_tail=_kanal(text))), text
    for text in (_T402, "429: insufficient credits"):
        assert pl._belegter_ausfall(_befund(text=text, stderr_tail=_kanal(text))), text
    assert pl._belegter_ausfall(_claude_hart(stderr_tail=_CLAUDE_HINWEIS))
    assert pl._belegter_ausfall(_claude_5209(stderr_tail=_CLAUDE_HINWEIS))
    ergebnis, _schritt, befunde = _gegencheck(
        _befund(text=rechte[0], stderr_tail=_kanal(rechte[0])), _gut())
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    claude = _aus(rechte[1], "claude_result_is_error", returncode=1)
    claude["meta"]["stderr_tail"] = _kanal(rechte[1])
    ergebnis, _zeile, befunde, aufrufe = _echo(tmp_path, claude)
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    assert aufrufe == [_CLAUDE[1]]


def test_ersetzter_unbelegter_ausfall_ist_rot():
    ergebnis, _schritt, befunde = _gegencheck(
        _befund(text=_T402), _gut(), verworfen=[_befund(text="401 Unauthorized")])
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    ergebnis, _schritt, befunde = _gegencheck(
        _befund(text=_T402), _gut(), verworfen=[_befund(text=_T402)])
    assert ergebnis.gruen and befunde == []


def test_nein_vor_dem_limit_bleibt_rot():
    nein = _befund(text=_T402, raw_output="VERDIKT: NO-GO")
    gekuerzt = _befund(text=_T402, raw_output="Ende",
                       raw_output_voll="VERDIKT: NO-GO\nEnde")
    for findings, extra in (((nein, _gut()), {}),
                            ((_befund(text=_T402), _gut()), {"verworfen": [gekuerzt]}),
                            ((_gut(), _gut()), {"code": 0, "verworfen": [nein]})):
        ergebnis, _schritt, befunde = _gegencheck(*findings, **extra)
        assert not ergebnis.gruen and not ergebnis.nicht_pruefbar, extra
        assert len(befunde) == 1


# --- Voller Abo-Wortlaut und veralteter Zweig ------------------------------------- #

def test_voller_abo_wortlaut_ist_belegt():
    openai = ("pi", "openai/gpt-6.1-sol")
    assert pl._belegter_ausfall(_befund(openai, _ABO))
    ergebnis, schritt, befunde = _gegencheck(_befund(openai, _ABO), _gut())
    assert ergebnis.gruen and befunde == []
    assert schritt.grund == "gruen · Konto leer: openai (frei unbekannt)"
    # Neben dem Limit-Wortlaut, damit allein der Anmelde-Fehler entscheidet.
    for fehler in ("invalid api key", "API key expired", "missing api key",
                   "Incorrect API key provided", "API key is not valid", "invalid_api_key"):
        assert not pl._belegter_ausfall(_befund(openai, f"{_ABO} {fehler}")), fehler


def test_veralteter_zweig_ohne_marke_und_akte(tmp_path, monkeypatch, capsys):
    def git(repo, *args):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
             *args], check=True, capture_output=True, text=True, encoding="utf-8",
            stdin=subprocess.DEVNULL, timeout=30, creationflags=flags_verborgen()).stdout.strip()

    quelle = tmp_path / "quelle"
    quelle.mkdir()
    git(quelle, "init", "-b", "main")
    datei = quelle / "scripts/praxis_lauf.py"
    datei.parent.mkdir()

    def stand(text):
        datei.write_text(text, encoding="utf-8", newline="\n")
        git(quelle, "add", "scripts/praxis_lauf.py")
        git(quelle, "commit", "-m", text.strip())
        return git(quelle, "rev-parse", "HEAD")

    basis_commit = stand("alt\n")
    ticket = tmp_path / "quelle.worktrees/3393"
    git(quelle, "worktree", "add", "-b", "ticket/3393-test", str(ticket), basis_commit)
    main_commit = stand("neu\n")
    git(quelle, "update-ref", "refs/remotes/origin/main", main_commit)
    echt = pl._git

    def netzgrenze(repo, *args):
        if args == ("remote", "get-url", "origin"):
            return "https://github.com/test/probe"
        if args == ("fetch", "origin", "main"):
            echt(repo, "update-ref", "refs/remotes/origin/main", main_commit)
            return ""
        return echt(repo, *args)

    kommentare, akten = [], []
    monkeypatch.setattr(pl, "_git", netzgrenze)
    monkeypatch.setattr(pl, "eltern_python", lambda pid: None)
    monkeypatch.setattr(pl, "_kommentar", lambda *a: kommentare.append(a))
    monkeypatch.setattr(pl, "_befund", lambda *a, **k: akten.append(a))
    monkeypatch.chdir(ticket)

    assert pl.main(["3393"]) == 1
    aus = capsys.readouterr()
    assert "Ticket-Zweig ist veraltet" in aus.err and "git rebase origin/main" in aus.err
    assert "PRAXIS-LAUF ROT" not in aus.out + aus.err
    assert kommentare == [] and akten == []
    lauf = next((ticket / "_runtime/praxis_lauf").iterdir())
    assert not (lauf / "haupt").exists() and not (lauf / "haupt.worktrees").exists()
    assert not (lauf / "protokoll.txt").exists()

    # Gegenprobe: jeder andere ValueError im Aufbau bleibt ROT mit Kommentar und Akte.
    def kaputt(*a):
        raise ValueError("Probe: Aufbau kaputt")

    monkeypatch.setattr(pl, "_aufrufer_veraltet_pruefen", kaputt)
    assert pl.main(["3393"]) == 1
    assert "PRAXIS-LAUF ROT" in capsys.readouterr().out
    assert len(kommentare) == 1 and len(akten) == 1


# --- Positivliste der Belege und Bericht-Urteil (Audit Runde 2) ------------------- #

# Form aus tests/test_kontingent_agy_3839.py (`_finding`).
_AGY_TEXT = ("Individual quota reached. Please upgrade your subscription to "
             "increase your limits. Resets in 109h35m40s.")
_AGY_ZEILE = ('AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): ' + _AGY_TEXT
              + '","status":"RESOURCE_EXHAUSTED","error_code":429}')


def _urteil(*findings, **extra):
    bericht = {"findings": list(findings), "verworfene_befunde": [],
               "exit_verdict": "LAUF-FEHLER", **extra}
    return pl._gegencheck_urteil(json.dumps(bericht, indent=2))


def test_nur_belegter_limit_wortlaut_zaehlt():
    # Rechte- und Tarif-Fehler, die ein Limit-Wort tragen.
    for text in ("insufficient privileges", "insufficient_scope",
                 "access denied; check billing", "billing account disabled",
                 "quota project not set"):
        for befund in (_befund(text=text), _befund(text=text, stderr_tail=_kanal(text)),
                       _befund(grund="", stderr_tail=_kanal(text))):
            assert not pl._belegter_ausfall(befund), befund
            assert _urteil(befund, _gut()) is None, befund
    ergebnis, _schritt, befunde = _gegencheck(
        _befund(text="insufficient_scope", stderr_tail=_kanal("insufficient_scope")), _gut())
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1
    # Anmeldefehler erst in der zweiten Anbieter-Zeile.
    zwei = _kanal("429 insufficient credits") + "\n" + _kanal("401 Unauthorized")
    for grund in ("pi_assistant_error", "kontingent_erschoepft"):
        befund = _befund(text="insufficient credits", grund=grund, stderr_tail=zwei)
        assert not pl._belegter_ausfall(befund), grund
    # Die echten Formen bleiben belegt.
    agy = _befund(("agy", "agy/gemini-4-neon-medium"), _AGY_TEXT, "agy_result_error",
                  returncode=1, stderr_tail=_AGY_ZEILE, model_error=_AGY_ZEILE)
    credits = "429: insufficient credits"
    for befund in (
            _befund(text=_T402), _befund(text=_T402, stderr_tail=_kanal(_T402)),
            _befund(text=credits, stderr_tail=_kanal(credits)),
            _befund(("pi", "openai/gpt-6.1-sol"), _ABO, stderr_tail=_kanal(_ABO)),
            _claude_hart(), _claude_5209(), agy, _befund(text=_STOERUNG)):
        assert pl._belegter_ausfall(befund), befund


def test_echte_absage_trotz_messfeld_und_wochenlimit():
    """Messfelder sind kein Status 401/403; der Wochen-/Monats-Wortlaut ist ein Limit."""
    for feld in ("http.span=403", "durationMs=401"):
        befund = _befund(text=_T402, stderr_tail=f"{_kanal(_T402)} {feld}")
        assert pl._belegter_ausfall(befund), feld
    for fehler in ("403 Forbidden", "status=401", "http.status=403"):
        befund = _befund(text=_T402, stderr_tail=f"{_kanal(_T402)} {fehler}")
        assert not pl._belegter_ausfall(befund), fehler
    woche = "Weekly/Monthly Limit Exhausted"
    assert pl._belegter_ausfall(_befund(text=woche))
    # Zeile neben getyptem Text, der selbst kein Limit belegt; eine Zeile ganz ohne
    # getypten Fehler zaehlt auch bei 402 nicht (gegencheck.ist_anbieter_absage).
    status = "429 Too Many Requests"
    assert not pl._belegter_ausfall(_befund(text=status, stderr_tail=_kanal(status)))
    assert pl._belegter_ausfall(_befund(
        text=status, grund="opencode_strukturierter_fehler", stderr_tail=_kanal(woche)))


def test_unvollstaendiger_befund_ist_rot():
    """Ein beschaedigter findings-Eintrag macht auch ein sonst gruenes Paar rot."""
    paar = (_befund(text=_T402), _gut())
    assert _urteil(*paar)[0] is True
    fehlt = object()
    for stelle in (0, 1):
        for feld, wert in (("note", fehlt), ("note", None), ("raw_output", fehlt),
                           ("raw_output", 1), ("blockers", fehlt), ("blockers", "x"),
                           ("blockers", [1])):
            findings = [dict(f) for f in paar]
            if wert is fehlt:
                del findings[stelle][feld]
            else:
                findings[stelle][feld] = wert
            assert _urteil(*findings) is None, (stelle, feld, wert)


def test_bericht_ohne_lauf_fehler_urteil_ist_rot():
    paar = (_befund(text=_T402), _gut())
    assert _urteil(*paar)[0] is True
    for wert in ("SECRET", "GO", "NO-GO", "UNPARSBAR", "unbekannt"):
        assert _urteil(*paar, exit_verdict=wert) is None, wert
        assert _urteil(exit_verdict=wert, nicht_pruefbar="kontingent") is None, wert
    # Getoeteter Prozess hat keinen returncode; der Adapter-Exit muss eine Zahl sein.
    assert _urteil(_befund(text=_T402, returncode=None), _gut())[0] is True
    assert _urteil(_befund(text=_T402, adapter_exit=None, returncode=None), _gut()) is None
    ergebnis, _schritt, befunde = _gegencheck(*paar, exit_verdict="SECRET")
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar and len(befunde) == 1


def test_meldung_nennt_auch_ersetzte_konten():
    # #6084: Hans laedt nicht nach; kein Auflade-Rat, keine erfundenen 24 h fuer Go.
    openai = _befund(("pi", "openai/gpt-6.1-sol"), _ABO)
    ergebnis, schritt, befunde = _gegencheck(_befund(text=_T402), _gut(), verworfen=[openai])
    assert ergebnis.gruen and befunde == []
    assert schritt.grund == ("gruen · Konto leer: openai (frei unbekannt), "
                             "opencode-go (frei unbekannt)")
    assert _urteil(_befund(text=_T402), verworfene_befunde=[openai]) == (False, (
        "nicht pruefbar: Kontingent · Konto leer: openai (frei unbekannt), "
        "opencode-go (frei unbekannt) · neuer Versuch: Freigabezeit unbekannt, "
        "Wiederwahl nach Anbieterzeit oder anderen freigegebenen Weg nutzen"))
    # Dasselbe Konto in beiden Listen steht nur einmal.
    assert _urteil(_befund(text=_T402), _gut(), verworfene_befunde=[_befund(text=_T402)]) == (
        True, "gruen · Konto leer: opencode-go (frei unbekannt)")
    # Ohne gefragten Pruefer nennt die Zeile die ersetzten Konten ebenfalls.
    assert "Konto leer: openai (frei unbekannt)" in _urteil(
        verworfene_befunde=[openai], nicht_pruefbar="kontingent")[1]
    # Ohne cli oder model als Text: rot statt Absturz.
    for feld in ("cli", "model"):
        for wert in (None, 1):
            assert _urteil(_gut(), verworfene_befunde=[dict(openai, **{feld: wert})]) is None
        ohne = {k: v for k, v in openai.items() if k != feld}
        assert _urteil(_befund(text=_T402), _gut(), verworfene_befunde=[ohne]) is None
