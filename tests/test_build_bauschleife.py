#!/usr/bin/env python3
"""Tests fuer die Bau-Weiterzieh-Schleife (W-KONT-BAUSCHLEIFE-1, Fassung F4).

Nahte wie in tests/test_build.py: run_adapter, eskalation.kandidaten,
_bau_karte und _ist_kontingent_ende per monkeypatch; die ECHTE reihum/zieh-
Rotation laeuft ueber einen isolierten Vermerk-Store (Env
KS_PRUEFER_ROTATION). Nie echte Registry-Laeufe, nie die echte
Merkzettel-Datei, nie die echte Ausfall-Akte (befunde.fuege_ausfall ist
Recorder). KEIN echter Modell-Lauf.

Deckt:
  (a) zwei leere Konten, dann Exit 0 — EIN Aufruf, drei Laeufe, Bericht = letztes Paar
  (b) alle Konten leer -> Exit 1, kein_modell_frei, Meldung nennt Konten + Laufzahl
  (c) Ende auch mit scheiterndem Sperr-Schreiben und mit Exit 7 ohne Sperre
  (d) zweiter Zugang desselben Basismodells wird gezogen, wenn nur der erste leer
  (g) --bau-ausschluss wirkt in JEDEM Zug
  (h) andere Exits (1/3/4) loesen kein Weiterziehen aus
  (j) eine Bau-Quittung je Aufruf, mit dem zuletzt gezogenen Paar
  (n) Korrektur F4 — laut statt still: leer MIT Schreiben -> IMMER
      weitergezogen, der Folge-Auftrag traegt den Hinweis-Block (Vorgaenger in
      Reihenfolge, laut git veraenderte Pfade, ohne Gewaehr); auch das per
      --bau-ausschluss konto= uebergebene Paar ist Vorgaenger (Art modell
      nicht); Pfadliste nicht bestimmbar -> Hinweis-Zeile, kein Halt; Vermerk
      "nach leerem Konto weitergezogen, n Vorgaenger" auf stderr bei jedem
      Ausgang und in der Akten-Zeile jedes Zugs mit Vorgaengern; ohne leeres
      Konto Auftrag byte-gleich; fester Weg ohne Block, ohne Messung, Exit 7
  (k) Ende-zu-Ende wie der Operator: Wegwerf-Repo, --out-dir = Repo-Wurzel,
      Logs unter _runtime/ — weitergezogen bis 'kein Konto frei';
      auch wenn die Attrappe eine echte Datei schreibt
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

# Wie tests/test_build.py: die Ausfall-Akte auf einen Wegwerf-Ort umlenken,
# damit der Standalone-Lauf die versionierte Datei NIE anfasst. Ist
# KS_BEFUNDE_DIR schon (von conftest) gesetzt, wird er uebernommen.
import befunde  # noqa: E402
if not os.environ.get("KS_BEFUNDE_DIR"):
    _tmp = tempfile.mkdtemp(prefix="build_schleife_befunde_")
    (Path(_tmp) / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "## Die bekannten Fehlerbilder\n\n**A · Test**\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Grund |\n|---|---|---|---|---|\n", encoding="utf-8")
    (Path(_tmp) / "MEMO_Bau-Fehlerbilder.md").write_text(
        "## 1 · Test\n",
        encoding="utf-8")
    os.environ["KS_BEFUNDE_DIR"] = _tmp
_BEF_DIR = Path(os.environ["KS_BEFUNDE_DIR"])
befunde.REPO = _BEF_DIR
befunde.AUSFALL = _BEF_DIR / "MEMO_Pruefer-Ausfaelle.md"
befunde.FEHLERBILDER = _BEF_DIR / "MEMO_Bau-Fehlerbilder.md"
befunde.AUSFALL_ARCHIV = _BEF_DIR / "ARCHIV_Pruefer-Ausfaelle.md"

import eskalation  # noqa: E402
import model_registry  # noqa: E402
import pruefer_rotation  # noqa: E402

try:
    import pytest
except ImportError:  # Standalone-Lauf ohne pytest (siehe __main__ unten)
    pytest = None

mark = pytest.mark if pytest is not None else types.SimpleNamespace(schwer=lambda **_: None)  # ohne pytest: Marke wirkungslos
pytestmark = mark.schwer(
    warum_nicht_leichter="build.py wird als Kindprozess mit Wegwerf-git-Repo gestartet (Quittung mit letztem Paar, Operator-Lauf mit lauf.log); die Rotation ueber den echten Prozess-Start gibt es nur im Kindprozess",
    zustaendig="W-KONT-BAUSCHLEIFE-1",
)


def _live_konto_da():
    """Der build.py-Unterprozess liest `opencode models` und den Katalog selbst
    (model_registry._opencode_bin / KATALOG_PFAD) — ohne beides keine Rotation."""
    try:
        return (model_registry._opencode_bin() is not None
                and Path(model_registry.KATALOG_PFAD).expanduser().is_file())  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Tests, OSError gefangen
    except OSError:
        return False


_LIVE_KONTO_GRUND = ("bewusst: braucht das Live-Konto (opencode im PATH und Katalog "
                     "~/.cache/opencode/models.json); auf dem Runner nicht vorhanden")
_braucht_live_konto = (
    pytest.mark.nur_lokal("opencode-Konto und Katalog")
    if pytest is not None else (lambda fn: fn))


def live_konto():
    if not _live_konto_da():
        pytest.skip(_LIVE_KONTO_GRUND)


if pytest is not None:
    live_konto = pytest.fixture(live_konto)


def _envelope(files):
    inner = json.dumps({"files": files})
    return "%s\n%s\n%s\n" % (build.BUILD_BEGIN, inner, build.BUILD_END)


_KONTINGENT_RES = {
    "adapter_exit": 1, "returncode": None, "error": "",
    "abbruch_grund": "kontingent_erschoepft", "raw_output": "",
    # Belegzeile aus dem echten Anbieter-Kanal (level=ERROR + error.error=),
    # damit ist_anbieter_absage die Sperre versucht (Test c, Teil 1).
    "abbruch_beleg": "level=ERROR error.error=quota_exhausted — Konto leer",
    "kontingent": True,  # Test-Flag, gelesen vom _ist_kontingent_ende-Stand-in
}

_ERFOLG_RES = {
    "adapter_exit": 0, "returncode": 0, "error": "",
    "abbruch_grund": None, "raw_output": _envelope([{"path": "neu.txt"}]),
}

_KONT = dict(_KONTINGENT_RES)
_KONT_ERFOLG = dict(_ERFOLG_RES)
_AUFTRAG = "Baue eine Datei.\n"
_UEBERSCHRIFT = "## HINWEIS — Vorgaenger am leeren Konto abgebrochen"


def _k(cli, model, konto=None, basis=None, gesperrt=0):
    """(Kandidat, Karten-Eintrag); konto=None -> ohne Konto-Feld (Sicherungs-
    Fall fuer die benutzt-Menge), basis=None -> Basismodell = model."""
    kandidat = {"cli": cli, "model": model, "rang_gesperrt": gesperrt,
                "familie": "test", "konto": konto}
    if konto is not None:
        kandidat["konto"] = konto
    return kandidat, {"freigabe": frozenset({"bau"}),
                      "basismodell": basis if basis is not None else model}


def _pool(*eintraege):
    pool, karte = [], {}
    for k, v in eintraege:
        pool.append(k)
        karte[(k["cli"], k["model"])] = v
    return pool, karte


def _lauf(monkeypatch, tmp_path, pool, karte, ergebnisse, *,
          wahl_bericht=None, felder=None, modellwahl="bauer", model=None,
          sperre_scheitert=False, ohne_sperre=False,
          welle_id=None, set_id=None, out_dir=None, sperre_versuche=None,
          kontingent_grund="konto leer (Attrappe)", prompts=None):
    """Ein cmd_build mit programmierbarem Lauf-Ablauf.

    Rueckgabe (code, laeufe, stderr, stdout_text, berichte, ausfall_zeilen):
    laeufe = (cli, model) je Adapter-Aufruf; berichte = Wahl-Bericht-Inhalt
    JE ZUG (beim jeweiligen Lauf gelesen); ausfall_zeilen = Recorder von
    befunde.fuege_ausfall. `prompts` (Liste, optional): der Auftragstext je
    Zug, gelesen aus der Prompt-Datei, die build.py dem Adapter gibt."""
    laeufe, berichte, ausfall = [], [], []
    if out_dir is None:
        out_dir = tmp_path / "ziel"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    auftrag = tmp_path / "auftrag.txt"
    auftrag.write_bytes(_AUFTRAG.encode("utf-8"))

    def fake_kandidaten(rolle, *a, **kw):
        assert rolle == "bauer", rolle
        # 6a/#6084: Kandidaten tragen den wirksamen Rang, auch bei Testordnung.
        return [dict(k, rang_sperre=pruefer_rotation.sperr_rang(k["konto"], kw["_sperren"]))
                for k in pool]

    zustand = {"idx": 0}

    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        laeufe.append((cli_, model_))
        if prompts is not None:
            prompts.append(Path(prompt_file).read_text(encoding="utf-8"))
        i = zustand["idx"]
        zustand["idx"] += 1
        ergebnis = dict(ergebnisse[i] if i < len(ergebnisse) else ergebnisse[-1])
        for rel in ergebnis.pop("schreibe", ()):
            ziel = out_dir / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text("gebaut von %s/%s\n" % (cli_, model_), encoding="utf-8")
        if wahl_bericht is not None:
            p = Path(wahl_bericht)
            berichte.append(json.loads(p.read_text(encoding="utf-8"))
                            if p.exists() else None)
        return dict(ergebnis, cli=cli_, model=model_)

    def fake_kontingent(res):
        return ((True, kontingent_grund) if res.get("kontingent")
                else (False, ""))

    # 4b: die Wahl liest die kanonische Karte, nicht mehr build._bau_karte.
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
    monkeypatch.setattr(eskalation, "kandidaten", fake_kandidaten)
    monkeypatch.setattr(build, "run_adapter", fake_run_adapter)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    monkeypatch.setattr(build, "_ist_kontingent_ende", fake_kontingent)
    monkeypatch.setattr(befunde, "fuege_ausfall",
                        lambda **kw: ausfall.append(kw) or 0)
    if sperre_scheitert:
        # Realistischer Ausfall: merke_sperre scheitert fail-soft (kein Abbruch),
        # genau wie bei einem unbeschreibbaren Vermerk-Store.
        def _scheiternde_sperre(konto, **kw):
            if sperre_versuche is not None:
                sperre_versuche.append(konto)
            return False, None

        monkeypatch.setattr(pruefer_rotation, "merke_sperre",
                            _scheiternde_sperre)
    if ohne_sperre:
        monkeypatch.setattr(build, "_merke_bau_kontingent", lambda res: None)
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV,
                       str(tmp_path / "vermerk.json"))
    monkeypatch.setenv("KS_FAKE_CLI", "1")
    # Der Riegel liest nun den Snapshot statt eines vorgerechneten Rang-Felds.
    for k in pool:
        if k["rang_gesperrt"]:
            pruefer_rotation.merke_sperre(k["konto"], grund="Test", beleg="Test")

    args = types.SimpleNamespace(
        cli=None if modellwahl else "opencode", model=model,
        modellwahl=modellwahl, task_file=str(auftrag), out_dir=str(out_dir),
        effort=None, timeout=5, bau_ausschluss=None,
        wahl_bericht=wahl_bericht, welle_id=welle_id, set_id=set_id)
    for _feld, _wert in (felder or {}).items():
        setattr(args, _feld, _wert)
    ausgabe, fehler = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(fehler):
        code = build.cmd_build(args)
    return (code, laeufe, fehler.getvalue(), ausgabe.getvalue(), berichte,
            ausfall)


def _vermerk_zeile(n):
    return "[build:modellwahl] nach leerem Konto weitergezogen, %d Vorgaenger.\n" % n


def _auftrag_ohne_block(out_dir):
    """Der Auftragstext, wie ihn build.py ohne Vorgaenger baut (byte-gleich zu
    vor der Welle): Auftrag + Format-Anweisung."""
    return _AUFTRAG + build.format_instruction(Path(str(out_dir)))


# --------------------------------------------------------------------------- #
# (a) Weiterziehen: zwei leere Konten, dann Erfolg — EIN Aufruf, drei Laeufe.
# --------------------------------------------------------------------------- #
def test_a_zwei_leere_konten_dann_erfolg_ein_aufruf_drei_laeufe(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("opencode", "konto-b/m2", konto="konto-b"),
        _k("claude", "konto-c/m3", konto="konto-c"),
    )
    bericht_pfad = tmp_path / "wahl.json"
    code, laeufe, stderr, out, berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT), dict(_KONT_ERFOLG)],
        wahl_bericht=str(bericht_pfad))
    assert code == build.EX_OK, code
    assert len(laeufe) == 3, laeufe
    assert laeufe[0] == ("opencode", "konto-a/m1"), laeufe
    assert laeufe[1] == ("opencode", "konto-b/m2"), laeufe
    assert laeufe[2] == ("claude", "konto-c/m3"), laeufe
    # EINE stderr-Zeile je Wechsel, mit Modell und Konto.
    assert stderr.count("[build:modellwahl] WECHSEL:") == 2, stderr
    assert "konto-a/m1" in stderr and "konto-a" in stderr, stderr
    assert "konto-b/m2" in stderr and "konto-b" in stderr, stderr
    # Das Gedaechtnis wirkt laut (Melder-Zeile je gefiltertem Zug).
    assert stderr.count(
        "Kandidat(en) fallen weg: Konto in diesem Aufruf leer gemeldet") == 2, stderr
    # Wahl-Bericht je Zug neu gezogen, einschliesslich des zu DIESEM Paar
    # gehoerenden Grundes (4d); kein Wegfiltern mitreisender Herkunft.
    assert len(berichte) == 3, berichte
    for bericht, (cli, model) in zip(berichte, laeufe):
        grund = bericht["wahl_grund"]
        assert grund.startswith("Wahl bauer: " + cli + "/" + model + " ")
        assert bericht == {"wahl": "gezogen", "cli": cli,
                           "model": model, "wahl_grund": grund}, bericht
    assert json.loads(bericht_pfad.read_text(encoding="utf-8")) == berichte[-1]
    # stdout-JSON traegt das zuletzt gezogene Paar.
    report = json.loads(out)
    assert report["cli"] == "claude" and report["model"] == "konto-c/m3", report
    # Vermerk-Zeile bei Erfolg nach Weiterziehen, genau einmal, am Ende.
    assert stderr.count(_vermerk_zeile(2)) == 1, stderr
    assert stderr.endswith(_vermerk_zeile(2)), stderr[-400:]


def test_a2_modellwahl_ohne_leeres_konto_bleibt_ein_lauf(tmp_path, monkeypatch):
    """Byte-gleich nach aussen: kein leeres Konto -> ein Lauf, kein WECHSEL,
    KEIN Hinweis-Block (Auftragstext byte-gleich), KEINE Vermerk-Zeile."""
    pool, karte = _pool(_k("opencode", "konto-a/m1", konto="konto-a"))
    prompts = []
    code, laeufe, stderr, out, berichte, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT_ERFOLG)],
        prompts=prompts)
    assert code == build.EX_OK, code
    assert laeufe == [("opencode", "konto-a/m1")], laeufe
    assert "WECHSEL" not in stderr, stderr
    assert "[build:modellwahl] Rotation gezogen: opencode / konto-a/m1" in stderr
    assert json.loads(out)["model"] == "konto-a/m1"
    assert prompts == [_auftrag_ohne_block(tmp_path / "ziel")], prompts
    assert "weitergezogen" not in stderr, stderr
    assert ausfall == [], ausfall


# --------------------------------------------------------------------------- #
# (b) Ende "kein Konto mehr frei": Exit 1, kein_modell_frei, Konten + Laufzahl.
# --------------------------------------------------------------------------- #
def test_b_alle_konten_leer_ende_kein_konto_mehr_frei(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("claude", "konto-b/m2", konto="konto-b"),
    )
    bericht_pfad = tmp_path / "wahl.json"
    code, laeufe, stderr, _out, _berichte, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT)], wahl_bericht=str(bericht_pfad))
    assert code == build.EX_RUN_ERROR, code
    assert len(laeufe) == 2, laeufe  # Laeufe = Zahl der Konten
    assert "kein bau-faehiges Modell frei" in stderr, stderr
    assert ("In diesem Aufruf leer gemeldete Konten: konto-a, konto-b — "
            "nach 2 Modell-Lauf/Laeufen.") in stderr, stderr
    # #6084 W-MW-12c: eigenes Auftragsgedaechtnis bleibt; kein erfundener Reset.
    sperren = pruefer_rotation.sperren_auswerten(
        json.loads((tmp_path / "vermerk.json").read_text(encoding="utf-8")))
    assert all(s["bis"] is None for s in sperren.values())
    assert json.loads(bericht_pfad.read_text(encoding="utf-8")) == {"wahl": "kein_modell_frei"}
    # Je leerem Lauf eine Ausfall-Zeile (Automatik, Recorder) — bei JEDEM.
    assert len(ausfall) == 2, ausfall
    # (n/e) Vermerk-Zeile auch beim Ende "kein Konto frei", zusaetzlich zur
    # Meldung der leeren Konten, nach ihr.
    assert stderr.count(_vermerk_zeile(2)) == 1, stderr
    assert stderr.index("In diesem Aufruf leer gemeldete Konten") < \
        stderr.index(_vermerk_zeile(2)), stderr


def test_b2_erster_zug_nichts_frei_bleibt_byte_gleich(tmp_path, monkeypatch):
    """#6084 W-MW-12c: Merker allein erlaubt den ersten Zug, keine Leer-Meldung."""
    pool, karte = _pool(_k("opencode", "m1", konto="konto-a", gesperrt=1))
    code, laeufe, stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT_ERFOLG)])
    assert code == 0, code
    assert len(laeufe) == 1, laeufe
    assert "kein bau-faehiges Modell frei" not in stderr, stderr
    assert "In diesem Aufruf leer gemeldete Konten" not in stderr, stderr
    assert "weitergezogen" not in stderr, stderr


