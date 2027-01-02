"""#6084 W-MW-12b: leeres Guthaben faellt 24 Stunden aus der Wahl.

Echter Merker und echte Wahlwege (`gegencheck.kandidaten_pruefer`,
`eskalation.kandidaten`); kein Netz, kein Unterprozess, Dateien nur in tmp_path,
die Uhr ist ein gesetztes `time.time`.

Beispiel 1 -> test_leer_auch_ohne_zweites_haus
    Faengt: das leere Konto steht nur hinten und wird gezogen, wenn sonst
    niemand passt; ein Wahl-Weg schliesst still aus (keine Meldung mit Konto,
    "Guthaben" und Rueckkehr). Faengt nicht: ob der Anbieter wirklich so
    antwortet; `eskalation.waehle`.
Beispiel 2 -> test_ablauf_und_neue_absage
    Faengt: Ausschluss kuerzer als 24 Stunden, ewiger Ausschluss, neue Absage
    setzt keine neuen 24 Stunden. Faengt nicht: wann der Anbieter auffuellt.
Beispiel 3 -> test_andere_limits_und_bremse_bleiben_weich
    Faengt: ein anderes Limit oder die Bremse wird hart ausgeschlossen oder
    haelt kuerzer oder laenger als bisher (3 Stunden, Anbieterzeit, 30 Minuten;
    je 60 s um die Grenze). Faengt nicht: andere Anbieter und Zeit-Wortlaute.
    Absicherung: darf schon vor dem Bau gruen sein.
"""
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import kontingent_stand as ks  # noqa: E402
import model_registry as mr  # noqa: E402
import pruefer_rotation as pr  # noqa: E402

START: int = 2_000_000_000
STUNDE: int = 3600
TAG: int = 24 * STUNDE
KONTO: str = "commandcode"

LEER: str = ('commandcode API error (429): {"message":"You have insufficient credits '
             'to make this request. Please purchase more credits to continue using '
             'the service."}')
BREMSE: str = ("You have insufficient credits to make this request while your other "
               "requests are still running. Please wait for them to finish or purchase "
               "more credits to continue using the service.")
GO_LIMIT: str = "402: Your OpenCode Go limit is used up"
GO_LIMIT_MIT_ZEIT: str = GO_LIMIT + ". Resets in 5hr 30min"

A: tuple[str, str] = ("opencode", "commandcode/deepseek/x")
A_PI: tuple[str, str] = ("pi", "commandcode/qwen/y")
B: tuple[str, str] = ("opencode", "openai/gpt-x")
G: tuple[str, str] = ("opencode", "opencode-go/deepseek-z")
F: tuple[str, str] = ("opencode", "zai-coding-plan/glm-frei")

FAMILIEN: dict[str, str] = {A[1]: "deepseek", A_PI[1]: "alibaba", B[1]: "openai",
                            G[1]: "deepseek", F[1]: "zhipu"}

STAENDE: tuple[str, str] = ("lesbar", "unlesbar")


@pytest.fixture
def welt(monkeypatch, tmp_path):
    uhr: dict[str, float] = {"t": float(START)}
    stand: dict[str, str] = {"art": "lesbar"}
    pfad: str = str(tmp_path / "rotation.json")

    def lesen(**kwargs):
        if stand["art"] == "unlesbar":
            raise OSError("Orca-Stand nicht erreichbar")
        return dict(lesbar=True, hinweis="", konten=[], anbieter=[], kurze_fenster=[])

    karte = {p: dict(freigabe={"bau", "pruefung"}, basismodell=p[1])
             for p in (A, A_PI, B, G, F)}
    monkeypatch.setattr(time, "time", lambda: uhr["t"])
    monkeypatch.setenv(pr.SPEICHER_ENV, pfad)
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(ks, "lesen", lesen)
    monkeypatch.setattr(mr, "hersteller", lambda m: (FAMILIEN.get(str(m)), "test"))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(gc, "_pruef_beleg", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a, **kw: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {p: set(v["freigabe"]) for p, v in karte.items()})
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    return dict(uhr=uhr, stand=stand, pfad=pfad)


def merke(welt, paar, text):
    """Echte Anbieter-Absage ueber den echten Schreibweg merken."""
    cli, model = paar
    finding = dict(
        cli=cli, model=model, adapter_exit=1, returncode=1, verdict=None,
        raw_output="", note="", stderr_tail="", abbruch_beleg="",
        abbruch_grund=("pi_assistant_error" if cli == "pi"
                       else "opencode_strukturierter_fehler"),
        strukturierter_fehler_art="provider", strukturierter_fehler_text=text)
    meldungen: list[str] = []
    gc._merke_kontingent_sperren([finding], pfad=welt["pfad"], melder=meldungen.append,
                                 jetzt=welt["uhr"]["t"])
    return meldungen


