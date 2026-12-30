"""OSV-Vertrag: keine ausgelassene Liste und keine unbegrenzte Ausnahme.

Grenze: prueft Konfiguration, nicht Wahrheit der Gruende oder den Netz-Scanner.
V5: Lastprobe der neuen Datei folgt beim Landen durch den Router.
"""
from datetime import date, timedelta
from pathlib import Path
import re
import tomllib

import pytest
import yaml

WURZEL = Path(__file__).resolve().parents[1]


def _hook():
    config = yaml.safe_load((WURZEL / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    treffer = [(repo, hook) for repo in config["repos"] for hook in repo["hooks"]
               if hook["id"] == "osv-scanner"]
    assert len(treffer) == 1, "Genau ein OSV-Hook muss alle Paketlisten pruefen"
    return treffer[0]


def _pruefe_ausnahme(eintrag, heute):
    assert re.fullmatch(r"(?:GHSA-[a-z0-9-]+|PYSEC-\d{4}-\d+)", eintrag["id"])
    grund = re.fullmatch(r"(\d{4}-\d{2}-\d{2}): (\S.*)", eintrag["reason"])
    assert grund, "Eintragsdatum und begruendeter Satz fehlen"
    eingetragen = date.fromisoformat(grund[1])
    assert eingetragen <= heute + timedelta(days=1), "Eintragsdatum liegt in der Zukunft"
    ende = eintrag["effectiveUntil"]
    assert isinstance(ende, date)
    assert 0 < (ende - eingetragen).days <= 90


def test_ausnahme_hat_grund_datum_und_ablauf():
    config = tomllib.loads((WURZEL / "osv-scanner.toml").read_text(encoding="utf-8"))
    assert set(config) <= {"IgnoredVulns"}, "Nur befristete IgnoredVulns sind erlaubt"
    # V7: Anzahl und Ticket-Woerter sind kein Vertrag; leere Listen sind gueltig.
    ausnahmen = config.get("IgnoredVulns", [])
    assert len({eintrag["id"] for eintrag in ausnahmen}) == len(ausnahmen)
    for eintrag in ausnahmen:
        _pruefe_ausnahme(eintrag, date.today())


@pytest.mark.parametrize("aenderung", [
    {"reason": "2026-01-01: "},
    {"reason": "Begruendete Ausnahme"},
    {"effectiveUntil": None},
    {"effectiveUntil": date(2026, 4, 2)},
    {"reason": "2026-01-03: Begruendete Ausnahme"},
], ids=["ohne-grund", "ohne-datum", "ohne-ablauf", "91-tage", "zukunft"])
def test_ausnahme_weist_ungueltigen_eintrag_zurueck(aenderung):
    eintrag = {"id": "GHSA-aaaa-bbbb-cccc", "reason": "2026-01-01: Begruendete Ausnahme",
               "effectiveUntil": date(2026, 1, 1) + timedelta(days=90)}
    eintrag.update(aenderung)
    with pytest.raises((AssertionError, KeyError)):
        _pruefe_ausnahme(eintrag, date(2026, 1, 1))


@pytest.mark.parametrize("feld", ["reason", "effectiveUntil"])
def test_ausnahme_weist_fehlendes_pflichtfeld_zurueck(feld):
    eintrag = {"id": "GHSA-aaaa-bbbb-cccc", "reason": "2026-01-01: Begruendete Ausnahme",
               "effectiveUntil": date(2026, 4, 1)}
    del eintrag[feld]
    with pytest.raises(KeyError):
        _pruefe_ausnahme(eintrag, date(2026, 1, 1))


@pytest.mark.parametrize("datum", ["2026-01-01", "2026-01-02"], ids=["heute", "zeitzone-morgen"])
def test_ausnahme_mit_90_tagen_ist_gueltig(monkeypatch, datum):
    eintrag = {"id": "GHSA-aaaa-bbbb-cccc", "reason": f"{datum}: Begruendete Ausnahme",
               "effectiveUntil": date.fromisoformat(datum) + timedelta(days=90)}
    _pruefe_ausnahme(eintrag, date(2026, 1, 1))
    monkeypatch.setattr(tomllib, "loads", lambda text: {"IgnoredVulns": [eintrag]})
    test_ausnahme_hat_grund_datum_und_ablauf()


@pytest.mark.parametrize("config", [{}, {"IgnoredVulns": []}])
def test_leere_ausnahmeliste_ist_gueltig(monkeypatch, config):
    monkeypatch.setattr(tomllib, "loads", lambda text: config)
    test_ausnahme_hat_grund_datum_und_ablauf()


@pytest.mark.parametrize("config", [
    {"PackageOverrides": [{"name": "langgraph", "ignore": True}]},
    {"IgnoredVulns": [], "PackageOverrides": [{"ignore": True}]},
    {"Unbekannt": []},
], ids=["paket-override", "gemischter-override", "unbekanntes-feld"])
def test_ausnahme_weist_fremde_konfiguration_zurueck(monkeypatch, config):
    monkeypatch.setattr(tomllib, "loads", lambda text: config)
    with pytest.raises(AssertionError):
        test_ausnahme_hat_grund_datum_und_ablauf()


def test_hook_prueft_alle_sechs_listen():
    repo, hook = _hook()
    assert repo["repo"] == "https://github.com/google/osv-scanner"
    assert re.fullmatch(r"[0-9a-f]{40}", repo["rev"])
    assert hook["stages"] == ["manual"]
    assert hook["pass_filenames"] is False
    args = hook["args"]
    assert args[:2] == ["scan", "source"]
    assert "--no-resolve" in args
    assert args[args.index("--config") + 1] == "osv-scanner.toml"
    listen = [args[i + 1] for i, arg in enumerate(args) if arg == "-L"]
    erwartet = {pfad.name for pfad in WURZEL.glob("requirements*.txt")}
    # W16: requirements-eingabe.txt prueft die getrennte Gooey-Umgebung mit;
    # sechs statt fuenf Listen, keine Ausnahme fuer deren Pins.
    assert len(erwartet) == 6
    assert len(listen) == len(erwartet) and set(listen) == erwartet


def test_w16_hook_prueft_eingabe_liste():
    # Auftrag Punkt 1; Nachbar: alle_sechs_listen prueft nicht den files-Ausloeser.
    _, hook = _hook()
    name = 'requirements-eingabe.txt'
    assert re.search(hook['files'], name), 'Aenderung der Eingabe-Liste muss den Hook ausloesen'
    args = hook['args']
    assert any(args[i:i + 2] == ['-L', name] for i in range(len(args) - 1)), (
        'Die Eingabe-Liste muss als eigene Paketliste geprueft werden')


def test_hook_laeuft_nur_bei_paketliste():
    _, hook = _hook()
    assert hook["always_run"] is False
    for name in ("requirements-worker.txt", "osv-scanner.toml"):
        assert re.search(hook["files"], name), name
    for name in ("README.md", "sub/requirements-worker.txt"):
        assert not re.search(hook["files"], name), name
