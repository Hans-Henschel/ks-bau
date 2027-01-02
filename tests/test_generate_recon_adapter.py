"""O2: ganze Adapter, Rechte und sichtbare P0-Saetze bleiben quellentreu."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def generator():
    spec = importlib.util.spec_from_file_location(
        "generate_recon_adapter", ROOT / "scripts/generate_recon_adapter.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def welt(tmp_path):
    quelle, ziel = tmp_path / "quelle", tmp_path / "ziel"
    quelle.mkdir()
    ziel.mkdir()
    for path in (ROOT / ".opencode/agent").glob("ks-recon-*.md"):
        (quelle / path.name).write_bytes(path.read_bytes())
    return quelle, ziel


def lauf(quelle, ziel, *args):
    return generator().main([
        "--quelle-dir", str(quelle), "--ziel-dir", str(ziel), *args
    ])


def test_rumpf_handaenderung_gemeldet(tmp_path, capsys):
    # Fehler: nur Kopfvergleich wuerde einen fremden Rumpf still akzeptieren.
    quelle, ziel = welt(tmp_path)
    assert lauf(quelle, ziel, "--write") == 0
    path = ziel / "ks-recon-existenz.md"
    path.write_bytes(path.read_bytes() + b"\nHandaenderung\n")
    vorher = path.read_bytes()
    assert lauf(quelle, ziel) == 1
    assert path.name in capsys.readouterr().err
    assert path.read_bytes() == vorher


def test_crlf_checkout_gilt_als_synchron(tmp_path, capsys):
    # Fehler: Bytevergleich meldet gleiche CRLF-Checkouts als Abweichung.
    # Anders als test_repo_synchron erzwingt dieser Test beide Zeilenenden.
    quelle, ziel = welt(tmp_path)
    for path in quelle.glob("ks-recon-*.md"):
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    assert lauf(quelle, ziel, "--write") == 0
    for path in ziel.glob("ks-recon-*.md"):
        assert b"\r\n" not in path.read_bytes()

    for path in quelle.glob("ks-recon-*.md"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert lauf(quelle, ziel) == 0
    for path in ziel.glob("ks-recon-*.md"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert lauf(quelle, ziel) == 0
    assert capsys.readouterr().err == ""

    path = ziel / "ks-recon-existenz.md"
    path.write_bytes(path.read_bytes() + b"\r\nHandaenderung\r\n")
    vorher = path.read_bytes()
    assert lauf(quelle, ziel) == 1
    assert f"{path}: Abweichung (Kopf oder Rumpf)" in capsys.readouterr().err
    assert path.read_bytes() == vorher


def test_rechte_abbildung(tmp_path):
    # Fehler: Bash/Web-Rechte werden ausgelassen oder zu breit vergeben.
    quelle, ziel = welt(tmp_path)
    path = quelle / "ks-recon-existenz.md"
    original = path.read_text(encoding="utf-8")
    for bash in (False, True):
        for web in (False, True):
            text = original.replace("  bash: false", f"  bash: {str(bash).lower()}")
            text = text.replace("  webfetch: false", f"  webfetch: {str(web).lower()}")
            path.write_text(text, encoding="utf-8")
            assert lauf(quelle, ziel, "--write") == 0
            expected = "tools: Read, Grep, Glob"
            if bash:
                expected += ", Bash"
            if web:
                expected += ", WebFetch, WebSearch"
            assert expected in (ziel / path.name).read_text(encoding="utf-8").splitlines()


def test_kopf_felder_aus_quelle(tmp_path):
    # Fehler: Beschreibung/Name kommen aus einer fest verdrahteten Abschrift.
    quelle, ziel = welt(tmp_path)
    path = quelle / "ks-recon-existenz.md"
    text = path.read_text(encoding="utf-8").splitlines()
    text[1] = 'description: "Neue Beschreibung: wörtlich # erhalten"'
    neu = quelle / "ks-recon-neu.md"
    neu.write_text("\n".join(text) + "\n", encoding="utf-8")
    assert lauf(quelle, ziel, "--write") == 0
    content = (ziel / neu.name).read_text(encoding="utf-8")
    assert f"name: {neu.stem}\n{text[1]}\n" in content
    assert "\nmodel:" not in content


def test_reissleinen_aus_quelle():
    # Fehler: Hand-Abschrift verliert/verkuerzt sichtbare P0-Saetze.
    for path in (ROOT / ".opencode/agent").glob("ks-recon-*.md"):
        section = path.read_text(encoding="utf-8").split("## Reissleinen\n", 1)[1]
        section = section.split("\n## ", 1)[0].strip()
        adapter = (ROOT / ".claude/agents" / path.name).read_text(encoding="utf-8")
        for paragraph in section.split("\n"):
            if paragraph:
                assert f"- {paragraph}\n" in adapter, path.name


# OM-0: git show 4b22bd59ea:.claude/agents/<name>.md | wc -c.
# Bei bewusstem Quellenwachstum den jeweiligen Wert mit Begründung anpassen.
AUSGANG = {
    "ks-recon-abhaengigkeit": 1108, "ks-recon-api": 1370,
    "ks-recon-direktiven": 1276, "ks-recon-empirie": 1330,
    "ks-recon-existenz": 1208, "ks-recon-historie": 1341,
    "ks-recon-kartograph": 1190, "ks-recon-schema": 1226,
}


def test_adapter_nicht_groesser_als_ausgang():
    # Fehler: Fülltext vergrößert den Start gegenüber OM-0.
    paths = sorted((ROOT / ".opencode/agent").glob("ks-recon-*.md"))
    assert {p.stem for p in paths} == AUSGANG.keys()
    for path in paths:
        assert len(generator().render(path)) <= AUSGANG[path.stem], path.name


def test_adapter_behaelt_pflichtteile():
    # Fehler: Beim Kürzen verschwinden Bestätigung, Leitplanken oder Rechte.
    for path in (ROOT / ".opencode/agent").glob("ks-recon-*.md"):
        source = path.read_text(encoding="utf-8")
        adapter = generator().render(path).decode("utf-8")
        assert f'Bestätige im Bericht: "Spec `.opencode/agent/{path.name}` gelesen ✓"' in adapter
        assert "**Rote Leitplanken (bindend, auch ohne Nachlesen):**" in adapter
        assert "- Der Router entscheidet, dein Output bleibt Befund — Quelle:" in adapter
        rights = "tools: Read, Grep, Glob"
        if "  bash: true" in source:
            rights += ", Bash"
        if "  webfetch: true" in source:
            rights += ", WebFetch, WebSearch"
        assert rights in adapter.splitlines()


def test_doppelter_task_eintrag_wird_abgewiesen(tmp_path, capsys):
    # Fehler: Leer-/Kommentarzeilen beenden permission vor task: allow;
    # doppelte task-Eintraege werden dadurch als synchron akzeptiert.
    quelle, ziel = welt(tmp_path)
    path = quelle / "ks-recon-existenz.md"
    original = path.read_text(encoding="utf-8")
    # Verschachtelte oder zitierte task-Schluessel duerfen keine kaputte Ausgabe erzeugen.
    for entry in ("  task:\n    helper: allow\n", '  "task": allow\n', "  'task': allow\n"):
        text = original.replace("  task: deny\n", entry)
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="task"):
            generator().source_with_task_denied(path)
        assert lauf(quelle, ziel, "--write") == 2
        assert "task" in capsys.readouterr().err
        assert path.read_text(encoding="utf-8") == text
        assert list(ziel.iterdir()) == []
    for separator in ("", "\n", "# Rechte\n", "  # Rechte\n"):
        text = original.replace("  task: deny\n", "  task: deny\n" + separator + "  task: allow\n")
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="task"):
            generator().source_with_task_denied(path)
        assert lauf(quelle, ziel, "--write") == 2
        assert "task" in capsys.readouterr().err
        assert path.read_text(encoding="utf-8") == text
        assert list(ziel.iterdir()) == []
    for separator in ("\n", "# Rechte\n", "  # Rechte\n"):
        text = original.replace("  task: deny\n", separator + "  task: allow\n")
        path.write_text(text, encoding="utf-8")
        expected = text.replace("  task: allow\n", "  task: deny\n")
        assert generator().source_with_task_denied(path).decode("utf-8") == expected
        assert lauf(quelle, ziel, "--write") == 0
        assert path.read_text(encoding="utf-8") == expected
        # Abgesetztes allow darf auch bei schon vorhandenen Adaptern nicht synchron gelten.
        path.write_text(text, encoding="utf-8")
        assert lauf(quelle, ziel, "--check") == 1


def test_repo_synchron():
    # Fehler: eingecheckte Adapter sind nicht das vollstaendige Erzeugnis.
    assert generator().main([]) == 0
