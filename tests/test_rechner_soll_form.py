"""RV-4 (#4646): Form-Pruefung der Soll-Datei und der Abweichungs-Liste.

Fangen Form-Fehler der Daten (fehlende Felder, unbekannter Rechner, Abweichung ohne Grund oder
ohne Bezug, fehlende Pflichtzeilen). Ob ein Soll-Wert in der Wirklichkeit stimmt, prueft erst der
spaetere Abgleich, nicht dieser Test.

Die Pruef-Funktionen stehen seit RV-4-W2-1 im Lader scripts/ks_abgleich_rechner.py (nicht doppelt);
dieser Test ruft ihn auf den echten Dateien und auf Kopien in tmp_path.
"""
import copy
import json
from pathlib import Path

from scripts import ks_abgleich_rechner as kar

WURZEL = Path(__file__).resolve().parents[1]
SOLL = WURZEL / "config" / "rechner_soll.json"
ABW = WURZEL / "config" / "rechner_abweichungen.json"
RECHNER = WURZEL / "config" / "rechner.json"


def _lade(pfad):
    return json.loads(pfad.read_text(encoding="utf-8"))


def _soll():
    soll, fehler = kar.lade_soll(SOLL, RECHNER)
    assert fehler == []
    return soll


def _abw_fehler(tmp_path, abw):
    """Fehler der Abweichungs-Kopie `abw` gegen die echte Soll-Datei."""
    pfad = tmp_path / "abw.json"
    pfad.write_text(json.dumps(abw), encoding="utf-8")
    return kar.lade_abweichungen(pfad, _soll())[1]


def test_soll_datei_form():
    soll, fehler = kar.lade_soll(SOLL, RECHNER)
    assert fehler == []
    assert soll["_schema"] == 1


def test_echte_soll_datei_haken_zeilen_und_gueltig():
    # Faengt: eine Haken-Zeile ohne Projekt-Eintrag bricht den ganzen Abgleich mit Datenfehler; erlaubt sind genau
    # die vier Zeilen (Codex und die drei Claude-Zeilen), keine davon schon vorab entschieden.
    assert kar.pruefe(SOLL, ABW, RECHNER) == []
    soll = _soll()
    erwartet = ["haken:codex", "haken:claude-papier", "haken:claude-code", "haken:claude-persoenlich"]
    for name in soll["rechner"]:
        assert [z["id"] for z in kar.soll_zeilen(soll, name) if z["id"].startswith("haken:")] == erwartet
        fragen, vorab = kar.fragen_aus_soll(soll, name, RECHNER)
        assert [f["id"] for f in fragen["haken"]] == erwartet and not any(i in vorab for i in erwartet)


def test_rechner_namen_wie_rechner_json():
    namen = set(_lade(RECHNER)["rechner"])
    assert set(_lade(SOLL)["rechner"]) == namen
    assert set(_lade(ABW)["rechner"]) == namen


def test_genau_ein_rechner_traegt_server():
    # Der bisherige Namenstest bindet keine Rollen an einen Rechner.
    rechner = _lade(SOLL)["rechner"]
    assert {name: eintrag.get("rollen") for name, eintrag in rechner.items()} == {
        "hans02": ["worker"], "hans-mini": ["server", "worker"], "razer": ["worker"],
    }
    assert [name for name, eintrag in rechner.items() if "server" in eintrag["rollen"]] == ["hans-mini"]


def test_grund_programme_genau_fuenf():
    soll = _lade(SOLL)
    grund = soll["schichten"]["grund"]["programme"]
    ids = [z["id"] for z in grund]
    assert len(ids) == 5
    assert set(ids) == {
        "programm:Git.Git", "programm:GitHub.cli", "programm:Python.Python.3.12",
        "programm:Gitleaks.Gitleaks", "programm:Anthropic.ClaudeCode",
    }
    node = "programm:OpenJS.NodeJS.LTS"
    assert node not in ids
    assert node in {z["id"] for z in soll["schichten"]["verbund"]["programme"]}
    quelle = next(z["quelle"] for z in grund if z["id"] == "programm:Anthropic.ClaudeCode")
    assert all(name.lower() not in quelle.lower() for name in ("hans02", "hans-mini", "razer"))


