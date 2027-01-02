"""W-MW-3: eine Karte fuer Namen, Freigaben und feste Zwecke (ohne Anbieter-Aufruf)."""
import ast
import builtins
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
KARTE = ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="zwei Tests starten Python als Kindprozess: Paketimport ohne scripts/ im Suchpfad und Dateistart des Preis-Laufs lassen sich im selben Prozess nicht nachstellen",
    zustaendig="#5536",
)


def _laden(name, monkeypatch):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name.rsplit(".", 1)[-1] + ".py"))
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, modul)
    spec.loader.exec_module(modul)
    return modul


def _welt(monkeypatch, tmp_path, text):
    """Frische Module statt reload: bestehende Klassen anderer Tests bleiben gleich."""
    kopie = tmp_path / "karte.md"
    kopie.write_text(text, encoding="utf-8")
    original_open = builtins.open

    def karten_open(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).resolve() == KARTE.resolve():
            file = kopie
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", karten_open)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    # Auch ein bereits importierter reiner Leser darf keine alte Karte behalten.
    _laden("modellkarte_tabellen", monkeypatch)
    mr = _laden("model_registry", monkeypatch)
    mk = _laden("modellkarte", monkeypatch)
    monkeypatch.setattr(mr, "gesperrte_clis", lambda melder=None: {})
    return mr, mk


def test_neues_modell_braucht_nur_die_karte(monkeypatch, tmp_path):
    # Verify RED: bisher ignoriert die Registry neue Karteneintraege vollstaendig.
    text = KARTE.read_text(encoding="utf-8")
    a = "| Claude Sonnet 5.6 |"
    zeile = next(z for z in text.splitlines() if z.startswith(a))
    neu = zeile.replace("Claude Sonnet 5.6", "Claude Test 5536").replace("claude-sonnet-5-6", "claude-test-5536")
    text = text.replace(zeile, zeile + "\n" + neu)
    b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    text = text.replace(b, b + "\n" + b.replace("claude-sonnet-5-6", "claude-test-5536").replace("Claude Sonnet 5.6", "Claude Test 5536"))
    mr, mk = _welt(monkeypatch, tmp_path, text)
    # #5536 Audit: mindestens eine Zugangsliste antwortet; voller Ausfall
    # wird separat geprueft und darf keine Karten-Kandidaten liefern.
    kandidaten = mr.alle_kandidaten(runner=lambda: "openai/gpt-6.1-sol", katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)
    assert any(k["cli"] == "claude" and k["model"] == "claude-test-5536" for k in kandidaten)
    assert mk.bau_freigegeben("claude", "claude-test-5536")
    assert mr.pruefe_modellname("claude", "claude-test-5536")[0]


def test_neues_modell_erreicht_pruefung_und_helfer(monkeypatch, tmp_path):
    # Fehler vorab: Neuer Kartenname erreicht Pruefer oder Helfer nicht.
    # Naechster: test_neues_modell_braucht_nur_die_karte prueft nur Bau/Registry.
    # Verify RED ohne Verhaltensaenderung: dieselben Ziel-Assertions muessen
    # ohne die beiden Kartenzeilen fehlschlagen (Gegenprobe), mit ihnen bestehen.
    text = KARTE.read_text(encoding="utf-8")
    basis, model = "Claude Test 5536", "claude-test-5536"
    paar = ("claude", model)
    a = (f"| {basis} | anthropic | stark | — | pruefung | recherche | Test #5536 | "
         "Freigabe-Verweis: audit: Mess-Beleg messung.json | pruefung,recon,routing |")
    b = f"| claude | {model} | {basis} | Claude-Abo | — | — | — |"
    zeile_a = next(z for z in text.splitlines() if z.startswith("| Claude Sonnet 5.6 |"))
    zeile_b = next(z for z in text.splitlines() if z.startswith("| claude | claude-sonnet-5-6 |"))
    erweitert = text.replace(zeile_a, zeile_a + "\n" + a).replace(zeile_b, zeile_b + "\n" + b)

    for karten_text, vorhanden in ((text, False), (erweitert, True)):
        # Frische Module und Rueckbau je Welt, keine Klassen anderer Tests reloaden.
        with monkeypatch.context() as mp:
            mr, mk = _welt(mp, tmp_path, karten_text)
            pf = _laden("pruef_freigabe", mp)
            _laden("pruefer_rotation", mp)
            gc = _laden("gegencheck", mp)
            es = _laden("eskalation", mp)
            beleg = {"modell": "claude:" + model, "pruef_arten": ["audit"],
                     "urteil": "freigabereif"}
            beleg["pruefziffer"] = pf.pruefziffer(beleg)
            (tmp_path / "messung.json").write_text(json.dumps(beleg), encoding="utf-8")
            beleg_aufrufe = []

            def freigabe(basismodell, art):
                # Nur Dateigrenze umlenken; der echte Belegleser bleibt scharf.
                ergebnis = pf.freigabe_gueltig(
                    basismodell, art, karte_pfad=tmp_path / "karte.md",
                    wurzel=tmp_path, bestand_pfad=ROOT / pf.BESTAND)
                beleg_aufrufe.append((basismodell, art, ergebnis[0]))
                return ergebnis

            def zugaenge():
                # Fremd-CLI-Listen einspeisen, keine Prozesse/Anbieter starten.
                return mr.alle_kandidaten(
                    runner=lambda: "openai/gpt-6.1-sol",
                    katalog_pfad=str(tmp_path / "fehlt.json"), melder=lambda _: None)

            pruefer = gc.kandidaten_pruefer(
                "codex", kandidaten_fn=zugaenge, pruef_art="audit",
                freigabe_fn=freigabe, rotation_pfad=str(tmp_path / "rotation.json"),
                melder=lambda _: None)
            routing = mk.routing_freigegebene()
            # Recon hat keinen eigenen Slot: eskalation.kandidaten nutzt prozess.
            helfer = es.kandidaten(
                "prozess", kandidaten_fn=zugaenge,
                rotation_pfad=str(tmp_path / "rotation.json"), melder=lambda _: None)
            erreicht = {
                "pruefung": paar in {(k["cli"], k["model"]) for k in pruefer},
                "routing": paar in routing,
                "recon/prozess": paar in {(k["cli"], k["model"]) for k in helfer},
            }
            for weg, angekommen in erreicht.items():
                if vorhanden:
                    assert angekommen, weg
                else:
                    with pytest.raises(AssertionError, match=weg):
                        assert angekommen, weg
                    assert not angekommen, weg
            if vorhanden:
                assert (basis, "audit", True) in beleg_aufrufe
                assert "recon" in mk.kategorie_quelle()[paar]["freigabe"]
            else:
                assert not any(b == basis for b, _, _ in beleg_aufrufe)
                assert paar not in mk.kategorie_quelle()


