#!/usr/bin/env python3
"""E23 T5 (#3646): Pruefer-Hinweis „ueberspezifizierter Test“ im Audit-Auftrag.

Prueft die Zusammensetzung von Auftrag und Zusatz in `scripts/gegencheck.py`
(Konstante, Parameter `mit_rueckverfolgung`, Schalter `--mit-rueckverfolgung`,
Fingerabdruck je Variante, Bericht-Feld). Kein Modell-Aufruf: der Adapter-Lauf
(`adapter_puls.warte_beobachtet`) ist ersetzt; ob ein Modell die Frage gut
beantwortet, zeigt nur der Abnahme-Lauf (Beispiel 10) und die Messakte T5.
"""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_puls  # noqa: E402
import brief_preflight as bp  # noqa: E402
import gegencheck as gc  # noqa: E402


@pytest.fixture(autouse=True)
def _e9_audit_transport_isoliert(monkeypatch):
    # #3236 E9.3 / V4: T5 prueft Prompt, Schalter und Fingerabdruck, keinen
    # Issue-/Modelltransport. Den echten Anschluss prueft test_audit_code_review.py.
    monkeypatch.setattr(gc, "_audit_start", lambda *args: None)

#: Vor dem Bau auf dem alten Stand abgelesen (`vorlagen_text("audit")` bei
#: fb991416b0, vor E23 T5): Laenge, SHA-256 des Textes, `prompt_fassung(...)`.
#: NICHT aus dem Code abgeleitet, sonst wuerde der Test zwei Seiten derselben
#: aktuellen Funktion vergleichen.
_ALT_AUDIT_LAENGE = 4643
_ALT_AUDIT_SHA256 = "d0e649f2996b14c0866a9c8a096d12a42df1c60544d999aa04e44232a11b573d"
_ALT_AUDIT_FASSUNG = "d0e649f2996b"

_BLOCK = (bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT + "\n\n"
          "Rückverfolgung: test_x | Plan Abschnitt 1 | „x tut y.“\n")


def test_audit_auftrag_mit_block_enthaelt_ueberspez_zeile_nur_im_audit():
    audit = gc.prompt_mit_format("# Bau\n" + _BLOCK, "audit", mit_rueckverfolgung=True)
    assert gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE in audit
    for art in (None, "plan", "kontra", "treue", "beispiel"):
        for schalter in (False, True):
            text = gc.prompt_mit_format("# X\n", art, mit_rueckverfolgung=schalter)
            assert gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE not in text, (art, schalter)
            assert "überspezifiziert" not in text, (art, schalter)


def test_audit_auftrag_ohne_schalter_hat_weder_pruef_frage_noch_block():
    ohne = gc.prompt_mit_format("# Bau\n", "audit", mit_rueckverfolgung=False)
    assert ohne == gc.prompt_mit_format("# Bau\n", "audit")
    assert gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE not in ohne
    assert "überspezifiziert" not in ohne
    assert "ohne Rückverfolgung" not in ohne
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT not in ohne
    assert gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE not in gc.vorlagen_text("audit")


def test_ueberspez_zeile_ist_nicht_bindend_und_formt_hinweis():
    zeile = gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE
    # Plan E23 T5 Soll 1 (iii): der Prompt selbst weist die Meldung als nicht bindend aus.
    for text in ("nie EINWAND", "nie Grund fuer NO-GO", "kein Erfolgsmass"):
        assert text in zeile
    # Die im Prompt vorgegebenen Zeilenformen sind Hinweise, kippen aber kein GO.
    antwort = ("HINWEIS: überspezifiziert — test_b — Skala 4 — verlangt die Reihenfolge\n"
               "HINWEIS: ohne Rückverfolgung — test_neu\n"
               "VERDIKT: GO\n")
    hinweise = gc.extract_hinweise(antwort)
    assert len(hinweise) == 2
    assert any("überspezifiziert — test_b" in h for h in hinweise)
    assert any("ohne Rückverfolgung — test_neu" in h for h in hinweise)
    assert gc.extract_verdict(antwort)[0] == "GO"
    # Das Wort EINWAND/NO-GO im Prompt selbst ist kein Urteil.
    assert gc.extract_verdict(zeile)[0] is None


