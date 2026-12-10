"""T2667 W10b: unveränderte Abnahme-Beispiele, echte Leser mit Offline-Grenzen.

V1/V4: im Prozess; nur Fremdbefehle, Register und GitHub sind Attrappen.
"""
import json
import socket
import subprocess
from pathlib import Path

import pytest

import programm_liste as pl
import worker_neuerungen as wn


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def verboten(*args, **kwargs):
        raise AssertionError("Netz oder Fremdprozess im Offline-Test")
    monkeypatch.setattr(socket.socket, "connect", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setattr(wn, "_dist_module", lambda: {})


class Befehle:
    def __init__(self, root, daten=None):
        self.root, self.daten, self.calls = root, daten or {}, []

    def lauf(self, argv, erlaubte_exit_codes=(0,)):
        self.calls.append((argv, erlaubte_exit_codes))
        key = " ".join(argv)
        value = self.daten.get(key, OSError("nicht vorhanden"))
        if isinstance(value, Exception):
            raise value
        return value


class Register:
    def __init__(self, pypi=None, npm=None, eol=None, hub=None):
        self.py, self.js, self.eol, self.hub = pypi or {}, npm or {}, eol or {}, hub or {}
        self.calls = []

    def pypi(self, name):
        return self.py.get(name)

    def npm(self, name):
        return self.js.get(name)

    def endoflife(self, name):
        return self.eol.get(name)

    def json(self, url):
        self.calls.append(url)
        return self.hub.get(url.split("/repositories/", 1)[1].split("/tags", 1)[0])


class Releases:
    def __init__(self, rows=None):
        self.rows, self.calls = rows or {}, []

    def holen(self, name):
        self.calls.append(name)
        rows = self.rows.get(name, [])
        if isinstance(rows, Exception):
            raise rows
        return [dict(version=v, vorab=False, zeilen=["Fixed `interrupt_after`"]) for v in rows]


def prog(name, version, art="bibliothek", quelle=True, **extra):
    return dict(name=name, art=art, version=version, pin=None, fundstelle="test:1",
                quelle={"art": "github", "adresse": "x/demo"} if quelle else None, **extra)


def inventar(*programme):
    return dict(programme=list(programme), warnungen=[], zahlen={"gesamt": len(programme)})


def lesen(root, *programme, commands=None, register=None, zuordnung=None):
    inv = inventar(*programme)
    befehle = Befehle(root, commands)
    pl.installiert_lesen(inv, befehle, zuordnung or {}, register or Register(), root)
    return inv, befehle


def lauf(root, inv, rows=None, stand=None, quellen=None):
    return wn.verarbeite(quellen if quellen is not None else Releases(rows), stand, root, inv)


def text(res):
    return "\n".join(w["text"] for w in res["warnungen"])


def exakt(name, alt, neu, art="programm", **extra):
    p = prog(name, alt, art, **extra)
    p.update(installiert=alt, installiert_art="exakt", installiert_quelle="Attrappe",
             neueste=neu, neueste_quelle="Kanal", neueste_fehler=None)
    return p


def eol(*versionen):
    return {"result": {"releases": [dict(name=linie, latest={"name": neu}) for linie, neu in versionen]}}


def test_beispiel_01_bibliothek_veraltet(tmp_path):
    p = prog("anthropic", "0.112.0")
    inv, _ = lesen(tmp_path, p, commands={"pip list --outdated --format=json": '[{"name":"anthropic","latest_version":"2.10.0"}]'})
    res = lauf(tmp_path, inv, {"anthropic": ["0.112.0", "0.113.0", "2.0.0", "2.10.0", "2.11.0"]})
    assert "anthropic: veraltet: installiert 0.112.0, neueste 2.10.0" in text(res)
    assert res["zaehler"]["gelesen"] == 3 and res["staende"]["anthropic"] == "0.112.0"


def test_beispiel_02_bibliothek_aktuell(tmp_path):
    inv, _ = lesen(tmp_path, prog("aiofiles", "25.1.0"), commands={"pip list --outdated --format=json": "[]"})
    res = lauf(tmp_path, inv, {"aiofiles": ["25.1.0"]})
    assert res["veraltet"] == [] and res["zaehler_arten"]["bibliothek"]["aktuell"] == 1


def test_beispiel_03_pip_installierbarkeit_hat_vorrang(tmp_path):
    reg = Register(pypi={"typing": {"info": {"version": "3.10.0.0", "requires_python": "<3.5"}}})
    inv, _ = lesen(tmp_path, prog("typing", "3.7.4.3"), commands={"pip list --outdated --format=json": "[]"}, register=reg)
    res = lauf(tmp_path, inv, {"typing": ["3.10.0.0"]})
    assert res["veraltet"] == [] and res["zaehler_arten"]["bibliothek"]["aktuell"] == 1


def test_beispiel_04_pip_fehler_niemals_aktuell(tmp_path):
    inv, _ = lesen(tmp_path, prog("a", "1.0"), commands={"pip list --outdated --format=json": OSError("Exit 1")})
    res = lauf(tmp_path, inv, {"a": ["2.0"]})
    assert "veraltet-Urteil Bibliotheken nicht möglich" in text(res)
    assert res["zaehler_arten"]["bibliothek"]["aktuell"] == 0 and res["eingeschraenkt"]


def test_audit_pip_ausfall_gebuendelt(tmp_path):
    inv, _ = lesen(tmp_path, prog("a", "1.0"), prog("b", "1.0"),
                   commands={"pip list --outdated --format=json": OSError("Exit 1")})
    res = lauf(tmp_path, inv, {"a": ["2.0"], "b": ["2.0"]})
    assert res["eingeschraenkt"] == [{
        "quelle": "pip list --outdated", "grund": "veraltet-Urteil Bibliotheken nicht möglich",
        "auswirkung": "2 Bibliotheken ohne neueste; veraltet-Urteil nicht möglich"}]
    counts = res["zaehler_arten"]["bibliothek"]
    assert counts["aktuell"] == counts["veraltet"] == 0
    assert counts["neueste_unbekannt"] == 2
    assert sum("veraltet-Urteil Bibliotheken nicht möglich" in w["text"] for w in res["warnungen"]) == 1


def test_beispiel_05_pin_ist_keine_installation(tmp_path):
    p = prog("pytest-test-groups", None)
    p["pin"] = "1.2.1"
    inv, _ = lesen(tmp_path, p, commands={"pip list --outdated --format=json": "[]"})
    res = lauf(tmp_path, inv, {p["name"]: ["1.0", "1.1", "1.2"]})
    assert res["zaehler"]["gelesen"] == 2 and not res["veraltet"]
    assert "installierte Version nicht lesbar" in text(res)


def test_beispiel_06_vierzig_versionen_kein_deckel(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text('{"interrupt_after": true}', encoding="utf-8")
    p = exakt("claude-code", "2.1.282", "2.1.328", "werkzeug-cli")
    class Viele(Releases):
        def holen(self, name):
            return [dict(version="2.1.%d" % i, vorab=False, zeilen=["Fixed `interrupt_after`"] * 35) for i in range(289, 329)]
    res = lauf(tmp_path, inventar(p), quellen=Viele())
    assert res["zaehler"]["gelesen"] == 40 * 35
    assert len(res["ueber_deckel"]) == 40 and all(u["anzahl"] == 5 for u in res["ueber_deckel"])
    assert "Versionsdeckel" not in json.dumps(res) and "neueste 2.1.328" in text(res)


def test_beispiel_07_installationskanal_obergrenze(tmp_path):
    p = exakt("opencode-ai", "1.19.0", "1.19.6", "npm-paket")
    res = lauf(tmp_path, inventar(p), {p["name"]: ["1.19.%d" % i for i in range(7)] + ["2.3.2"]})
    assert res["zaehler"]["gelesen"] == 6
    assert "GitHub kennt neuere Version 2.3.2 (nicht im Kanal)" in text(res)
    assert "installiert 1.19.0, neueste 1.19.6" in text(res)


def test_beispiel_08_cli_aktuell(tmp_path):
    res = lauf(tmp_path, inventar(exakt("agy", "1.5.12", None, "werkzeug-cli")), {"agy": ["1.5.12"]})
    assert res["veraltet"] == [] and res["zaehler_arten"]["werkzeug-cli"]["aktuell"] == 1


def test_beispiel_09_opencode_paket_cache(tmp_path):
    name = "@devtheops/opencode-plugin-otel"
    pfad = Path.home() / ".cache/opencode/packages" / name / "node_modules" / name / "package.json"  # benutzerpfad-ok: autouse-Fixture lenkt Heim auf tmp_path um
    pfad.parent.mkdir(parents=True)
    pfad.write_text('{"version":"1.5.1"}', encoding="utf-8")
    inv, _ = lesen(tmp_path, prog(name, None, "npm-paket"), register=Register(npm={name: {"version": "2.1.0"}}))
    res = lauf(tmp_path, inv, {name: ["1.5.1", "2.1.0"]})
    assert "installiert 1.5.1 (opencode-Paket-Cache), neueste 2.1.0" in text(res)
    assert res["staende"][name] == "1.5.1"


def test_beispiel_09b_sperrdatei_nur_festgelegt(tmp_path):
    name = "@devtheops/opencode-plugin-otel"
    (tmp_path / "package-lock.json").write_text(json.dumps({"packages": {"node_modules/" + name: {"version": "1.5.1"}}}), encoding="utf-8")
    inv, _ = lesen(tmp_path, prog(name, None, "npm-paket"), register=Register(npm={name: {"version": "2.1.0"}}))
    res = lauf(tmp_path, inv, {name: ["2.1.0"]}, {name: "2.1.0"})
    assert "festgelegt 1.5.1 (Sperrdatei, Installation nicht belegt), neueste 2.1.0" in text(res)
    assert name not in res["staende"] and not res["veraltet"]
    assert res["zaehler_arten"]["npm-paket"]["festgelegt"] == 1


def test_beispiel_10_programm_version_befehl(tmp_path):
    inv, befehle = lesen(tmp_path, prog("gh", None, "programm"), commands={"gh --version": "gh version 2.95.0"}, zuordnung={"gh": {"version_befehl": ["gh", "--version"]}})
    res = lauf(tmp_path, inv, {"gh": ["v2.105.0"]})
    assert "installiert 2.95.0, neueste 2.105.0" in text(res)
    assert befehle.calls[0][0] == ["gh", "--version"]


def protokoll_quelle(root, p, *, tags=(), commits=(), datum=False):
    p["quelle"] = {"art": "aenderungsprotokoll", "adresse": "x/demo"}
    inv = inventar(p)
    q = wn.Quellen(root, aussen=object(), inventar=inv)
    calls = []
    kopf = "f" * 40
    rows = [dict(sha="%040x" % (i + 1), commit={"message": "Fixed `interrupt_after`"}) for i in range(commits)]
    def api(endpoint, raw=False):
        calls.append(endpoint)
        if "/git/ref/tags/" in endpoint:
            tag = endpoint.split("/tags/", 1)[1]
            if tag in tags:
                return {"object": {"sha": "a" * 40}}
            raise wn.QuelleFehler("Tag fehlt", "HTTP 404", http=404)
        if endpoint == "repos/x/demo":
            return {"default_branch": "main"}
        if "/commits/" in endpoint:
            return {"sha": kopf}
        if "/compare/" in endpoint:
            page = int(endpoint.rsplit("page=", 1)[1])
            return {"commits": rows[(page - 1) * 100:page * 100], "total_commits": len(rows),
                    "base_commit": {"sha": "a" * 40},
                    "status": "ahead" if rows else "identical"}
        if "/commits?" in endpoint:
            if "since=" in endpoint:
                page = int(endpoint.rsplit("page=", 1)[1])
                return list(reversed(rows))[(page - 1) * 100:page * 100]
            return list(reversed(rows))[:20]
        raise AssertionError(endpoint)
    q._api = api  # Systemgrenze; Anker-Suche und Seitenlauf bleiben echt.
    return inv, q, calls, kopf


def test_beispiel_11_git_windows_und_protokoll(tmp_path):
    p = prog("git", None, "programm")
    inv, _ = lesen(tmp_path, p, commands={"git --version": "git version 2.54.0.windows.1"},
        zuordnung={"git": {"version_befehl": ["git", "--version"], "neueste": "git"}},
        register=Register(eol={"git": eol(("2.54", "2.54.1"), ("2.56", "2.56.1"))}))
    assert inv["programme"][0]["installiert"] == "2.54.0"
    inv, q, _, kopf = protokoll_quelle(tmp_path, p, tags=("v2.54.0", "v2.56.1"), commits=3)
    res = lauf(tmp_path, inv, quellen=q)
    assert "installiert 2.54.0, neueste 2.56.1" in text(res) and res["staende"]["git"] == kopf


def test_beispiel_12_programm_nicht_im_path(tmp_path):
    inv, _ = lesen(tmp_path, prog("otelcol-contrib", None, "programm"), zuordnung={"otelcol-contrib": {"version_befehl": ["otelcol-contrib", "--version"]}})
    res = lauf(tmp_path, inv, {"otelcol-contrib": ["1.0", "2.0", "3.0"]})
    assert res["zaehler"]["gelesen"] == 2 and not res["veraltet"]
    assert res["zaehler_arten"]["programm"]["aktuell"] == 0 and "installierte Version nicht lesbar" in text(res)


def test_beispiel_13_keine_gefaehrlichen_befehle(tmp_path):
    inv, befehle = lesen(tmp_path, prog("shutdown", None, "programm", quelle=False), prog("taskkill", None, "programm", quelle=False))
    res = lauf(tmp_path, inv)
    assert befehle.calls == [] and res["zaehler_arten"]["programm"]["ohne_quelle"] == 2


def test_audit_beispiel_13_ohne_quelle_kein_ausfall(tmp_path):
    namen = ("shutdown", "taskkill", "npm", "nvidia-smi", "powershell", "powershell.exe")
    inv, befehle = lesen(tmp_path, *(prog(n, None, "programm", quelle=False) for n in namen))
    res = lauf(tmp_path, inv)
    assert not befehle.calls and not res["eingeschraenkt"] and not res["veraltet"]
    assert res["zaehler_arten"]["programm"]["ohne_quelle"] == len(namen)
    assert res["zaehler_arten"]["programm"]["aktuell"] == 0
    assert all(n in text(res) for n in namen)


def test_beispiel_14_action_linie(tmp_path):
    p = prog("actions/checkout", None, "action")
    p["pin"] = "v4"
    inv, _ = lesen(tmp_path, p)
    res = lauf(tmp_path, inv, {p["name"]: ["v4.9.0", "v5.0.0", "v6.0.0", "v7.0.1"]})
    assert res["zaehler"]["gelesen"] == 3 and "installiert v4, neueste v7.0.1" in text(res)


def test_beispiel_15_action_hash_laut(tmp_path):
    p = prog("actions/x", None, "action")
    p["pin"] = "a" * 40
    inv, _ = lesen(tmp_path, p)
    res = lauf(tmp_path, inv, {p["name"]: ["1.0"]})
    assert "installierte Version nicht lesbar (Pin ist ein Commit)" in text(res) and not res["veraltet"]


def test_beispiel_16_postgres_env(tmp_path):
    reg = Register(eol={"postgresql": eol(("17", "17.12"), ("18", "18.7"))})
    inv, _ = lesen(tmp_path, prog("postgres", "17", "abbild"), register=reg,
        commands={"docker image inspect postgres:17": '[{"Config":{"Env":["PG_VERSION=17.11-1.pgdg13+2"]}}]'})
    # Versionsurteil ist vom Änderungsprotokoll unabhängig.
    inv["programme"][0]["quelle"] = None
    res = lauf(tmp_path, inv)
    assert "installiert 17.11, neueste 18.7" in text(res)


def test_beispiel_17_clickhouse_label_nur_in_linie(tmp_path):
    data = [{"Config": {"Labels": {"org.opencontainers.image.version": "22.04", "com.clickhouse.build.version": "25.12.11.4"}}}]
    p = prog("clickhouse-server", "25.12", "abbild")
    inv, _ = lesen(tmp_path, p, commands={"docker image inspect clickhouse-server:25.12": json.dumps(data)})
    assert p["installiert"] == "25.12.11.4" and p["abbild_label_verworfen"] == 1
    p.update(neueste="25.13.1", quelle=None)
    assert lauf(tmp_path, inv)["zaehler"]["abbild_label_verworfen"] == 1


def test_beispiel_18_abbilder_hub_und_fremde_registry(tmp_path):
    bilder = [prog("%012x" % (i + 1), None, "abbild", quelle=False) for i in range(10)]
    bilder += [prog("vllm/vllm-openai", "v0.33.0", "abbild", quelle=False), prog("docker.langfuse.com/langfuse/langfuse", "4.0.0", "abbild", quelle=False)]
    reg = Register(hub={"vllm/vllm-openai": {"results": [{"name": "v0.34.0"}, {"name": "latest"}], "next": None}})
    inv, _ = lesen(tmp_path, *bilder, register=reg)
    res = lauf(tmp_path, inv)
    assert "Abbilder ohne lesbare Version: 10" in text(res)
    assert "installiert v0.33.0, neueste v0.34.0" in text(res)
    assert len(res["veraltet"]) == 1 and len(reg.calls) == 1


def test_audit_beispiel_18_langfuse_ohne_quelle_kein_ausfall(tmp_path):
    name = "docker.langfuse.com/langfuse/langfuse"
    inv, _ = lesen(tmp_path, prog(name, "4.0.0", "abbild", quelle=False))
    res = lauf(tmp_path, inv)
    assert not res["eingeschraenkt"] and not res["veraltet"]
    assert res["zaehler_arten"]["abbild"]["ohne_quelle"] == 1
    assert res["zaehler_arten"]["abbild"]["aktuell"] == 0 and name in text(res)


def test_audit_docker_hub_grenze_urteil_laut(tmp_path):
    name = "vllm/vllm-openai"
    # Jede Seite meldet eine Folgeseite: die reale Abrufgrenze muss laut greifen.
    reg = Register(hub={name: {"results": [{"name": "v0.33.0"}, {"name": "v0.34.0"}], "next": "weitere"}})
    inv, _ = lesen(tmp_path, prog(name, "v0.33.0", "abbild", quelle=False), register=reg)
    assert len(reg.calls) == pl.DOCKER_HUB_SEITEN
    for result in (inv, lauf(tmp_path, inv)):
        assert any(name in w["text"] and "neueste möglicherweise unvollständig" in w["text"]
                   and not w.get("hinweis") for w in result["warnungen"])


def plugin_inventar(root, marker=">", marketplace=None):
    # Lesende CLI-Messung 2026-11-19; Vorlagen anonymisiert (Home, private
    # Namen/Repo, Sync-IDs). Nur die Fremd-CLI ist ersetzt, beide Leser sind echt.
    fixtures = Path(__file__).parent / "fixtures"
    plugins = (fixtures / "w10b_claude_plugin_list.txt").read_text(encoding="utf-8")
    markets = (fixtures / "w10b_claude_marketplace_list.txt").read_text(encoding="utf-8")
    if marketplace is not None:
        markets = marketplace
    for alt, neu in (("example/private-plugins", "Hans-Henschel/produktions-ordnung"),
                     ("private-plugin", "produktions-ordnung"),
                     ("private-market", "hans-henschel")):
        plugins, markets = plugins.replace(alt, neu), markets.replace(alt, neu)
    commands = {"claude plugin list": plugins.replace("  > ", "  " + marker + " "),
                "claude plugin marketplace list": markets.replace("  > ", "  " + marker + " ")}
    befehle = Befehle(root, commands)
    inv = pl.inventar(root, befehle)
    pl.installiert_lesen(inv, befehle, {}, Register(), root)
    inv["programme"] = [p for p in inv["programme"] if p["art"] == "plugin"]
    inv["zahlen"]["gesamt"] = len(inv["programme"])
    return inv


def plugin_lauf(root, name, alt, manifest, datei=None, repo="openai/codex-plugin-cc"):
    inv = plugin_inventar(root)
    inv["programme"] = [p for p in inv["programme"] if p["name"] == name]
    assert len(inv["programme"]) == 1
    p = inv["programme"][0]
    assert p["installiert"] == alt and p["marktplatz_repo"] == repo
    inv["zahlen"]["gesamt"] = 1
    q = wn.Quellen(root, aussen=object(), inventar=inv)
    calls = []
    def api(endpoint, raw=False):
        calls.append(endpoint)
        assert raw
        return json.dumps(manifest if endpoint.endswith("marketplace.json") else datei)
    q._api = api
    return lauf(root, inv, quellen=q), calls


def test_beispiel_19_plugin_marktplatz(tmp_path):
    res, calls = plugin_lauf(tmp_path, "codex@openai-codex", "1.0.4", {"plugins": [{"name": "codex", "version": "1.0.6"}]})
    assert "installiert 1.0.4, neueste 1.0.6" in text(res) and len(calls) == 1
    assert res["staende"]["codex@openai-codex"] == "1.0.4"


def test_beispiel_20_plugin_json_auch_privates_repo(tmp_path):
    for name, version, repo in [("discord@claude-plugins-official", "0.0.6", "anthropics/claude-plugins-official"),
                                ("produktions-ordnung@hans-henschel", "0.54.0", "Hans-Henschel/produktions-ordnung")]:
        res, calls = plugin_lauf(tmp_path, name, version, {"plugins": [{"name": name.split("@")[0], "source": "./dist/claude"}]}, {"version": version}, repo)
        assert not res["veraltet"] and res["zaehler_arten"]["plugin"]["aktuell"] == 1
        assert len(calls) == 2 and all(c.startswith("repos/" + repo + "/contents/") for c in calls)


@pytest.mark.parametrize("marker", [">", "❯", "•"])
def test_audit_marktplatz_gemessene_formen(tmp_path, marker):
    inv = plugin_inventar(tmp_path, marker)
    programme = {p["name"]: p for p in inv["programme"]}
    assert programme["codex@openai-codex"]["marktplatz_repo"] == "openai/codex-plugin-cc"
    assert programme["discord@claude-plugins-official"]["marktplatz_repo"] == "anthropics/claude-plugins-official"
    assert programme["produktions-ordnung@hans-henschel"]["marktplatz_repo"] == "Hans-Henschel/produktions-ordnung"
    assert "nicht prüfbar" in programme["writers-room@local-desktop-app-uploads"]["neueste_fehler"]


def test_audit_marktplatz_unbekannte_quelle_laut(tmp_path):
    inv = plugin_inventar(tmp_path, marketplace="  > openai-codex\n    Source: Unbekannt (nicht lesbar)\n")
    res = lauf(tmp_path, inv)
    assert "codex@openai-codex: neueste nicht lesbar: nicht prüfbar" in text(res)
    assert not res["veraltet"] and res["zaehler_arten"]["plugin"]["aktuell"] == 0


def test_audit_merkpunkt_ohne_textquelle_jeder_lauf(tmp_path):
    p = exakt("ohne-text", "1.2.3", "1.2.3", quelle=False)
    res = lauf(tmp_path, inventar(p), stand={p["name"]: "1.0"})
    assert res["staende"][p["name"]] == "1.2.3" and not res["melden"]
    p["installiert"] = p["neueste"] = "1.2.4"
    neu = lauf(tmp_path, inventar(p), stand=res["staende"])
    assert neu["staende"][p["name"]] == "1.2.4"


def test_audit_sperrdatei_ohne_textquelle_kein_merkpunkt(tmp_path):
    p = exakt("festgelegt-ohne-text", "1.2.3", "2.0", quelle=False)
    p["installiert_art"] = "sperrdatei"
    res = lauf(tmp_path, inventar(p), stand={p["name"]: "1.0"})
    assert p["name"] not in res["staende"] and not res["veraltet"]


def test_beispiel_21_plugin_verzeichnis_nicht_pruefbar(tmp_path):
    inv, _ = lesen(tmp_path, prog("writers-room@local-desktop-app-uploads", "1.0", "plugin", quelle=False))
    res = lauf(tmp_path, inv)
    assert "nicht prüfbar" in text(res) and res["zaehler_arten"]["plugin"]["aktuell"] == 0


def test_beispiel_22_uvx_nur_gemessenes_lesbar(tmp_path):
    p = prog("blender-mcp", None, "mcp-server", paket="blender-mcp", paket_art="pypi")
    bad = prog("anderer", None, "mcp-server", paket="anderer", paket_art="pypi")
    cmd = "uvx --offline --from blender-mcp python -c import importlib.metadata as m; print(m.version('blender-mcp'))"
    inv, _ = lesen(tmp_path, p, bad, commands={cmd: "2.0.0"}, register=Register(pypi={"blender-mcp": {"info": {"version": "2.0.0"}}}))
    res = lauf(tmp_path, inv, {"blender-mcp": ["2.0.0"], "anderer": ["1.0"]})
    assert res["zaehler_arten"]["mcp-server"]["aktuell"] == 1
    assert res["zaehler_arten"]["mcp-server"]["installiert_unbekannt"] == 1


def test_beispiel_23_mcp_dienst(tmp_path):
    inv, befehle = lesen(tmp_path, prog("context7", None, "mcp-server", quelle=False, dienst=True))
    res = lauf(tmp_path, inv)
    assert "Dienst, Version liegt beim Anbieter, nicht prüfbar" in text(res)
    assert res["zaehler_arten"]["mcp-server"]["aktuell"] == 0 and not res["veraltet"] and not befehle.calls


def test_beispiel_24_anwendungen(tmp_path):
    inv, _ = lesen(tmp_path, prog("blender", "5.2.1", "anwendung", quelle=False), prog("DaVinci Resolve", "21.0.2.4", "anwendung", quelle=False),
        register=Register(eol={"blender": eol(("5.2", "5.2.4"), ("5.3", "5.3.0"))}))
    res = lauf(tmp_path, inv)
    assert "installiert 5.2.1, neueste 5.3.0 (der Linie 5.2: 5.2.4)" in text(res)
    assert "nicht prüfbar (keine maschinenlesbare Versionsquelle)" in text(res)


def test_beispiel_25_quellenausfall_kein_aktuell(tmp_path):
    for code in (404, 504):
        p = exakt("gh", "2.95.0", None)
        res = lauf(tmp_path, inventar(p), {"gh": wn.QuelleFehler("Fehler", "HTTP %d" % code, http=code)})
        assert "neueste nicht lesbar" in text(res) and res["eingeschraenkt"]
        assert not res["veraltet"] and res["zaehler_arten"]["programm"]["aktuell"] == 0


def test_beispiel_26_wiederholung(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/x.py").write_text("import demo\ndemo.interrupt_after\n", encoding="utf-8")
    inv = inventar(exakt("demo", "1.0", "2.0", "bibliothek"))
    a = lauf(tmp_path, inv, {"demo": ["2.0"]})
    b = lauf(tmp_path, inv, {"demo": ["2.0"]}, a["staende"])
    assert a["melden"] and a["melden"] == b["melden"] and a["staende"] == b["staende"]
    assert a["veraltet"] == b["veraltet"] and b["zaehler_arten"]["bibliothek"]["neu"] == 0


def test_beispiel_27_nach_update(tmp_path):
    p = exakt("gh", "2.105.0", "2.105.0")
    res = lauf(tmp_path, inventar(p), {"gh": ["2.95.0", "2.105.0"]}, {"gh": "2.95.0"})
    assert not res["veraltet"] and not res["melden"] and res["staende"]["gh"] == "2.105.0"


def test_beispiel_28_alter_merkzettel_ignoriert(tmp_path):
    p = exakt("claude-code", "2.1.282", "2.1.328", "werkzeug-cli")
    res = lauf(tmp_path, inventar(p), {"claude-code": ["2.1.300", "2.1.328"]}, {"claude-code": "2.1.320"})
    assert res["zaehler"]["gelesen"] == 2 and res["staende"]["claude-code"] == "2.1.282"


def test_beispiel_29_github_grenze_unabhaengige_urteile(tmp_path):
    inv = inventar(exakt("a", "1.0", "2.0", "bibliothek"), exakt("b", "1.0", "2.0", "npm-paket"))
    res = lauf(tmp_path, inv, {"a": wn.GrenzeErreicht("Grenze")})
    assert {v["name"] for v in res["veraltet"]} == {"a", "b"}
    assert all(c["nicht_abgefragt"] == 1 for c in res["zaehler_arten"].values())


def test_beispiel_30_installiert_gleich_neueste(tmp_path):
    res = lauf(tmp_path, inventar(exakt("gh", "2.105.0", "2.105.0")), {"gh": ["2.105.0"]})
    assert res["staende"]["gh"] == "2.105.0" and not res["veraltet"] and res["zaehler"]["gelesen"] == 0


def test_beispiel_31_compare_alle_1787_commits(tmp_path):
    inv, q, calls, kopf = protokoll_quelle(tmp_path, exakt("git", "2.54.0", "2.56.1"), tags=("v2.54.0", "v2.56.1"), commits=1787)
    res = lauf(tmp_path, inv, quellen=q)
    assert res["zaehler"]["gelesen"] == 1787 and res["staende"]["git"] == kopf
    assert len([c for c in calls if "/compare/" in c]) == 18
    assert not any("commits?" in c for c in calls) and "Versionsdeckel" not in json.dumps(res)


def test_beispiel_32_registerdatum_ohne_tag(tmp_path):
    p = exakt("blender-mcp", "2.0.0", "2.0.0", "mcp-server")
    p["register_datum"] = "2026-09-16T05:27:31Z"
    inv, q, calls, _ = protokoll_quelle(tmp_path, p, commits=123)
    res = lauf(tmp_path, inv, quellen=q)
    assert res["zaehler"]["gelesen"] == 123
    assert any("since=2026-09-16T05%3A27%3A31Z" in c for c in calls)
    assert "Commits zwischen Bau und Upload können fehlen" in text(res)


def test_beispiel_33_identical_keine_commits(tmp_path):
    inv, q, calls, kopf = protokoll_quelle(tmp_path, exakt("aiosqlite", "0.22.1", "0.22.1", "bibliothek"), tags=("v0.22.1",), commits=0)
    res = lauf(tmp_path, inv, quellen=q)
    assert res["zaehler"]["gelesen"] == 0 and res["staende"]["aiosqlite"] == kopf
    assert not res["veraltet"] and res["zaehler_arten"]["bibliothek"]["aktuell"] == 1
    assert any("compare/" in c for c in calls)


def test_beispiel_34_lauter_rueckfall_jeden_lauf(tmp_path):
    p = exakt("unbekannt", "1.0", "2.0")
    inv, q, _, _ = protokoll_quelle(tmp_path, p, commits=30)
    a = lauf(tmp_path, inv, quellen=q)
    b = lauf(tmp_path, inv, stand=a["staende"], quellen=q)
    for res in (a, b):
        assert "Abgleich nur ab Lauf" in text(res) and "kein Tag zu 1.0, kein Register-Datum" in text(res)
        assert any("Abgleich nur ab Lauf" in e["grund"] for e in res["eingeschraenkt"])
    assert a["zaehler"]["gelesen"] == 20


def test_beispiel_35_programmversion_nie_commit_merkpunkt(tmp_path):
    p = exakt("git", "2.54.0", "2.56.1")
    inv, q, calls, _ = protokoll_quelle(tmp_path, p, commits=5)
    res = lauf(tmp_path, inv, stand={"git": "2.54.0"}, quellen=q)
    assert res["staende"]["git"] != "2.54.0"
    assert sum("commits?" in c for c in calls) == 1  # kein Historien-Blättern
    with pytest.raises(wn.QuelleFehler, match="keine Commit-ID"):
        q.protokoll("git", "2.54.0")


def test_beispiel_36_volle_praefix_laenge(tmp_path):
    for alt, neu, erwartet in [("25.12", "25.13.1", True), ("25.12", "25.12.5", False),
                                ("v4", "v5.0.0", True), ("v4", "v4.2", False)]:
        p = exakt("linie", alt, neu, "abbild")
        p["installiert_art"] = "linie"
        res = lauf(tmp_path, inventar(p), {"linie": [neu, alt]})
        assert bool(res["veraltet"]) is erwartet
        assert res["zaehler"]["gelesen"] == int(erwartet)


def test_audit_r5_versionsquellen_integration_marktplatz_und_endoflife(tmp_path):
    """Produktive Stufen; nur Prozess-/Netzgrenzen sind ersetzt (R5.1/R5.2)."""
    plugin = prog("codex@openai-codex", "1.0.4", "plugin", quelle=False)
    postgres = prog("postgres", "17", "abbild", quelle=False)
    inv = inventar(plugin, postgres)
    reg = Register(eol={"postgresql": eol(("17", "17.12"), ("18", "18.7"))})
    markets = (Path(__file__).parent / "fixtures/w10b_claude_marketplace_list.txt").read_text(encoding="utf-8")
    commands = Befehle(tmp_path, {
        "claude plugin marketplace list": markets,
        "docker image inspect postgres:17": '[{"Config":{"Env":["PG_VERSION=17.11-1.pgdg13+2"]}}]',
    })
    pl.quellen_aufloesen(inv, reg)
    pl.installiert_lesen(inv, commands, {}, reg, tmp_path)
    assert plugin["marktplatz_repo"] == "openai/codex-plugin-cc"
    assert postgres["neueste_quelle"] == "endoflife postgresql"
    assert all(p["quelle"] is None for p in inv["programme"])
    assert "ohne Quelle:" not in text(inv)
    assert sum("nur Versionsquelle:" in w["text"] for w in inv["warnungen"]) == 2

    q = wn.Quellen(tmp_path, aussen=object(), inventar=inv)
    calls = []

    def api(endpoint, raw=False):
        calls.append(endpoint)
        assert raw and endpoint == "repos/openai/codex-plugin-cc/contents/.claude-plugin/marketplace.json"
        return '{"plugins":[{"name":"codex","version":"1.0.6"}]}'

    q._api = api
    res = lauf(tmp_path, inv, quellen=q)
    assert len(calls) == 1
    assert {p["name"] for p in res["veraltet"]} == {plugin["name"], "postgres"}
    assert "ohne Quelle:" not in text(res)
    assert sum("nur Versionsquelle:" in w["text"] for w in res["warnungen"]) == 1
    assert not res["eingeschraenkt"]
    for art in ("plugin", "abbild"):
        assert res["zaehler_arten"][art]["nur_versionsquelle"] == 1
        assert res["zaehler_arten"][art]["ohne_quelle"] == 0


def test_audit_r5_docker_hub_nur_versionsquelle(tmp_path):
    name = "vllm/vllm-openai"
    reg = Register(hub={name: {"results": [{"name": "v0.34.0"}], "next": None}})
    inv = inventar(prog(name, "v0.33.0", "abbild", quelle=False))
    pl.quellen_aufloesen(inv, reg)
    pl.installiert_lesen(inv, Befehle(tmp_path), {}, reg, tmp_path)
    assert inv["programme"][0]["nur_versionsquelle"]
    res = lauf(tmp_path, inv)
    for result in (inv, res):
        assert "ohne Quelle:" not in text(result)
        assert sum("nur Versionsquelle:" in w["text"] for w in result["warnungen"]) == 1
    assert res["zaehler_arten"]["abbild"]["ohne_quelle"] == 0
    assert res["zaehler_arten"]["abbild"]["nur_versionsquelle"] == 1
    assert "installiert v0.33.0, neueste v0.34.0" in text(res)


@pytest.mark.parametrize("daten", ["repo", "ohne-repo", "404", "ausfall", "zuordnung"])
def test_audit_r5_pypi_nur_ein_abruf_je_bibliothek(tmp_path, daten):
    datum = "2026-09-16T05:27:31Z"
    payload = {"info": {"version": "2.0", "project_urls": {}},
               "releases": {"1.0": [{"upload_time_iso_8601": datum}]}}
    if daten == "repo":
        payload["info"]["project_urls"]["Source"] = "https://github.com/example/demo"

    class Gezahlt(Register):
        def pypi(self, name):
            self.calls.append(name)
            if daten == "ausfall":
                raise OSError("Register nicht erreichbar")
            return None if daten == "404" else payload

    reg = Gezahlt()
    inv = inventar(prog("demo", "1.0", quelle=False))
    mapping = {"demo": {"art": "github", "adresse": "example/demo", "grund": "Test"}} if daten == "zuordnung" else {}
    pl.quellen_aufloesen(inv, reg, mapping)
    pl.installiert_lesen(inv, Befehle(tmp_path, {"pip list --outdated --format=json": "[]"}), mapping, reg, tmp_path)
    assert reg.calls == ["demo"]
    if daten not in {"404", "ausfall"}:
        assert inv["programme"][0]["register_datum"] == datum
    if daten == "ausfall":
        assert "Quellenauflösung nicht erreichbar" in text(inv)


class BudgetGitHub:
    """Offline-Netzgrenze; Quellen-, Budget- und Seitenlogik bleiben echt."""

    def __init__(self, remaining):
        self.remaining, self.calls = remaining, []

    def gh_lesen(self, *args):
        endpoint = args[1]
        self.calls.append(endpoint)
        if endpoint == "rate_limit":
            return json.dumps({"resources": {"core": {"remaining": self.remaining}}})
        if endpoint.endswith("/releases/latest"):
            return json.dumps({"tag_name": "v2.0", "prerelease": False})
        if "/contents/.claude-plugin/marketplace.json" in endpoint:
            return json.dumps({"plugins": [{"name": "plugin", "version": "2.0"}]})
        if "/git/ref/tags/" in endpoint:
            return json.dumps({"object": {"sha": "a" * 40}})
        if "/commits/" in endpoint:
            return json.dumps({"sha": "f" * 40})
        if "/compare/" in endpoint:
            page = int(endpoint.rsplit("page=", 1)[1])
            rows = [{"sha": "%040x" % i, "commit": {"message": "Fixed `interrupt_after`"}}
                    for i in range((page - 1) * 100 + 1, page * 100 + 1)]
            return json.dumps({"commits": rows, "total_commits": 200, "base_commit": {"sha": "a" * 40}})
        if "/releases?" in endpoint:
            return json.dumps([{"tag_name": "v2.0", "prerelease": False, "body": "Fixed `interrupt_after`"}] * 100)
        raise AssertionError(endpoint)


def test_runde6_veraltet_neun_arten_trotz_erschoepftem_textbudget(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/demo.py").write_text("import bibliothek\nbibliothek.interrupt_after\n", encoding="utf-8")
    arten = ["action", "abbild", "anwendung", "bibliothek", "mcp-server", "npm-paket",
             "plugin", "programm", "werkzeug-cli"]
    programme = [exakt(art, "1.0", "2.0", art) for art in arten]
    for p in programme:
        p["quelle"]["adresse"] = "x/" + p["name"]
        if p["art"] == "programm":
            p.update(neueste=None, neueste_quelle=None)
        if p["art"] == "plugin":
            p.update(name="plugin@markt", quelle=None, neueste=None, neueste_quelle=None, marktplatz_repo="x/markt")
    inv = inventar(*programme)
    stand, ergebnisse = None, []
    for _ in range(2):
        # Zwei Versionsabfragen + acht erste Seiten; keine Tiefe mehr möglich.
        gh = BudgetGitHub(wn.GITHUB_RESTGRENZE_MIN + 10)
        q = wn.Quellen(tmp_path, gh, inv)
        res = lauf(tmp_path, inv, stand=stand, quellen=q)
        assert {p["art"] for p in res["veraltet"]} == set(arten)
        assert all(c["veraltet"] == 1 for c in res["zaehler_arten"].values())
        assert all(c["nicht_abgefragt"] == 0 for c in res["zaehler_arten"].values())
        assert "Tiefe nicht gelesen ab Seite 2" in text(res)
        assert q.rest == wn.GITHUB_RESTGRENZE_MIN
        erste_texte = next(i for i, ep in enumerate(gh.calls) if "/releases?" in ep)
        assert all(i < erste_texte for i, ep in enumerate(gh.calls)
                   if ep.endswith("/releases/latest") or "/contents/" in ep)
        ergebnisse.append(res)
        stand = res["staende"]
    # Der bestehende Fortsetzungszeiger rotiert die Bearbeitung, nicht das Urteil.
    assert sorted(ergebnisse[0]["veraltet"], key=lambda p: p["name"]) == sorted(ergebnisse[1]["veraltet"], key=lambda p: p["name"])
    assert ergebnisse[0]["staende"] == ergebnisse[1]["staende"]
    assert ergebnisse[0]["melden"]
    assert sorted(m["kennung"] for m in ergebnisse[0]["melden"]) == sorted(m["kennung"] for m in ergebnisse[1]["melden"])


def test_runde6_zwei_historien_erste_seiten_vor_tiefe(tmp_path):
    programme = [exakt(n, "1.0", "2.0") for n in ("a", "b", "z")]
    for p in programme:
        p["quelle"] = {"art": "aenderungsprotokoll" if p["name"] != "z" else "github", "adresse": "x/" + p["name"]}
    inv = inventar(*programme)
    gh = BudgetGitHub(wn.GITHUB_RESTGRENZE_MIN + 10)
    res = lauf(tmp_path, inv, quellen=wn.Quellen(tmp_path, gh, inv))
    tief = next(i for i, ep in enumerate(gh.calls) if "page=2" in ep)
    for repo in ("a", "b"):
        assert any(i < tief and "repos/x/" + repo + "/compare/" in ep and "page=1" in ep
                   for i, ep in enumerate(gh.calls))
    assert any(i < tief and "repos/x/z/releases?" in ep for i, ep in enumerate(gh.calls))
    assert any(e["quelle"] == "b" and e["grund"] == "Tiefe nicht gelesen ab Seite 2" for e in res["eingeschraenkt"])
    assert not any(c["nicht_abgefragt"] for c in res["zaehler_arten"].values())


def test_runde6_echte_restgrenze_statt_1000(tmp_path):
    q = wn.Quellen(tmp_path, BudgetGitHub(5000), inventar(exakt("gh", "1", "2")))
    for _ in range(1001):
        q._api("repos/x/demo/releases/latest")
    assert q.abrufe == 1001 and q.rest == 3999
    q.rest = wn.GITHUB_RESTGRENZE_MIN + 1
    q._api("repos/x/demo/releases/latest")
    with pytest.raises(wn.GrenzeErreicht):
        q._api("repos/x/demo/releases/latest")
    assert q.rest == wn.GITHUB_RESTGRENZE_MIN


def test_runde6_rueckfall_teilhistorie_ueberspringt_keinen_commit(tmp_path):
    class Historie(BudgetGitHub):
        def gh_lesen(self, *args):
            ep = args[1]
            if "/releases?" in ep:
                self.calls.append(ep)
                return "[]"
            if "/commits?" in ep:
                self.calls.append(ep)
                return json.dumps([{"sha": "%040x" % i, "commit": {"message": "Fixed `interrupt_after`"}}
                                   for i in range(100, 0, -1)])
            return super().gh_lesen(*args)

    inv = inventar(exakt("demo", None, "2.0"))
    gh = Historie(wn.GITHUB_RESTGRENZE_MIN + 3)
    res = lauf(tmp_path, inv, stand={"demo": "c0"}, quellen=wn.Quellen(tmp_path, gh, inv))
    assert res["staende"]["demo"] == "c0"
    assert not res["melden"]
    assert "Tiefe nicht gelesen ab Seite 3" in text(res)
    assert "gemerkte Änderung fehlt" not in text(res)
    assert res["zaehler_arten"]["programm"]["nicht_abgefragt"] == 0


@pytest.mark.parametrize("name", ["pytest-test-groups", "otelcol-contrib", "wt.exe"])
def test_runde6_installation_fehlt_ein_grund_ein_eintrag(tmp_path, name):
    p = exakt(name, None, "2.0")
    p["installiert_fehler"] = "nicht im PATH"
    res = lauf(tmp_path, inventar(p), {name: ["2.0"]})
    eintraege = [e for e in res["eingeschraenkt"] if e["quelle"] == name]
    assert len(eintraege) == 1
    assert "installierte Version nicht lesbar" in eintraege[0]["grund"]


def test_runde6_hash_doppel_nur_mit_belegter_image_id_entfernt(tmp_path):
    image_id = "a" * 64
    programme = [prog("postgres", "17", "abbild", quelle=False),
                 prog("sha256:" + image_id, None, "abbild", quelle=False),
                 prog(image_id[:12], None, "abbild", quelle=False),
                 prog("b" * 64, None, "abbild", quelle=False)]
    inv, _ = lesen(tmp_path, *programme, commands={
        "docker image inspect postgres:17": json.dumps([{"Id": "sha256:" + image_id, "Config": {}}])},
        register=Register(eol={"postgresql": eol(("17", "17.12"))}))
    assert [p["name"] for p in inv["programme"]] == ["postgres", "b" * 64]
    assert inv["abbild_id_doppel"] == 2
    res = lauf(tmp_path, inv)
    assert "Abbilder ohne lesbare Version: 1" in text(res)
    assert res["zaehler_arten"]["abbild"]["programme"] == 2
    assert inv["zahlen"] == {"abbild": 2, "gesamt": 2}


def test_runde6_hash_abgleich_erhaelt_registry_aus_docker_ps(tmp_path):
    image_id = "c" * 64
    commands = Befehle(tmp_path, {
        "docker ps -a --format {{.Image}}": "ghcr.io/example/demo:1.2.3\nsha256:" + image_id,
        "docker image inspect ghcr.io/example/demo:1.2.3": json.dumps([{"Id": "sha256:" + image_id}]),
    })
    inv = pl.inventar(tmp_path, commands)
    pl.installiert_lesen(inv, commands, {}, Register(), tmp_path)
    bilder = [p for p in inv["programme"] if p["art"] == "abbild"]
    assert [p["name"] for p in bilder] == ["example/demo"]
    assert inv["abbild_id_doppel"] == 1
    assert not any("ID-Abgleich nicht lesbar" in w["text"] for w in inv["warnungen"])


@pytest.mark.parametrize("fehler", [wn.QuelleFehler("HTTP 404", "HTTP 404"),
                                    wn.QuelleFehler("HTTP 504", "HTTP 504"),
                                    wn.GrenzeErreicht("Grenze")])
def test_runde7_release_merkpunkt_trotz_quellenfehler_und_grenze(tmp_path, fehler):
    inv = inventar(exakt("a", "1.0", "2.0"), exakt("z", "3.0", "4.0"))
    res = lauf(tmp_path, inv, {"a": fehler, "z": ["4.0"]}, stand={"a": "0.5", "z": "0.5"})
    assert res["staende"]["a"] == "1.0"
    assert res["staende"]["z"] == "3.0"  # Auch nach dem Grenz-Abbruch nicht mehr besuchte Programme.
    assert res["eingeschraenkt"]


@pytest.mark.parametrize("fehler", [wn.QuelleFehler("HTTP 504", "HTTP 504"), wn.GrenzeErreicht("Grenze")])
def test_runde7_protokoll_fehler_bewahrt_alten_commit(tmp_path, fehler):
    class Ausfall(BudgetGitHub):
        def gh_lesen(self, *args):
            if "/compare/" in args[1]:
                raise fehler
            return super().gh_lesen(*args)

    p = exakt("git", "1.0", "2.0")
    p["quelle"]["art"] = "aenderungsprotokoll"
    inv = inventar(p)
    alt = "b" * 40
    res = lauf(tmp_path, inv, stand={"git": alt}, quellen=wn.Quellen(tmp_path, Ausfall(5000), inv))
    assert res["staende"]["git"] == alt
    assert res["eingeschraenkt"] and not res["melden"]


@pytest.mark.parametrize("budget,vollstaendig", [(4, False), (5, True)])
def test_runde7_compare_merkpunkt_nur_nach_vollstaendigem_lesen(tmp_path, budget, vollstaendig):
    p = exakt("git", "1.0", "2.0")
    p["quelle"]["art"] = "aenderungsprotokoll"
    inv = inventar(p)
    gh = BudgetGitHub(wn.GITHUB_RESTGRENZE_MIN + budget)
    q = wn.Quellen(tmp_path, gh, inv)
    res = lauf(tmp_path, inv, stand={"git": "b" * 40}, quellen=q)
    assert res["zaehler"]["gelesen"] == (200 if vollstaendig else 100)
    assert res["staende"]["git"] == ("f" * 40 if vollstaendig else "a" * 40)
    assert ("Tiefe nicht gelesen ab Seite 2" in text(res)) is not vollstaendig
    assert bool(res["eingeschraenkt"]) is not vollstaendig
    assert len([ep for ep in gh.calls if "/compare/" in ep and ep.endswith("&page=1")]) == 1


@pytest.mark.parametrize("http", [404, 504])
@pytest.mark.parametrize("alt", [None, "b" * 40, "0.22.1"])
def test_runde8_protokoll_typ_bei_release_ausfall_nicht_als_version_gemerkt(tmp_path, http, alt):
    class Ausfall:
        def gh_lesen(self, *args):
            if args[1] == "rate_limit":
                return json.dumps({"resources": {"core": {"remaining": 5000}}})
            raise wn.WorkerFehler("HTTP %d" % http)

    p = exakt("aiosqlite", "0.22.1", "0.22.1", "bibliothek")
    inv = inventar(p)
    q = wn.Quellen(tmp_path, Ausfall(), inv)
    res = lauf(tmp_path, inv, stand={"aiosqlite": alt}, quellen=q)
    assert res["staende"]["aiosqlite"] == (alt if alt == "b" * 40 else None)
    assert res["eingeschraenkt"] and not res["melden"]
    # Ein zweiter, frischer Leser darf denselben Fehler nicht als Release-Typ deuten.
    neu = lauf(tmp_path, inv, stand=res["staende"], quellen=wn.Quellen(tmp_path, Ausfall(), inv))
    assert neu["staende"]["aiosqlite"] == res["staende"]["aiosqlite"]


@pytest.mark.parametrize("quelle", [False, True])
def test_runde8_festgelegt_bestandsmerkpunkt_ohne_installation(tmp_path, quelle):
    p = exakt("@opencode-ai/plugin", "1.0", "2.0", "npm-paket", quelle=quelle)
    p["installiert_art"] = "sperrdatei"
    inv = inventar(p)
    eins = lauf(tmp_path, inv, {p["name"]: ["2.0"]})
    zwei = lauf(tmp_path, inv, {p["name"]: ["2.0"]}, stand=eins["staende"])
    assert eins["zaehler_arten"]["npm-paket"]["neu"] == 1
    assert zwei["zaehler_arten"]["npm-paket"]["neu"] == 0
    assert zwei["zaehler_arten"]["npm-paket"]["nicht_mehr_im_bestand"] == 0
    assert eins["staende"] == zwei["staende"]
    assert p["name"] not in zwei["staende"]  # Beispiel 9b: nie ein Installationsmerkpunkt.
    assert zwei["staende"][wn.FESTGELEGT_SCHLUESSEL + p["name"]] == "1.0"
    assert zwei["zaehler_arten"]["npm-paket"]["festgelegt"] == 1 and not zwei["veraltet"]
    # Ein später belegter Einbau ist kein neu entdecktes Programm.
    p["installiert_art"] = "exakt"
    drei = lauf(tmp_path, inv, {p["name"]: ["2.0"]}, stand=zwei["staende"])
    assert drei["zaehler_arten"]["npm-paket"]["neu"] == 0
    assert drei["staende"][p["name"]] == "1.0"
    assert wn.FESTGELEGT_SCHLUESSEL + p["name"] not in drei["staende"]


def test_runde8_npm_fehler_exit_stderr_echter_befehlsleser(tmp_path, monkeypatch):
    calls = []

    def prozess(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 17, "", "npm ERR! registry unavailable\n" + "x" * 800)

    monkeypatch.setattr(pl.shutil, "which", lambda name: name)
    monkeypatch.setattr(pl.subprocess, "run", prozess)
    inv = inventar(prog("@opencode-ai/plugin", "1.0", "npm-paket"))
    pl.installiert_lesen(inv, pl.Befehle(tmp_path), {}, Register(), tmp_path)
    grund = inv["programme"][0]["neueste_fehler"]
    assert "npm outdated nicht lesbar" in grund
    assert "Exit-Code 17" in grund and "npm ERR! registry unavailable" in grund
    assert "gekürzt" in grund and "x" * 800 not in grund
    res = lauf(tmp_path, inv)
    assert grund in text(res) and res["eingeschraenkt"]
    assert calls == [["npm", "outdated", "-g", "--json"]]  # Keine Wiederholung.


def test_runde8_stderr_schluesselmuster_vor_kuerzung_verworfen(tmp_path, monkeypatch):
    monkeypatch.setattr(pl.shutil, "which", lambda name: name)
    geheim = "?password=" + "test-only"
    monkeypatch.setattr(pl.subprocess, "run", lambda argv, **kwargs:
                        subprocess.CompletedProcess(argv, 2, "", "x" * 800 + geheim))
    with pytest.raises(OSError) as exc:
        pl.Befehle(tmp_path).lauf(["npm", "outdated", "-g", "--json"], erlaubte_exit_codes=(0, 1))
    assert "Exit-Code 2" in str(exc.value)
    assert "Schlüssel-Muster" in str(exc.value) and geheim not in str(exc.value)


def test_runde8_bestaetigter_release_typ_ueberlebt_ausfall(tmp_path):
    class GitHub:
        kaputt = False

        def gh_lesen(self, *args):
            ep = args[1]
            if ep == "rate_limit":
                return json.dumps({"resources": {"core": {"remaining": 5000}}})
            if self.kaputt:
                raise wn.WorkerFehler("HTTP 504")
            release = {"tag_name": "v2.0", "body": "", "prerelease": False}
            return json.dumps(release if ep.endswith("/latest") else [release])

    gh = GitHub()
    p = exakt("gh", "1.0", "2.0")
    inv = inventar(p)
    eins = lauf(tmp_path, inv, quellen=wn.Quellen(tmp_path, gh, inv))
    assert eins["staende"][wn.QUELLENTYP_SCHLUESSEL + "gh"] == "x/demo:release"
    gh.kaputt = True
    p["installiert"] = "1.5"
    zwei = lauf(tmp_path, inv, stand=eins["staende"], quellen=wn.Quellen(tmp_path, gh, inv))
    assert zwei["staende"]["gh"] == "1.5"  # Nicht der alte Stand 1.0, trotz Textfehler.
    assert zwei["eingeschraenkt"] and not zwei["melden"]
    assert zwei["zaehler_arten"]["programm"]["neu"] == 0
    assert zwei["zaehler_arten"]["programm"]["nicht_mehr_im_bestand"] == 0


def test_runde8_gemerkter_protokoll_typ_mit_korrumpierter_version(tmp_path):
    class Ausfall:
        def gh_lesen(self, *args):
            if args[1] == "rate_limit":
                return json.dumps({"resources": {"core": {"remaining": 5000}}})
            raise wn.WorkerFehler("HTTP 504")

    inv = inventar(exakt("aiosqlite", "0.22.1", "0.22.1", "bibliothek"))
    stand = {"aiosqlite": "0.22.1", wn.QUELLENTYP_SCHLUESSEL + "aiosqlite": "x/demo:protokoll"}
    res = lauf(tmp_path, inv, stand=stand, quellen=wn.Quellen(tmp_path, Ausfall(), inv))
    assert res["staende"]["aiosqlite"] is None
    assert res["staende"][wn.QUELLENTYP_SCHLUESSEL + "aiosqlite"] == "x/demo:protokoll"
    assert res["eingeschraenkt"] and not res["melden"]


@pytest.mark.parametrize("command", ["node", "python"])
def test_runde9_lokaler_mcp_ohne_paket_ist_kein_dienst(tmp_path, command):
    # Produktiver Fundweg und Leser; Attrappen nur an Prozess-/Registergrenzen.
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {
        "lokal": {"command": command, "args": ["server.js" if command == "node" else "server.py"]}
    }}), encoding="utf-8")
    befehle = Befehle(tmp_path)
    inv = pl.inventar(tmp_path, befehle)
    pl.quellen_aufloesen(inv, Register(), {})
    pl.installiert_lesen(inv, befehle, {}, Register(), tmp_path)
    p = next(p for p in inv["programme"] if p["name"] == "lokal")
    assert not p["dienst"] and p["paket"] is None
    assert p["installiert_fehler"] == "Installation nicht belegt"
    res = lauf(tmp_path, inv)
    assert res["zaehler_arten"]["mcp-server"]["installiert_unbekannt"] == 1
    assert "lokal: installierte Version nicht lesbar" in text(res)
    assert "Dienst, Version liegt beim Anbieter" not in text(res)
    assert not res["veraltet"] and res["zaehler_arten"]["mcp-server"]["aktuell"] == 0


@pytest.mark.parametrize("config", [
    {"url": "https://example.invalid/mcp"},
    {"type": "remote"}, {"type": "http"}, {"type": "sse"}, {"type": "streamable-http"},
])
def test_runde9_mcp_url_oder_online_transport_ist_dienst(tmp_path, config):
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"online": config}}), encoding="utf-8")
    befehle = Befehle(tmp_path)
    inv = pl.inventar(tmp_path, befehle)
    pl.quellen_aufloesen(inv, Register(), {})
    pl.installiert_lesen(inv, befehle, {}, Register(), tmp_path)
    res = lauf(tmp_path, inv)
    assert "online: Dienst, Version liegt beim Anbieter, nicht prüfbar" in text(res)
    counts = res["zaehler_arten"]["mcp-server"]
    assert counts["installiert_unbekannt"] == counts["aktuell"] == counts["veraltet"] == 0