def wahlen(welt, pool, ausschliessen=False):
    """{weg: (geordnete Paare, statistik, meldungen)} ueber die echten Wahl-Wege.

    `ausschliessen` nimmt B (andere Familie) auf jedem Weg aus der Wahl.
    """
    def quelle():
        return [dict(cli=c, model=m) for c, m in pool]

    ergebnis = {}
    statistik: dict = {}
    meldungen: list[str] = []
    liste = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=quelle, rotation_pfad=welt["pfad"],
        bau_modell=B[1] if ausschliessen else None,
        statistik=statistik, melder=meldungen.append)
    ergebnis["pruefer-wahl"] = ([(k["cli"], k["model"]) for k in liste],
                                statistik, meldungen)
    for rolle in ("pruefer", "bauer"):
        statistik = {}
        meldungen = []
        liste = es.kandidaten(
            rolle, ("openai",) if ausschliessen else (), kandidaten_fn=quelle,
            rotation_pfad=welt["pfad"], freigabe_fn=lambda *a: (True, ""),
            statistik=statistik, melder=meldungen.append)
        ergebnis["eskalation-" + rolle] = ([(k["cli"], k["model"]) for k in liste],
                                           statistik, meldungen)
    return ergebnis


def test_leer_auch_ohne_zweites_haus(welt):
    """Beispiel 1: auch ohne zweites freies Haus wird das leere Konto nicht gezogen."""
    pool: list[tuple[str, str]] = [A, A_PI, B]
    # Gegenprobe: ohne Absage sind beide Zugaenge des Kontos auf jedem Weg waehlbar.
    for weg, (paare, _, _) in wahlen(welt, pool).items():
        assert {A, A_PI} <= set(paare), weg

    merke(welt, A, LEER)
    zurueck: str = ks.bis_kurz(datetime.fromtimestamp(START + TAG, timezone.utc))

    for stunden in (1, 4, 23):
        welt["uhr"]["t"] = START + stunden * STUNDE
        for art in STAENDE:
            welt["stand"]["art"] = art
            for ausschliessen in (False, True):
                erwartet: set = set() if ausschliessen else {B}
                for weg, (paare, statistik, meldungen) in wahlen(
                        welt, pool, ausschliessen).items():
                    lage = (stunden, art, ausschliessen, weg)
                    assert set(paare) == erwartet, lage
                    assert any(KONTO in m and "guthaben" in m.lower() and zurueck in m
                               for m in meldungen), (lage, meldungen)
                    leer = [e for e in statistik.get("kontingent_leer", ())
                            if gc.konto(e[1], cli=e[0]) == KONTO]
                    assert {(e[0], e[1]) for e in leer} == {A, A_PI}, lage
                    for eintrag in leer:
                        assert eintrag[3] is not None, lage
                        rueckkehr = ks.zeitpunkt(eintrag[3]).timestamp()
                        assert abs(rueckkehr - (START + TAG)) < 60, lage


def test_ablauf_und_neue_absage(welt):
    """Beispiel 2: nach 24 Stunden ohne Eingriff waehlbar; neue Absage sperrt neu."""
    pool: list[tuple[str, str]] = [A, A_PI]
    beginn: int = START
    for runde in ("erste Absage", "neue Absage"):
        welt["uhr"]["t"] = beginn
        merke(welt, A, LEER)

        welt["uhr"]["t"] = beginn + TAG - 60
        for weg, (paare, _, _) in wahlen(welt, pool).items():
            assert paare == [], (runde, weg, "eine Minute vor Ablauf")

        welt["uhr"]["t"] = beginn + TAG + 60
        for weg, (paare, statistik, _) in wahlen(welt, pool).items():
            assert set(paare) == {A, A_PI}, (runde, weg, "eine Minute nach Ablauf")
            assert not statistik.get("kontingent_leer"), (runde, weg)
        beginn += TAG + 60


@pytest.mark.parametrize("paar,text,nachbar,hinten_s,frei_s", [
    (G, GO_LIMIT, F, 3 * STUNDE - 60, 3 * STUNDE + 60),
    (G, GO_LIMIT_MIT_ZEIT, F, 5 * STUNDE + 29 * 60, 5 * STUNDE + 31 * 60),
    (A, BREMSE, F, 29 * 60, 31 * 60),
], ids=["opencode-go-limit", "opencode-go-anbieterzeit", "commandcode-bremse"])
def test_andere_limits_und_bremse_bleiben_weich(welt, monkeypatch, paar, text, nachbar,
                                                hinten_s, frei_s):
    """Beispiel 3: hinten, aber waehlbar, danach frei. Heute schon gruen (Absicherung)."""
    # Limit-/Brems-Merker pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    pool: list[tuple[str, str]] = [paar, nachbar]
    # Gegenprobe: ohne Merker steht das Paar vorn, "hinten" ist also messbar.
    for weg, (paare, _, _) in wahlen(welt, pool).items():
        assert paare == [paar, nachbar], weg

    merke(welt, paar, text)
    konto: str = gc.konto(paar[1], cli=paar[0])
    assert konto in pr.lies_sperren(welt["pfad"])

    welt["uhr"]["t"] = START + hinten_s
    for weg, (paare, _, _) in wahlen(welt, pool).items():
        assert paare == [nachbar, paar], (weg, "hinten")
    for weg, (paare, _, _) in wahlen(welt, [paar]).items():
        assert paare == [paar], (weg, "sonst passt niemand")

    welt["uhr"]["t"] = START + frei_s
    assert konto not in pr.lies_sperren(welt["pfad"])
    for weg, (paare, _, _) in wahlen(welt, pool).items():
        assert paare == [paar, nachbar], (weg, "frei")