def _lauf(prompt_text, **args_extra):
    """`cmd_check` mit ersetztem Adapter-Lauf; liefert (Bericht-JSON, gesendete Prompt-Dateien).

    Die gesendete Prompt-Datei (Umschlag) und alle Papierfassungen, die der Prueferlesen
    wuerde, werden waehrend des Aufrufs gelesen (sie werden danach aufgeraeumt).
    """
    gesehen = []

    def _fake(argv, puls_datei, on_tick=None, **kw):
        p = Path(argv[argv.index("--prompt-file") + 1])
        eintrag = {"auftrag": p.read_text(encoding="utf-8"),
                   "fassung": argv[argv.index("--prompt-fassung") + 1], "papier": []}
        for token in eintrag["auftrag"].splitlines():
            for kandidat in (token.strip(), token.strip().strip("`").strip("- ").strip()):
                if kandidat.endswith(".md") and Path(kandidat).is_file():
                    eintrag["papier"].append(Path(kandidat).read_text(encoding="utf-8"))
        gesehen.append(eintrag)
        return 0, "VERDIKT: GO\n", ""

    orig = adapter_puls.warte_beobachtet
    adapter_puls.warte_beobachtet = _fake
    tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.md", delete=False, encoding="utf-8")
    tf.write(prompt_text)
    tf.close()
    ausgabe = io.StringIO()
    try:
        args = types.SimpleNamespace(native="claude", prompt_file=tf.name, effort=None,
                                     timeout=0, pruef_art="audit", **args_extra)
        with contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(io.StringIO()):
            gc.cmd_check(args)
    finally:
        adapter_puls.warte_beobachtet = orig
        Path(tf.name).unlink(missing_ok=True)
    return json.loads(ausgabe.getvalue()), gesehen


def test_cmd_check_audit_mit_schalter_haengt_zusatz_an_und_pruefer_liest_block():
    bericht, gesehen = _lauf("# Bau\n" + _BLOCK, mit_rueckverfolgung=True)
    assert bericht["rueckverfolgung_zusatz"] is True
    assert gesehen, "kein Pruefer-Lauf gesehen"
    for eintrag in gesehen:
        # Die Pruef-Frage steht im gesendeten Auftrag (Umschlag) ...
        assert "HINWEIS: überspezifiziert" in eintrag["auftrag"]
        # ... und die Papierfassung, die der Pruefer liest, traegt den Block.
        assert any(_BLOCK.strip() in p for p in eintrag["papier"]), eintrag["papier"]
    # Fingerabdruck der Variante mit Schalter.
    assert gesehen[0]["fassung"] == gc.prompt_fassung(
        gc.vorlagen_text("audit", None, True))


def test_cmd_check_audit_ohne_schalter_kein_zusatz_auch_wenn_pruefstoff_die_ueberschrift_enthaelt():
    diff_zitat = ("# Bau\n\n## Bau-Diff des Werkstuecks\n\n+ " + bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT
                  + "\n+ Rückverfolgung: test_x | Plan | „x.“\n")
    bericht, gesehen = _lauf(diff_zitat)   # Schalter fehlt im Namensraum
    assert bericht["rueckverfolgung_zusatz"] is False
    bericht2, _ = _lauf(diff_zitat, mit_rueckverfolgung=False)
    assert bericht2["rueckverfolgung_zusatz"] is False
    for eintrag in gesehen:
        assert "HINWEIS: überspezifiziert" not in eintrag["auftrag"] + "".join(eintrag["papier"]) \
            .replace(diff_zitat, "")
        # #3236 E9.2: neuer Testfrage-Block, T5 bleibt weiterhin ausgeschaltet.
        assert eintrag["fassung"] == gc.prompt_fassung(gc.vorlagen_text("audit"))


def test_main_schalter_wird_gelesen_und_nur_im_audit_wirksam(tmp_path, monkeypatch):
    """`main([... --mit-rueckverfolgung])` ist der echte Aufrufweg des Graphen."""
    prompt = tmp_path / "p.md"
    prompt.write_text("# Bau\n" + _BLOCK, encoding="utf-8")
    gesehen = []

    def _fake(argv, puls_datei, on_tick=None, **kw):
        gesehen.append(argv[argv.index("--prompt-fassung") + 1])
        return 0, "VERDIKT: GO\n", ""

    monkeypatch.setattr(adapter_puls, "warte_beobachtet", _fake)
    ausgaben = []
    for art, schalter in (("audit", True), ("audit", False), ("plan", True)):
        puffer = io.StringIO()
        argv = ["--native", "claude", "--prompt-file", str(prompt), "--pruef-art", art]
        if art == "audit":
            # #5342: der Audit-Aufruf verlangt Bau-Modell, Ticket und Plan-Papier;
            # Bau-Modell aus fremder Familie (openai) zum Native claude, damit die
            # Pruefer-Wahl unveraendert bleibt (der Bauer faellt nicht mit).
            argv += ["--bau-modell", "openai/gpt-6.1-sol",
                     "--audit-ticket", "5342",
                     "--audit-plan-doc", str(prompt)]
        if schalter:
            argv.append("--mit-rueckverfolgung")
        with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(io.StringIO()):
            try:
                gc.main(argv)
            except SystemExit:
                pass
        ausgaben.append(puffer.getvalue())
    assert gesehen, "kein Lauf"
    assert gc.prompt_fassung(gc.vorlagen_text("audit", None, True)) in gesehen
    # #3236 E9.2: der alte Basis-Hash ist im Byte-Gleichheits-Test separat belegt.
    assert gc.prompt_fassung(gc.vorlagen_text("audit")) in gesehen