def test_routinen_nach_rollen_verteilt():
    # Pflichtzeilen RV-4 prueft Abweichungen/Einstellungen, nicht die Rollen-Verteilung.
    soll = _lade(SOLL)
    server = {
        "routine:KS_prometheus", "routine:KS_set_phase", "routine:KS-Modell-Hinweise",
        "routine:KS_cockpit_takt", "routine:KS_cockpit_tafel", "routine:KS_cockpit_glance",
    }
    worker = {
        "routine:KS-Herzschlag-Anmeldung", "routine:KS_windows_exporter",
        "routine:KS_lastwaechter", "routine:KS_wartezeit", "routine:KS_cswap_auto", "routine:KS-Links-Dienst",
    }
    assert {z["id"] for z in soll["schichten"].get("server", {}).get("routinen", [])} == server
    assert {z["id"] for z in soll["schichten"]["verbund"]["routinen"]} == worker
    assert {z["id"] for z in soll["schichten"]["verbund"]["programme"]} == {
        "programm:StablyAI.Orca", "programm:Tailscale.Tailscale", "programm:OpenJS.NodeJS.LTS",
        "befehl:codex", "befehl:opencode", "befehl:pi", "befehl:cswap", "befehl:pwsh",
        "pypaket:requirements-worker.txt",
    }
    for name in soll["rechner"]:
        ids = [z["id"] for z in kar.soll_zeilen(soll, name) if z["id"].startswith("routine:")]
        erwartet = worker | (server if name == "hans-mini" else set())
        if name == "hans02":
            erwartet |= {"routine:KS_kurzlebig"}
        assert set(ids) == erwartet
        assert len(ids) == len(erwartet)
    assert [z["id"] for z in soll["rechner"]["hans02"]["zusaetze"]] == ["routine:KS_kurzlebig"]
    assert soll["rechner"]["hans-mini"]["zusaetze"] == soll["rechner"]["razer"]["zusaetze"] == []
    # RV-6-W2 E5: genau die Runner-Zeile im Verbund, ohne Runner-Namen in der Soll-Datei.
    zus = soll["schichten"]["verbund"]["zusaetze"]
    assert [z["id"] for z in zus] == ["runner:namen"]
    assert zus[0]["soll"] == "vorhanden"
    assert "config/rechner.json" in zus[0]["quelle"]
    assert all(f in zus[0]["quelle"] for f in ("runner_test", "runner_vortest", "runner_gate", "runner_org"))
    assert not any("ks-" in z["quelle"] or "ks-" in z["soll"] for z in zus)


def test_jede_abweichung_hat_grund_und_quelle():
    fehler = kar.pruefe(SOLL, ABW, RECHNER)
    assert [f for f in fehler if f.art in (kar.ART_GRUND, kar.ART_QUELLE)] == []


def test_claude_abweichung_mini():
    # Form-Pruefung allein verlangt weder die beiden Eintraege noch den Installationsgrund.
    abw = _lade(ABW)["rechner"]
    for name in ("hans02", "hans-mini"):
        eintrag = next(e for e in abw[name] if e["id"] == "programm:Anthropic.ClaudeCode")
        assert eintrag["ist"] == "fehlt" and eintrag["bis"] is None
        assert all(w in eintrag["grund"] for w in ("npm", "winget", "fremde Rechner"))
        assert eintrag["quelle"]
    assert "ERGEBNIS_messungen_w5.md M1" in next(
        e["quelle"] for e in abw["hans-mini"] if e["id"] == "programm:Anthropic.ClaudeCode")


def test_duckdb_pin():
    # Die Paket-Formpruefung garantiert weder einen duckdb-Pin noch dessen Gleichlauf.
    def pins(datei):
        return [z.strip() for z in (WURZEL / datei).read_text(encoding="utf-8").splitlines()
                if z.strip().startswith("duckdb==")]
    assert pins("requirements-worker.txt") == pins("requirements-ci-hosted.txt") == ["duckdb==1.5.5"]


def test_abweichung_zeigt_auf_soll_zeile():
    assert kar.pruefe(SOLL, ABW, RECHNER) == []