# --------------------------------------------------------------------------- #
# (c) Das Ende haengt am eigenen Gedaechtnis, nicht an der Sperre.
# --------------------------------------------------------------------------- #
def test_c1_scheiterndes_sperr_schreiben_endet_trotzdem(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("claude", "konto-b/m2", konto="konto-b"),
    )
    versuche = []
    code, laeufe, stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT)],
        sperre_scheitert=True, sperre_versuche=versuche)
    assert code == build.EX_RUN_ERROR, code
    assert len(laeufe) == 2, laeufe
    # Die Sperre wurde je leerem Konto VERSUCHT und scheiterte fail-soft —
    # das Gedaechtnis (leere_konten) fuellte sich trotzdem (weites Signal).
    assert len(versuche) == 2, versuche
    assert ("In diesem Aufruf leer gemeldete Konten: konto-a, konto-b"
            in stderr), stderr


def test_c2_exit7_ohne_sperre_endet_trotzdem(tmp_path, monkeypatch):
    """Weites Signal ohne Merkzettel-Eintrag (B5-Fall, geparkt): der Aufruf
    endet trotzdem — das eigene Gedaechnis traegt das Ende."""
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("claude", "konto-b/m2", konto="konto-b"),
    )
    code, laeufe, stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT)],
        ohne_sperre=True)
    assert code == build.EX_RUN_ERROR, code
    assert len(laeufe) == 2, laeufe
    assert "konto-a, konto-b" in stderr, stderr