def test_runde9_plugin_gelesene_version_bleibt_ohne_cache_und_lock(tmp_path):
    paket = "@example/plugin"
    p = prog("demo@market", "1.0.4", "plugin", quelle=False, paket=paket)
    # Weder Cache noch Lock existiert im umgelenkten Home/Repo. Der Leser muss
    # die schon gelesene Version bewahren, nicht mit dem fehlenden Fund ersetzen.
    inv, _ = lesen(tmp_path, p, commands={"npm outdated -g --json": "{}"},
                   register=Register(npm={paket: {"version": "1.0.6"}}))
    assert p["installiert"] == "1.0.4"
    assert p["installiert_quelle"] == "claude plugin list"
    assert p["installiert_art"] == "exakt" and p["installiert_fehler"] is None
    res = lauf(tmp_path, inv)
    assert "demo@market: veraltet: installiert 1.0.4, neueste 1.0.6" in text(res)
    assert res["zaehler_arten"]["plugin"]["veraltet"] == 1
    assert res["staende"]["demo@market"] == "1.0.4"


@pytest.mark.parametrize("budget,vollstaendig", [(5, False), (6, True)])
@pytest.mark.parametrize("alt", [None, "b" * 40])
def test_runde10_registerdatum_kopf_erst_nach_letzter_seite(tmp_path, budget, vollstaendig, alt):
    class RegisterHistorie(BudgetGitHub):
        def gh_lesen(self, *args):
            ep = args[1]
            if "/git/ref/tags/" in ep:
                self.calls.append(ep)
                raise wn.WorkerFehler("HTTP 404")
            if ep == "repos/x/demo":
                self.calls.append(ep)
                return json.dumps({"default_branch": "main"})
            if "/commits?" in ep:
                self.calls.append(ep)
                params = dict(part.split("=", 1) for part in ep.split("?", 1)[1].split("&"))
                page, size = int(params["page"]), int(params["per_page"])
                rows = [{"sha": "%040x" % i, "commit": {"message": "Fixed `interrupt_after`"}}
                        for i in range(35, 0, -1)]
                return json.dumps(rows[(page - 1) * size:page * size])
            return super().gh_lesen(*args)

    p = exakt("blender-mcp", "2.0.0", "2.0.0", "mcp-server")
    p.update(quelle={"art": "aenderungsprotokoll", "adresse": "x/demo"},
             register_datum="2026-09-16T05:27:31Z")
    inv = inventar(p)
    gh = RegisterHistorie(wn.GITHUB_RESTGRENZE_MIN + budget)
    q = wn.Quellen(tmp_path, gh, inv)
    res = lauf(tmp_path, inv, stand={p["name"]: alt}, quellen=q)
    assert res["staende"][p["name"]] == ("f" * 40 if vollstaendig else alt)
    assert res["zaehler"]["gelesen"] == (35 if vollstaendig else 30)
    assert q.tiefen_luecken == ({} if vollstaendig else {p["name"]: 2})
    assert any(e["quelle"] == p["name"] and e["grund"] == "Tiefe nicht gelesen ab Seite 2"
               for e in res["eingeschraenkt"]) is not vollstaendig
    assert sum("since=" in ep and ep.endswith("page=1") for ep in gh.calls) == 1


