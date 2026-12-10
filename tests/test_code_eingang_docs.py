"""E1: statisch adressierte Markdown-Eingaenge bleiben sichtbar und erklaert."""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import testgate  # noqa: E402

LISTE = ROOT / testgate.CODE_EINGANG_DOCS_DATEI
DOC_ROOTS = ("docs/", "regeln/")


def _daten():
    return json.loads(LISTE.read_text(encoding="utf-8"))


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def _ist_getrackt(pfad):
    return _git("ls-files", "--error-unmatch", pfad).returncode == 0


def _ist_ignoriert(pfad):
    """`git check-ignore` matcht rein auf den Pfad — funktioniert auch, wenn die
    Datei (noch) nicht generiert/vorhanden ist, z. B. in einem frischen Publish-
    Kandidaten-Checkout ohne gelaufenen Board-Render."""
    return _git("check-ignore", "-q", pfad).returncode == 0


def _pruefe_liste(daten):
    assert daten["code_eingang"] and daten["nicht_steuer"]
    alle = [e["pfad"] for rubrik in ("code_eingang", "nicht_steuer") for e in daten[rubrik]]
    assert len(alle) == len(set(alle))
    for e in daten["code_eingang"]:
        # Existenz-Pflicht gilt NUR fuer code_eingang: diese Docs sind echte
        # Code-Eingaenge und muessen im untersuchten Baum liegen.
        assert e["pfad"].startswith(DOC_ROOTS) and e["pfad"].endswith(".md")
        assert (ROOT / e["pfad"]).is_file(), e
        assert isinstance(e["grund"], str) and e["grund"].strip(), e
        assert e["leser"] and e["warum_md"].strip(), e
    for e in daten["nicht_steuer"]:
        # Kein Existenz-Zwang hier: ein `erzeugt`-Eintrag darf in einem frischen
        # Checkout (z. B. Publish-Kandidat K) fehlen, solange git ihn als
        # ignoriert/erzeugt kennt. Ein NICHT als `erzeugt` markierter Eintrag
        # muss dagegen getrackt sein — sonst waere er weder im Baum noch erklaert.
        assert e["pfad"].startswith(DOC_ROOTS) and e["pfad"].endswith(".md")
        assert isinstance(e["grund"], str) and e["grund"].strip(), e
        if e.get("erzeugt"):
            assert _ist_ignoriert(e["pfad"]), e
        else:
            assert _ist_getrackt(e["pfad"]), e
            assert (ROOT / e["pfad"]).is_file(), e


_MAX_KONST_TIEFE = 3  # Nachbesserung NO-GO/C1: Modul-Konstanten-Ketten bis Tiefe 3.


def _modul_konstanten(tree):
    """Modul-Ebene-Zuweisungen `NAME = <Pfad-Ausdruck>` (direkte `tree.body`-Kinder)
    — die Grundlage der Konstanten-Aufloesung (C1). Erfasst `ast.Assign` mit einem
    einzelnen Namens-Ziel, `ast.AnnAssign` mit Wert (`DOC: str = "regeln"`, auch
    `Final`-Annotationen — die Annotation selbst wird nicht geprueft) und die
    einfache Tupel-Zuweisung `A, B = "x", "y"` (Ziel- und Wert-Tupel gleicher
    Laenge, nur Namens-Ziele). Funktions-lokale Variablen, Datei-uebergreifende
    Konstanten (z. B. `modul.KONSTANTE`), verschachtelte/gesternte Tupel-Ziele und
    Tupel-Zuweisungen aus einem nicht-literalen Wert (`A, B = func()`) stehen hier
    bewusst NICHT drin — das ist die benannte dynamische Luecke."""
    konst = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                konst[target.id] = node.value
            elif isinstance(target, (ast.Tuple, ast.List)) \
                    and isinstance(node.value, (ast.Tuple, ast.List)) \
                    and len(target.elts) == len(node.value.elts) \
                    and all(isinstance(t, ast.Name) for t in target.elts):
                for ziel, wert in zip(target.elts, node.value.elts):
                    konst[ziel.id] = wert
        elif isinstance(node, ast.AnnAssign) and node.value is not None \
                and isinstance(node.target, ast.Name):
            konst[node.target.id] = node.value
    return konst