def test_claude_modelle_waehlbar_ohne_katalog(monkeypatch, tmp_path):
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    fehlt = str(tmp_path / "fehlt.json")
    namen, quelle = mr.claude_modelle(pfad=fehlt, cache=False)
    erwartet = {m for cli, m in mk.kategorie_quelle() if cli == "claude"} | set(mr.CLAUDE_ALIASE)
    assert set(namen) == erwartet
    assert quelle == "modellkarte"
    # Kartenwahl ohne Katalog braucht eine antwortende uebrige Zugangsliste.
    kandidaten = mr.alle_kandidaten(runner=lambda: "openai/gpt-6.1-sol", katalog_pfad=fehlt, melder=lambda _: None)
    assert {k["model"] for k in kandidaten if k["cli"] == "claude"} == {"claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
    for name in erwartet:
        assert mr.pruefe_modellname("claude", name, katalog_pfad=fehlt)[0]


def test_unlesbare_karte_bricht_laut_ab(monkeypatch):
    original_open = builtins.open

    def unlesbar(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).resolve() == KARTE.resolve():
            raise PermissionError("Karte absichtlich unlesbar #5536")
        return original_open(file, *args, **kwargs)

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.setattr(builtins, "open", unlesbar)
    # Kehrtwende aus Audit 1873d7ce18a6: Import bleibt fuer unbeteiligte
    # Programme moeglich; der laute Abbruch gehoert an die Wahl.
    mr = _laden("model_registry", monkeypatch)
    with pytest.raises(mr._kartentabellen.ModellkarteError, match="Karte.*unlesbar"):
        mr.claude_modelle()


def _konstanten(datei):
    baum = ast.parse((ROOT / "scripts" / datei).read_text(encoding="utf-8"))
    return {n.targets[0].id: ast.literal_eval(n.value) for n in baum.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in {"REVIEW_MODELL", "MODELL", "STANDARD_MODELL", "OPENCODE_VORGABE_MODELL", "PRAXIS_PI_PRUEFER", "PONG_WAHL",
                                     "ROUTERS", "SUBS", "ERZEUGER_MODELL", "MODELL_STANDARD",
                                     "DEFAULT_OPENCODE_MODEL", "DEFAULT_CLAUDE_MODEL", "DEFAULT_AGY_MODEL",
                                     "DEFAULT_ZWEIT_MODEL", "DEFAULT_PI_MODEL", "DEFAULT_NATIVE",
                                     "ABGLEICH_MODELL"}}


def _mit_tabelle_e(text, zeilen, kopf="| basismodell | aufgabe | startet_als | beleg |"):
    """Nur die optionale Aufgaben-Tabelle einer Karten-Kopie austauschen."""
    basis = []
    in_e = False
    for z in text.splitlines():
        if z.startswith("## "):
            in_e = z.startswith("## Tabelle E")
        if not in_e:
            basis.append(z)
    if zeilen is not None:
        basis += ["", "## Tabelle E — Start je Aufgabe", "", kopf,
                  "|---|---|---|---|", *zeilen, ""]
    return "\n".join(basis) + "\n"


@pytest.mark.parametrize("zeilen, erwartet", [
    (None, "agy/gemini-4-neon-medium"),
    ([], "agy/gemini-4-neon-medium"),
    (["| Gemini 4 Neon | pruefung | agy/gemini-4-neon-low | Test #6084 |"],
     "agy/gemini-4-neon-low"),
])
def test_6084_optionale_aufgaben_zeile(monkeypatch, tmp_path, zeilen, erwartet):
    # Naechster: test_karten_zeile_bestimmt_stufe prueft Adapter/Registry, nicht das Kartentor.
    # Fehler: fehlendes E wird abgelehnt oder eine gueltige Zeile wirkt nur im Kartentor.
    text = _mit_tabelle_e(KARTE.read_text(encoding="utf-8"), zeilen)
    mr, mk = _welt(monkeypatch, tmp_path, text)
    assert mk.kategorie_quelle()[("agy", "agy/gemini-4-neon-medium")]["basismodell"] == "Gemini 4 Neon"
    assert mr.startname("gemini-4-neon", aufgabe="pruefung") == erwartet
    assert mr.startname("gemini-4-neon") == "agy/gemini-4-neon-medium"


@pytest.mark.parametrize("fehler", [
    "aufgabe", "basis", "beleg", "dublette", "abrufname", "fremde_basis", "kopf",
])
def test_6084_ungueltiges_e_an_beiden_eingaengen(monkeypatch, tmp_path, fehler):
    # Naechster: test_karten_zeile_bestimmt_stufe prueft Fehler nur direkt in der Registry.
    # Fehler: Kartentor und direkte Registry sehen verschiedene Validierung von E.
    kopf = "| basismodell | aufgabe | startet_als | beleg |"
    zeile = "| Gemini 4 Neon | pruefung | agy/gemini-4-neon-low | Test #6084 |"
    zeilen = [zeile]
    if fehler == "aufgabe":
        zeilen = [zeile.replace("pruefung", "bau")]
    elif fehler == "basis":
        zeilen = [zeile.replace("Gemini 4 Neon", "Unbekannt")]
    elif fehler == "beleg":
        zeilen = [zeile.replace("Test #6084", "—")]
    elif fehler == "dublette":
        zeilen += [zeile.replace("neon-low", "neon-medium")]
    elif fehler == "abrufname":
        zeilen = [zeile.replace("neon-low", "neon-ultra")]
    elif fehler == "fremde_basis":
        zeilen = [zeile.replace("gemini-4-neon-low", "gemini-3.7-flash-high")]
    elif fehler == "kopf":
        kopf = kopf.replace("startet_als", "start")
    text = _mit_tabelle_e(KARTE.read_text(encoding="utf-8"), zeilen, kopf)
    mr, mk = _welt(monkeypatch, tmp_path, text)
    # Absichtlich zuerst Registry: kein vorheriges Kartentor darf erforderlich sein.
    with pytest.raises(mr._kartentabellen.ModellkarteError):
        mr.startname("gemini-4-neon", aufgabe="pruefung")
    with pytest.raises(mk.ModellkarteError):
        mk.kategorie_quelle()


def test_6084_xhigh_start_bericht_und_mitschrift(monkeypatch, tmp_path, capsys):
    # Naechster: test_karten_zeile_bestimmt_stufe wechselt zwischen low/high, nicht xhigh.
    # Fehler: Adapter lehnt xhigh aus der Karte ab oder schreibt alte effort-Metadaten.
    import cli_adapter as ca
    import verteiler

    erwartet = "agy/gemini-4-neon-xhigh"
    text = _mit_tabelle_e(KARTE.read_text(encoding="utf-8"),
                         ["| Gemini 4 Neon | pruefung | %s | Test #6084 |" % erwartet])
    mr, _ = _welt(monkeypatch, tmp_path, text)
    monkeypatch.setattr(ca, "model_registry", mr)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    papier = tmp_path / "papier"
    papier.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    monkeypatch.setattr(verteiler, "aktiv", lambda: False)
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.setattr(ca, "_agy_haken_aktiv", lambda *a, **k: (False, "Test"))
    starts, felder = [], []

    def spawn(argv, text, timeout, **kw):
        starts.append(list(argv))
        return "", "", 0

    original = ca._mit_trace

    def mitschrift(fn, args):
        felder.append(ca._trace_felder(args))
        return original(fn, args)

    monkeypatch.setattr(ca, "_spawn", spawn)
    monkeypatch.setattr(ca, "_mit_trace", mitschrift)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Test #6084\n", encoding="utf-8")
    ca.main(["run", "--cli", "agy", "--model", "gemini-4-neon-low",
             "--effort", "medium", "--aufgabe", "pruefung",
             "--prompt-file", str(prompt), "--set-id", "ticket-9001",
             "--welle-id", "TEST-neon"])
    bericht = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert len(starts) == len(felder) == 1
    assert starts[0][starts[0].index("--model") + 1] == "gemini-4-neon-xhigh"
    assert "--effort" not in starts[0]
    assert bericht["model"] == felder[0]["model"] == erwartet
    assert felder[0]["effort"] == "xhigh"


@pytest.mark.parametrize("eingang", ["registry", "kartentor"])
@pytest.mark.parametrize("fehler", [
    "leer_vor_gueltig", "leer_vor_ungueltig", "ohne_pipe",
    "ueberschrift_stufe", "ueberschrift_vertippt", "ueberschrift_ersatz",
    "ueberschrift_bindestrich", "ueberschrift_schraegstrich", "ueberschrift_punkt",
    "zweite_tabelle", "zeile_vor_kopf", "zeile_vor_leerem_kopf",
])
def test_6084_uebergangene_zeile_ist_fehler(monkeypatch, tmp_path, fehler, eingang):
    # Fehler vorab / Verify RED: vor dem Kopf, nach Tabellenende oder in einer
    # zweiten Aufgaben-Tabelle bleibt eine Zeile ungeprueft; beide Eingaenge
    # muessen auch bei gleichzeitig gueltiger Tabelle E abbrechen.
    # Naechster: test_6084_ungueltiges_e_an_beiden_eingaengen hat nur lueckenlose Tabellen.
    # Rueckverfolgung: Plan E1, Aenderungen und Abhaengigkeiten: "nie still".
    zeile = "| Gemini 4 Neon | pruefung | agy/gemini-4-neon-low | Test #6084 |"
    zeilen = [zeile]
    if fehler.startswith("leer_vor_"):
        nachtrag = zeile.replace("neon-low", "neon-ultra") if fehler == "leer_vor_ungueltig" else zeile
        zeilen = ["", nachtrag]
    elif fehler == "ohne_pipe":
        zeilen = [zeile.lstrip("|")]
    text = _mit_tabelle_e(KARTE.read_text(encoding="utf-8"), zeilen)
    if fehler == "ueberschrift_stufe":
        text = text.replace("## Tabelle E", "### Tabelle E")
    elif fehler == "ueberschrift_vertippt":
        text = text.replace("## Tabelle E", "## Tabele E")
    elif fehler == "ueberschrift_ersatz":
        # N9: ein gemeinsamer Wortanfang macht Ersatz nicht zu Tabelle E.
        text = text.replace("## Tabelle E", "## Tabelle Ersatz")
    elif fehler in {"ueberschrift_bindestrich", "ueberschrift_schraegstrich", "ueberschrift_punkt"}:
        # N12/N13: auch ein Wortende ersetzt nicht den vereinbarten Trenner.
        zusatz = {"ueberschrift_bindestrich": "-anderes",
                  "ueberschrift_schraegstrich": "/F", "ueberschrift_punkt": ".1"}[fehler]
        text = text.replace("## Tabelle E", "## Tabelle E" + zusatz)
    elif fehler == "zweite_tabelle":
        text += ("\n## Andere Aufgaben\n\n"
                 "| basismodell | aufgabe | startet_als | beleg |\n"
                 "|---|---|---|---|\n" + zeile + "\n")
    elif fehler in {"zeile_vor_kopf", "zeile_vor_leerem_kopf"}:
        if fehler == "zeile_vor_leerem_kopf":
            text = _mit_tabelle_e(KARTE.read_text(encoding="utf-8"), [])
        text = text.replace("| basismodell | aufgabe |", zeile + "\n\n| basismodell | aufgabe |")
    mr, mk = _welt(monkeypatch, tmp_path, text)
    with pytest.raises(mk.ModellkarteError):
        if eingang == "registry":
            mr.startname("gemini-4-neon", aufgabe="pruefung")
        else:
            mk.kategorie_quelle()


@pytest.mark.parametrize("eingang", ["registry", "kartentor"])
def test_6084_mehrdeutiger_zugang_ist_fehler(monkeypatch, tmp_path, eingang):
    # Fehler vorab / Verify RED: ein gemeinsamer Name wird auch fuer eine CLI
    # umgeschrieben, die den Zielnamen gar nicht fuehrt.
    # Naechster: test_6084_zeile_gilt_nur_im_selben_zugang hat verschiedene
    # Namen je Zugang; nur dieser Test faengt denselben Namen bei zwei CLIs.
    # Rueckverfolgung: Plan E1, Aenderungen und Abhaengigkeiten: "nie still";
    # N7 verlangt den lauten Fehler mit beiden Namen und betroffenem Zugang.
    quelle, ziel = "openai/gpt-5.4", "openai/gpt-5.4-fast"
    text = _mit_tabelle_e(
        KARTE.read_text(encoding="utf-8"),
        [f"| GPT-5.4 | pruefung | {ziel} | Test #6084 |"])
    mr, mk = _welt(monkeypatch, tmp_path, text)
    with pytest.raises(mk.ModellkarteError) as exc:
        if eingang == "registry":
            mr.startname(quelle, aufgabe="pruefung")
        else:
            mk.kategorie_quelle()
    meldung = str(exc.value)
    assert quelle in meldung and ziel in meldung
    assert "pi" in meldung and "openai (Direkt)" in meldung


@pytest.mark.parametrize("eingang", ["registry", "kartentor"])
def test_6084_unabhaengige_tabelle_ersatz_ist_erlaubt(monkeypatch, tmp_path, eingang):
    # Fehler vorab: blosse Praefix-Suche wertet den unabhaengigen Abschnitt als zweites E.
    # Naechster: test_6084_uebergangene_zeile_ist_fehler prueft einen Aufgaben-Kopf
    # unter falscher Ueberschrift, nicht einen fremden Abschnitt ohne diesen Kopf.
    # Rueckverfolgung: N9/N13: Tabelle Ersatz und E-Archiv ohne Aufgaben-Kopf sind kein Fehler.
    ziel = "agy/gemini-4-neon-low"
    text = _mit_tabelle_e(
        KARTE.read_text(encoding="utf-8"),
        [f"| Gemini 4 Neon | pruefung | {ziel} | Test #6084 |"])
    text += "\n## Tabelle Ersatz\n\n| zweck | hinweis |\n|---|---|\n| Test | unabhaengig |\n"
    text += "\n## Tabelle E-Archiv\n\n| zweck | hinweis |\n|---|---|\n| Test | unabhaengig |\n"
    mr, mk = _welt(monkeypatch, tmp_path, text)
    if eingang == "registry":
        assert mr.startname("gemini-4-neon", aufgabe="pruefung") == ziel
    else:
        assert mk.kategorie_quelle()[("agy", ziel)]["basismodell"] == "Gemini 4 Neon"


@pytest.mark.parametrize("cli", ["opencode", "claude", "agy", "pi"])
@pytest.mark.parametrize("gemeldet", ["anders", "gleich", "fehlt", "leer", "leerraum", "kein_text"])
@pytest.mark.parametrize("urteil", ["GO", "NO-GO"])
def test_6084_bericht_nennt_gemeldeten_namen(monkeypatch, tmp_path, cli, gemeldet, urteil):
    # Fehler vorab / Verify RED: run_adapter ignoriert den gemeldeten Modellnamen;
    # selbst ein Urteil vom falschen Modell wird als angefragtes Modell gezaehlt.
    # Naechster: test_6084_xhigh_start_bericht_und_mitschrift prueft die Adapter-
    # Ausgabe, nicht deren Uebernahme und Urteilswertung durch den Gegencheck.
    # Rueckverfolgung: Plan Beispiel 1: "Start, Bericht und Mitschrift nennen high";
    # N10/N11: abweichender nichtleerer Name ist Lauf-Fehler, nie ein Urteil.
    gc = _laden("gegencheck", monkeypatch)
    angefragt, anderer = "modell-angefragt-6084", "modell-gestartet-6084"
    envelope = {"cli": cli, "raw_output": f"VERDIKT: {urteil}\n",
                "meta": {"returncode": 0, "run_status": "ok"}}
    if gemeldet != "fehlt":
        envelope["model"] = {"anders": anderer, "gleich": angefragt,
                             "leer": "", "leerraum": "  ", "kein_text": 6084}[gemeldet]

    def warte(argv, puls_datei, **kwargs):
        assert argv[argv.index("--model") + 1] == angefragt
        return 0, json.dumps(envelope), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    res = gc.run_adapter(cli, angefragt, tmp_path / "prompt.txt", None)
    finding = gc._judge(res)
    if gemeldet == "anders":
        assert res["adapter_exit"] != 0
        assert angefragt in res["error"] and anderer in res["error"]
        assert finding["verdict"] is None
        assert angefragt in finding["note"] and anderer in finding["note"]
        assert gc.urteil_art(finding) is None
        assert gc.exit_verdict([finding]) == gc.EX_RUN_ERROR
    else:
        assert res["model"] == angefragt
        assert res["adapter_exit"] == 0 and res["error"] == ""
        assert res["returncode"] == 0 and res["run_status"] == "ok"
        assert finding["verdict"] == urteil
        assert gc.exit_verdict([finding]) == (gc.EX_GO if urteil == "GO" else gc.EX_NO_GO)


def test_6084_zeile_gilt_nur_im_selben_zugang(monkeypatch, tmp_path):
    # Fehler vorab / Verify RED: eine Aufgabenzeile zieht andere Konten/CLIs
    # desselben Basismodells auf den Zielzugang um.
    # Naechster: test_6084_optionale_aufgaben_zeile hat nur Neon mit einem Zugang.
    # Rueckverfolgung: Plan E1: "Bestehende Platznamen und Zuletzt-Vermerk erhalten".
    ziel = "opencode-go/deepseek-v4.1-flash"
    gleicher_zugang = ziel + "-konto-probe-6084"
    andere_cli = ziel + "-cli-probe-6084"
    text = KARTE.read_text(encoding="utf-8")
    b = next(z for z in text.splitlines() if z.startswith(f"| opencode | {ziel} |"))
    pi = next(z for z in text.splitlines() if z.startswith(f"| pi | {ziel} |"))
    # Karten-Kopie: positiver Alias desselben Zugangs und andere CLI mit gleichem Abo.
    text = text.replace(b, b + "\n" + b.replace(ziel, gleicher_zugang))
    text = text.replace(pi, pi.replace(ziel, andere_cli))
    text = _mit_tabelle_e(
        text, [f"| DeepSeek V4.1 Flash | pruefung | {ziel} | Test #6084 |"])
    # Gewoehnlicher Nachtext ohne Pipe ist erlaubt.
    text += "\nDiese Einstellung gilt nur fuer denselben Zugang.\n"
    mr, mk = _welt(monkeypatch, tmp_path, text)
    assert mk.kategorie_quelle()[("opencode", ziel)]["basismodell"] == "DeepSeek V4.1 Flash"
    for model in (ziel, gleicher_zugang):
        assert mr.startname(model, aufgabe="pruefung") == ziel
        assert mr.startgrund(model, aufgabe="pruefung") == "Test #6084"
    for model in ("opencode/deepseek-v4.1-flash",
                  "commandcode/deepseek/deepseek-v4.1-flash", andere_cli):
        assert mr.startname(model, aufgabe="pruefung") == model
        assert mr.startgrund(model, aufgabe="pruefung") is None


def test_feste_einzweck_modelle_stehen_in_der_karte(monkeypatch, tmp_path):
    _, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    erwartet = []
    for datei, name, cli in [
        ("audit_code_review.py", "REVIEW_MODELL", "claude"),
        ("review_lage.py", "REVIEW_MODELL", "claude"),
        ("weck_weiche.py", "MODELL", "claude"),
        ("cockpit_kurz.py", "MODELL", "claude"),
        ("langstack_bau.py", "STANDARD_MODELL", None),
        ("langstack_probe.py", "STANDARD_MODELL", None),
        ("orca_ticket.py", "OPENCODE_VORGABE_MODELL", "opencode"),
        ("praxis_lauf.py", "PRAXIS_PI_PRUEFER", None),
        ("gegenprobe_test.py", "ERZEUGER_MODELL", "claude"),
        ("ereignis.py", "ABGLEICH_MODELL", "claude"),
        ("adapter_smoke.py", "DEFAULT_OPENCODE_MODEL", "opencode"),
        ("adapter_smoke.py", "DEFAULT_CLAUDE_MODEL", "claude"),
        ("adapter_smoke.py", "DEFAULT_AGY_MODEL", "agy"),
        ("adapter_smoke.py", "DEFAULT_ZWEIT_MODEL", "opencode"),
        ("adapter_smoke.py", "DEFAULT_PI_MODEL", "pi"),
        ("adapter_smoke.py", "DEFAULT_NATIVE", None),
    ]:
        model = _konstanten(datei)[name]
        if cli is None:
            cli, model = model.split(":", 1)
        erwartet.append((f"scripts/{datei}:{name}", cli, model))
    # #5871: statt des einen argv liest der Test die Konstante, weil das Echo jetzt
    # Ersatz-Modelle hat; die argv-Probe darunter faengt ein Skript, das an ihr vorbeigeht.
    pong = _konstanten("praxis_lauf.py")["PONG_WAHL"]
    for i, (cli, model) in enumerate(pong):
        zusatz = f"/ersatz-{i}" if i else ""
        erwartet.append((f"scripts/praxis_lauf.py:cli_pong{zusatz}", cli, model))
    from scripts import praxis_lauf
    schritt = next(s for s in praxis_lauf.schritte_fuer("code", 1, tmp_path, tmp_path)
                   if s.name == "cli_pong")
    assert [(a[a.index("--cli") + 1], a[a.index("--model") + 1])
            for a in [schritt.argv, *schritt.ersatz]] == list(pong)
    for name in ("ROUTERS", "SUBS"):
        for kuerzel, cli, model, _ in _konstanten("abnahme_router_matrix.py")[name]:
            erwartet.append((f"scripts/abnahme_router_matrix.py:{name}/{kuerzel}", cli, model))
    for cli, model in _konstanten("bench/tempo_1169/tempo_lauf.py")["MODELL_STANDARD"].items():
        erwartet.append((f"scripts/bench/tempo_1169/tempo_lauf.py:MODELL_STANDARD/{cli}", cli, model))
    # Alte Direkt-Benchmarks enthalten ebenfalls feste Starts, nicht bloss Beispiele.
    # AST statt Import: diese Module bauen beim Import ihre Mess-Umgebung.
    for datei in ("bench/review/review_bench.py", "bench/review/review_bench2.py",
                  "bench/build/build_bench.py"):
        baum = ast.parse((ROOT / "scripts" / datei).read_text(encoding="utf-8"))
        voll = next(n.value for n in ast.walk(baum) if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "FULL" for t in n.targets))
        for zeile in voll.elts:
            cli, label = [ast.literal_eval(n) for n in zeile.elts[:2]]
            spec = zeile.elts[2]
            if isinstance(spec, ast.Call):
                spec = spec.args[0]
            model = ast.literal_eval(spec)
            if isinstance(model, tuple):
                namen = [(f"/{label}/T{i + 1}", m) for i, m in enumerate(model)]
            else:
                namen = [(f"/{label}", model)]
                if cli == "opencode" and not datei.endswith("/review_bench.py"):
                    namen.append((f"/{label}/T2", model + "#high"))
            erwartet.extend((f"scripts/{datei}:FULL{suffix}", cli, m) for suffix, m in namen)
    einstellung = json.loads((ROOT / "tools/ideen_eingang/einstellung.json").read_text(encoding="utf-8"))
    erwartet.append(("tools/ideen_eingang/einstellung.json:auswertung_modell",
                     "claude", einstellung["auswertung_modell"]))
    import yaml
    config = yaml.safe_load((ROOT / "scripts/bench/regelwirkung/promptfooconfig.yaml").read_text(encoding="utf-8"))
    # Alle Provider teilen heute ein Modell; die eine Karten-Zeile deckt jeden ab.
    for model in {p["config"]["modell"] for p in config["providers"]}:
        erwartet.append(("scripts/bench/regelwirkung/promptfooconfig.yaml:providers/config.modell",
                         "claude", model))
    saetze = mk.einzweck_modelle()
    assert all(s["zweck"] for s in saetze)
    assert {(s["fundstelle"], s["cli"], s["model"]) for s in saetze} == set(erwartet)
    assert len(saetze) == len(erwartet)