def test_pflichtzeilen_rv4_vorhanden():
    soll, abw = _soll(), _lade(ABW)
    mini = {e["id"]: e for e in abw["rechner"]["hans-mini"]}
    for dienst in ("mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield"):
        assert mini[dienst]["grund"] == "Orca ohne Anlege-Befehl, Hans-Entscheid 2026-12-18"
    # RV-6: die Einstellung ist auf hans-mini gesetzt (Ist 1000000 = Soll), der Abweichungs-Eintrag ist entfernt.
    assert "einstellung:autoCompactWindow" not in mini
    assert mini["ablage:worktrees"]["quelle"].find("ABWEICHUNGEN_RV-3.md") >= 0
    assert "raeum_orte.json:7" in mini["ablage:worktrees"]["ist"]
    # RV-6: vier MCP-Abweichungen plus Node ueber fnm statt winget (probelauf_w2-5.md:33); keine Luecke ausgenommen.
    razer = {e["id"]: e for e in abw["rechner"]["razer"]}
    assert sorted(razer) == ["mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield", "mcp:magnific-job",
                             "programm:OpenJS.NodeJS.LTS"]
    assert len(abw["rechner"]["razer"]) == 5 and {e["ist"] for e in razer.values()} == {"fehlt"}
    assert razer["mcp:blender"]["grund"] == 'Hans 2026-12-24: "ich brauche blender gar nicht am razer"'
    assert razer["mcp:blender"]["bis"] is None
    assert "Schniz.fnm" in razer["programm:OpenJS.NodeJS.LTS"]["grund"]
    assert razer["programm:OpenJS.NodeJS.LTS"]["bis"] is None
    for name in soll["rechner"]:
        ids = {z["id"] for z in kar.soll_zeilen(soll, name)}
        assert {"einstellung:autoCompactWindow", "ablage:worktrees", "ablage:fremd"} <= ids
    auto = [z for z in kar.soll_zeilen(soll, "hans02") if z["id"] == "einstellung:autoCompactWindow"][0]
    assert auto["soll"] == 1000000
    assert auto["ort"] == "%USERPROFILE%\\.claude\\settings.json"


def test_soll_aus_sammler_form(tmp_path):
    # Faengt: der zweite erlaubte soll_aus-Wert fehlt in _pfad_zeile (auch ohne Rechner); jeder fremde Wert
    # oder soll und soll_aus zugleich rutscht durch; config/rechner.json:klon braucht keinen Rechner mehr.
    neu = {"id": "pfad:otelcol", "art": "datei", "soll_aus": "scripts/otel_collector.py:_exe", "quelle": "q"}

    def fehler(zeile, schicht="verbund", block="pfade"):
        soll = _lade(SOLL)
        soll["schichten"][schicht][block] = [copy.deepcopy(zeile)]
        pfad = tmp_path / "soll.json"
        pfad.write_text(json.dumps(soll), encoding="utf-8")
        _, liste = kar.lade_soll(pfad, RECHNER)
        return [(f.art, f.rechner, f.id) for f in liste]

    assert fehler(neu) == []
    assert fehler(dict(neu, soll="C:/x")) != []
    assert fehler(dict(neu, soll_aus="config/rechner.json:fern_zugang")) != []
    assert fehler({"id": "pfad:klon", "art": "ordner", "soll_aus": "config/rechner.json:klon", "quelle": "q"},
                  schicht="grund") != []


def test_unbegruendete_abweichung_wird_abgewiesen(tmp_path):
    abw = copy.deepcopy(_lade(ABW))
    attrappe = {"id": "mcp:blender", "ist": "fehlt", "quelle": "x", "bis": None}
    abw["rechner"]["hans-mini"].append(attrappe)
    # Eintrag ohne grund: Feld fehlt (und nebenbei die doppelte id des echten Eintrags).
    fehler = _abw_fehler(tmp_path, abw)
    assert any(f.art == kar.ART_FELD_FEHLT and f.id == "mcp:blender" for f in fehler)
    abw["rechner"]["hans-mini"][-1] = dict(attrappe, grund="  ")
    assert any(f.art == kar.ART_GRUND for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:gibtsnicht", "ist": "x", "grund": "g", "quelle": "q", "bis": None}
    assert any(f.art == kar.ART_ABW_ID for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["unbekannt"] = []
    assert any(f.art == kar.ART_RECHNER_UNBEKANNT for f in _abw_fehler(tmp_path, abw))
    abw["rechner"]["hans-mini"][-1] = {"id": "mcp:blender", "ist": "x", "grund": None, "quelle": None, "bis": None}
    arten = {f.art for f in _abw_fehler(tmp_path, abw)}
    assert {kar.ART_GRUND, kar.ART_QUELLE} <= arten
