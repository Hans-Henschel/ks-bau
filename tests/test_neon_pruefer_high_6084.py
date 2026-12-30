"""#6084 E1: Neon prueft auf der Stufe der Modell-Karte, sonst laeuft er auf medium.

Naechster vorhandener Test: tests/test_neon_nur_medium.py (#5420, Neon ueberall
medium). Er kennt keine Aufgabe und keine Tabelle E; nur diese Datei faengt, dass
ein Pruef-Lauf eine andere Stufe bekommt als jeder andere Lauf.

Beispiel -> Test:

1. `test_adapter_pruefer_laeuft_high`
   Faengt: Adapter-Eingang ohne `--aufgabe pruefung`; Start, Bericht oder
   Mitschrift-Felder nennen medium; `gegencheck.run_adapter` reicht die Aufgabe
   nicht durch; ein gesetzter oder automatisch gewaehlter Pruefer kommt als
   medium heraus.
   Faengt nicht: was agy wirklich als Stufe faehrt; ob die Mitschrift geschrieben
   wird (braeuchte Netz); Pruefer-Wege, die weder `run_adapter` noch
   `waehle_pairing` nehmen.
2. `test_adapter_sonst_bleibt_medium`
   Faengt: die Pruef-Stufe gilt auch ohne Aufgabe (Lauf-Rolle oder `--anlass`
   als heimlicher Ausloeser).
   Faengt nicht: Bauer-Wahl und fester Bau-Weg (tests/test_neon_nur_medium.py).
3. `test_karten_zeile_bestimmt_stufe`
   Faengt: die eingetragene Zeile der echten Karte wirkt nicht (ohne Zeile:
   medium); Stufe fest im Code statt aus Tabelle E; kaputte Tabelle E wird still
   zu medium; die Karte wirkt auch auf Laeufe ohne Aufgabe.
   Faengt nicht: welche Stufe in der echten Karte stehen soll; Wechsel der Karte
   in einem laufenden Prozess ohne Verwerfen des Zwischenspeichers.

Die Einstellung ist ohne Test-Aenderung umstellbar: Beispiel 1 und 2 arbeiten auf
einer Karten-Kopie mit der high-Zeile; die echte Karte liest nur Beispiel 3 und
erwartet genau das, was dort steht.

Ersetzt wird nur an Systemgrenzen (V4): Programmsuche, Prozessstart, Verteiler,
agy-Arbeitsordner-Haken; Rotations-Speicher liegt in tmp_path. Kein Netz, kein
Modell-Lauf.
"""
import json
import types

import pytest

import cli_adapter as ca
import gegencheck as gc
import model_registry as mr
import pruefer_rotation as pr
import verteiler

_LOW = "agy/gemini-4-neon-low"
_MEDIUM = "agy/gemini-4-neon-medium"
_HIGH = "agy/gemini-4-neon-high"
_DEEPSEEK = {"cli": "opencode", "model": "opencode-go/deepseek-v4.1-flash"}
_GPT = "openai/gpt-6.1-sol"
_ECHTE_KARTE = mr._kartentabellen._REFERENZ_PFAD
_MIT_TRACE = ca._mit_trace
_KOPF = "| basismodell | aufgabe | startet_als | beleg |"