def test_klein_kennzeichen_gleicht_waechter(monkeypatch, tmp_path):
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("waechter_5536", ROOT / "scripts/hooks/helferstart_erinnerung.py")
    waechter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(waechter)
    for cli, model in mk.kategorie_quelle():
        assert mk.klein(cli, model) == waechter.ist_kleinliste(model), (cli, model)
    # Vorherige kuratierte Menge: kein Modell darf beim Ableiten hinzukommen/fehlen.
    assert mr.FAMILIEN_ALLOWLIST == {
        "anthropic": {"claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"},
        "openai": {"gpt-6.1-sol", "gpt-6-luna", "gpt-6.1-terra"},
        "google": {"gemini-4-neon"}, "deepseek": {"deepseek-v4.1-flash"},
        "zai": {"glm-5.3-flash"}, "alibaba": {"qwen3.8-flash"},
    }


@pytest.mark.parametrize("fehler", ["leer_a", "leer_b", "token", "basis", "keine_freigabe", "abgeschnitten", "beschriftung"])
def test_leere_oder_widerspruechliche_karte_schaltet_filter_nicht_aus(monkeypatch, tmp_path, fehler):
    # Fehler vorab: leere Ableitung liefert {} und schaltet den Familienfilter aus;
    # unbekannte Freigabe wird sogar als Erlaubnis gewertet (Verify RED).
    text = KARTE.read_text(encoding="utf-8")
    mr, mk = _welt(monkeypatch, tmp_path, text)
    zeilen = text.splitlines()
    if fehler in {"leer_a", "leer_b"}:
        start = next(i for i, z in enumerate(zeilen) if z.startswith(
            "| basismodell |" if fehler == "leer_a" else "| cli | model |"))
        ende = start + 2
        while ende < len(zeilen) and zeilen[ende].startswith("|"):
            ende += 1
        zeilen[start + 2:ende] = []
    elif fehler == "token":
        zeilen = [z.replace("| code-review |", "| unbekannt |") for z in zeilen]
    elif fehler == "basis":
        zeilen = [z.replace("| claude-opus-5-6 | Claude Opus 5.6 |", "| claude-opus-5-6 | Fehlt |") for z in zeilen]
    elif fehler == "keine_freigabe":
        in_a = False
        for i, z in enumerate(zeilen):
            if z.startswith("| basismodell |"):
                in_a = True
            elif in_a and not z.startswith("|"):
                in_a = False
            elif in_a and z.startswith("| "):
                zeilen[i] = z.rsplit("|", 2)[0] + "| — |"
    elif fehler == "abgeschnitten":
        i = next(i for i, z in enumerate(zeilen) if z.startswith("| Claude Opus 5.6 |"))
        zeilen[i] = "| Claude Opus 5.6 | anthropic |"
    else:
        zeilen = [z.replace("| freigabe |", "| freigaben |") for z in zeilen]
    (tmp_path / "karte.md").write_text("\n".join(zeilen), encoding="utf-8")
    # Audit: keine Import-Abbrueche mehr; frische Wahl muss laut scheitern.
    for lesen in (mr._kartenlisten, mk.kategorie_quelle,
                  lambda: _laden("model_registry", monkeypatch).claude_modelle()):
        with pytest.raises(mk.ModellkarteError) as exc:
            lesen()
        assert KARTE.name in str(exc.value)
        assert len(str(exc.value).split(":", 1)[-1].strip()) > 10
    # Selbst bei einer kaputten Karte muss der Waechter laden und berichten.
    monkeypatch.delitem(sys.modules, "model_registry", raising=False)
    monkeypatch.delitem(sys.modules, "modellkarte", raising=False)
    mw = _laden("modellkarte_waechter", monkeypatch)
    frisch = _laden("model_registry", monkeypatch)
    # Fremd-CLI-Grenze: kaputte Karte muss ohne echte Listen-Aufrufe melden.
    monkeypatch.setattr(frisch, "_cli_namen", lambda: ("claude",))
    erg = mw.pruefe()
    assert not erg["gelistet_ok"] and not erg["live_ok"]
    report = mw.render_report(erg)
    assert KARTE.name in report and "ausgefallen" in report
    assert not erg["tot"] and not erg["uneingeordnet"]
    # Nur die ausdrueckliche Prozess-Setzung darf die Reissleine betaetigen.
    # setattr liest zuvor den kaputten Lazy-Wert; direktes Setzen entspricht
    # mr.FAMILIEN_ALLOWLIST = {} und braucht gerade KEIN erfolgreiches Lesen.
    monkeypatch.setitem(mr.__dict__, "FAMILIEN_ALLOWLIST", {})
    assert mr._familie_erlaubt("claude-erfunden", "anthropic")