def test_vorlagen_text_audit_fingerabdruck_mit_und_ohne_schalter_verschieden(monkeypatch, tmp_path):
    mit = gc.vorlagen_text("audit", None, True)
    ohne = gc.vorlagen_text("audit")
    assert mit != ohne
    assert gc.prompt_fassung(mit) != gc.prompt_fassung(ohne)
    # Eine Aenderung am T5-Text aendert den Fingerabdruck mit Schalter.
    monkeypatch.setattr(gc, "PROMPT_AUDIT_UEBERSPEZ_ZEILE",
                        gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE + "Zusatz.\n")
    assert gc.prompt_fassung(gc.vorlagen_text("audit", None, True)) != gc.prompt_fassung(mit)
    assert gc.prompt_fassung(gc.vorlagen_text("audit")) == gc.prompt_fassung(ohne)
    # Ueber `run_adapter()`: der gesendete `--prompt-fassung` folgt dem Schalter.
    gesehen = []

    def warte(argv, puls_datei, **kw):
        gesehen.append(argv[argv.index("--prompt-fassung") + 1])
        return 0, json.dumps({"raw_output": "GO", "meta": {"returncode": 0}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    for schalter in (False, True):
        gc.run_adapter("claude", "test", tmp_path / "p.md", 0, pruef_art="audit",
                       mit_rueckverfolgung=schalter)
    assert gesehen == [gc.prompt_fassung(gc.vorlagen_text("audit")),
                       gc.prompt_fassung(gc.vorlagen_text("audit", None, True))]
    assert gesehen[0] != gesehen[1]


def test_vorlagen_text_ohne_schalter_gleich_wie_vorher():
    """#3236 E9.2 / #5816: nur die zwei neuen Auftragsbloecke aendern den Audittext.

    Die alte Byte-Zusicherung bleibt fuer alle bisherigen Bloecke bestehen;
    T5 bleibt unveraendert bedingt. Kein Abschwaechen der T5-Pruefung.
    """
    neu = gc.vorlagen_text("audit")
    assert neu.count(gc.PROMPT_AUDIT_TESTFRAGE) == 1
    assert neu.count(gc.PROMPT_EIGENE_LAEUFE) == 1
    text = neu.replace(gc.PROMPT_AUDIT_TESTFRAGE, "", 1)
    text = text.replace(gc.PROMPT_EIGENE_LAEUFE, "", 1)
    assert len(text) == _ALT_AUDIT_LAENGE
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == _ALT_AUDIT_SHA256
    assert gc.prompt_fassung(text) == _ALT_AUDIT_FASSUNG


def test_ueberspez_prompt_traegt_skala_und_wortlaut_aus_beleg():
    z = gc.PROMPT_AUDIT_UEBERSPEZ_ZEILE
    assert "Skala 1-4" in z
    # Die zwei Skalen-Anker wörtlich aus `prompt_judge.md` (Beleg, gelaufen 3 von 3).
    assert "1 = prueft nur, was die Anforderung verlangt" in z
    assert ("4 = verlangt Details, die die Anforderung nicht festlegt, sodass eine "
            "korrekte andere Umsetzung rot wird") in z
    assert "ab Skala 3" in z
    assert "HINWEIS: überspezifiziert — <Test-ID> — Skala <3 oder 4> — <Grund in einem Satz>" in z
    assert "HINWEIS: ohne Rückverfolgung — <Test-ID>" in z
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT in z
    # Die Frage nennt den Satz der Zeile `Rückverfolgung:` als einzige Anforderung.
    assert "Nur dieser Satz" in z


def test_main_hilfe_nennt_schalter(capsys):
    with pytest.raises(SystemExit):
        gc.main(["--help"])
    assert "--mit-rueckverfolgung" in capsys.readouterr().out