@pytest.mark.parametrize("alt", [None, "b" * 40])
@pytest.mark.parametrize("quellentyp", ["github", "aenderungsprotokoll"])
def test_runde10_blender_anwendung_und_mcp_bei_commit_404(tmp_path, alt, quellentyp):
    class CommitAusfall(BudgetGitHub):
        def gh_lesen(self, *args):
            ep = args[1]
            if "/git/ref/tags/" in ep or "/commits" in ep:
                self.calls.append(ep)
                raise wn.WorkerFehler("HTTP 404")
            if "/releases?" in ep:
                self.calls.append(ep)
                return "[]"
            return super().gh_lesen(*args)

    mcp = exakt("blender", "2.0.0", "2.0.0", "mcp-server")
    mcp["quelle"] = {"art": quellentyp, "adresse": "ahujasid/blender-mcp"}
    app = exakt("blender", "5.2.1", "5.3.0", "anwendung")
    # Produktiver Quellentyp: Versionsdaten und API-Neuerungen von endoflife.
    app["quelle"] = {"art": "endoflife", "adresse": "blender", "neueste": "5.3.0"}
    inv = inventar(mcp, app)
    gh = CommitAusfall(5000)
    res = lauf(tmp_path, inv, stand={"mcp-server/blender": alt, "anwendung/blender": "5.2.1"},
               quellen=wn.Quellen(tmp_path, gh, inv))
    assert res["staende"]["anwendung/blender"] == "5.2.1"
    assert res["staende"]["mcp-server/blender"] == alt
    assert any("/commits?" in ep for ep in gh.calls)
    assert res["eingeschraenkt"]
    assert any(p["art"] == "anwendung" and p["installiert"] == "5.2.1" for p in res["veraltet"])