def test_registry_als_paket_importierbar(monkeypatch):
    # Unterprozess zwingend: conftest verdeckt den fehlenden scripts-Suchpfad.
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    code = '''
import sys
from pathlib import Path
root = Path.cwd()
assert str(root / "scripts") not in sys.path
from scripts import model_registry, langfuse_modelle
import modellkarte_tabellen as tabellen
import modellkarte
import model_registry as direkt
assert tabellen.ModellkarteError is modellkarte.ModellkarteError
assert tabellen.ModellkarteError is model_registry._kartentabellen.ModellkarteError
assert langfuse_modelle.model_registry is direkt
assert langfuse_modelle._register_modelle()
# Fremdes Paket scripts stoert die direkten Verbraucher nicht.
import types
sys.modules['scripts'] = types.ModuleType('scripts')
import importlib.util
for name in ('model_registry', 'modellkarte', 'langfuse_modelle'):
    spec = importlib.util.spec_from_file_location('fremd_' + name, root / 'scripts' / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if name == 'langfuse_modelle':
        assert m.model_registry is direkt
'''
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                       **verborgen_kwargs())
    # 60 s: grosszuegiger Haenger-Schutz des reinen Importtests, keine Betriebsgrenze.
    assert p.returncode == 0, p.stderr


def test_waechter_prueft_claude_gegen_katalog(monkeypatch, tmp_path):
    # Naechster: test_toter_zugang_erkannt injiziert die Live-Liste; nur hier
    # muss der echte Default-Leser den unabhaengigen Katalog verwenden.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    mw = _laden("modellkarte_waechter", monkeypatch)
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {"claude-nur-katalog": {}}}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "_cli_namen", lambda: ("claude",))
    monkeypatch.setattr(mr, "cache_leeren", lambda: None)
    erg = mw.pruefe(kategorie_fn=lambda: {("claude", "claude-nur-karte"): {}})
    # Audit 12f8bd5a1b82: nur Tabelle D belegt Verzug; der erfundene
    # Name hat keinen Messbeleg und muss wieder als toter Zugang auffallen.
    assert erg["tot"] == [("claude", "claude-nur-karte")]
    assert erg["nicht_gefuehrt"] == []
    assert erg["uneingeordnet"] == [("claude", "claude-nur-katalog")]
    assert not erg["fehler"]
    pfad.write_text("{}", encoding="utf-8")
    erg = mw.pruefe(kategorie_fn=lambda: {("claude", "claude-nur-karte"): {}})
    assert not erg["live_ok"]
    assert not erg["tot"] and not erg["uneingeordnet"]
    assert "Claude" in mw.render_report(erg) and "nicht pruefbar" in mw.render_report(erg)


