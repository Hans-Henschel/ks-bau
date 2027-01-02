#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für scripts/doc_paths.py (SYS-STATUS-001 / W-UI3.4).

Deckt: Form der Allowlist-Wurzeln (die Paritaet mit den Board-Modulen entfiel mit
W-ABBAU-4B, #1003, weil beide Module geloescht sind),
to_allowed_doc_rel (erlaubt/Traversal/Fremdpfad/Case/falsche-Endung/NUL/leer).
Lauffähig ohne pytest:  python3 tests/test_doc_paths.py
"""

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import time

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
sys.path.insert(0, _SCRIPTS)

import doc_paths as dp  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

try:
    import pytest  # noqa: E402
except ImportError:  # Lauf ohne pytest: Attrappe, die die Marke zu einem No-op macht
    class _Attrappe:
        def __getattr__(self, _name):
            return self

        def __call__(self, *_a, **_k):
            return self

    pytest = type("pytest", (), {"mark": _Attrappe()})

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="W4-A5 verlangt den Nachweis, dass zwei gleichzeitige echte Prozesse nicht kollidieren; Threads im selben Prozess teilen die Modul-Globalen MAIN_ROOT/ALLOWED_ROOTS und wuerden genau diese Grenze nicht belegen",
    zustaendig="SYS-PCLAST-01 W4 #1438",
)


# ---- Form der Allowlist-Wurzeln ----

def test_allowed_roots_form():
    # Wurzeln sind absolute realpath-Pfade.
    assert dp.ALLOWED_ROOTS, "keine Allowlist-Wurzeln"
    for root in dp.ALLOWED_ROOTS:
        assert os.path.isabs(root), root
        assert root == os.path.realpath(root), "Wurzel nicht realpath-normalisiert"


# ---- to_allowed_doc_rel ----

_AKTIV = []   # Stapel der aktiven Temp-Roots (leer = ausserhalb von _temp_root)


@contextlib.contextmanager
def _temp_root(*dirs):
    """Je Lauf ein frischer Temp-Ordner als MAIN_ROOT (W4-A5, #1438): nichts wird im
    echten Hauptordner angelegt, zwei gleichzeitige Laeufe teilen keine Dateinamen.

    dp.MAIN_ROOT zeigt auf den Temp-Ordner, dp.ALLOWED_ROOTS auf dieselben Wurzel-Teile
    darunter (aus den echten Wurzeln relativ zum echten MAIN_ROOT abgeleitet, nicht
    dupliziert). Beides wird am Ende zurueckgesetzt, der Ordner geloescht.
    """
    old_main, old_roots = dp.MAIN_ROOT, dp.ALLOWED_ROOTS
    real_main = os.path.realpath(old_main)
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="ks_docpaths_"))
    try:
        rels = [os.path.relpath(r, real_main) for r in old_roots]
        dp.MAIN_ROOT = tmp
        dp.ALLOWED_ROOTS = tuple(os.path.realpath(os.path.join(tmp, rel)) for rel in rels)
        for root in dp.ALLOWED_ROOTS:
            os.makedirs(root, exist_ok=True)
        for d in dirs:
            os.makedirs(os.path.join(tmp, d), exist_ok=True)
        _AKTIV.append(tmp)
        yield tmp
    finally:
        if _AKTIV and _AKTIV[-1] == tmp:
            _AKTIV.pop()
        dp.MAIN_ROOT, dp.ALLOWED_ROOTS = old_main, old_roots
        shutil.rmtree(tmp, ignore_errors=True)


def _unter(pfad, wurzel):
    pfad, wurzel = os.path.normcase(os.path.realpath(pfad)), os.path.normcase(os.path.realpath(wurzel))
    try:
        return os.path.commonpath([pfad, wurzel]) == wurzel
    except ValueError:
        return False


def _temp_files(paths_contents):
    """Legt (abs_pfad, inhalt) an - verweigert jeden Pfad, der nicht unter dem aktiven
    Temp-Root liegt (realpath-Vergleich). Beweist konstruktiv: kein Schreiben in den
    echten Hauptordner. Aufraeumen macht _temp_root."""
    for p, content in paths_contents:
        assert _AKTIV and _unter(p, _AKTIV[-1]), f"Schreiben ausserhalb des Temp-Roots verweigert: {p}"
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)


def test_to_rel_gueltige_md_absolut_und_relativ():
    # Gültige erlaubte .md (echte Datei) → forward-slash-rel; absolut UND relativ.
    with _temp_root() as root:
        md = os.path.join(root, _ort_wurzeln.REL_VORHABEN, "konzepte", "KONZEPT_ZZDocPaths_Reso.md")
        _temp_files([(md, "# K")])
        rel_expected = _REL_VORHABEN + "/konzepte/KONZEPT_ZZDocPaths_Reso.md"
        assert dp.to_allowed_doc_rel(md) == rel_expected           # absoluter Pfad
        assert dp.to_allowed_doc_rel(rel_expected) == rel_expected  # schon relativ


def test_to_rel_svg_erlaubt():
    with _temp_root() as root:
        svg = os.path.join(root, _ort_wurzeln.REL_VORHABEN, "konzepte", "KONZEPT_ZZDocPaths_Reso.svg")
        _temp_files([(svg, "<svg></svg>")])
        assert dp.to_allowed_doc_rel(svg) == (_REL_VORHABEN + "/konzepte/KONZEPT_ZZDocPaths_Reso.svg")


def test_to_rel_case_variante_erlaubt():
    if os.name != "nt":
        import pytest      # Datei bleibt ohne pytest lauffaehig (Kopf); nur der Skip braucht es
        pytest.skip("Case-Variante setzt case-insensitives Dateisystem voraus (POSIX ist case-sensitiv)")
    # Case-Variante des absoluten Pfads (auf case-insensitivem FS real existent) →
    # erlaubt (normcase greift). Der zurückgegebene rel trägt die reale Schreibweise.
    with _temp_root() as root:
        md = os.path.join(root, _ort_wurzeln.REL_VORHABEN, "konzepte", "KONZEPT_ZZDocPaths_Case.md")
        _temp_files([(md, "# K")])
        rel = dp.to_allowed_doc_rel(md.upper())
        assert rel is not None, "Case-Variante muss via normcase erlaubt sein"
        assert rel.lower() == (_REL_VORHABEN + "/konzepte/konzept_zzdocpaths_case.md")


def test_to_rel_traversal_none():
    assert dp.to_allowed_doc_rel("../../Windows/win.ini") is None
    assert dp.to_allowed_doc_rel("../../../etc/passwd") is None


def test_to_rel_fremder_absolutpfad_none():
    # Absoluter Fremdpfad außerhalb der Wurzeln (anderes/gleiches Laufwerk) → None.
    assert dp.to_allowed_doc_rel("C:/Windows/x.ini") is None
    with _temp_root() as root:
        cfg = os.path.join(root, "config.py")
        _temp_files([(cfg, "x=1")])
        assert dp.to_allowed_doc_rel(cfg) is None   # MAIN_ROOT, nicht Doc-Wurzel


def test_to_rel_falsche_endung_none():
    # Echte .py/.txt unter erlaubter Wurzel → None (nur .md/.svg).
    with _temp_root() as root:
        py = os.path.join(root, _ort_wurzeln.REL_VORHABEN, "konzepte", "ZZDocPaths_falsch.py")
        txt = os.path.join(root, _ort_wurzeln.REL_VORHABEN, "konzepte", "ZZDocPaths_falsch.txt")
        _temp_files([(py, "x=1"), (txt, "hallo")])
        assert dp.to_allowed_doc_rel(py) is None
        assert dp.to_allowed_doc_rel(txt) is None


def test_to_rel_nul_und_leer_none():
    assert dp.to_allowed_doc_rel(_REL_VORHABEN + "/konzepte/x\x00.md") is None
    assert dp.to_allowed_doc_rel("") is None
    assert dp.to_allowed_doc_rel(None) is None


def test_plan_pfad_nicht_erlaubt():
    # `plan/` ist abgeschafft (E5e): selbst eine echte Datei dort ist keine erlaubte Doc.
    with _temp_root() as root:
        md = os.path.join(root, "plan", "konzepte", "KONZEPT_ZZDocPaths_Plan.md")
        _temp_files([(md, "# K")])
        assert dp.to_allowed_doc_rel(md) is None
        assert dp.to_allowed_doc_rel("plan/konzepte/KONZEPT_ZZDocPaths_Plan.md") is None


def test_to_rel_nicht_existent_none():
    # Erlaubte Wurzel + Endung, aber Datei existiert nicht → None.
    with _temp_root():
        assert dp.to_allowed_doc_rel(_REL_VORHABEN + "/konzepte/GIBT_ES_NICHT_zzdocpaths.md") is None


# ---- Parallel-Gegenprobe (W4-A5) ----

_DATEI_TESTS = (
    test_to_rel_gueltige_md_absolut_und_relativ,
    test_to_rel_svg_erlaubt,
    test_to_rel_falsche_endung_none,
    test_to_rel_fremder_absolutpfad_none,
    test_to_rel_nicht_existent_none,
)
_WIEDERHOLUNGEN = 20


def _nur_dateitests(syncdir=None, name="x"):
    """Unterprozess-Modus. Mit syncdir: Startschranke (Bereit-Datei anlegen, auf
    Start-Datei warten), danach Zeitfenster (time.time, prozessuebergreifend
    vergleichbar) in eine Datei schreiben."""
    if syncdir:
        _temp_files_roh(os.path.join(syncdir, "bereit_" + name), "")
        while not os.path.exists(os.path.join(syncdir, "start")):
            time.sleep(0.002)
    t0 = time.time()
    for _ in range(_WIEDERHOLUNGEN):
        for fn in _DATEI_TESTS:
            fn()
    if syncdir:
        _temp_files_roh(os.path.join(syncdir, "zeit_" + name), f"{t0} {time.time()}")
    return 0


def _temp_files_roh(pfad, inhalt):
    # Nur fuer den Synchronisationsordner des Elternprozesses (eigener Temp-Ordner).
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt)


def test_temp_files_lehnt_pfad_im_echten_hauptordner_ab():
    echter = os.path.join(dp.MAIN_ROOT, _ort_wurzeln.REL_VORHABEN, "konzepte", "ZZDocPaths_nie_schreiben.md")
    with _temp_root():
        try:
            _temp_files([(echter, "x")])
        except AssertionError:
            pass
        else:
            raise AssertionError("_temp_files haette in den echten Hauptordner geschrieben")
    assert not os.path.exists(echter)
    # ausserhalb jedes _temp_root wird ebenfalls verweigert
    try:
        _temp_files([(echter, "x")])
    except AssertionError:
        pass
    else:
        raise AssertionError("_temp_files ohne aktiven Temp-Root darf nicht schreiben")
    assert not os.path.exists(echter)


def test_zwei_parallele_laeufe_kollidieren_nicht():
    # Zwei Unterprozesse fuehren die Datei-Tests wirklich gleichzeitig aus: Startschranke
    # (beide melden "bereit", erst dann legt der Elternprozess "start" an) und der
    # Elternprozess prueft, dass sich die Zeitfenster ueberlappen. Beide muessen Exit 0
    # haben, im echten Hauptordner darf nichts "ZZDocPaths" liegen.
    # Keine eigene Stoppuhr: Warteschleifen enden ueber Lebenszeichen (Bereit-Datei bzw.
    # Prozessende des Kindes), nicht ueber eine Zeitgrenze.
    me = os.path.abspath(__file__)
    sync = tempfile.mkdtemp(prefix="ks_docpaths_sync_")
    try:
        procs = [
            subprocess.Popen([sys.executable, me, "--nur-dateitests", sync, n],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for n in ("a", "b")
        ]
        for n, p in zip(("a", "b"), procs):
            while not os.path.exists(os.path.join(sync, "bereit_" + n)):
                if p.poll() is not None:
                    raise AssertionError("Unterprozess " + n + " endete vor Bereit: " + p.communicate()[0])
                time.sleep(0.002)
        _temp_files_roh(os.path.join(sync, "start"), "")
        outs = [(p.communicate()[0], p.returncode) for p in procs]
        for out, rc in outs:
            assert rc == 0, out
        fenster = []
        for n in ("a", "b"):
            with open(os.path.join(sync, "zeit_" + n), encoding="utf-8") as f:
                fenster.append(tuple(float(x) for x in f.read().split()))
        (a0, a1), (b0, b1) = fenster
        assert a0 < b1 and b0 < a1, f"Zeitfenster ueberlappen nicht: {fenster}"
    finally:
        shutil.rmtree(sync, ignore_errors=True)
    for sub in (_REL_VORHABEN,):
        d = os.path.join(dp.MAIN_ROOT, *sub.split("/"))
        if os.path.isdir(d):
            reste = [f for f in os.listdir(d) if "zzdocpaths" in f.lower()]
            assert not reste, f"Reste im Hauptordner {d}: {reste}"


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} grün")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--nur-dateitests" in sys.argv[1:]:
        i = sys.argv.index("--nur-dateitests")
        raise SystemExit(_nur_dateitests(*sys.argv[i + 1:i + 3]))
    raise SystemExit(_run())
