"""#6084 W-MW-12c: die Messung entscheidet, nicht die Uhr.

Echter Merker und echte Wahl-Wege (`gegencheck.kandidaten_pruefer`,
`eskalation.kandidaten`, `eskalation.waehle("bauer")`); kein Netz, kein
Unterprozess, Dateien nur in tmp_path, die Uhr ist ein gesetztes `time.time`
(der Kontingent-Stand liest dieselbe Uhr).

Beispiel 1 -> test_messung_mit_rest_schlaegt_absage
    Faengt: eine alte Absage sperrt oder verschiebt ein Konto, obwohl eine
    juengere Messung Rest zeigt; eine aeltere Messung hebt die Absage auf oder
    schliesst aus. Faengt nicht: ob der Anbieter richtig misst.
Beispiel 2 -> test_messung_leer_bestimmt_rueckkehr
    Faengt: ein Merker verlaengert die gemessene Rueckkehr oder haelt ein Konto
    nach neuer Messung mit Rest draussen; Anbieterzeit wird gekappt; bei
    unveraenderter Leermessung bleibt das Konto nach dem Reset ausgeschlossen
    oder ist schon davor waehlbar. Faengt nicht: den Zeit-Wortlaut anderer
    Anbieter und die Sekunde des Resets selbst.
Beispiel 3 -> test_ohne_messwert_nur_hinten
    Faengt: ohne Messwert wird ausgeschlossen oder nach fester Frist wieder
    vorn gezogen; eine Bremse ersetzt den Merker ohne Ende. Faengt nicht: wann
    der Anbieter wirklich auffuellt.
Beispiel 4 -> test_gelungener_lauf_loescht_merker
    Faengt: ein gelungener Lauf laesst den Merker stehen, loescht fremde Konten
    oder die Meldefelder, oder schlaegt eine Absage unter den Endbefunden.
    Faengt nicht: ob der echte Lauf seinen Befund so liefert.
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
import modellkarte as mk  # noqa: E402
import pruefer_rotation as pr  # noqa: E402

START: int = 2_000_000_000
MINUTE: int = 60
STUNDE: int = 60 * MINUTE
TAG: int = 24 * STUNDE
KONTO: str = "commandcode"

LEER: str = ('commandcode API error (429): {"message":"You have insufficient credits '
             'to make this request. Please purchase more credits to continue using '
             'the service."}')
BREMSE: str = ("You have insufficient credits to make this request while your other "
               "requests are still running. Please wait for them to finish or purchase "
               "more credits to continue using the service.")
GO_LIMIT: str = "402: Your OpenCode Go limit is used up"

A: tuple[str, str] = ("opencode", "commandcode/deepseek/x")
A_PI: tuple[str, str] = ("pi", "commandcode/qwen/y")
B: tuple[str, str] = ("opencode", "openai/gpt-x")
G: tuple[str, str] = ("opencode", "opencode-go/deepseek-z")
F: tuple[str, str] = ("opencode", "zai-coding-plan/glm-frei")

FAMILIEN: dict[str, str] = {A[1]: "deepseek", A_PI[1]: "alibaba", B[1]: "openai",
                            G[1]: "deepseek", F[1]: "zhipu"}


@pytest.fixture
def welt(monkeypatch, tmp_path):
    uhr: dict[str, float] = {"t": float(START)}
    stand: dict = {"lesbar": True, "zeilen": []}
    pfad: str = str(tmp_path / "rotation.json")

    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(uhr["t"], tz)

    def lesen(**kwargs):
        if not stand["lesbar"]:
            raise OSError("Orca-Stand nicht erreichbar")
        return dict(lesbar=True, hinweis="", konten=[],
                    anbieter=list(stand["zeilen"]), kurze_fenster=[])

    karte: dict = {p: dict(freigabe={"bau", "pruefung"}, basismodell=p[1])
                   for p in (A, A_PI, B, G, F)}
    monkeypatch.setattr(time, "time", lambda: uhr["t"])
    monkeypatch.setattr(ks, "datetime", Uhr)
    monkeypatch.setenv(pr.SPEICHER_ENV, pfad)
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(ks, "lesen", lesen)
    monkeypatch.setattr(mr, "hersteller", lambda m: (FAMILIEN.get(str(m)), "test"))
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(gc, "_pruef_beleg", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a, **kw: karte)
    # Merker pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {p: set(v["freigabe"]) for p, v in karte.items()})
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    return dict(uhr=uhr, stand=stand, pfad=pfad, ordner=tmp_path)


def zeile(anbieter, prozent, stand_t, reset_t):
    """Eine Messzeile wie vom Leser: Zahl, Messzeit und Reset (Unix-Zeit)."""
    return dict(anbieter=anbieter, fenster="Woche", prozent=prozent,
                stand=datetime.fromtimestamp(stand_t, timezone.utc).isoformat(),
                reset=datetime.fromtimestamp(reset_t, timezone.utc).isoformat())


def absage(paar, text):
    cli, model = paar
    return dict(
        cli=cli, model=model, adapter_exit=1, returncode=1, verdict=None,
        raw_output="", note="", stderr_tail="", abbruch_beleg="",
        abbruch_grund=("pi_assistant_error" if cli == "pi"
                       else "opencode_strukturierter_fehler"),
        strukturierter_fehler_art="provider", strukturierter_fehler_text=text)


def erfolg(paar, verdict="GO"):
    cli, model = paar
    return dict(cli=cli, model=model, adapter_exit=0, returncode=0, verdict=verdict,
                raw_output="fertig", note="", stderr_tail="", abbruch_beleg="",
                abbruch_grund="")


def melde(welt, findings, verworfen=None):
    """Befunde ueber den echten Schreibweg melden."""
    meldungen: list[str] = []
    gc._merke_kontingent_sperren(findings, verworfen, pfad=welt["pfad"],
                                 melder=meldungen.append, jetzt=welt["uhr"]["t"])
    return meldungen


def merke(welt, paar, text):
    return melde(welt, [absage(paar, text)])


def wahlen(welt, pool):
    """{weg: (geordnete Paare, statistik)} ueber die beiden Listen-Wege."""
    def quelle():
        return [dict(cli=c, model=m) for c, m in pool]

    ergebnis: dict = {}
    statistik: dict = {}
    meldungen: list[str] = []
    liste = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=quelle, rotation_pfad=welt["pfad"],
        statistik=statistik, melder=meldungen.append)
    ergebnis["pruefer-wahl"] = ([(k["cli"], k["model"]) for k in liste], statistik)
    for rolle in ("pruefer", "bauer"):
        statistik = {}
        liste = es.kandidaten(
            rolle, (), kandidaten_fn=quelle, rotation_pfad=welt["pfad"],
            freigabe_fn=lambda *a: (True, ""), statistik=statistik,
            melder=meldungen.append)
        ergebnis["eskalation-" + rolle] = ([(k["cli"], k["model"]) for k in liste],
                                           statistik)
    return ergebnis


def bauwahl(welt, pool):
    """`waehle("bauer")` mit demselben Stand, den die Listen-Wege lesen."""
    stand: dict = dict(lesbar=welt["stand"]["lesbar"],
                       hinweis="" if welt["stand"]["lesbar"] else "nicht erreichbar",
                       konten=[], anbieter=list(welt["stand"]["zeilen"]),
                       kurze_fenster=[])
    meldungen: list[str] = []
    return es.waehle(
        "bauer", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in pool],
        kontingent=stand, rotation_pfad=welt["pfad"], melder=meldungen.append)


def pruefe_reihe(welt, pool, erwartet, lage):
    """Jeder Weg liefert genau diese Reihe; `waehle` zieht ihren ersten Platz."""
    for weg, (paare, statistik) in wahlen(welt, pool).items():
        assert paare == erwartet, (lage, weg)
        assert not statistik.get("kontingent_leer"), (lage, weg)
    wahl = bauwahl(welt, pool)
    assert (wahl.cli, wahl.model) == erwartet[0], (lage, "waehle-bauer")


def test_messung_mit_rest_schlaegt_absage(welt):
    """Beispiel 1: juengere Messung mit Rest -> ohne Wartezeit an alter Stelle."""
    faelle = ((A, LEER, "Command Code"), (G, GO_LIMIT, "opencode-go"))
    for nummer, (paar, text, anbieter) in enumerate(faelle):
        welt["pfad"] = str(welt["ordner"] / ("rest-%d.json" % nummer))
        welt["uhr"]["t"] = START
        pool: list[tuple[str, str]] = [paar, F]
        welt["stand"]["zeilen"] = [zeile(anbieter, 40, START + 30, START + 5 * TAG)]
        # Gegenprobe: ohne Merker steht das Paar vorn.
        welt["uhr"]["t"] = START + MINUTE
        pruefe_reihe(welt, pool, [paar, F], (anbieter, "ohne Merker"))

        welt["uhr"]["t"] = START
        merke(welt, paar, text)
        welt["uhr"]["t"] = START + MINUTE
        pruefe_reihe(welt, pool, [paar, F], (anbieter, "Messung nach Absage"))
        pruefe_reihe(welt, [paar], [paar], (anbieter, "nur dieses Konto"))

        # Gegenfall: die Messung ist aelter als die Absage.
        welt["stand"]["zeilen"] = [
            zeile(anbieter, 40, START - 30 * MINUTE, START + 5 * TAG)]
        pruefe_reihe(welt, pool, [F, paar], (anbieter, "Messung vor Absage"))
        pruefe_reihe(welt, [paar], [paar], (anbieter, "alt, sonst niemand"))


def test_messung_leer_bestimmt_rueckkehr(welt):
    """Beispiel 2: gemessen leer -> bis genau zum gemessenen Reset draussen."""
    pool: list[tuple[str, str]] = [A, A_PI, B]
    reset: int = START + 5 * TAG
    ohne_merker: list[tuple[str, str]] = wahlen(welt, pool)["pruefer-wahl"][0]
    assert set(ohne_merker) == set(pool)
    merke(welt, A, LEER + " Resets in 9 days")
    welt["uhr"]["t"] = START + MINUTE
    welt["stand"]["zeilen"] = [zeile("Command Code", 100, START + 30, reset)]

    for weg, (paare, statistik) in wahlen(welt, pool).items():
        assert paare == [B], weg
        leer = statistik.get("kontingent_leer", [])
        assert {(e[0], e[1]) for e in leer} == {A, A_PI}, weg
        for eintrag in leer:
            assert ks.zeitpunkt(eintrag[3]).timestamp() == reset, (weg, eintrag)
    wahl = bauwahl(welt, pool)
    assert (wahl.cli, wahl.model) == B
    wahl = bauwahl(welt, [A, A_PI])
    assert wahl.model is None
    assert wahl.kontingent_bis.timestamp() == reset
    # Die Vorbedingung ist echt: der Merker traegt die laengere Anbieterzeit.
    assert pr.lies_sperren(welt["pfad"])[KONTO]["bis"] == START + 9 * TAG

    welt["uhr"]["t"] = START + STUNDE
    welt["stand"]["zeilen"] = [
        zeile("Command Code", 40, START + STUNDE - MINUTE, reset)]
    pruefe_reihe(welt, pool, ohne_merker, "naechste Messung zeigt Rest")

    # Grenze: dieselbe Leermessung vor und nach dem Reset (hoechstens 24 h alt).
    welt["stand"]["zeilen"] = [
        zeile("Command Code", 100, reset - STUNDE, reset)]
    welt["uhr"]["t"] = reset - MINUTE
    for weg, (paare, statistik) in wahlen(welt, pool).items():
        assert paare == [B], ("vor dem Reset", weg)
    assert bauwahl(welt, [A, A_PI]).model is None
    welt["uhr"]["t"] = reset + MINUTE
    # Der laengere Merker darf nach hinten stellen, daher keine Reihenfolge.
    for weg, (paare, statistik) in wahlen(welt, pool).items():
        assert sorted(paare) == sorted(pool), ("nach dem Reset", weg)
        assert not statistik.get("kontingent_leer"), ("nach dem Reset", weg)
    wahl = bauwahl(welt, [A, A_PI])
    assert (wahl.cli, wahl.model) in (A, A_PI), "nach dem Reset, waehle-bauer"


def test_ohne_messwert_nur_hinten(welt):
    """Beispiel 3: ohne Messwert und Rueckkehrzeit hinten, nie draussen."""
    for lage in ("unlesbar", "ohne-zahl"):
        welt["pfad"] = str(welt["ordner"] / (lage + ".json"))
        welt["uhr"]["t"] = START
        welt["stand"].update(lesbar=True, zeilen=[])
        pruefe_ohne_messwert(welt, lage)


def pruefe_ohne_messwert(welt, lage):
    """Ein Durchgang fuer Stand unlesbar oder ohne Zahl."""
    pool: list[tuple[str, str]] = [A, F]

    def messen():
        if lage == "unlesbar":
            welt["stand"]["lesbar"] = False
        else:
            jetzt: float = welt["uhr"]["t"]
            welt["stand"]["zeilen"] = [
                zeile("Command Code", None, jetzt, jetzt + 5 * TAG)]

    messen()
    pruefe_reihe(welt, pool, [A, F], "ohne Merker")
    merke(welt, A, LEER)
    for abstand in (MINUTE, 4 * STUNDE, 3 * TAG):
        welt["uhr"]["t"] = START + abstand
        messen()
        pruefe_reihe(welt, pool, [F, A], abstand)
        pruefe_reihe(welt, [A], [A], (abstand, "sonst niemand"))
        eintrag = pr.lies_sperren(welt["pfad"]).get(KONTO)
        assert eintrag is not None, abstand
        assert eintrag["bis"] is None, abstand
        assert eintrag["seit"] == START, abstand

    # Eine spaetere Bremse ersetzt den Merker ohne Ende nicht.
    merke(welt, A, BREMSE)
    welt["uhr"]["t"] += STUNDE
    messen()
    pruefe_reihe(welt, pool, [F, A], "nach der Bremse")

    # Mit Anbieterzeit: bis dahin hinten, danach frei.
    welt["pfad"] = str(welt["ordner"] / (lage + "-anbieterzeit.json"))
    welt["uhr"]["t"] = START
    merke(welt, A, LEER + " Resets in 5 days")
    assert pr.lies_sperren(welt["pfad"])[KONTO]["bis"] == START + 5 * TAG
    for abstand in (MINUTE, 3 * TAG, 5 * TAG - MINUTE):
        welt["uhr"]["t"] = START + abstand
        messen()
        pruefe_reihe(welt, pool, [F, A], ("Anbieterzeit", abstand))
        pruefe_reihe(welt, [A], [A], ("Anbieterzeit", abstand, "sonst niemand"))
    welt["uhr"]["t"] = START + 5 * TAG + MINUTE
    messen()
    pruefe_reihe(welt, pool, [A, F], "Anbieterzeit vorbei")


def test_gelungener_lauf_loescht_merker(welt):
    """Beispiel 4: Erfolg auf dem Konto -> Merker weg, alte Stelle."""
    pool: list[tuple[str, str]] = [A, F]
    welt["stand"]["lesbar"] = False
    faelle = (
        ("Pruef-Erfolg", [erfolg(A)], None),
        ("Bau-Erfolg ohne Verdikt", [erfolg(A, None)], None),
        ("anderer Zugang desselben Kontos", [erfolg(A_PI)], None),
        ("Erfolg nach verworfener Absage", [erfolg(A)], [absage(A, LEER)]),
    )
    for nummer, (lage, findings, verworfen) in enumerate(faelle):
        welt["pfad"] = str(welt["ordner"] / ("erfolg-%d.json" % nummer))
        welt["uhr"]["t"] = START
        merke(welt, A, LEER)
        welt["uhr"]["t"] = START + MINUTE
        gemeldet = pr.lies_sperren(welt["pfad"])[KONTO]["gemeldet"]

        melde(welt, [erfolg(F)])
        assert KONTO in pr.lies_sperren(welt["pfad"]), (lage, "fremdes Konto")
        pruefe_reihe(welt, pool, [F, A], (lage, "Erfolg auf anderem Konto"))

        melde(welt, findings, verworfen)
        assert KONTO not in pr.lies_sperren(welt["pfad"]), lage
        alles = pr.lies_sperren(welt["pfad"], auch_abgelaufene=True)
        assert alles[KONTO]["gemeldet"] == gemeldet, (lage, "Meldefeld")
        pruefe_reihe(welt, pool, [A, F], (lage, "wieder an alter Stelle"))

    welt["pfad"] = str(welt["ordner"] / "absage-gilt.json")
    melde(welt, [erfolg(A), absage(A_PI, LEER)])
    assert KONTO in pr.lies_sperren(welt["pfad"]), "Absage unter den Endbefunden gilt"