def test_ausdruecklicher_claude_name_aus_katalog_bleibt_erlaubt(monkeypatch, tmp_path):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {"claude-fable-5-2": {}}}}), encoding="utf-8")
    assert mr.pruefe_modellname("claude", "claude-fable-5-2", katalog_pfad=str(pfad))[0]
    assert "claude-fable-5-2" not in mr.claude_modelle()[0]
    kandidaten = mr.alle_kandidaten(runner=lambda: "", katalog_pfad=str(pfad), melder=lambda _: None)
    assert "claude-fable-5-2" not in {k["model"] for k in kandidaten}
    ok, meldung = mr.pruefe_modellname("claude", "claude-tippfehler", katalog_pfad=str(pfad))
    assert not ok and KARTE.name in meldung
    pfad.write_text("{}", encoding="utf-8")
    meldungen = []
    ok, meldung = mr.pruefe_modellname("claude", "claude-tippfehler", katalog_pfad=str(pfad), melder=meldungen.append)
    assert ok and "NICHT geprueft" in meldung
    assert any("KATALOG-AUSFALL" in m for m in meldungen)


@pytest.mark.parametrize("inhalt", ["{}", "[]", "null", '"text"'])
def test_leerer_katalog_wird_laut_gemeldet(monkeypatch, tmp_path, inhalt):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = tmp_path / "katalog.json"
    pfad.write_text(inhalt, encoding="utf-8")
    meldungen = []
    assert mr.katalog(str(pfad), meldungen.append) is None
    assert len(meldungen) == 1 and "KATALOG-AUSFALL" in meldungen[0]
    assert "leer oder kein Objekt" in meldungen[0]