# --------------------------------------------------------------------------- #
# (d) Abnahme 4: zweiter Zugang desselben Basismodells wird gezogen.
# --------------------------------------------------------------------------- #
def test_d_zweiter_zugang_gleicher_basismodells_nach_leerem_ersten(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/zugang1", konto="konto-a", basis="gemeinsam"),
        _k("claude", "konto-b/zugang2", konto="konto-b", basis="gemeinsam"),
    )
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT_ERFOLG)])
    assert code == build.EX_OK, code
    # Ohne das leere_konten-Gedaechtnis wuerde der Basismodell-Dedupe den
    # zweiten Zugang fuer immer verdecken — hier rueckt er nach.
    assert laeufe == [("opencode", "konto-a/zugang1"),
                      ("claude", "konto-b/zugang2")], laeufe


def test_d2_benutzt_netz_fehlendes_konto_feld(tmp_path, monkeypatch):
    """Sicherung: Kandidaten OHNE Konto-Feld fallen ueber die benutzten Paare
    raus, nicht ueber die Konten-Menge."""
    pool, karte = _pool(
        _k("opencode", "ohne-konto/m1", konto=None),
        _k("claude", "ohne-konto/m2", konto=None),
    )
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT_ERFOLG)])
    assert code == build.EX_OK, code
    assert laeufe == [("opencode", "ohne-konto/m1"),
                      ("claude", "ohne-konto/m2")], laeufe