@pytest.fixture(autouse=True)
def _grenzen(tmp_path, monkeypatch):
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "vermerk.json"))
    # Der Adapter verlangt einen Papier-Ordner; nie den echten des Tickets.
    (tmp_path / "papier").mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path / "papier"))
    monkeypatch.setattr(verteiler, "aktiv", lambda: False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    # Ohne Haken fragt der Pruef-Zweig kein git (sonst Kindprozesse).
    monkeypatch.setattr(ca, "_agy_haken_aktiv", lambda *a, **k: (False, "Test"))
    monkeypatch.setattr(mr, "_KARTENLISTEN", None)


def _starte(tmp_path, monkeypatch, capsys, modell, *zusatz):
    """Echter Adapter-Eingang: (Start-argv, Bericht, Mitschrift-Felder)."""
    starts: list = []
    felder: list = []

    def spawn(argv, text, timeout, **kw):
        starts.append(list(argv))
        return "", "", 0

    def mitschrift(fn, args):
        felder.append(ca._trace_felder(args))
        return _MIT_TRACE(fn, args)

    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_mit_trace", mitschrift)  # Spion, ruft das Original
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Sag hallo.\n", encoding="utf-8")
    argv: list = ["run", "--cli", "agy", "--model", modell, "--prompt-file", str(prompt),
                  "--set-id", "ticket-9001", "--welle-id", "TEST-neon", *zusatz]
    try:
        ca.main(argv)
    except SystemExit as exc:
        pytest.fail("Adapter-Eingang bricht ab (Exit %s) bei %s: %s"
                    % (exc.code, list(zusatz), capsys.readouterr().err[-400:]))
    aus = capsys.readouterr()
    assert len(starts) == 1, aus.err
    assert len(felder) == 1, aus.err
    bericht: dict = json.loads(aus.out.strip().splitlines()[-1])
    return starts[0], bericht, felder[0]


def _assert_stufe(lauf, erwartet):
    """Start, Bericht und Mitschrift nennen denselben Namen und keine andere Stufe."""
    start, bericht, felder = lauf
    stufe: str = erwartet.rpartition("-")[2]
    assert start[start.index("--model") + 1] == erwartet.partition("/")[2], start
    assert "--effort" not in start or start[start.index("--effort") + 1] == stufe, start
    assert bericht["model"] == erwartet
    assert felder["model"] == erwartet
    assert felder.get("effort", stufe) == stufe, felder


def _adapter_aufruf_des_pruefers(tmp_path, monkeypatch, pruef_art):
    """argv, das `gegencheck.run_adapter` baut; nur der Prozessstart ist ersetzt."""
    aufrufe: list = []

    def warte(argv, puls_datei, **kw):
        aufrufe.append(list(argv))
        return 0, "{}", ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    prompt = tmp_path / "pruefauftrag.txt"
    prompt.write_text("Bitte pruefen.\n", encoding="utf-8")
    gc.run_adapter("agy", _HIGH, prompt, 5, pruef_art=pruef_art)
    assert len(aufrufe) == 1
    return aufrufe[0]


_FORMEN = (
    ("agy/gemini-4-neon-low", None),
    ("agy/gemini-4-neon-medium", None),
    ("agy/gemini-4-neon-medium", "medium"),
    ("agy/gemini-4-neon-high", None),
    ("agy/gemini-4-neon-high", "medium"),
    ("agy/gemini-4-neon", None),
    ("agy/gemini-4-neon", "medium"),
    ("gemini-4-neon-low", "medium"),
    ("Agy/Gemini-4-Neon-XHigh", "medium"),
)


def _neon_zuerst(kandidaten):
    return sorted(kandidaten,
                  key=lambda k: not k["model"].startswith("agy/gemini-4-neon"))


def _pruefer_wege(tmp_path, monkeypatch):
    """`run_adapter` und `waehle_pairing`: unabhaengig von der Schreibweise."""
    for pruef_art in ("plan", "kontra", "smoke", None):
        argv = _adapter_aufruf_des_pruefers(tmp_path, monkeypatch, pruef_art)
        assert "--aufgabe" in argv, (pruef_art, argv)
        assert argv[argv.index("--aufgabe") + 1] == "pruefung", (pruef_art, argv)

    gesetzt, _quelle, _reserve = gc.waehle_pairing(
        "claude", {0: ("agy", _LOW)},
        kandidaten_fn=lambda: [{"cli": "agy", "model": _LOW}, dict(_DEEPSEEK)],
        reserve_fn=lambda: [], rotation_pfad=str(tmp_path / "rotation.json"),
        melder=lambda t: None)
    assert gesetzt[0] == ("agy", _HIGH), gesetzt

    neons: list = [{"cli": "agy", "model": m} for m in (_LOW, _MEDIUM, _HIGH)]
    gewaehlt, _quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: neons + [dict(_DEEPSEEK)],
        reserve_fn=lambda: [], sortier_fn=_neon_zuerst, pruef_art="plan",
        rotation_pfad=str(tmp_path / "rotation-wahl.json"), melder=lambda t: None)
    assert gewaehlt[0] == ("agy", _HIGH), gewaehlt


@pytest.mark.parametrize("modell, effort", _FORMEN)
def test_adapter_pruefer_laeuft_high(tmp_path, monkeypatch, capsys, modell, effort):
    _setze_karte(tmp_path, monkeypatch, [_zeile(_HIGH)])
    zusatz: list = ["--aufgabe", "pruefung", "--lauf-rolle", "pruefer-plan"]
    if effort:
        zusatz += ["--effort", effort]

    lauf = _starte(tmp_path, monkeypatch, capsys, modell, *zusatz)

    _assert_stufe(lauf, _HIGH)
    if effort:
        assert lauf[2].get("effort") == "high", lauf[2]

    if (modell, effort) == _FORMEN[0]:
        _pruefer_wege(tmp_path, monkeypatch)


@pytest.mark.parametrize("zusatz", [
    ["--lauf-rolle", "bauer"],
    ["--lauf-rolle", "messung"],
    ["--lauf-rolle", "worker"],
    ["--lauf-rolle", "smoke"],
    ["--lauf-rolle", "pruefer"],
    [],
    ["--anlass", "pruefung"],
    ["--anlass", "pruefung", "--lauf-rolle", "pruefer"],
], ids=["bauer", "messung", "worker", "smoke", "pruefer", "ohne-rolle",
        "anlass-pruefung", "anlass-und-rolle"])