def _statische_pfade(node, konst, first=True, tiefe=0):
    """Feste String-/Path-/join-Segmente PLUS die erste Position als Wurzel-
    Platzhalter (`__ROOT__`), egal ob Name, Attribut, Index oder Aufruf (NO-GO-
    Nachbesserung). Modul-Konstanten (Regel 1) werden bis `_MAX_KONST_TIEFE`
    aufgeloest (C1) — tiefer, oder funktions-lokal, oder aus einer anderen Datei
    importiert (`modul.KONSTANTE`), bleibt die dokumentierte dynamische Luecke.
    `+`-Verkettung (Hinweis deepseek) wird wie `/` behandelt, nur ohne
    eingefuegten Trenner; `os.sep` zaehlt dabei als Trenner-Literal."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.replace("\\", "/")
    if isinstance(node, (ast.Tuple, ast.List)):
        return None
    if isinstance(node, ast.Attribute) and node.attr == "sep" \
            and isinstance(node.value, ast.Name) and node.value.id == "os":
        return "/"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        a = _statische_pfade(node.left, konst, first, tiefe)
        b = _statische_pfade(node.right, konst, False, tiefe)
        return "/".join((a, b)) if a is not None and b is not None else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a = _statische_pfade(node.left, konst, first, tiefe)
        b = _statische_pfade(node.right, konst, False, tiefe)
        return (a + b) if a is not None and b is not None else None
    if isinstance(node, ast.Call):
        name = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        if name in {"Path", "join"}:
            parts = [_statische_pfade(arg, konst, first and i == 0, tiefe)
                     for i, arg in enumerate(node.args)]
            if parts and all(part is not None for part in parts):
                return "/".join(parts)
            return None
        # Jeder andere Aufruf (os.path.dirname/abspath, .resolve(), …): in erster
        # Position eine dynamische Wurzel, sonst unbekannt und verworfen.
        return "__ROOT__" if first else None
    if isinstance(node, ast.Name):
        if node.id in konst and tiefe < _MAX_KONST_TIEFE:
            return _statische_pfade(konst[node.id], konst, first, tiefe + 1)
        return "__ROOT__" if first else None
    # Attribut-Ketten (Path(...).parent.parent) und Subscripts (parents[1]) ohne
    # eigene Sonderregel: in erster Position dynamische Wurzel, sonst unbekannt.
    return "__ROOT__" if first else None


def _kandidaten(text):
    """Nimmt nur konkrete repo-relative Ziele, keine Wildcards/Test-Attrappen."""
    if not text or any(c in text for c in "*{}%<>"):
        return set()
    matches = re.findall(r"(?:docs|plan|regeln)/[\w./-]+\.md", text)
    # W-RK-5 E2: eine flach genannte Regel (`regeln/<name>.md`) liegt im Ordner ihrer Lage; Aufloesung
    # ueber den Namen (eine Suche unter regeln/, ohne _archive), nicht ueber einen festen Pfad.
    return {_regel_ort(p) for p in matches if _regel_ort(p)}


def _regel_ort(p):
    if (ROOT / p).is_file():
        return p
    teile = p.split("/")
    if len(teile) == 2 and teile[0] == "regeln":
        treffer = [t for t in (ROOT / "regeln").glob("*/" + teile[1]) if t.parent.name != "_archive"]
        if len(treffer) == 1:
            return treffer[0].relative_to(ROOT).as_posix()
    return None


def _referenzen(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        raise
    konst = _modul_konstanten(tree)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Call, ast.BinOp)):
            found.update(_kandidaten(_statische_pfade(node, konst)))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Nur echte Pfad-Literale, keine Kommentare/Docstrings.
            if node.value.startswith(DOC_ROOTS):
                found.update(_kandidaten(node.value))
    return found


def test_leerer_grund_faellt_auf():
    daten = _daten()
    daten["code_eingang"][0]["grund"] = ""
    with pytest.raises(AssertionError):
        _pruefe_liste(daten)


def test_statische_skript_referenzen_sind_eingeordnet():
    daten = _daten()
    benannt = {e["pfad"] for rubrik in ("code_eingang", "nicht_steuer") for e in daten[rubrik]}
    gefunden = set()
    for script in (ROOT / "scripts").rglob("*.py"):
        gefunden.update(_referenzen(script.read_text(encoding="utf-8")))
    assert not (gefunden - benannt), "\n".join(sorted(gefunden - benannt))


def test_neuer_statischer_leser_ohne_einordnung_faellt_auf():
    gefunden = _referenzen('from pathlib import Path\nx = Path("regeln") / "BAUKLASSEN.md"')
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in gefunden
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen('os.path.join("regeln", "BAUKLASSEN.md")')
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen('os.path.join(repo_root, "regeln", "BAUKLASSEN.md")')
    neu = _referenzen('from pathlib import Path\nx = Path("regeln") / "feedback_anti_raten.md"')
    assert neu - {e["pfad"] for rubrik in ("code_eingang", "nicht_steuer") for e in _daten()[rubrik]}


def test_dynamische_wurzel_in_erster_position_wird_erkannt():
    """NO-GO-Nachbesserung (opus): eine dynamische Wurzel in erster Position bleibt
    sichtbar, auch wenn sie kein blosser Variablenname ist — Attribut-Kette,
    Subscript oder verschachtelter Aufruf zaehlen jetzt genauso. Alle vier Faelle
    sind die vom Audit konkret benannten uebersehenen Leser."""
    faelle = [
        'import os\n'
        'x = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '
        '"regeln", "BAUKLASSEN.md")',
        'import os\n'
        'x = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", '
        '"regeln", "BAUKLASSEN.md")',
        'from pathlib import Path\n'
        'x = Path(__file__).resolve().parents[1] / "regeln" / "BAUKLASSEN.md"',
        'from pathlib import Path\n'
        'x = Path(__file__).parent.parent / "regeln" / "BAUKLASSEN.md"',
    ]
    for quelle in faelle:
        assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(quelle), quelle


def test_modul_konstanten_werden_bis_tiefe_drei_aufgeloest():
    """C1 (KS-Audit): eine Kette aus Modul-Konstanten (`K3 = os.path.join(K2)` usw.)
    wird bis Tiefe 3 aufgeloest, weil das versteckte feste Segment ("regeln") sonst
    beim naechsten Namen verloren ginge. Eine vierte Stufe ist die benannte
    dynamische Luecke: sie bleibt UNGEFUNDEN statt geraten (kein stiller Voll-Zug)."""
    drei_stufen = (
        'import os\n'
        'K1 = "regeln"\n'
        'K2 = os.path.join(K1)\n'
        'K3 = os.path.join(K2)\n'
        'X = os.path.join(K3, "BAUKLASSEN.md")\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(drei_stufen)

    vier_stufen = (
        'import os\n'
        'K0 = "regeln"\n'
        'K1 = os.path.join(K0)\n'
        'K2 = os.path.join(K1)\n'
        'K3 = os.path.join(K2)\n'
        'X = os.path.join(K3, "BAUKLASSEN.md")\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" not in _referenzen(vier_stufen)


def test_string_verkettung_wird_erkannt():
    """Hinweis deepseek (uebernommen): `wurzel + "/regeln/....md"` und eine
    `os.sep`-Verkettung werden erkannt, solange alle Teile ausser der Wurzel feste
    Strings sind (Beleg-Muster hygiene_checks.py `_roots()`)."""
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(
        'root = irgendwas()\nx = root + "/regeln/' + 'BAUKLASSEN.md"')  # verkettet: synthetischer Quelltext
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(
        'import os\nROOT = irgendwas()\n'
        'x = ROOT + os.sep + "regeln" + os.sep + "BAUKLASSEN.md"')


def test_annassign_modul_konstante_wird_aufgeloest():
    """Audit-Nachbesserung R2 (gpt-6-sol NO-GO, bindend): `ast.AnnAssign` mit
    Typ-Annotation (`DOC: str = "regeln"`) wird wie `ast.Assign` aufgeloest —
    sonst bleibt das mittlere Pfad-Segment unbekannt und der Leser verschwindet
    aus der Liste. Beispiel-Quelltext exakt aus dem Audit-Fund."""
    quelle = (
        'from pathlib import Path\n'
        'DOC: str = "regeln"\n'
        'x = Path(root) / DOC / "feedback_anti_raten.md"\n'
    )
    assert "regeln/bei-mehrdeutigen-hans-aussagen/feedback_anti_raten.md" in _referenzen(quelle)


def test_final_annotation_und_einfache_tupel_zuweisung_werden_aufgeloest():
    """Im selben Zug geprueft (Brief-Auftrag Punkt 1): `Final`-Annotationen
    laufen ueber denselben AnnAssign-Zweig (Annotation selbst wird nicht
    geprueft); eine einfache Tupel-Zuweisung mit Namens-Zielen und literalem
    Werte-Tupel gleicher Laenge wird ebenfalls aufgeloest."""
    final_quelle = (
        'from typing import Final\n'
        'from pathlib import Path\n'
        'DOC: Final = "regeln"\n'
        'x = Path(root) / DOC / "BAUKLASSEN.md"\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(final_quelle)

    tupel_quelle = (
        'from pathlib import Path\n'
        'DOC, DATEI = "regeln", "BAUKLASSEN.md"\n'
        'x = Path(root) / DOC / DATEI\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" in _referenzen(tupel_quelle)


def test_dynamische_luecken_bleiben_dokumentiert_und_unerkannt():
    """Benannte Grenzen (nicht geloest, hier nur belegt statt nur behauptet):
    f-Strings, funktions-lokale Variablen, Datei-uebergreifende Konstanten
    (`modul.KONSTANTE`), Tupel-Zuweisungen aus einem nicht-literalen Wert
    (`A, B = func()`) und verschachtelte/gesternte Tupel-Ziele bleiben die
    dynamische Luecke — kein falscher Fund, aber auch kein stiller Vollzug."""
    assert not _referenzen('name = "x"\nx = f"regeln/{name}.md"')
    lokal = (
        'import os\n'
        'def f():\n'
        '    lokal = os.path.join(os.path.dirname(__file__), "regeln")\n'
        '    x = os.path.join(lokal, "BAUKLASSEN.md")\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" not in _referenzen(lokal)
    fremd = (
        'import fremdmodul\n'
        'x = fremdmodul.VORHABEN_ROOT + "/" + fremdmodul.PLAN_DOC\n'
    )
    assert not _referenzen(fremd)
    tupel_aus_aufruf = (
        'from pathlib import Path\n'
        'DOC, DATEI = irgendwas()\n'
        'x = Path(root) / DOC / DATEI\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" not in _referenzen(tupel_aus_aufruf)
    tupel_verschachtelt = (
        'from pathlib import Path\n'
        '(DOC, DATEI), REST = ("regeln", "BAUKLASSEN.md"), "x"\n'
        'x = Path(root) / DOC / DATEI\n'
    )
    assert "regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md" not in _referenzen(tupel_verschachtelt)


def test_modellkarte_ist_keine_reine_doc_aenderung():
    # B2-Nachbesserung: `root` ist jetzt Pflicht (kein stiller Host-main-Fallback
    # mehr) — der einzige Aufrufer ohne `root` wird hier auf `root=ROOT` umgestellt.
    modellkarte = "docs/referenz/REFERENZ_Modell-Kategorien-v0.md"
    assert testgate._is_doc_only_delta({modellkarte}, root=ROOT) is False
    assert testgate._is_doc_only_delta({"regeln/MEMORY.md"}, root=ROOT) is True


def test_ungueltige_oder_fehlende_liste_ist_keine_leere_ausnahme(tmp_path):
    with pytest.raises(testgate.TestgateError, match="CODE_EINGANG_DOCS"):
        testgate._is_doc_only_delta({"regeln/MEMORY.md"}, root=tmp_path)
    p = tmp_path / testgate.CODE_EINGANG_DOCS_DATEI
    p.parent.mkdir()
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(testgate.TestgateError, match="CODE_EINGANG_DOCS"):
        testgate._is_doc_only_delta({"regeln/MEMORY.md"}, root=tmp_path)