# --------------------------------------------------------------------------- #
# (g) --bau-ausschluss wirkt in JEDEM Zug.
# --------------------------------------------------------------------------- #
def test_g_bau_ausschluss_wirkt_in_jedem_zug(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("opencode", "konto-b/m2", konto="konto-b"),
        _k("claude", "konto-c/m3", konto="konto-c"),
    )
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT_ERFOLG)],
        felder={"bau_ausschluss": "modell=opencode:konto-a/m1"})
    assert code == build.EX_OK, code
    # Das ausgeschlossene Basismodell wird in KEINEM Zug gezogen.
    assert laeufe == [("opencode", "konto-b/m2"), ("claude", "konto-c/m3")], laeufe


# --------------------------------------------------------------------------- #
# (h) Andere Exits loesen KEIN Weiterziehen aus.
# --------------------------------------------------------------------------- #
def test_h_andere_exits_brechen_ab(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("claude", "konto-b/m2", konto="konto-b"),
    )
    # Exit 1 ohne Kontingent (Lauf-Fehler).
    lauf_fehler = {"adapter_exit": 1, "returncode": None, "error": "kaputt",
                   "raw_output": ""}
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path / "e1", pool, karte, [lauf_fehler])
    assert code == build.EX_RUN_ERROR, code
    assert len(laeufe) == 1, laeufe
    # Exit 3 (Geheimnis-Riegel) -> EX_SECRET.
    secret = {"adapter_exit": 3, "returncode": None, "error": "secret",
              "raw_output": ""}
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path / "e3", pool, karte, [secret])
    assert code == build.EX_SECRET, code
    assert len(laeufe) == 1, laeufe
    # Exit 4 ohne Kontingent-Signal -> Lauf-Fehler, kein Weiterziehen.
    zeit = {"adapter_exit": 4, "returncode": None, "error": "zeit",
            "raw_output": ""}
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path / "e4", pool, karte, [zeit])
    assert code == build.EX_RUN_ERROR, code
    assert len(laeufe) == 1, laeufe


# --------------------------------------------------------------------------- #
# (j) Eine Bau-Quittung je Aufruf, mit dem zuletzt gezogenen Paar.
# --------------------------------------------------------------------------- #
def test_j_eine_quittung_mit_letztem_paar(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("claude", "konto-b/m2", konto="konto-b"),
    )
    code, laeufe, _stderr, _out, _berichte, _ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT_ERFOLG)],
        out_dir=repo / "ziel",
        welle_id="W-TEST-BAUSCHLEIFE", set_id="set-test")
    assert code == build.EX_OK, code
    assert len(laeufe) == 2, laeufe
    datei = repo / "_runtime" / "bau_berichte" / \
        "W-TEST-BAUSCHLEIFE.jsonl"
    zeilen = [json.loads(z) for z in
              datei.read_text(encoding="utf-8").splitlines() if z.strip()]
    assert len(zeilen) == 1, zeilen  # EINE Quittung je Aufruf
    # Sie traegt das ZULETZT gezogene Paar, nicht das erste.
    assert zeilen[0]["cli"] == "claude", zeilen[0]
    assert zeilen[0]["model"] == "konto-b/m2", zeilen[0]


# --------------------------------------------------------------------------- #
# (n) Korrektur F4 — laut statt still. Wegwerf-Repos in tmp_path: versioniert =
# im Index (`git add`), ignoriert wie im Bau-System-Repo (_runtime/*).
# --------------------------------------------------------------------------- #
_IGNORIERT = "_runtime/*\n*.pyc\n.pytest_cache/\noutput/\n"


def _git(repo, *argv):
    subprocess.run(["git"] + list(argv), cwd=str(repo), check=True,
                   capture_output=True)


def _schreibe(basis, rel, text):
    ziel = Path(basis) / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(text.encode("utf-8"))


def _wegwerf_repo(tmp_path, name="repo"):
    repo = tmp_path / name
    repo.mkdir()
    _git(repo, "init", "-q")
    _schreibe(repo, ".gitignore", _IGNORIERT)
    _schreibe(repo, "versioniert.txt", "v1\n")
    (repo / "_runtime").mkdir(parents=True)
    _git(repo, "add", ".gitignore", "versioniert.txt")
    return repo


