"""W-FIX-5 (SYS-FIXDIENST-01): Ausfall-Meldung umbauen — Beispiele 1-5 des Bauplans.

(a) Protokollzeilen sind kein Grund · (b) Limit bekommt Bild H · (c) eine Zeile je
Meldeschluessel und Rechner (Kontingent-Buch als Schreib-Marke) · (d) belegte
Absage-Wortlaute werden als Limit erkannt.

Alle Schreibwege treffen Wegwerf-Akten (`Fall`) und ein Wegwerf-Buch
(`KS_PRUEFER_ROTATION` in tmp_path) — nie die echte Akte, nie das echte Buch.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from test_befunde import Fall, befunde
import gegencheck
import pruefer_rotation
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Fall 5 (iii) braucht zwei echte Kindprozesse (zwei Arbeitsbaeume auf demselben Rechner), die gleichzeitig dieselbe Absage melden; der Wettlauf um die Schreib-Marke im Kontingent-Buch ist mit einer Attrappe oder einem Thread nicht belegbar",
    zustaendig="ticket-4782",
)

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_VORLAGE = Path(__file__).parent / "fixtures" / "t5e6_doc_kopien" / "MEMO_Pruefer-Ausfaelle.md"

_TEXT_402 = ('402: {"type":"invalid_request_error","message":"Your OpenCode Go limit is '
             'used up. Extra usage is on, but your balance is empty."}')
_TEXT_CC = ('commandcode API error (429): {"message":"You have insufficient credits to '
            'make this request. Please purchase more credits."}')
_PROTOKOLL = ('timestamp=2026-12-17T03:56:47.903Z level=INFO run=306eeeaa '
              'message="watcher started"')


@pytest.fixture
def buch(tmp_path, monkeypatch):
    pfad = tmp_path / "buch" / "pruefer_rotation.json"
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(pfad))
    return str(pfad)


@pytest.fixture
def akten():
    with Fall() as f:
        yield f


def _befund(text=_TEXT_402, model="opencode-go/glm-5.3-flash", cli="opencode", **extra):
    f = {"model": model, "cli": cli, "adapter_exit": 1, "returncode": 1, "verdict": None,
         "strukturierter_fehler": True, "strukturierter_fehler_art": "provider",
         "strukturierter_fehler_text": text, "stderr_tail": "", "note": "Pruefer-Ausfall"}
    f.update(extra)
    return f


def _zeilen():
    return [z for _, _, z in befunde.ausfall_reihe() if "ticket-9001" in z]


def _lauf(findings, lauf_id="L1", verworfen=None):
    """Der echte Schreibweg eines gegencheck-Laufs: Sperre merken, dann Akte."""
    gegencheck._merke_kontingent_sperren(findings, verworfen, melder=lambda t: None)
    gegencheck._ausfall_akten(findings, verworfen, set_id="ticket-9001", lauf_id=lauf_id,
                              melder=lambda t: None)


def _marke(konto):
    return pruefer_rotation.lies_sperren(auch_abgelaufene=True)[konto]


# --- (a) Beispiel 1 ---------------------------------------------------------
def test_b1_protokollzeile_gibt_abbruchgrund(akten, buch):
    f = _befund(text="", stderr_tail=_PROTOKOLL, abbruch_grund="still",
                strukturierter_fehler_art="", strukturierter_fehler=False)
    gegencheck._ausfall_akten([f], set_id="ticket-9001", lauf_id="L1", melder=lambda t: None)
    (zeile,) = _zeilen()
    assert "still" in zeile
    assert "watcher started" not in zeile and "level=INFO" not in zeile


# --- (b) Beispiel 2 ---------------------------------------------------------
def test_b2_limit_bekommt_bild_h(akten, buch):
    _lauf([_befund("402 Payment Required: insufficient balance; " + _TEXT_402)])
    (zeile,) = _zeilen()
    zellen = befunde.zellen(zeile)
    assert zellen[3] == "H", zeile
    assert "Klasse: Limit" in zeile


# --- (c) Beispiel 3 ---------------------------------------------------------
def test_b3_zweite_absage_nur_logzeile(akten, buch, capsys):
    resets = _TEXT_402 + " Resets in 5h0m0s."
    _lauf([_befund(resets)], lauf_id="L1")
    capsys.readouterr()
    _lauf([_befund(resets)], lauf_id="L2")
    log = capsys.readouterr()
    assert len(_zeilen()) == 1
    assert "Ausfall-Akte: Limit opencode-go schon vermerkt" in log.out + log.err


def test_b3_unbekanntes_fenster_einmal_je_24h(akten, buch, capsys):
    t0 = 1_800_000_000.0
    for i, dt in enumerate((0, 3 * 3600)):          # zwei Absagen im Abstand 3 h
        befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m",
                              bild="?", grund="x", rohtext=_TEXT_402, klasse="Limit",
                              treffer="limit", konto="opencode-go",
                              fenster_ende="unbekannt", beleg="auto:u-%d" % i,
                              jetzt=t0 + dt)
    assert len(_zeilen()) == 1
    assert "Ausfall-Akte: Limit opencode-go schon vermerkt" in capsys.readouterr().out


def test_b3_buch_unschreibbar_traegt_ein(akten, tmp_path, monkeypatch, capsys):
    blockade = tmp_path / "datei"
    blockade.write_text("x", encoding="utf-8")          # Eltern-"Ordner" ist eine Datei
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(blockade / "buch.json"))
    for i in range(2):
        befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m",
                              bild="?", grund="x", rohtext=_TEXT_402, klasse="Limit",
                              treffer="limit", konto="opencode-go",
                              fenster_ende="2026-12-19 10:00", beleg="auto:b-%d" % i)
    log = capsys.readouterr()
    assert len(_zeilen()) == 2                          # wie heute: nichts verschluckt
    assert "WARNUNG" in log.err


# --- (d) Beispiel 4 ---------------------------------------------------------
def test_b4_commandcode_insufficient_credits_limit(akten, buch):
    f = _befund(_TEXT_CC, model="commandcode/deepseek/deepseek-v4.1-flash")
    _lauf([f])
    (zeile,) = _zeilen()
    assert "Klasse: Limit" in zeile
    assert befunde.zellen(zeile)[3] == "H"


# --- Beispiel 5: eine Zeile je Meldeschluessel und Rechner ------------------
def test_b5i_drei_absagen_ein_lauf_eine_zeile(akten, buch):
    drei = [_befund(_TEXT_402 + " Resets in 5h0m0s.") for _ in range(3)]
    _lauf(drei)
    assert len(_zeilen()) == 1
    assert _marke("opencode-go")["akte_unterdrueckt"] == 2
    assert "Schlüssel: opencode-go|" in _zeilen()[0].replace("\\|", "|")


def test_b5ii_zwei_laeufe_eine_zeile(akten, buch):
    _lauf([_befund(_TEXT_402 + " Resets in 5h0m0s.")], lauf_id="L1")
    _lauf([_befund(_TEXT_402 + " Resets in 5h0m0s.")], lauf_id="L2")
    assert len(_zeilen()) == 1
    assert _marke("opencode-go")["akte_unterdrueckt"] == 1


_KIND = textwrap.dedent("""
    import sys
    sys.path.insert(0, sys.argv[1])
    import befunde
    from pathlib import Path
    while not Path(sys.argv[2]).exists():
        pass
    befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m", bild="?",
                          grund="x", rohtext="402 limit is used up", klasse="Limit",
                          treffer="limit", konto="opencode-go",
                          fenster_ende="2026-12-19 10:00", beleg="auto:p-" + sys.argv[3])
