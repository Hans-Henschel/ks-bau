"""O8: Markenvergleich am echten CLI-Einstieg, isoliert in tmp_path.

V5: Lastprobe bleibt dem landenden Router vorbehalten; dieser Bauauftrag
erlaubt nur die vier benannten Testdateien ohne parallelen Komplettlauf.
"""
from pathlib import Path
import shutil

from scripts.generate_recon_adapter import render

ROOT = Path(__file__).resolve().parents[1]
KLAMMER = "[belegt|vermutet|nicht prüfbar]"


def _welt(tmp_path):
    specs, adapters = tmp_path / "spec", tmp_path / "adapter"
    specs.mkdir()
    adapters.mkdir()
    for source in (ROOT / ".opencode/agent").glob("ks-recon-*.md"):
        shutil.copyfile(source, specs / source.name)
    papier = tmp_path / "router_fuetter_fleet_spaeher.md"
    shutil.copyfile(ROOT / "regeln/router_fuetter_fleet_spaeher.md", papier)
    _adapter(specs, adapters)
    return specs, adapters, papier


def _adapter(specs, adapters):
    for source in specs.glob("ks-recon-*.md"):
        (adapters / source.name).write_bytes(render(source))


def _ersetze(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_bytes(text.replace(old, new).encode("utf-8"))


def _lauf(specs, adapters, papier):
    from scripts.recon_abweichung import main
    return main(["--spec-dir", str(specs), "--adapter-dir", str(adapters),
                 "--papier", str(papier)])


def test_regelwerk_pfad_abweichung_befund(tmp_path, capsys):
    # Fehler: der Adaptervergleich allein bemerkt einen falschen Papier-Pfad nicht.
    specs, adapters, papier = _welt(tmp_path)
    spec = specs / "ks-recon-api.md"
    _ersetze(spec, "regeln/router_fuetter_fleet_spaeher.md", "regeln/falsch.md")
    _adapter(specs, adapters)
    assert _lauf(specs, adapters, papier) == 1
    out = capsys.readouterr()
    assert out.err == ""
    assert any(line.startswith("ABWEICHUNG ") and spec.name in line
               and "regeln/falsch.md" in line
               and "regeln/router_fuetter_fleet_spaeher.md" in line
               and "Reparatur:" in line for line in out.out.splitlines())


def test_beleg_klammer_leerraum_normiert_still(tmp_path, capsys):
    # Fehler: gleicher Payload mit Leerraum wird als Drift gemeldet.
    specs, adapters, papier = _welt(tmp_path)
    _ersetze(specs / "ks-recon-api.md", KLAMMER,
             "[ belegt \t| vermutet | nicht   prüfbar ]")
    _adapter(specs, adapters)
    assert _lauf(specs, adapters, papier) == 0
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")


def test_crlf_still(tmp_path, capsys):
    # Fehler: Windows-Zeilenenden liefern falsche Marken/Adapter-Abweichungen.
    specs, adapters, papier = _welt(tmp_path)
    for path in [*specs.iterdir(), *adapters.iterdir(), papier]:
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert _lauf(specs, adapters, papier) == 0
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")


def test_papier_fehlt_exit2(tmp_path, capsys):
    # Fehler: ein nicht gelesener Vertrag wird still als synchron gewertet.
    specs, adapters, _ = _welt(tmp_path)
    papier = tmp_path / "fehlt.md"
    assert _lauf(specs, adapters, papier) == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert str(papier) in out.err


def test_rollen_klammer_ausnahme(tmp_path, capsys):
    # Fehler: Rollenformate sind Daueralarme oder werden gar nicht mehr geprueft.
    specs, adapters, papier = _welt(tmp_path)
    assert _lauf(specs, adapters, papier) == 0
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")
    for role, bracket in (("direktiven", "[belegt|vermutet]"),
                          ("empirie", "[gemessen|behauptet|nicht prüfbar]")):
        spec = specs / f"ks-recon-{role}.md"
        _ersetze(spec, bracket, "[falsch|anders]")
        _adapter(specs, adapters)
        assert _lauf(specs, adapters, papier) == 1
        out = capsys.readouterr()
        assert out.err == ""
        assert any(spec.name in line and "ROLLEN_KLAMMER" in line
                   and "[falsch|anders]" in line and bracket in line
                   for line in out.out.splitlines())
        _ersetze(spec, "[falsch|anders]", bracket)
    _adapter(specs, adapters)
    # Ein verwaister Tafel-Eintrag darf ebenfalls nicht still verschwinden.
    (specs / "ks-recon-direktiven.md").rename(tmp_path / "direktiven.md")
    assert _lauf(specs, adapters, papier) == 1
    out = capsys.readouterr()
    assert "ks-recon-direktiven" in out.out and "ROLLEN_KLAMMER" in out.out
    assert "Reparatur:" in out.out