def _zwei_konten():
    return _pool(_k("opencode", "konto-a/m1", konto="konto-a"),
                 _k("claude", "konto-b/m2", konto="konto-b"))


def _block_von(prompt):
    """Der Hinweis-Block im Auftragstext (ab Ueberschrift bis vor die
    Format-Anweisung) — mit Pruefung der Lage: Auftrag davor, Format-Anweisung
    danach und am Ende."""
    assert prompt.startswith(_AUFTRAG + "\n\n" + _UEBERSCHRIFT + "\n"), prompt
    rest = prompt[len(_AUFTRAG) + 2:]
    ende = rest.index("\n\nSchreibe die Dateien selbst nach: ")
    assert prompt.endswith("nicht davor und nicht danach."), prompt[-200:]
    return rest[:ende]


def _block_kopf(paare):
    return (
        _UEBERSCHRIFT + "\n"
        "Vor dir lief(en) fuer diesen Auftrag %d Bau-Modell(e), die am leeren "
        "Konto endeten: %s.\n"
        "Pruefe den vorgefundenen Stand, bevor du weiterbaust.\n"
        "Laut git veraenderte Pfade im Bau-Ordner (nur als Hilfe, ohne Gewaehr "
        "— die Liste kann unvollstaendig sein oder fehlen, obwohl etwas "
        "angefasst wurde):\n"
        % (len(paare), ", ".join("%s/%s" % p for p in paare)))


def _leer_mit_schreiben(tmp_path, monkeypatch, leer_ergebnis):
    repo = _wegwerf_repo(tmp_path)
    pool, karte = _zwei_konten()
    prompts = []
    erg = _lauf(monkeypatch, tmp_path, pool, karte,
                [dict(leer_ergebnis, schreibe=["halb.txt"]), dict(_KONT_ERFOLG)],
                out_dir=repo, prompts=prompts)
    return repo, prompts, erg


def test_n1_leer_mit_schreiben_zieht_weiter_folge_auftrag_traegt_block(
        tmp_path, monkeypatch):
    """F4 Punkt 1+2, Exit-7-Weg 1 (adapter_exit 1): das leere Konto hat schon
    geschrieben -> es wird TROTZDEM weitergezogen; der Auftrag des Folge-Zugs
    traegt den Block mit dem Vorgaenger-Paar und dem geschriebenen Pfad; der
    ERSTE Zug traegt ihn nicht (Auftragstext byte-gleich zu heute)."""
    repo, prompts, (code, laeufe, stderr, _o, _b, _a) = _leer_mit_schreiben(
        tmp_path, monkeypatch, _KONT)
    assert code == build.EX_OK, (code, stderr)
    assert laeufe == [("opencode", "konto-a/m1"), ("claude", "konto-b/m2")], laeufe
    assert len(prompts) == 2, prompts
    assert prompts[0] == _auftrag_ohne_block(repo), prompts[0]
    block = _block_von(prompts[1])
    assert block.startswith(_block_kopf([("opencode", "konto-a/m1")])), block
    assert "\n- halb.txt" in block, block
    # Nichts geloescht oder zurueckgesetzt: der Halbstand liegt noch da.
    assert (repo / "halb.txt").read_text(
        encoding="utf-8") == "gebaut von opencode/konto-a/m1\n"
    assert stderr.count(_vermerk_zeile(1)) == 1, stderr


def test_n1b_leer_mit_schreiben_returncode_weg_zieht_ebenso_weiter(
        tmp_path, monkeypatch):
    """Exit-7-Weg 2 (adapter_exit 0, returncode 1 + Kontingent): dasselbe."""
    _repo, prompts, (code, laeufe, stderr, _o, _b, _a) = _leer_mit_schreiben(
        tmp_path, monkeypatch, dict(_KONT, adapter_exit=0, returncode=1))
    assert code == build.EX_OK, (code, stderr)
    assert len(laeufe) == 2, laeufe
    block = _block_von(prompts[1])
    assert block.startswith(_block_kopf([("opencode", "konto-a/m1")])), block
    assert "\n- halb.txt" in block, block


def test_n1c_eigene_log_datei_an_nicht_ignoriertem_ort_haelt_nicht_an(
        tmp_path, monkeypatch):
    """F4-Probe: eine Log-Datei an einem NICHT ignorierten Ort unter dem
    Bau-Ordner loest keinen Halt aus — sie steht nur in der Pfadliste."""
    repo = _wegwerf_repo(tmp_path)
    _schreibe(repo, "bau.err", "log\n")
    pool, karte = _zwei_konten()
    prompts = []
    code, laeufe, stderr, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT_ERFOLG)],
        out_dir=repo, prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert len(laeufe) == 2, laeufe
    assert "\n- bau.err" in _block_von(prompts[1])


def test_n2_drei_zuege_block_nennt_beide_vorgaenger_in_reihenfolge(
        tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("opencode", "konto-b/m2", konto="konto-b"),
        _k("claude", "konto-c/m3", konto="konto-c"),
    )
    prompts = []
    code, laeufe, stderr, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte,
        [dict(_KONT), dict(_KONT), dict(_KONT_ERFOLG)], prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert len(prompts) == 3, prompts
    assert _UEBERSCHRIFT not in prompts[0], prompts[0]
    assert _block_von(prompts[1]).startswith(
        _block_kopf([("opencode", "konto-a/m1")]))
    assert _block_von(prompts[2]).startswith(
        _block_kopf([("opencode", "konto-a/m1"), ("opencode", "konto-b/m2")]))


def test_n3_ausschluss_konto_ist_vorgaenger_schon_im_ersten_zug(
        tmp_path, monkeypatch):
    """--bau-ausschluss konto=CLI:MODELL: der Aufrufer meldet einen eben leer
    gelaufenen Zugang -> schon der ERSTE Zug traegt den Block mit diesem Paar;
    Vermerk-Zeile mit n=1 auch ohne eigenen leeren Lauf."""
    pool, karte = _zwei_konten()
    prompts = []
    code, laeufe, stderr, _o, _b, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT_ERFOLG)],
        felder={"bau_ausschluss": "konto=opencode:konto-a/m1"}, prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert laeufe == [("claude", "konto-b/m2")], laeufe
    assert _block_von(prompts[0]).startswith(
        _block_kopf([("opencode", "konto-a/m1")])), prompts[0]
    assert stderr.count(_vermerk_zeile(1)) == 1, stderr
    assert ausfall == [], ausfall