""")


def test_b5iii_zwei_sitzungen_eine_zeile(tmp_path, buch):
    start = tmp_path / "go"
    kinder, ordner = [], []
    for i in (1, 2):
        wurzel = tmp_path / ("baum%d" % i)
        (wurzel / "docs" / "befunde").mkdir(parents=True)
        (wurzel / "docs" / "befunde" / "MEMO_Pruefer-Ausfaelle.md").write_bytes(
            _VORLAGE.read_bytes())
        ordner.append(wurzel / "docs" / "befunde")
        env = dict(os.environ, KS_PAPIER_ROOT=str(wurzel), KS_PRUEFER_ROTATION=buch,
                   KS_BEFUNDE_DIR=str(wurzel / "docs" / "befunde"))
        kinder.append(subprocess.Popen(
            [sys.executable, "-I", "-c", _KIND, str(_SCRIPTS), str(start), str(i)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            **verborgen_kwargs()))
    time.sleep(1.0)
    start.write_text("go", encoding="utf-8")
    ausgaben = [k.communicate(timeout=60) for k in kinder]
    assert [k.returncode for k in kinder] == [0, 0], ausgaben
    dateien = [p for o in ordner for p in (o / "ausfaelle").glob("*.md")]
    assert len(dateien) == 1, dateien
    log = "".join(a + b for a, b in ausgaben)
    assert "Ausfall-Akte: Limit opencode-go schon vermerkt" in log


def test_b5iv_zwei_unbekannte_fenster_zwei_zeilen(akten, buch):
    t0 = 1_800_000_000.0
    for i, dt in enumerate((0, 25 * 3600)):             # Tag 1, dann > MELDE_ZEITRAUM_S
        befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m",
                              bild="?", grund="x", rohtext=_TEXT_402, klasse="Limit",
                              treffer="limit", konto="opencode-go",
                              fenster_ende="unbekannt", beleg="auto:v-%d" % i,
                              jetzt=t0 + dt)
    zeilen = _zeilen()
    assert len(zeilen) == 2
    schluessel = [z.replace("\\|", "|").split("Schlüssel: ")[1].split(" ")[0] for z in zeilen]
    assert schluessel[0] != schluessel[1], schluessel


# --- (d) Wortlaute: je belegter Wortlaut ein Test; nie ein Nicht-Absage-Text ----
def test_d_wortlaut_commandcode_insufficient_credits_429():
    # Beleg: MEMO_Pruefer-Ausfaelle, Einzeldatei t3340 (2026-12-01) und t1887.
    f = _befund(_TEXT_CC, model="commandcode/z-ai/glm-5.3-flash")
    assert gegencheck.ist_anbieter_absage(f)[0]


def test_d_wortlaut_opencode_go_limit_is_used_up_402():
    # Beleg: Einzeldatei t3660 (2026-12-04), 124 Zeilen, Klasse sonstiges.
    assert gegencheck.ist_anbieter_absage(_befund(_TEXT_402))[0]


def test_d_wortlaut_gleichzeitigkeits_bremse_ist_kein_limit():
    # Beleg: Einzeldatei t4684 (2026-12-17): 400 "... while your other requests are
    # still running" ist keine leere Kasse, sondern eine Wartebitte.
    text = ('400: {"message":"You have insufficient credits to make this request while '
            'your other requests are still running. Please wait for them to finish."}')
    assert not gegencheck.ist_anbieter_absage(_befund(text, stderr_tail=text))[0]


@pytest.mark.parametrize("text", [
    "ECONNRESET: connection reset by peer",
    "Pruefer lieferte keine Schlusszeile Verdikt",
    "Der Pruefer zitiert: insufficient credits (kein Status, nur Text)",
])
def test_d_wortlaut_kein_nicht_absage_text_wird_limit(text):
    assert not gegencheck.ist_anbieter_absage(
        _befund(text, stderr_tail=text, strukturierter_fehler_art=""))[0]


# --- Runde 2 (Audit-NO-GO): E1 Zaehler je Schluessel, E2 Marke zurueck, E3 note ----
def _limit_zeile(ende, beleg):
    befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m",
                          bild="?", grund="x", rohtext=_TEXT_402, klasse="Limit",
                          treffer="limit", konto="opencode-go", fenster_ende=ende,
                          beleg=beleg)


def test_e1_zaehler_ueberlebt_fensterwechsel(akten, buch):
    # Fehler: ein neues Fenster setzte den Zaehler des alten auf 0 -> W-FIX-7 sieht
    # die unterdrueckten Doppel von Fenster 1 nicht mehr (Plan: Zaehler je Schluessel).
    for i, ende in enumerate(("2026-12-19 10:00",) * 3 + ("2026-12-26 10:00",)):
        _limit_zeile(ende, "auto:e1-%d" % i)
    karte = _marke("opencode-go")["akte_zaehler"]
    assert karte == {"opencode-go|2026-12-19 10:00": 2, "opencode-go|2026-12-26 10:00": 0}
    assert len(_zeilen()) == 2


def test_e2_marke_zurueck_bei_fremder_ausnahme(akten, buch, monkeypatch):
    # Fehler: nur OSError/AktenFehler nahmen die Marke zurueck; jede andere Ausnahme
    # liess eine Marke ohne Aktenzeile stehen -> spaetere Absagen gingen verloren.
    def kaputt(*a, **k):
        raise RuntimeError("fremd")
    with monkeypatch.context() as m:
        m.setattr(befunde, "schreibe_einzel", kaputt)
        with pytest.raises(RuntimeError):
            _limit_zeile("2026-12-19 10:00", "auto:e2")
    assert "akte_gemeldet" not in pruefer_rotation.lies_sperren(
        auch_abgelaufene=True).get("opencode-go", {})
    _limit_zeile("2026-12-19 10:00", "auto:e2b")
    assert len(_zeilen()) == 1


def test_e3_note_mit_absage_zitat_ist_keine_absage():
    # Fehler: der neue Wortlaut-Zweig galt auch fuer `note` (kann Modelltext tragen).
    zitat = '429: insufficient credits to make this request, please purchase more'
    f = _befund("", strukturierter_fehler_art="", note=zitat)
    assert not gegencheck.ist_anbieter_absage(f)[0]


# --- Runde 3 ------------------------------------------------------------------
_KIND_R3 = textwrap.dedent("""
    import sys, time
    sys.path.insert(0, sys.argv[1])
    import befunde
    if sys.argv[3] == "kaputt":
        def kaputt(*a, **k):
            time.sleep(2.0)                    # haelt das Schloss, scheitert dann
            raise OSError("Platte voll")
        befunde.schreibe_einzel = kaputt
    else:
        time.sleep(0.7)                        # A hat dann das Schloss
    try:
        befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m", bild="?",
                              grund="x", rohtext="402 limit is used up", klasse="Limit",
                              treffer="limit", konto="opencode-go",
                              fenster_ende="2026-12-19 10:00", beleg="auto:r3-" + sys.argv[3])
    except OSError:
        sys.exit(3)
