"""W-PRF-ABLAUF: Vorbereitung mit echtem Git-Schreibschutz."""
import importlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="vorbereiten prueft den Schreibschutz mit echtem git check-ignore und braucht git init",
    zustaendig="#3298 W-PRF-ABLAUF",
)


@pytest.fixture
def pm(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("pruefer_messung")


def vorbereitungs_repo(pm, monkeypatch, tmp_path, ignore):
    # Echtes git check-ignore an der Dateisystemgrenze, kein Ersatz des Schutzes.
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True,
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                   **verborgen_kwargs())
    (tmp_path / ".gitignore").write_text(ignore, encoding="utf-8")
    monkeypatch.setattr(pm, "ROOT", tmp_path)


def test_vorbereiten_falscher_hash_keine_schreibung(pm, monkeypatch, tmp_path, capsys):
    vorbereitungs_repo(pm, monkeypatch, tmp_path, "ziel.json\ntexte/\n")
    quelle = tmp_path / "quelle.json"
    quelle.write_text('{"faelle": []}', encoding="utf-8")
    ziel = tmp_path / "ziel.json"
    assert pm.main(["vorbereiten", "--snapshot-quelle", str(quelle),
                    "--snapshot-ziel", str(ziel), "--falltexte-ziel", str(tmp_path / "texte")]) == 2
    assert not ziel.exists()
    assert "SHA-256-Abweichung" in capsys.readouterr().err


def test_vorbereiten_idempotent_mit_hashes(pm, monkeypatch, tmp_path):
    import io
    import tarfile
    vorbereitungs_repo(pm, monkeypatch, tmp_path, "ziel.json\ntexte/\n")
    text = "Ein sauberer Fall\n".encode("utf-8")
    snapshot = json.dumps({"faelle": []}).encode("utf-8")
    quelle = tmp_path / "snapshot.json"
    quelle.write_bytes(snapshot)
    archiv = tmp_path / "texte.tar"
    with tarfile.open(archiv, "w") as tar:
        info = tarfile.TarInfo("gerettet/faelle_v4a/r1/r1-f01.md")
        info.size = len(text)
        tar.addfile(info, io.BytesIO(text))
    monkeypatch.setattr(pm, "FALLSATZ_GOBIAS_SHA256", pm.sha(snapshot))
    monkeypatch.setattr(pm, "SAUBERE_R1", ("r1-f01",))
    monkeypatch.setattr(pm.gm, "pr2_lade_pruefgut", lambda *a, **k: {
        "faelle": [{"fall": "r1-f01", "soll": "GO", "fall_sha256": pm.sha(text)}]})
    ziel = tmp_path / "ziel.json"
    texte = tmp_path / "texte"
    argv = ["vorbereiten", "--snapshot-quelle", str(quelle), "--snapshot-ziel", str(ziel),
            "--falltext-tar", str(archiv), "--falltexte-ziel", str(texte)]
    assert pm.main(argv) == 0
    assert (texte / "r1-f01.md").read_bytes() == text
    assert ziel.read_bytes() == snapshot
    def schreiben_verboten(*a, **k):
        pytest.fail("Deckungsgleiche Vorbereitung darf keine Datei erneut schreiben")
    monkeypatch.setattr(pm, "atomic_write_text", schreiben_verboten)
    assert pm.main(argv) == 0


@pytest.mark.parametrize("ignore", ["", "ziel.json\n", "texte/\n"])
def test_vorbereiten_nicht_ignoriert_schreibt_nichts(pm, monkeypatch, tmp_path, capsys, ignore):
    vorbereitungs_repo(pm, monkeypatch, tmp_path, ignore)
    def verboten(*a, **k):
        pytest.fail("Nicht ignorierte Ziele duerfen keine Schreibung ausloesen")
    monkeypatch.setattr(pm, "atomic_write_text", verboten)
    ziel, texte = tmp_path / "ziel.json", tmp_path / "texte"
    assert pm.main(["vorbereiten", "--snapshot-ziel", str(ziel),
                    "--falltexte-ziel", str(texte)]) == 2
    assert "nicht gitignoriert" in capsys.readouterr().err
    assert not ziel.exists() and not texte.exists()