def test_n3b_ausschluss_konto_plus_leerer_zug_zaehlt_beide(tmp_path, monkeypatch):
    """Vorgaenger (b) vor (a): erst das uebergebene Paar, dann der leere Zug."""
    pool, karte = _pool(
        _k("opencode", "konto-a/m1", konto="konto-a"),
        _k("opencode", "konto-b/m2", konto="konto-b"),
        _k("claude", "konto-c/m3", konto="konto-c"),
    )
    prompts = []
    code, _l, stderr, _o, _b, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT_ERFOLG)],
        felder={"bau_ausschluss": "konto=opencode:konto-a/m1"}, prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert _block_von(prompts[1]).startswith(_block_kopf(
        [("opencode", "konto-a/m1"), ("opencode", "konto-b/m2")]))
    assert stderr.count(_vermerk_zeile(2)) == 1, stderr
    # Akten-Zeile des leeren Zugs: er hatte 1 Vorgaenger (das uebergebene Paar).
    assert len(ausfall) == 1, ausfall
    assert ausfall[0]["grund"] == ("konto leer (Attrappe) — nach leerem Konto "
                                   "weitergezogen, 1 Vorgaenger"), ausfall


def test_n3c_ausschluss_modell_ist_kein_vorgaenger(tmp_path, monkeypatch):
    pool, karte = _zwei_konten()
    prompts = []
    code, laeufe, stderr, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT_ERFOLG)],
        felder={"bau_ausschluss": "modell=opencode:konto-a/m1"}, prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert laeufe == [("claude", "konto-b/m2")], laeufe
    assert prompts == [_auftrag_ohne_block(tmp_path / "ziel")], prompts
    assert "weitergezogen" not in stderr, stderr