""")


def test_r3_schreibfehler_unter_schloss_keine_verlorene_zeile(tmp_path, buch):
    # Fehler: Marke vor dem Schreiben, Schloss frei -> B unterdrueckt, dann scheitert
    # A: beide ohne Aktenzeile. Jetzt haelt A das Schloss ueber das Schreiben.
    wurzel = tmp_path / "baum"
    (wurzel / "docs" / "befunde").mkdir(parents=True)
    (wurzel / "docs" / "befunde" / "MEMO_Pruefer-Ausfaelle.md").write_bytes(_VORLAGE.read_bytes())
    env = dict(os.environ, KS_PAPIER_ROOT=str(wurzel), KS_PRUEFER_ROTATION=buch,
               KS_BEFUNDE_DIR=str(wurzel / "docs" / "befunde"))
    a = subprocess.Popen([sys.executable, "-I", "-c", _KIND_R3, str(_SCRIPTS), "x", "kaputt"],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         **verborgen_kwargs())
    b = subprocess.Popen([sys.executable, "-I", "-c", _KIND_R3, str(_SCRIPTS), "x", "gut"],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         **verborgen_kwargs())
    a.communicate(timeout=60)
    b.communicate(timeout=60)
    assert a.returncode == 3 and b.returncode == 0
    assert len(list((wurzel / "docs" / "befunde" / "ausfaelle").glob("*.md"))) == 1


def test_r3_fenster_a_b_a_eine_zeile_je_schluessel(akten, buch):
    # Fehler: Vergleich nur mit dem letzten Schluessel -> A, B, A schrieb A doppelt
    # und setzte dessen Zaehler zurueck.
    for i, ende in enumerate(("2026-12-19 10:00", "2026-12-26 10:00", "2026-12-19 10:00")):
        _limit_zeile(ende, "auto:r3aba-%d" % i)
    assert len(_zeilen()) == 2
    assert _marke("opencode-go")["akte_zaehler"] == {
        "opencode-go|2026-12-19 10:00": 1, "opencode-go|2026-12-26 10:00": 0}


def test_r3_zaehler_bleiben_ueber_neun_fenster(akten, buch):
    # Fehler: Kappung auf 8 Schluessel liess aelteste Zaehler verfallen (W-FIX-7 braucht sie).
    enden = ["2026-12-%02d 10:00" % t for t in range(10, 19)]
    for i, ende in enumerate(enden * 2):                 # je Fenster zwei Absagen
        _limit_zeile(ende, "auto:r3n-%d" % i)
    karte = _marke("opencode-go")["akte_zaehler"]
    assert len(karte) == 9 and set(karte.values()) == {1}
    # nur nach Alter: 91 Tage spaeter faellt der Altbestand weg
    befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m", bild="?",
                          grund="x", rohtext=_TEXT_402, klasse="Limit", treffer="limit",
                          konto="opencode-go", fenster_ende="2027-03-30 10:00",
                          beleg="auto:r3n-alt", jetzt=time.time() + 91 * 86400)
    assert list(_marke("opencode-go")["akte_zaehler"]) == ["opencode-go|2027-03-30 10:00"]


def test_r3_note_zitat_aendert_sperrdauer_nicht(tmp_path):
    # Fehler: die Dauer-Sammelstelle las `note` mit Wortlaut-Zweig -> ein Zitat
    # "... Resets in 30 days" hob die Sperre von 3 h auf 24 h.
    echt = _befund(stderr_tail="level=ERROR error.error=" + _TEXT_402)
    zitat = dict(echt, note="429: insufficient credits to make this request. Resets in 30 days")
    bis = {}
    for name, f in (("echt", echt), ("zitat", zitat)):
        pfad = str(tmp_path / name / "buch.json")
        gegencheck._merke_kontingent_sperren([f], None, melder=lambda t: None,
                                             pfad=pfad, jetzt=1_800_000_000.0)
        bis[name] = pruefer_rotation.lies_sperren(
            pfad, jetzt=1_800_000_000.0, auch_abgelaufene=True)["opencode-go"]["bis"]
    assert bis["echt"] == bis["zitat"]


def test_r3_protokollzeile_mit_fehlertext_bleibt():
    # Fehler: jede `level=INFO`-Zeile fiel weg, auch mit echtem Fehlertext darin.
    text = ('timestamp=2026-12-17T03:56:47.503Z level=INFO message="request failed" '
            'status=500 provider error')
    assert "request failed" in gegencheck.ausfall_rohtext(
        {"stderr_tail": text, "abbruch_grund": "still"})
    assert gegencheck.ausfall_rohtext(
        {"stderr_tail": _PROTOKOLL, "abbruch_grund": "still"}) == "still"


def test_messfelder_sind_kein_fehlerstatus():
    # #5345: `\b[45]\d\d\b` traf Messfelder (`http.span=423`, `durationMs=547`);
    # die INFO-Zeile blieb faelschlich als Fehlertext stehen. Echte Statusfelder
    # (`http.status=500`, `status=500`) bleiben Fehler-Merkmal.
    mess = ('timestamp=2026-12-17T03:56:47.903Z level=INFO run=306eeeaa '
            'http.span=423 durationMs=547 message="request done"')
    assert gegencheck.ausfall_rohtext(
        {"stderr_tail": mess, "abbruch_grund": "still"}) == "still"
    for status in ("http.status=500", "status=500"):
        zeile = ('timestamp=2026-12-17T03:56:47.903Z level=INFO run=306eeeaa '
                 + status + ' message="request done"')
        assert gegencheck.ausfall_rohtext(
            {"stderr_tail": zeile, "abbruch_grund": "still"}) == zeile


# --- Runde 4: Limit-Zeile ohne rohtext traegt Konto/Fenster/Schluessel -------------
def test_r4_limit_ohne_rohtext_traegt_schluessel(akten, buch):
    # Fehler: Konto/Fenster-Ende/Schluessel standen nur im rohtext-Zweig; ein
    # Limit-Aufruf mit rohtext=None wurde gebuendelt, trug aber keinen Schluessel
    # -> W-FIX-7 koennte die Zeile nicht bereinigen.
    befunde.fuege_ausfall(datum="2026-12-18", set_id="ticket-9001", modell="m",
                          bild="?", grund="x", rohtext=None, klasse="Limit",
                          treffer="limit", konto="opencode-go",
                          fenster_ende="2026-12-19 10:00", beleg="auto:r4")
    (zeile,) = _zeilen()
    assert "Konto: opencode-go" in zeile, zeile
    assert "Fenster-Ende: 2026-12-19 10:00" in zeile, zeile
    # Die Tabellenzelle maskiert die Pipe des Schluessels als `\|` (maskiere()).
    assert "Schlüssel: opencode-go\\|2026-12-19 10:00" in zeile, zeile