def test_fehlender_preis_sperrt_andere_modelle_nicht(monkeypatch, tmp_path, capsys):
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    lm = _laden("langfuse_modelle", monkeypatch)
    monkeypatch.setattr(lm, "model_registry", mr)
    altpreise = {n: json.dumps(v, sort_keys=True) for n, v in lm.MODELLE.items()}
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {"anthropic": {"claude-sonnet-5-6", "claude-ohne-preis"}})
    assert lm._register_modelle() == ["claude-sonnet-5-6"]
    err = capsys.readouterr().err
    assert "HINWEIS" in err and "claude-ohne-preis" in err and "Preis" in err
    assert {n: json.dumps(v, sort_keys=True) for n, v in lm.MODELLE.items()} == altpreise
    monkeypatch.setattr(lm, "_umgebung", lambda: {})
    monkeypatch.setattr(lm, "_kopf", lambda: None)
    monkeypatch.setattr(lm, "_alle_definitionen", lambda _: [])
    assert lm.main(["pruefen"]) == 1  # fehlende Definition, NICHT globaler Exit 3
    assert "claude-sonnet-5-6" in capsys.readouterr().out


def test_fehlender_preis_ist_befund(monkeypatch, tmp_path, capsys):
    # Fehler vorab / Verify RED: fehlende Preise verschwinden trotz sonst
    # deckungsgleicher Definitionen aus Befundzahl und Exit-Code.
    # Naechster: test_fehlender_preis_sperrt_andere_modelle_nicht hat auch
    # fehlende Definitionen; deren Exit 1 verdeckt den fehlenden Preisbefund.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    lm = _laden("langfuse_modelle", monkeypatch)
    monkeypatch.setattr(lm, "model_registry", mr)
    name = "claude-sonnet-5-6"
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {"anthropic": {name, "claude-ohne-preis"}})
    monkeypatch.setattr(lm, "_umgebung", lambda: {})
    monkeypatch.setattr(lm, "_kopf", lambda: None)
    definition = lm._koerper(name)
    monkeypatch.setattr(lm, "_alle_definitionen", lambda _: [definition])
    assert lm.main(["pruefen"]) == 1
    ausgabe = capsys.readouterr()
    assert name in ausgabe.out and "deckungsgleich" in ausgabe.out
    assert "1 von 2" in ausgabe.out
    assert "claude-ohne-preis" in ausgabe.err
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {"anthropic": {"claude-ohne-preis"}})
    assert lm.main(["pruefen"]) == 3


def test_kaputte_karte_bricht_erst_bei_der_wahl(monkeypatch, tmp_path):
    # Fehler vorab: Import-I/O reissen Preisleser mit; naechster
    # test_unlesbare_karte_bricht_laut_ab prueft keine unbeteiligten Leser.
    text = KARTE.read_text(encoding="utf-8").replace("| code-review |", "| unbekannt |")
    original_open = builtins.open
    import_lesevorgaenge = []

    def import_beobachten(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).resolve() == (tmp_path / "karte.md").resolve():
            import_lesevorgaenge.append(1)
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", import_beobachten)
    mr, mk = _welt(monkeypatch, tmp_path, text)
    lm = _laden("langfuse_modelle", monkeypatch)
    assert import_lesevorgaenge == []
    assert lm.model_registry is mr
    assert lm.MODELLE and mk.ModellkarteError is mr._kartentabellen.ModellkarteError
    # Tagespfad und historische Preisleser duerfen keine Karte verlangen.
    monkeypatch.setattr(lm, "taeglich", lambda *a: 0)
    assert lm.main(["taeglich"]) == 0
    assert lm.erwartete_preisquelle("claude-sonnet-5-6")
    zaehler = []
    lesen = mr._kartentabellen.lese_zeilen

    def gezahlt(*a, **k):
        zaehler.append(1)
        return lesen(*a, **k)

    monkeypatch.setattr(mr._kartentabellen, "lese_zeilen", gezahlt)
    for _ in range(2):
        with pytest.raises(mk.ModellkarteError, match="unbekannt"):
            mr.alle_kandidaten(melder=lambda _: None)
    # Audit dd08c3d9c5ca: Fehler nicht cachen, damit ein kurzer Lesefehler
    # keinen dauerhaften Ausfall bewirkt; jeder Fehlzugriff liest erneut.
    assert len(zaehler) == 2
    assert lm.main(["pruefen"]) == 3
    assert len(zaehler) == 3
    # Frischer gueltiger Bestand: from-Zugriff, Cache und Patch einschliesslich
    # {} wirken; kein Reload bereits gehaltener Fehlerklassen.
    (tmp_path / "karte.md").write_text(KARTE.read_text(encoding="utf-8"), encoding="utf-8")
    mr = _laden("model_registry", monkeypatch)
    from model_registry import FAMILIEN_ALLOWLIST
    assert FAMILIEN_ALLOWLIST is mr.FAMILIEN_ALLOWLIST
    assert mr.claude_modelle()[0]
    assert len(zaehler) == 4
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {})
    assert mr._familie_erlaubt("claude-erfunden", "anthropic")
    assert len(zaehler) == 4


def test_pruef_freigabe_und_orca_melden_kartenfehler(monkeypatch, tmp_path):
    # Fehler vorab: Tabellenfehler entkommt als Traceback statt rotem Befund.
    # Naechster: test_unlesbare_karte_bricht_laut_ab treibt nur Registry-Wahl.
    text = KARTE.read_text(encoding="utf-8")
    zeile = next(z for z in text.splitlines() if z.startswith("| Claude Opus 5.6 |"))
    mr, mk = _welt(monkeypatch, tmp_path, text.replace(zeile, "| Claude Opus 5.6 | anthropic |"))
    pf = _laden("pruef_freigabe", monkeypatch)
    bestand = ROOT / pf.BESTAND
    fehler = pf.waechter(karte_pfad=tmp_path / "karte.md", bestand_pfad=bestand)
    assert fehler and fehler[0]["severity"] == "🔴"
    assert "Spalten" in fehler[0]["text"]
    ok, grund = pf.freigabe_gueltig("Claude Opus 5.6", "audit",
                                  karte_pfad=tmp_path / "karte.md", bestand_pfad=bestand)
    assert not ok and "Spalten" in grund
    ot = _laden("orca_ticket", monkeypatch)
    for werkzeug, modell in (("opencode", None), ("claude", "claude-opus-5-6"),
                            ("antigravity", "gemini-4-neon")):
        with pytest.raises(ot.Abbruch, match="Modellkarte nicht lesbar"):
            ot.modell_aufloesen(werkzeug, modell)
    assert ot.modell_aufloesen("claude", None) is None
    assert mk.ModellkarteError is mr._kartentabellen.ModellkarteError