def test_n4_pfadliste_nicht_bestimmbar_ausserhalb_eines_repos(tmp_path, monkeypatch):
    """Bau-Ordner ausserhalb jedes Repos (GIT_CEILING_DIRECTORIES haelt die
    Repo-Suche an tmp_path an) -> Hinweis-Zeile statt Liste, kein Halt, kein
    Fehler, Exit wie ohne."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    pool, karte = _zwei_konten()
    prompts = []
    code, laeufe, stderr, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT_ERFOLG)],
        prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert len(laeufe) == 2, laeufe
    assert _block_von(prompts[1]) == (
        _block_kopf([("opencode", "konto-a/m1")]) + "(Pfadliste nicht bestimmbar)")


def _git_status_scheitert(monkeypatch, fehler):
    """Nur der Pfadlisten-Aufruf (`git status --porcelain` OHNE --ignored)
    scheitert; jeder andere Unterprozess laeuft echt. Seit W-TESTGATE-LASTSICHT-1
    R1 startet git ueber die Popen-Startnaht (lastsicht.run): ein Startfehler
    (git fehlt) entsteht beim Erzeugen, ein Zeitueberlauf erst im Warten."""
    echt = subprocess.Popen

    class _Zeitueberlauf:
        def __init__(self, argv):
            self.args, self.returncode, self.pid = argv, None, 0
            self._erster = True

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, input=None, timeout=None):
            if self._erster:
                self._erster = False
                raise fehler
            return None, None

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = 1

    def attrappe(argv, *a, **kw):
        if (isinstance(argv, list) and argv[:1] == ["git"] and "status" in argv
                and "--porcelain" in argv and "--ignored" not in argv):
            if isinstance(fehler, subprocess.TimeoutExpired):
                return _Zeitueberlauf(argv)
            raise fehler
        return echt(argv, *a, **kw)

    monkeypatch.setattr(build.subprocess, "Popen", attrappe)


def test_n4b_git_aufruf_scheitert_pfadliste_nicht_bestimmbar(tmp_path, monkeypatch):
    """git fehlt bzw. Zeitueberlauf beim Pfadlisten-Aufruf -> dieselbe
    Hinweis-Zeile, Lauf geht weiter, Exit wie ohne Attrappe."""
    for nr, fehler in enumerate((
            FileNotFoundError("git fehlt"),
            subprocess.TimeoutExpired(["git"], 30))):
        lauf_pfad = tmp_path / ("f%d" % nr)
        lauf_pfad.mkdir()
        repo = _wegwerf_repo(lauf_pfad)
        pool, karte = _zwei_konten()
        prompts = []
        with monkeypatch.context() as m:
            _git_status_scheitert(m, fehler)
            code, laeufe, stderr, _o, _b, _a = _lauf(
                m, lauf_pfad, pool, karte,
                [dict(_KONT, schreibe=["halb.txt"]), dict(_KONT_ERFOLG)],
                out_dir=repo, prompts=prompts)
        assert code == build.EX_OK, (fehler, code, stderr)
        assert len(laeufe) == 2, laeufe
        assert _block_von(prompts[1]) == (
            _block_kopf([("opencode", "konto-a/m1")])
            + "(Pfadliste nicht bestimmbar)"), prompts[1]


def test_n4c_git_meldet_keine_veraenderten_pfade(tmp_path, monkeypatch):
    """Leerer Bau-Unterordner in einem Repo: git meldet nichts -> eigene Zeile."""
    repo = _wegwerf_repo(tmp_path)
    pool, karte = _zwei_konten()
    prompts = []
    code, _l, stderr, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT_ERFOLG)],
        out_dir=repo / "leer", prompts=prompts)
    assert code == build.EX_OK, (code, stderr)
    assert _block_von(prompts[1]) == (
        _block_kopf([("opencode", "konto-a/m1")])
        + "(git meldet keine veraenderten Pfade)"), prompts[1]


def test_n5_vermerk_auch_bei_anderem_fehler_nach_weiterziehen(tmp_path, monkeypatch):
    """Vermerk-Zeile bei JEDEM Ausgang: hier ein Lauf-Fehler im zweiten Zug;
    dessen Akten-Zeile traegt den Vermerk ebenfalls."""
    pool, karte = _zwei_konten()
    lauf_fehler = {"adapter_exit": 1, "returncode": None, "error": "kaputt",
                   "raw_output": ""}
    code, laeufe, stderr, _o, _b, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), lauf_fehler])
    assert code == build.EX_RUN_ERROR, (code, stderr)
    assert len(laeufe) == 2, laeufe
    assert stderr.count(_vermerk_zeile(1)) == 1, stderr
    assert len(ausfall) == 2, ausfall
    assert "weitergezogen" not in ausfall[0]["grund"], ausfall
    assert ausfall[1]["grund"].endswith(
        " — nach leerem Konto weitergezogen, 1 Vorgaenger"), ausfall


def test_n6_akten_zeile_zweiter_leerer_zug_traegt_vermerk_erster_nicht(
        tmp_path, monkeypatch):
    pool, karte = _zwei_konten()
    code, _l, _s, _o, _b, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT)])
    assert code == build.EX_RUN_ERROR, code
    assert len(ausfall) == 2, ausfall
    assert ausfall[0]["grund"] == "konto leer (Attrappe)", ausfall
    assert ausfall[1]["grund"] == ("konto leer (Attrappe) — nach leerem Konto "
                                   "weitergezogen, 1 Vorgaenger"), ausfall
    # Form der Zeile sonst unveraendert: dieselben Felder wie ohne Vermerk.
    assert set(ausfall[0]) == set(ausfall[1]), ausfall


def test_n7_fester_weg_kein_block_keine_messung_exit_7(tmp_path, monkeypatch):
    """Fester Weg (--cli/--model): ein Lauf, Exit 7, kein Hinweis-Block, keine
    Pfad-Messung, kein Vermerk — auch mit --bau-ausschluss konto= und
    --wahl-bericht (beide wirkungslos mit Hinweis, keine Datei)."""
    gerufen = []
    monkeypatch.setattr(build, "_git_pfade",
                        lambda out_dir: gerufen.append(out_dir) or [])
    pool, karte = _pool(_k("opencode", "konto-a/m1", konto="konto-a"))
    bericht_pfad = tmp_path / "wahl.json"
    prompts = []
    code, laeufe, stderr, _o, _b, ausfall = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT), dict(_KONT_ERFOLG)],
        modellwahl=None, model="konto-a/m1", wahl_bericht=str(bericht_pfad),
        felder={"bau_ausschluss": "konto=opencode:konto-x/m0"}, prompts=prompts)
    assert code == build.EX_KONTINGENT, (code, stderr)
    assert laeufe == [("opencode", "konto-a/m1")], laeufe
    assert prompts == [_auftrag_ohne_block(tmp_path / "ziel")], prompts
    assert gerufen == [], gerufen
    assert not bericht_pfad.exists(), bericht_pfad
    assert "HINWEIS: --wahl-bericht wirkt nur mit --modellwahl bauer" in stderr
    assert "HINWEIS: --bau-ausschluss wirkt nur mit --modellwahl bauer" in stderr
    assert "WECHSEL" not in stderr and "weitergezogen" not in stderr, stderr
    assert len(ausfall) == 1 and ausfall[0]["grund"] == "konto leer (Attrappe)"


def test_n7b_fester_weg_ohne_wahl_bericht_schreibt_keine_datei(
        tmp_path, monkeypatch):
    def verboten(*a, **kw):
        raise AssertionError("fester Weg schreibt keinen Wahl-Bericht")

    monkeypatch.setattr(build, "_schreibe_wahl_bericht", verboten)
    pool, karte = _pool(_k("opencode", "konto-a/m1", konto="konto-a"))
    code, laeufe, _s, _o, _b, _a = _lauf(
        monkeypatch, tmp_path, pool, karte, [dict(_KONT_ERFOLG)],
        modellwahl=None, model="konto-a/m1")
    assert code == build.EX_OK and len(laeufe) == 1, (code, laeufe)


# --------------------------------------------------------------------------- #
# (k) Ende-zu-Ende wie der Operator: Wegwerf-Repo, --out-dir = Repo-Wurzel,
# stdout/stderr in Logdateien unter _runtime/ (ignoriert).
# --------------------------------------------------------------------------- #
def _operator_umgebung(tmp_path, out_dir, attrappe_datei=None):
    """Env + Wegwerf-Akten fuer einen build.py-Unterprozess wie beim Operator.

    Die Ausfall-Akte (KS_BEFUNDE_DIR) liegt im tmp und wird vorab angelegt —
    `befunde.lies` verlangt eine existierende Akte."""
    bef_dir = tmp_path / "befunde"
    bef_dir.mkdir()
    (bef_dir / "MEMO_Pruefer-Ausfaelle.md").write_text(
        "## Die bekannten Fehlerbilder\n\n**A · Test**\n\n## Die Reihe\n\n"
        "| Datum | Set | Modell | Bild | Grund |\n|---|---|---|---|---|\n", encoding="utf-8")
    (bef_dir / "MEMO_Bau-Fehlerbilder.md").write_text(
        "## 1 · Test\n",
        encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["KS_FAKE_CLI"] = str(_REPO / "tests" / "fixtures" / "fake_cli_limit.py")
    env["KS_FAKE_CLI_ARGS"] = "--raffung 100"  # Test-Tempo, keine Logik
    env[pruefer_rotation.SPEICHER_ENV] = str(tmp_path / "vermerk.json")
    env["KS_BEFUNDE_DIR"] = str(bef_dir)
    if attrappe_datei is not None:
        # Wegwerf-Attrappe: schreibt erst eine echte Datei unter --out-dir,
        # dann spielt sie die Limit-Sequenz per runpy ab (Gegenprobe k3).
        # Das Ziel reist als ARGUMENT (KS_FAKE_CLI_ARGS -> sys.argv), nicht als
        # Env-Variable: cli_adapter startet die Attrappe mit Allowlist-Umgebung
        # (clean_child_env, cli_adapter._spawn) — eigene Test-Variablen kommen
        # dort nicht an (gemessen: KeyError), Argumente bleiben.
        wegwerf = tmp_path / "wegwerf_attrappe.py"
        wegwerf.write_text(
            "import runpy, sys\n"
            "with open(sys.argv[1], 'w', encoding='utf-8') as fh:\n"
            "    fh.write('halbstand\\n')\n"
            "del sys.argv[1]\n"
            "runpy.run_path(%r, run_name='__main__')\n" % str(env["KS_FAKE_CLI"]),
            encoding="utf-8")
        env["KS_FAKE_CLI"] = str(wegwerf)
        env["KS_FAKE_CLI_ARGS"] = attrappe_datei.as_posix() + " --raffung 100"
    return env


def _operator_lauf(tmp_path, out_dir, env):
    """build.py --modellwahl bauer wie der Operator: --out-dir = Wurzel des
    Wegwerf-Repos, stdout/stderr in Dateien unter <out_dir>/_runtime/
    (dort ignoriert). Rueckgabe (returncode, stderr_text)."""
    auftrag = tmp_path / "auftrag.txt"
    auftrag.write_text("Baue eine Datei.\n", encoding="utf-8")
    log_dir = out_dir / "_runtime"
    with open(log_dir / "lauf.log", "wb") as aus_fh, \
            open(log_dir / "lauf.err", "wb") as feh_fh:
        cp = subprocess.run(
            [sys.executable, str(_REPO / "scripts" / "build.py"),
             "--modellwahl", "bauer", "--task-file", str(auftrag),
             "--out-dir", str(out_dir)],
            stdout=aus_fh, stderr=feh_fh, env=env, cwd=str(_REPO),
            timeout=300)
    return cp.returncode, (log_dir / "lauf.err").read_text(
        encoding="utf-8", errors="replace")


@_braucht_live_konto
def test_k2_operator_repo_wurzel_logs_unter_plan_runtime_ziehen_weiter(tmp_path, live_konto):
    """Ende-zu-Ende wie der Operator: --out-dir = Repo-Wurzel, die waehrend
    des Laufs wachsenden Log-Dateien liegen unter _runtime/ — erwartet:
    mehrere Zuege, Ende 'kein Konto frei' (Exit 1) mit Vermerk-Zeile."""
    out_dir = _wegwerf_repo(tmp_path)
    env = _operator_umgebung(tmp_path, out_dir)
    code, fehler = _operator_lauf(tmp_path, out_dir, env)
    assert code == 1, (code, fehler[-2000:])
    assert "kein bau-faehiges Modell frei" in fehler, fehler[-2000:]
    assert "In diesem Aufruf leer gemeldete Konten" in fehler, fehler[-2000:]
    zuege = fehler.count("[build:modellwahl] Rotation gezogen")
    assert zuege >= 2, (zuege, fehler[-2000:])
    assert "[build:modellwahl] nach leerem Konto weitergezogen, %d Vorgaenger." \
        % zuege in fehler, fehler[-2000:]


@_braucht_live_konto
def test_k3_attrappe_schreibt_in_repo_wurzel_zieht_trotzdem_weiter(tmp_path, live_konto):
    """Migriert (frueher: ..._halbstand, Halt nach Schreiben): dasselbe
    Operator-Muster, die Attrappe schreibt zusaetzlich eine echte, nicht
    ignorierte Datei in die Repo-Wurzel -> F4: KEIN Halt, weitergezogen bis
    'kein Konto frei', die Datei liegt unveraendert da."""
    out_dir = _wegwerf_repo(tmp_path)
    env = _operator_umgebung(tmp_path, out_dir,
                             attrappe_datei=out_dir / "attrappe.txt")
    code, fehler = _operator_lauf(tmp_path, out_dir, env)
    assert code == 1, (code, fehler[-2000:])
    zuege = fehler.count("[build:modellwahl] Rotation gezogen")
    assert zuege >= 2, (zuege, fehler[-2000:])
    assert "nach leerem Konto weitergezogen, %d Vorgaenger" % zuege in fehler, \
        fehler[-2000:]
    assert (out_dir / "attrappe.txt").exists()


# --------------------------------------------------------------------------- #
# (2) Direkte Einheit: _waehle_bau_modell mit leere_konten/benutzt; ohne die
# Angaben byte-gleich (kein neuer Melder-Text).
# --------------------------------------------------------------------------- #
def test_waehle_filter_wirken_vor_dedupe(tmp_path, monkeypatch):
    pool, karte = _pool(
        _k("opencode", "konto-a/zugang1", konto="konto-a", basis="basis-x"),
        _k("claude", "konto-b/zugang2", konto="konto-b", basis="basis-x"),
    )
    monkeypatch.setattr(eskalation, "kandidaten",
                        lambda rolle, *a, **kw: [dict(k, rang_sperre=0) for k in pool])  # 6a-Vertrag
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV,
                       str(tmp_path / "rot.json"))
    stumm = lambda text: None  # noqa: E731
    # Nur das Konto des ersten Zugangs leer -> der zweite Zugang (gleiches
    # Basismodell) wird statt dessen gezogen (Filter VOR dem Dedupe).
    paar = build._waehle_bau_modell(melder=stumm, leere_konten={"konto-a"})
    assert paar == ("claude", "konto-b/zugang2"), paar
    # Und ohne Angaben der erste (byte-gleiches Verhalten).
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV,
                       str(tmp_path / "rot2.json"))
    paar2 = build._waehle_bau_modell(melder=stumm)
    assert paar2 == ("opencode", "konto-a/zugang1"), paar2


def test_standalone_import_ohne_pytest():
    # V1: fehlendes pytest ist eine Import-Systemgrenze; nur im Kind isolierbar.
    # 300 s wie _operator_lauf oben: ein Import-Haenger wird laut rot.
    code = ("import runpy, sys; sys.modules['pytest'] = None; "
            "m = runpy.run_path(sys.argv[1]); "
            "assert callable(m['live_konto']); assert m['pytest'] is None")
    lauf = subprocess.run([sys.executable, "-c", code, str(Path(__file__).resolve())],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          timeout=300, **verborgen_kwargs())
    assert lauf.returncode == 0, lauf.stderr


if __name__ == "__main__":
    # Lauffaehig ohne pytest (Muster tests/test_build.py): die Einheiten-Tests
    # ohne Fixtures laufen, die mit tmp_path/monkeypatch brauchen pytest.
    import inspect
    import traceback
    falsch = 0
    for name, fn in sorted(vars(sys.modules[__name__]).items()):
        if name.startswith("test_") and callable(fn):
            try:
                if inspect.signature(fn).parameters:
                    print("SKIP (braucht pytest-Fixtures): %s" % name)
                    continue
                fn()
                print("OK %s" % name)
            except Exception:
                falsch += 1
                traceback.print_exc()
    sys.exit(1 if falsch else 0)