def test_adapter_sonst_bleibt_medium(tmp_path, monkeypatch, capsys, zusatz):
    _setze_karte(tmp_path, monkeypatch, [_zeile(_HIGH)])
    for modell in (_HIGH, _MEDIUM, "gemini-4-neon"):
        lauf = _starte(tmp_path, monkeypatch, capsys, modell, "--effort", "high", *zusatz)
        _assert_stufe(lauf, _MEDIUM)

    # Gegenprobe: medium oben heisst "nicht beim Pruefen", nicht "nie high".
    pruefung = _starte(tmp_path, monkeypatch, capsys, _HIGH, *zusatz,
                       "--aufgabe", "pruefung")
    _assert_stufe(pruefung, _HIGH)


def _zeile(startet_als):
    return "| Gemini 4 Neon | pruefung | %s | Test #6084 |" % startet_als


def _setze_karte(tmp_path, monkeypatch, zeilen, kopf=_KOPF):
    """Kopie der echten Karte; `zeilen` None = ganz ohne Tabelle E."""
    text: list = []
    in_e: bool = False
    for zeile in mr._kartentabellen.lese_zeilen(_ECHTE_KARTE):
        if zeile.startswith("## "):
            in_e = zeile.startswith("## Tabelle E")
        if not in_e:
            text.append(zeile)
    if zeilen is not None:
        text += ["", "## Tabelle E — Start je Aufgabe", "", kopf, "|---|---|---|---|",
                 *zeilen, ""]
    kopie = tmp_path / "karte.md"
    kopie.write_text("\n".join(text) + "\n", encoding="utf-8")
    monkeypatch.setattr(mr._kartentabellen, "_REFERENZ_PFAD", str(kopie))
    monkeypatch.setattr(mr, "_KARTENLISTEN", None)


def _eingetragener_pruefname():
    """Was in der echten Karte in Tabelle E steht; ohne Zeile medium."""
    in_e: bool = False
    for zeile in mr._kartentabellen.lese_zeilen(_ECHTE_KARTE):
        if zeile.startswith("## "):
            in_e = zeile.startswith("## Tabelle E")
        zellen: list = [z.strip() for z in zeile.strip().strip("|").split("|")]
        if in_e and zellen[:2] == ["Gemini 4 Neon", "pruefung"]:
            return zellen[2]
    return _MEDIUM


def test_karten_zeile_bestimmt_stufe(tmp_path, monkeypatch, capsys):
    echt: str = _eingetragener_pruefname()
    _assert_stufe(_starte(tmp_path, monkeypatch, capsys, _HIGH,
                          "--aufgabe", "pruefung"), echt)

    gueltig = types.MappingProxyType({
        "low": ([_zeile(_LOW)], _LOW),
        "zeile-entfernt": ([], _MEDIUM),
        "tabelle-entfernt": (None, _MEDIUM),
        "high": ([_zeile(_HIGH)], _HIGH),
    })
    for lage, (zeilen, erwartet) in gueltig.items():
        _setze_karte(tmp_path, monkeypatch, zeilen)
        pruefung = _starte(tmp_path, monkeypatch, capsys, _HIGH, "--aufgabe", "pruefung")
        _assert_stufe(pruefung, erwartet)
        _assert_stufe(_starte(tmp_path, monkeypatch, capsys, _HIGH), _MEDIUM)
        assert mr.startname("gemini-4-neon", aufgabe="pruefung") == erwartet, lage
        assert mr.startname("gemini-4-neon") == _MEDIUM, lage
        assert mr.startname(_GPT, aufgabe="pruefung") == _GPT, lage
        assert isinstance(mr.startgrund("gemini-4-neon", aufgabe="pruefung"), str), lage

    kaputt = {
        "unbekannter-abrufname": ([_zeile("agy/gemini-4-neon-ultra")], _KOPF),
        "anderes-basismodell": ([_zeile("agy/gemini-3.7-flash-high")], _KOPF),
        "doppelte-zeile": ([_zeile(_HIGH), _zeile(_LOW)], _KOPF),
        "kaputter-kopf": ([_zeile(_HIGH)], "| basismodell | aufgabe | start | beleg |"),
    }
    for lage, (zeilen, kopf) in kaputt.items():
        _setze_karte(tmp_path, monkeypatch, zeilen, kopf)
        try:
            name = mr.startname(_HIGH, aufgabe="pruefung")
        except mr._kartentabellen.ModellkarteError:
            continue
        pytest.fail("Kaputte Tabelle E (%s) startet still als %s" % (lage, name))