def test_waechter_mit_echter_karte_ohne_fehlalarm(monkeypatch, tmp_path):
    # Fehler vorab: echte Karte fuehrt Kurznamen und Claude-IDs vor Katalog;
    # test_waechter_prueft_claude_gegen_katalog verwendet nur erfundene Namen.
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    mw = _laden("modellkarte_waechter", monkeypatch)
    gelistet = mk.kategorie_quelle()
    namen = {}
    for cli, name in gelistet:
        namen.setdefault(cli, []).append(name)
    pfad = tmp_path / "katalog.json"
    volle = {n: {} for n in namen["claude"] if n not in mr.CLAUDE_ALIASE}
    pfad.write_text(json.dumps({"anthropic": {"models": volle}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "bekannte_namen", lambda **kw: {c: list(ns) for c, ns in namen.items()})
    erg = mw.pruefe()
    assert not erg["tot"] and not erg["uneingeordnet"] and not erg["fehler"]
    assert not erg["nicht_gefuehrt"] and not mw._hat_drift(erg)
    # Belegter Katalog-Verzug #5277: keine falschen toten Zugaenge, Exit 0.
    del volle["claude-opus-5-6"]
    del volle["claude-sonnet-5-6"]
    pfad.write_text(json.dumps({"anthropic": {"models": volle}}), encoding="utf-8")
    erg = mw.pruefe()
    assert erg["nicht_gefuehrt"] == [("claude", "claude-opus-5-6"), ("claude", "claude-sonnet-5-6")]
    assert not erg["tot"] and not mw._hat_drift(erg)
    assert "im Katalog nicht geführt" in mw.render_report(erg)
    assert mw.main([]) == 0
    volle["claude-neu-5536"] = {}
    pfad.write_text(json.dumps({"anthropic": {"models": volle}}), encoding="utf-8")
    erg = mw.pruefe()
    assert erg["uneingeordnet"] == [("claude", "claude-neu-5536")]
    assert mw.main([]) == 1


def test_voller_listen_ausfall_bleibt_erkennbar(monkeypatch, tmp_path):
    # Fehler vorab: Karten-Namen verdecken das Leersignal fuer die Waehler.
    # Naechster: test_claude_modelle_waehlbar_ohne_katalog faengt nur Teilausfall.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = str(tmp_path / "fehlt.json")
    meldungen = []
    assert mr.alle_kandidaten(runner=lambda: "", katalog_pfad=pfad, melder=meldungen.append) == []
    assert any("REGISTRY-AUSFALL" in m and "keine Kandidaten" in m for m in meldungen)
    mr.cache_leeren()
    kandidaten = mr.alle_kandidaten(runner=lambda: "openai/gpt-6.1-sol", katalog_pfad=pfad, melder=meldungen.append)
    assert {k["model"] for k in kandidaten if k["cli"] == "claude"} == {
        "claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}


@pytest.mark.parametrize("daten", [
    {"openai": {"models": {"gpt-6.1-sol": {}}}},
    {},
    {"anthropic": {"models": {}}},
], ids=["ohne-anthropic", "leer", "leere-anthropic-modelle"])
@pytest.mark.parametrize("antwort", ["", "openai/gpt-6.1-sol"],
                         ids=["totalausfall", "andere-liste-antwortet"])
def test_katalog_ohne_claude_belegt_keinen_zugang(monkeypatch, tmp_path, daten, antwort):
    # Fehler vorab: Lesbarer Katalog ohne Claude-Inventar verdeckt Totalausfall.
    # Naechster: test_voller_listen_ausfall_bleibt_erkennbar nutzt nur fehlenden Katalog.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    inventar_lesen = mr.claude_katalog_modelle
    auswertungen = []

    def inventar(*args, **kwargs):
        auswertungen.append(kwargs["katalog_daten"])
        return inventar_lesen(*args, **kwargs)

    monkeypatch.setattr(mr, "claude_katalog_modelle", inventar)
    meldungen = []
    kandidaten = mr.alle_kandidaten(
        runner=lambda: antwort, katalog_pfad=str(pfad), melder=meldungen.append)
    if antwort:
        assert {k["model"] for k in kandidaten if k["cli"] == "claude"} == {
            "claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"}
        assert not any("keine Kandidaten" in m for m in meldungen)
    else:
        assert kandidaten == []
        assert any("REGISTRY-AUSFALL" in m and "keine Kandidaten" in m for m in meldungen)
    assert sum("KATALOG-AUSFALL" in m for m in meldungen) == 1
    assert len(auswertungen) == (1 if daten else 0)


def test_taeglich_startet_als_skript(tmp_path):
    # Fehler vorab: Paketimport im Tagespfad scheitert ohne Repo-Wurzel.
    # Naechster: test_registry_als_paket_importierbar startet keinen Dateipfad.
    # Echte Skriptkopie; nur die Netzgrenze wird durch ein Backend ersetzt.
    scripts = tmp_path / "repo" / "scripts"
    scripts.mkdir(parents=True)
    for name in ("langfuse_modelle.py", "model_registry.py", "modellkarte_tabellen.py"):
        (scripts / name).write_bytes((ROOT / "scripts" / name).read_bytes())
    (scripts / "__init__.py").write_text("", encoding="utf-8")
    (scripts / "spuren_backend.py").write_text(
        "class SpurenBackendFehler(RuntimeError): pass\n"
        "def _anfrage(*a, **k):\n"
        "    raise SpurenBackendFehler('NETZGRENZE_5536')\n", encoding="utf-8")
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.update(LANGFUSE_BASE_URL="http://ungueltig.invalid",
               LANGFUSE_PUBLIC_KEY="test", LANGFUSE_SECRET_KEY="test")
    # 60 s aus dem Importtest: Haenger-Schutz, keine erhoehte Betriebsgrenze.
    p = subprocess.run([sys.executable, str(scripts / "langfuse_modelle.py"),
                        "taeglich", "--namensliste", str(tmp_path / "namen.json"),
                        "--bericht", str(tmp_path / "bericht.json")],
                       cwd=fremd, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60,
                       **verborgen_kwargs())
    assert p.returncode == 3, p.stderr
    assert "E1 BLOCKER: NETZGRENZE_5536" in p.stdout
    assert "Traceback" not in p.stderr


def test_kartenfehler_wird_nicht_gemerkt(monkeypatch, tmp_path):
    # Fehler vorab: kurzer Lesefehler sperrt auch die inzwischen reparierte Karte.
    # Naechster: test_unlesbare_karte_bricht_laut_ab prueft keinen zweiten Zugriff.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    lesen = mr._kartentabellen.lese_zeilen
    versuche = []

    def kurz_unlesbar(*a, **k):
        versuche.append(1)
        if len(versuche) == 1:
            raise mr._kartentabellen.ModellkarteError("kurzer Lesefehler")
        return lesen(*a, **k)

    monkeypatch.setattr(mr._kartentabellen, "lese_zeilen", kurz_unlesbar)
    with pytest.raises(mr._kartentabellen.ModellkarteError, match="kurzer Lesefehler"):
        mr.claude_modelle()
    namen = mr.claude_modelle()[0]
    assert "claude-sonnet-5-6" in namen
    assert mr.claude_modelle()[0] == namen and len(versuche) == 2
    mr.cache_leeren()
    assert mr.claude_modelle()[0] == namen and len(versuche) == 3


def test_waechter_meldet_weggefallenes_claude_modell(monkeypatch, tmp_path):
    # Fehler vorab: ein verschwundenes Haiku wird als Katalog-Verzug versteckt.
    # Naechster: test_waechter_mit_echter_karte_ohne_fehlalarm prueft nur D-Namen.
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    mw = _laden("modellkarte_waechter", monkeypatch)
    namen = {}
    for cli, name in mk.kategorie_quelle():
        namen.setdefault(cli, []).append(name)
    pfad = tmp_path / "katalog.json"
    volle = {n: {} for n in namen["claude"]
             if n not in mr.CLAUDE_ALIASE and n != "claude-haiku-5-5"}
    pfad.write_text(json.dumps({"anthropic": {"models": volle}}), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "bekannte_namen", lambda **kw: {c: list(ns) for c, ns in namen.items()})
    erg = mw.pruefe()
    assert erg["tot"] == [("claude", "claude-haiku-5-5")]
    assert not erg["nicht_gefuehrt"]
    assert "claude-haiku-5-5" in mw.render_report(erg)
    assert mw.main([]) == 1


def test_gemessene_namen_stehen_in_der_karte(monkeypatch, tmp_path):
    # Fehler vorab: gemessene Ausnahmen verschwinden aus dem Datenvertrag.
    # Naechster: test_feste_einzweck_modelle_stehen_in_der_karte prueft Tabelle C.
    mr, mk = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    tabellen = mr._kartentabellen
    zeilen = tabellen.lese_zeilen()
    saetze = tabellen._parse_tabelle(zeilen, tabellen._finde_header(zeilen, "model", "gemessen_am"))
    assert saetze == [
        {"model": "claude-opus-5-6", "gemessen_am": "2026-12-21", "beleg": "#5277"},
        {"model": "claude-sonnet-5-6", "gemessen_am": "2026-12-21", "beleg": "#5277"},
    ]
    assert all(("claude", s["model"]) in mk.kategorie_quelle() for s in saetze)
    text = KARTE.read_text(encoding="utf-8")
    text = text.replace("| claude-opus-5-6 | 2026-12-21 | #5277 |", "| claude-fehlt-in-b | 2026-12-21 | #5277 |")
    (tmp_path / "karte.md").write_text(text, encoding="utf-8")
    with pytest.raises(mk.ModellkarteError, match="claude-fehlt-in-b"):
        mr._kartenlisten()


def test_kartenname_ohne_katalog_eintrag_wird_laut_gemeldet(monkeypatch, tmp_path):
    # Fehler vorab: Karten-Tippfehler wird ohne Warnung bestaetigt und gewaehlt.
    # Naechster: test_neues_modell_braucht_nur_die_karte prueft nur Waehlbarkeit.
    text = KARTE.read_text(encoding="utf-8").replace("claude-haiku-5-5", "claude-haikuu-5-5")
    mr, _ = _welt(monkeypatch, tmp_path, text)
    pfad = tmp_path / "katalog.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {"claude-haiku-5-5": {}}}}), encoding="utf-8")
    meldungen = []
    ok, meldung = mr.pruefe_modellname("claude", "claude-haikuu-5-5", katalog_pfad=str(pfad), melder=meldungen.append)
    assert ok and "claude-haikuu-5-5" in meldung
    assert any("claude-haikuu-5-5" in m and "Katalog" in m for m in meldungen)
    for name in ("claude-opus-5-6", "claude-sonnet-5-6", "sonnet"):
        meldungen.clear()
        assert mr.pruefe_modellname("claude", name, katalog_pfad=str(pfad), melder=meldungen.append) == (True, "")
        assert not meldungen
    meldungen.clear()
    kandidaten = mr.alle_kandidaten(runner=lambda: "openai/gpt-6.1-sol", katalog_pfad=str(pfad), melder=meldungen.append)
    assert any(k["model"] == "claude-haikuu-5-5" for k in kandidaten)
    warnungen = [m for m in meldungen if "Katalog" in m and "claude-haikuu-5-5" in m]
    assert len(warnungen) == 1
    assert "claude-fable-5-2" not in warnungen[0]  # keine Freigabe
    assert "claude-opus-5-6" not in warnungen[0]  # gemessene Ausnahme
    meldungen.clear()
    assert mr.pruefe_modellname("claude", "claude-haikuu-5-5", katalog_pfad=str(tmp_path / "fehlt.json"), melder=meldungen.append)[0]
    assert any("KATALOG-AUSFALL" in m for m in meldungen)
    assert not any("Tippfehler" in m for m in meldungen)


def test_anlegen_meldet_fehlenden_preis(monkeypatch, tmp_path, capsys):
    # Fehler vorab: anlegen liefert trotz uebersprungenem Modell Exit 0/Befunde 0.
    # Naechster: test_fehlender_preis_ist_befund prueft nur pruefen.
    mr, _ = _welt(monkeypatch, tmp_path, KARTE.read_text(encoding="utf-8"))
    lm = _laden("langfuse_modelle", monkeypatch)
    name = "claude-sonnet-5-6"
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {"anthropic": {name, "claude-ohne-preis"}})
    monkeypatch.setattr(lm, "_umgebung", lambda: {})
    monkeypatch.setattr(lm, "_kopf", lambda: None)
    definitionen = []
    monkeypatch.setattr(lm, "_alle_definitionen", lambda _: list(definitionen))

    def senden(methode, pfad, umg, koerper):
        assert methode == "POST" and pfad == "/api/public/models"
        definitionen.append(koerper)
        return 201, {}

    monkeypatch.setattr(lm, "_anfrage", senden)
    assert lm.main(["anlegen"]) == 1
    ausgabe = capsys.readouterr()
    assert "claude-ohne-preis" in ausgabe.out and "Befunde 1" in ausgabe.out
    assert name in ausgabe.out and "ANGELEGT" in ausgabe.out
    assert len(definitionen) == 1 and definitionen[0]["modelName"] == name
    assert lm.main(["zeigen"]) == 0
    assert "claude-ohne-preis" in capsys.readouterr().out


def test_pruef_freigabe_lehnt_unbekanntes_zeichen_ab(monkeypatch, tmp_path):
    # Fehler vorab: neben pruefung bleibt ein unbekanntes Token unentdeckt.
    # Naechster: test_pruef_freigabe_und_orca_melden_kartenfehler prueft Spaltenbruch.
    text = KARTE.read_text(encoding="utf-8")
    _welt(monkeypatch, tmp_path, text)
    pf = _laden("pruef_freigabe", monkeypatch)
    pfad = tmp_path / "karte.md"
    bestand = ROOT / pf.BESTAND
    # Die bestehende Freigabe bleibt unveraendert; zusaetzlich ein falsches Token.
    pfad.write_text(text.replace("| code-review |", "| code-review, unbekannt |"), encoding="utf-8")
    ok, grund = pf.freigabe_gueltig("Claude Opus 5.6", "audit",
                                  karte_pfad=pfad, bestand_pfad=bestand)
    assert not ok and "Unbekanntes Freigabe-Token" in grund
    befunde = pf.waechter(karte_pfad=pfad, bestand_pfad=bestand)
    assert any(b["severity"] == "🔴" and "Unbekanntes Freigabe-Token" in b["text"]
               for b in befunde)
