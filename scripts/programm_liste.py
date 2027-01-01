#!/usr/bin/env python3
"""W10-E4: read-only inventory, shared with W5. No user configuration is read.

The command and registry seams deliberately return data, never executable instructions.
No cache or state file is written. Missing collectors and sources are reported.
"""
import argparse
import ast
from collections import Counter
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from packaging.version import InvalidVersion, Version
from packaging.requirements import InvalidRequirement, Requirement
from secret_scan import PATTERNS

PARAMETER = re.compile(r"[?&](token|key|api_key|secret|password)=", re.I)
REPOS = {"claude-code": "anthropics/claude-code", "codex": "openai/codex",
         "opencode": "anomalyco/opencode", "pi": "earendil-works/pi",
          "agy": "google-antigravity/antigravity-cli"}
# Wert 4 Zuordnungen · Quelle: npm ls -g, Plan T2667 E1 · Konsequenz:
# diese CLIs verwenden den npm-Kanal, nicht eine neuere GitHub-Veröffentlichung.
CLI_NPM = {"claude-code": "@anthropic-ai/claude-code", "codex": "@openai/codex",
           "opencode": "opencode-ai", "pi": "@earendil-works/pi-coding-agent"}
# Werte 10 Seiten / 100 Tags · Quelle: Docker-Hub-Vergleich 2026-11-19,
# HTTP 403 ab Seite 11 · Konsequenz: Grenze und fehlende Linie werden laut berichtet.
DOCKER_HUB_SEITEN = 10
DOCKER_HUB_SEITENGROESSE = 100
# Wert 500 Zeichen (Set-Wahl, BAUCH) · Quelle: T2667 Runde 8 verlangt gekürzten stderr-Grund;
# Berichtsbudget 65 536 Zeichen (worker_start). Konsequenz: längere Ursachen
# werden nach der vollständigen Schlüssel-Prüfung sichtbar gekürzt, nie wiederholt.
BEFEHL_FEHLER_ZEICHEN = 500
ABBILD_PRODUKTE = {"postgres": "postgresql", "redis": "redis", "clickhouse-server": "clickhouse"}


def unsicher(zeile):
    return bool(PARAMETER.search(zeile) or any(p.search(zeile) for _, p in PATTERNS))


def saubere_zeilen(text, warnungen):
    for nr, zeile in enumerate(text.splitlines(), 1):
        if unsicher(zeile):
            warnungen.append({"text": "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"})
        else:
            yield nr, zeile


class Befehle:
    def __init__(self, root):
        self.root = Path(root)

    def lauf(self, argv, erlaubte_exit_codes=(0,)):
        # No shell. Failed stdout is discarded; stderr is checked before clipping.
        executable = shutil.which(argv[0])
        if executable is None and argv[0] == "blender.exe":
            # Blender's Windows installer does not add it to PATH. Inspect only
            # the installation directory, never preferences or user configuration.
            programme = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            kandidaten = []
            for p in (programme / "Blender Foundation").glob("Blender */blender.exe"):
                try:
                    version = Version(p.parent.name.removeprefix("Blender "))
                except InvalidVersion:
                    continue
                if p.is_file():
                    kandidaten.append((version, str(p)))
            if kandidaten:
                executable = max(kandidaten)[1]
        if executable is None:
            raise OSError("Fundweg nicht erreichbar")
        p = subprocess.run([executable, *argv[1:]], cwd=self.root, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if p.returncode not in erlaubte_exit_codes:
            grund = " ".join(p.stderr.split())
            if unsicher(grund):
                grund = "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"
            elif len(grund) > BEFEHL_FEHLER_ZEICHEN:
                grund = grund[:BEFEHL_FEHLER_ZEICHEN] + " … (gekürzt)"
            elif not grund:
                grund = "keine stderr-Ausgabe"
            raise OSError("Exit-Code %d: %s" % (p.returncode, grund))
        return p.stdout


def repo_text(root, pfad, warnungen):
    """Allow repo files only; symlinks cannot escape to user configuration."""
    if not pfad.is_file():
        return ""
    if not pfad.resolve().is_relative_to(root):
        warnungen.append({"text": "Fundweg außerhalb des Repos, nicht gelesen"})
        return ""
    # Only physical newlines delimit source lines. U+2028/U+2029 can occur
    # inside Python comments and must not turn their remainder into code.
    lines = pfad.read_text(encoding="utf-8").split("\n")
    for i, z in enumerate(lines):
        if unsicher(z):
            lines[i] = ""
            warnungen.append({"text": "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"})
    return "\n".join(lines)


def _orte(root, weitere=()):
    """`weitere` vor `root`, jeder Ort nur einmal (bei doppeltem Pin gewinnt `root`, der Werkzeug-Ort)."""
    orte = {}
    for ort in (*weitere, root):
        ort = Path(ort).resolve()
        orte.setdefault(os.path.normcase(str(ort)), ort)
    return list(orte.values())


def inventar(root, befehle, weitere=()):
    root = Path(root).resolve()
    orte = _orte(root, weitere)
    warnungen, gefunden = [], {}

    def add(art, name, stelle, version=None, pin=None, **extra):
        if not name or unsicher(name):
            return
        if art == "bibliothek":
            name = re.sub(r"[-_.]+", "-", name).lower()
        key = (art, name)
        if key not in gefunden:
            basis = ("e1-stichwort" if art == "werkzeug-cli" else
                     "skills-agents-regeln" if art in {"mcp-server", "plugin", "skill", "agent"} else
                     "anwendungsdokumente-und-mcp-tools" if art == "anwendung" else "ks-bestand-wortgrenze")
            gefunden[key] = dict(art=art, name=name, version=version, pin=pin,
                                  fundstelle=stelle, quelle=None, abgleichsbasis=basis, **extra)
        else:
            if version is not None:
                gefunden[key]["version"] = version
            if pin is not None:
                gefunden[key]["pin"] = pin
            for field, value in extra.items():
                if value is not None and not gefunden[key].get(field):
                    gefunden[key][field] = value

    def text(p, root):
        return repo_text(root, p, warnungen)

    def datei_json(p, root):
        raw = text(p, root)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except ValueError:
            rel = p.relative_to(root).as_posix()
            if p.read_text(encoding="utf-8") != raw:
                # repo_text hat Schluessel-Zeilen entfernt; nicht still verwerfen.
                warnungen.append({"text": rel + ": enthält Schlüssel-Muster, nicht ausgewertet"})
            else:
                warnungen.append({"text": "Fundweg nicht lesbar: " + rel})
            return {}

    def ausgabe(argv):
        try:
            return list(saubere_zeilen(befehle.lauf(argv), warnungen))
        except OSError:
            warnungen.append({"text": "Fundweg nicht erreichbar: " + " ".join(argv)})
            return []

    for basis in orte:
        for p in sorted(basis.glob("requirements*.txt")):
            for nr, z in enumerate(text(p, basis).splitlines(), 1):
                line = z.split(" #", 1)[0].strip()
                if not line or line.startswith(("#", "-r ", "--requirement ", "-c ", "--constraint ")):
                    continue
                try:
                    req = Requirement(line)
                except InvalidRequirement:
                    warnungen.append({"text": "Paketzeile nicht lesbar: %s:%d" % (p.name, nr)})
                    continue
                pins = [s.version for s in req.specifier if s.operator == "==" and "*" not in s.version]
                add("bibliothek", req.name, "%s:%d" % (p.name, nr), pin=pins[0] if len(pins) == 1 else None)
    for nr, z in ausgabe(["pip", "list", "--format=freeze"]):
        m = re.fullmatch(r"([\w.-]+)==(.+)", z.strip())
        if m:
            add("bibliothek", m[1], "pip-list:%d" % nr, version=m[2])

    for basis in orte:
        for rel in ("package.json", ".opencode/package.json"):
            p = basis / rel
            data = datei_json(p, basis)
            lines = text(p, basis).splitlines()
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                for name, pin in data.get(section, {}).items():
                    nr = next((i for i, z in enumerate(lines, 1) if json.dumps(name) in z), 1)
                    add("npm-paket", name, "%s:%d" % (rel, nr), pin=pin)
    for nr, z in ausgabe(["npm", "ls", "-g", "--depth=0"]):
        m = re.search(r"(@?[\w./-]+)@([\w.+-]+)\s*$", z)
        if m:
            add("npm-paket", m[1], "npm-list:%d" % nr, version=m[2])

    mcp = {}                # name -> [Ort, Paket, Art, Dienst]: der Werkzeug-Ort (zuletzt) gewinnt geschlossen
    for basis in orte:
        for rel, field in (("opencode.json", "mcp"), (".mcp.json", "mcpServers")):
            p = basis / rel
            data, lines = datei_json(p, basis), text(p, basis).splitlines()
            for name, config in data.get(field, {}).items():
                nr = next((i for i, z in enumerate(lines, 1) if json.dumps(name) in z), 1)
                # Only package coordinates/repository URLs are retained, never env or headers.
                command = config.get("command", [])
                if isinstance(command, str):
                    command = [command]
                args = config.get("args", [])
                if isinstance(args, str):
                    args = [args]
                hints = " ".join(str(x) for x in command + args)
                paket, paket_art = _paket(hints), "npm" if "npx" in command else "pypi"
                dienst = bool(config.get("url")) or config.get("type") in {
                    "remote", "http", "sse", "streamable-http"}
                stand = mcp.get(name)
                if not stand or stand[0] != basis:
                    mcp[name] = [basis, paket, paket_art, dienst]
                else:               # zweite Datei am selben Ort: ergaenzt nur
                    if not stand[1] and paket:
                        stand[1:3] = paket, paket_art
                    stand[3] = stand[3] or dienst
                add("mcp-server", name, "%s:%d" % (rel, nr), paket=paket,
                    paket_art=paket_art, dienst=dienst)
            for name in data.get("plugin", []):
                if name.startswith((".", "file:")):
                    continue
                nr = next((i for i, z in enumerate(lines, 1) if name in z), 1)
                add("plugin", name, "%s:%d" % (rel, nr), paket=name)

    for name, (_, paket, paket_art, dienst) in mcp.items():
        eintrag = gefunden.get(("mcp-server", name))
        if eintrag:
            eintrag.update(paket=paket, paket_art=paket_art, dienst=dienst)

    for nr, z in ausgabe(["claude", "mcp", "list"]):
        m = re.match(r"^\s*([\w.@/-]+):\s+(.+)", z)
        if m and m[1] not in {"Checking", "Tip"}:
            add("mcp-server", m[1], "claude-mcp-list:%d" % nr,
                paket=_paket(m[2]), paket_art="npm" if re.search(r"\bnpx\b", m[2]) else "pypi",
                dienst=bool(re.search(r"https?://", m[2])))
    plugin = None
    for nr, z in ausgabe(["claude", "plugin", "list"]):
        m = re.search(r"(?:^|[•├└─\s])([\w./-]+@[\w.-]+)(?:\s|$)", z)
        if m:
            plugin = m[1]
            add("plugin", plugin, "claude-plugin-list:%d" % nr)
        v = re.search(r"(?:Version:|version[: ]|\bv)\s*(\d[\w.+-]*)", z, re.I)
        if plugin and v:
            add("plugin", plugin, "claude-plugin-list:%d" % nr, version=v[1])
        repo = github_repo(z)
        if plugin and repo:
            gefunden[("plugin", plugin)]["quelle"] = {"art": "github", "adresse": repo}

    for nr, z in ausgabe(["docker", "ps", "-a", "--format", "{{.Image}}"]):
        image = z.strip()
        if not image:
            continue
        name = image.removeprefix("ghcr.io/")
        version = None
        if ":" in name.rsplit("/", 1)[-1] and not name.startswith("sha256:"):
            name, version = name.rsplit(":", 1)
        add("abbild", name, "docker-ps:%d" % nr, version=version, abbild_ref=image)

    for basis in orte:
        for directory in (".github/workflows", ".github/actions"):
            for p in sorted((basis / directory).rglob("*")):
                if p.suffix not in {".yml", ".yaml"}:
                    continue
                for nr, z in enumerate(text(p, basis).splitlines(), 1):
                    m = re.search(r"\buses:\s*['\"]?([\w.-]+/[\w./-]+)@([^\s'\"#]+)", z)
                    if m:
                        add("action", m[1], "%s:%d" % (p.relative_to(basis).as_posix(), nr), pin=m[2],
                            quelle_repo="/".join(m[1].split("/")[:2]))

        for p in sorted((basis / "scripts").rglob("*.py")):
            if "_archive" in p.relative_to(basis).parts:
                continue
            try:
                tree = ast.parse(text(p, basis))
            except SyntaxError:
                warnungen.append({"text": "Fundweg nicht lesbar: " + p.relative_to(basis).as_posix()})
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                f = node.func
                name = None
                if isinstance(f, ast.Attribute) and f.attr == "which" and isinstance(node.args[0], ast.Constant):
                    name = node.args[0].value
                elif (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                      and f.value.id == "subprocess" and isinstance(node.args[0], (ast.List, ast.Tuple))
                      and node.args[0].elts and isinstance(node.args[0].elts[0], ast.Constant)):
                    name = node.args[0].elts[0].value
                if isinstance(name, str) and re.fullmatch(r"[\w.-]+", name):
                    canonical = {"claude": "claude-code"}.get(name, name)
                    art = "werkzeug-cli" if canonical in REPOS else "programm"
                    add(art, canonical, "%s:%d" % (p.relative_to(basis).as_posix(), node.lineno))
            if p.name == "cli_adapter.py":
                for node in ast.walk(tree):
                    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CLIS"
                                                            for t in node.targets):
                        for literal in ast.walk(node.value):
                            if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                                name = {"claude": "claude-code"}.get(literal.value, literal.value)
                                if name in REPOS:
                                    add("werkzeug-cli", name, "%s:%d" % (p.relative_to(basis).as_posix(), literal.lineno))
            # Aktive Werkzeug-Liste (W10): `worker_neuerungen.WERKZEUGE` fuehrt alle gepflegten
            # Werkzeug-CLIs. E7.11d (#2678) nahm mit `OEFFNEN_PROGRAMME` die fruehere Quelle fuer
            # `codex` aus dem Bestand; diese Liste haelt das Inventar vollstaendig.
            if p.name == "worker_neuerungen.py":
                for node in ast.walk(tree):
                    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "WERKZEUGE"
                                                            for t in node.targets):
                        for literal in ast.walk(node.value):
                            if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                                name = {"claude": "claude-code"}.get(literal.value, literal.value)
                                if name in REPOS:
                                    add("werkzeug-cli", name, "%s:%d" % (p.relative_to(basis).as_posix(), literal.lineno))

    # Versions only; no preferences, Desktop configuration or user configuration.
    for p in list(gefunden.values()):
        if p["art"] == "werkzeug-cli":
            command = "claude" if p["name"] == "claude-code" else p["name"]
            for _, z in ausgabe([command, "--version"]):
                m = re.search(r"\b(\d+(?:\.\d+)+(?:[a-zA-Z0-9.+-]*))", z)
                if m:
                    p["version"] = m[1]
                    break
    for nr, z in ausgabe(["blender.exe", "--version"]):
        m = re.match(r"Blender\s+(\d+(?:\.\d+)+)", z)
        if m:
            add("anwendung", "blender", "blender-version:%d" % nr, version=m[1])
    for nr, z in ausgabe(["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                          "$p = Join-Path $env:ProgramFiles 'Blackmagic Design/DaVinci Resolve/Resolve.exe'; "
                          "if (Test-Path -LiteralPath $p) { [System.Diagnostics.FileVersionInfo]::GetVersionInfo($p).FileVersion }"]):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)+)\s*", z)
        if m:
            add("anwendung", "DaVinci Resolve", "resolve-dateiversion:%d" % nr, version=m[1])
    programme = sorted(gefunden.values(), key=lambda p: (p["art"], p["name"]))
    zahlen = dict(Counter(p["art"] for p in programme))
    zahlen["gesamt"] = len(programme)
    return {"programme": programme, "zahlen": zahlen, "warnungen": warnungen}


def _paket(text):
    m = re.search(r"(?:^|[\s\\/\"])(?:npx|uvx|pipx)(?:\.exe|\.cmd)?\"?"
                  r"(?:\s+(?:-y|--yes|run))*\s+(@?[\w./-]+)", text)
    return m[1] if m else None


def github_repo(url):
    m = re.search(r"(?:https?://|git\+https?://|git@|ssh://git@)github\.com[/:]([\w.-]+/[\w.-]+)", str(url))
    return m[1].removesuffix(".git") if m else None


# GitHub-eigene Seitenpfade, die kein Repo-Besitzer sind (E8a). Wert: `sponsors` aus den 11 gemessenen Faellen
# (attrs, pydantic, starlette, uvicorn u. a., alle `Funding: https://github.com/sponsors/<x>`); die uebrigen Namen
# sind GitHub-Seitenpfade (Plan-Wissen, nicht abgerufen). Konsequenz: ein Repo, das wirklich so hiesse, wuerde nicht
# aufgeloest und stuende laut unter "ohne Quelle", nie still.
KEIN_REPO_BESITZER = frozenset({"sponsors", "orgs", "users", "marketplace", "topics", "features", "apps",
                                "enterprise", "settings", "login"})
# Schluessel, die nie eine Quelle benennen (Spenden, Chat), und Rang der brauchbaren: Quelltext vor Startseite
# vor dem Rest (E8a).
_KEIN_QUELL_SCHLUESSEL = ("funding", "sponsor", "donate", "tidelift", "chat")
_QUELL_SCHLUESSEL = ("source", "repository", "repo", "code", "github", "git")
_START_SCHLUESSEL = ("homepage", "home")


def repo_aus_adressen(adressen):
    """Repo (`owner/repo`) aus Paar-Liste (Schluessel, URL): Sponsor-Seiten zaehlen nicht, Quell-Schluessel zuerst."""
    def rang(schluessel):
        k = str(schluessel).strip().lower()
        if any(w in k for w in _KEIN_QUELL_SCHLUESSEL):
            return None
        if k.startswith(_QUELL_SCHLUESSEL):
            return 0
        return 1 if k.startswith(_START_SCHLUESSEL) else 2

    geordnet = sorted((r, i, url) for i, (schluessel, url) in enumerate(adressen)
                      if (r := rang(schluessel)) is not None)
    for _, _, url in geordnet:
        repo = github_repo(url)
        if repo and repo.split("/", 1)[0].lower() not in KEIN_REPO_BESITZER:
            return repo
    return None


class Register:
    """Public unauthenticated registries; HTTP 404 means no source, errors stay loud."""
    @staticmethod
    def json(url):
        try:
            with urlopen(url) as response:  # noqa: S310 - Host immer fest, Paket- und Abbildnamen aus dem eigenen Inventar
                return json.load(response)
        except HTTPError as exc:
            if exc.code == 404:
                return None
            raise OSError("Register nicht erreichbar") from None
        except (URLError, ValueError) as exc:
            raise OSError("Register nicht erreichbar") from exc

    def pypi(self, name):
        return self.json("https://pypi.org/pypi/%s/json" % quote(name, safe=""))

    def npm(self, name):
        return self.json("https://registry.npmjs.org/%s/latest" % quote(name, safe=""))

    def endoflife(self, name):
        return self.json("https://endoflife.date/api/v1/products/%s" % quote(name, safe=""))


def quellen_art(p):
    """Textquelle und reine Versionsquelle sind unterschiedliche Abdeckungen."""
    if p["quelle"]:
        return "textquelle"
    if p.get("marktplatz_repo") or p.get("neueste_quelle") or p.get("nur_versionsquelle"):
        return "nur_versionsquelle"
    return "ohne_quelle"


def _quellen_hinweise(inv):
    # Quellen werden in zwei Stufen erkannt. Nur die eigenen Status-Hinweise
    # ersetzen; echte Fundweg-/Register-Ausfälle bleiben unverändert erhalten.
    warnings = inv["warnungen"]
    warnings[:] = [w for w in warnings if not w.get("quellenstatus")]
    for p in inv["programme"]:
        status = quellen_art(p)
        if status == "textquelle":
            continue
        name = p["name"]
        if status == "nur_versionsquelle":
            message = "nur Versionsquelle: " + name
        else:
            message = ("keine maschinenlesbare Versionsquelle: %s %s" % (name, p["version"])
                       if p["art"] == "anwendung" else "ohne Quelle: " + name)
        warnings.append({"text": message, "quellenstatus": True})
        if p.get("dienst"):
            warnings.append({"text": "Dienst ohne Versionsquelle: " + name, "quellenstatus": True})


def quellen_aufloesen(inv, register, zuordnung=None):
    zuordnung = {} if zuordnung is None else zuordnung
    warnings = inv["warnungen"]
    verwendet = set()
    for p in inv["programme"]:
        name, art = p["name"], p["art"]
        try:
            # A server's display name (e.g. blender) need not be its package
            # coordinate (blender-mcp). Prefer an explicit display-name override.
            schluessel = next((k for k in (name, p.get("paket")) if k in zuordnung), None)
            if schluessel is not None:
                verwendet.add(schluessel)
                source = zuordnung[schluessel]
                if not source.get("grund"):
                    raise ValueError("Quellen-Zuordnung ohne Grund: " + name)
                p["quelle"] = ({k: v for k, v in source.items() if k != "grund"}
                               if source["art"] is not None else None)
            elif p["quelle"]:
                pass
            elif art == "werkzeug-cli" and name in REPOS:
                p["quelle"] = {"art": "github", "adresse": REPOS[name]}
            elif art == "action":
                p["quelle"] = {"art": "github", "adresse": p["quelle_repo"]}
            elif art == "anwendung":
                produkt = name.lower().replace(" ", "-")
                data = register.endoflife(produkt)
                if data:
                    p["register_daten"] = data
                    p["quelle"] = {"art": "endoflife", "adresse": produkt}
                    _linien(p, data, warnings)
            elif art in {"bibliothek", "npm-paket", "plugin", "mcp-server"}:
                paket = p.get("paket")
                data = None
                if art == "bibliothek":
                    # Auch 404/Ausfall ist ein bereits versuchter Register-Abruf;
                    # installiert_lesen soll ihn nicht je Paket wiederholen.
                    p["register_daten"] = None
                    data = register.pypi(name)
                    p["register_daten"] = data
                elif art == "npm-paket" or paket:
                    key = paket if paket else name
                    # uvx coordinates are Python; scoped packages are npm.
                    if art == "mcp-server" and p.get("paket_art") == "pypi":
                        data = register.pypi(key)
                    if data is None:
                        data = register.npm(key)
                if data:
                    adressen = list((data.get("info", {}).get("project_urls") or {}).items())
                    repository = data.get("repository", {})
                    adressen.append(("repository", repository.get("url", "")
                                     if isinstance(repository, dict) else repository))
                    repo = repo_aus_adressen(adressen)
                    if repo:
                        p["quelle"] = {"art": "github", "adresse": repo}
        except OSError:
            warnings.append({"text": name + ": Quellenauflösung nicht erreichbar"})
        if p["quelle"] and unsicher(json.dumps(p["quelle"])):
            p["quelle"] = None
            warnings.append({"text": "Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen"})
    _quellen_hinweise(inv)
    for name in sorted(set(zuordnung) - verwendet):
        warnings.append({"text": "Quellen-Zuordnung nicht im Bestand verwendet: " + name})
    return inv


def _fassung(text):
    """Versionsausgabe eines Fremdprogramms; Windows-Git-Anhang ist kein Release."""
    match = re.search(r"(?<![\w.])v?(\d+(?:\.\d+)+(?:[a-zA-Z0-9.+-]*))", str(text))
    return re.sub(r"\.windows\.\d+$", "", match[1]) if match else None


def _npm_installation(roots, name):
    # Ausschließlich das Paketmanifest im gemessenen opencode-Cache, keine Home-Konfig.
    if not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name):
        return None, None
    cache = Path.home() / ".cache/opencode/packages" / name / "node_modules" / name / "package.json"
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("version"):
            return data["version"], "opencode-Paket-Cache"
    except (OSError, ValueError):
        pass  # Externe Installation fehlt; Sperrdatei belegt ausdrücklich nur die Festlegung.
    # `_orte` nennt den Werkzeug-Ort zuletzt; hier endet der erste Treffer, darum rueckwaerts.
    for root, rel in ((r, f) for r in reversed(roots) for f in (".opencode/package-lock.json", "package-lock.json")):
        raw = repo_text(root, root / rel, [])
        if not raw:
            continue
        try:
            data = json.loads(raw)
            entry = data.get("packages", {}).get("node_modules/" + name, {})
            if entry.get("version"):
                return entry["version"], "Sperrdatei"
        except ValueError:
            continue
    return None, None


def installiert_lesen(inv, befehle, zuordnung, register=None, root=None, weitere=()):
    """E1: Installation und Installations-Kanal. Pins ersetzen nie eine Installation.

    GitHub- und Marktplatz-Neueste liest der gemeinsame, budgetierte Quellen-Leser.
    Alle anderen Urteile sind bereits vor dessen Abfragen verfügbar.
    """
    register = Register() if register is None else register
    root = Path(befehle.root if root is None else root).resolve()

    def ausgabe(argv, **kwargs):
        value = befehle.lauf(argv, **kwargs)
        if unsicher(value):
            raise OSError("Ausgabe enthielt ein Schlüssel-Muster, nicht übernommen")
        return value

    def json_befehl(argv, **kwargs):
        return json.loads(ausgabe(argv, **kwargs))

    # docker ps kann dasselbe Image als Namen und als (verkürzte) ID nennen.
    # Nur nach belegter Identität entfernen, nicht nach ähnlichem Namen/Tag.
    bilder = [p for p in inv["programme"] if p["art"] == "abbild"]
    ids = [p for p in bilder if re.fullmatch(r"(?:sha256:)?[0-9a-f]{12,64}", p["name"])]
    benannt = [p for p in bilder if p not in ids]
    if ids and benannt:
        referenzen = [p["abbild_ref"] if "abbild_ref" in p else
                      p["name"] + (":" + p["version"] if p["version"] else "") for p in benannt]
        try:
            daten = json_befehl(["docker", "image", "inspect", *referenzen])
            image_ids = [d["Id"].removeprefix("sha256:") for d in daten]
            doppelt = [p for p in ids if any(i.startswith(p["name"].removeprefix("sha256:")) for i in image_ids)]
            inv["programme"] = [p for p in inv["programme"] if p not in doppelt]
            inv["abbild_id_doppel"] = len(doppelt)
            inv["zahlen"] = dict(Counter(p["art"] for p in inv["programme"]))
            inv["zahlen"]["gesamt"] = len(inv["programme"])
        except (OSError, ValueError, KeyError, TypeError):
            inv["warnungen"].append({"text": "Abbild-ID-Abgleich nicht lesbar; mögliche ID-Doppel weiter gezählt"})

    def register_metadaten(p, leser, name):
        try:
            return leser(name)
        except OSError:
            # Ein fehlendes Anker-Datum macht das unabhängige pip/npm-Urteil
            # nicht ungültig. Falls es gebraucht wird, folgt der laute Protokoll-Rückfall.
            p["register_datum_fehler"] = "Register-Datum nicht lesbar"
            return None

    pip, npm, pip_fehler, npm_fehler = {}, {}, None, None
    if any(p["art"] == "bibliothek" for p in inv["programme"]):
        try:
            rows = json_befehl(["pip", "list", "--outdated", "--format=json"])
            pip = {re.sub(r"[-_.]+", "-", r["name"]).lower(): r["latest_version"] for r in rows}
        except (OSError, ValueError, KeyError, TypeError):
            pip_fehler = "veraltet-Urteil Bibliotheken nicht möglich"
    if any(p["art"] == "npm-paket" or p["name"] in CLI_NPM for p in inv["programme"]):
        try:
            npm = json_befehl(["npm", "outdated", "-g", "--json"], erlaubte_exit_codes=(0, 1))
            if not isinstance(npm, dict) or any(not isinstance(r, dict) or "latest" not in r for r in npm.values()):
                raise ValueError("npm-JSON nicht lesbar")
        except (OSError, ValueError, TypeError) as exc:
            npm_fehler = "npm outdated nicht lesbar: " + str(exc)

    marktplatz = {}
    if any(p["art"] == "plugin" and not p.get("paket") for p in inv["programme"]):
        try:
            aktuell = None
            for line in ausgabe(["claude", "plugin", "marketplace", "list"]).splitlines():
                name = re.fullmatch(r"\s*[>❯•]\s*([\w.-]+)\s*", line)
                if name:
                    aktuell = name[1]
                repo = re.fullmatch(
                    r"\s*Source:\s*(?:GitHub\s*\(([\w.-]+/[\w.-]+)\)"
                    r"|Git\s*\(https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?\))\s*", line)
                if repo and aktuell:
                    marktplatz[aktuell] = repo[1] if repo[1] is not None else repo[2]
        except OSError:
            pass  # Jedes betroffene Plugin bekommt unten seinen nicht-prüfbar-Grund.

    for p in inv["programme"]:
        art, name = p["art"], p["name"]
        p.update(installiert=None, installiert_art="exakt", installiert_quelle=None,
                 installiert_fehler=None, neueste=None, neueste_quelle=None, neueste_fehler=None)
        try:
            if art in {"bibliothek", "werkzeug-cli", "npm-paket", "plugin", "anwendung"}:
                p["installiert"] = p["version"]
                p["installiert_quelle"] = {"bibliothek": "pip list", "npm-paket": "npm ls -g",
                    "plugin": "claude plugin list", "werkzeug-cli": "--version", "anwendung": "Programmversion"}[art]
            if art == "programm":
                command = zuordnung.get(name, {}).get("version_befehl")
                if command:
                    p["installiert"] = _fassung(ausgabe(command))
                    p["installiert_quelle"] = " ".join(command)
            elif art == "action":
                pin = p["pin"]
                if pin and re.fullmatch(r"[0-9a-fA-F]{40}", pin):
                    p["installiert_fehler"] = "Pin ist ein Commit"
                elif pin and re.fullmatch(r"v?\d+(?:\.\d+)*", pin):
                    p["installiert"] = pin
                    p["installiert_art"] = "linie" if "." not in pin else "exakt"
                    p["installiert_quelle"] = "uses-Pin"
            elif art == "mcp-server":
                if p.get("dienst"):
                    p["installiert_fehler"] = "Dienst, Version liegt beim Anbieter, nicht prüfbar"
                elif p.get("paket") and p.get("paket_art") == "pypi":
                    paket = p["paket"]
                    value = ausgabe(["uvx", "--offline", "--from", paket, "python", "-c",
                        "import importlib.metadata as m; print(m.version(%r))" % paket]).strip()
                    Version(value)
                    p.update(installiert=value, installiert_quelle="uvx --offline")
            elif art == "abbild":
                tag = p["version"]
                if tag and re.fullmatch(r"v?\d+(?:\.\d+){0,3}", tag):
                    p.update(installiert=tag, installiert_quelle="Abbild-Tag")
                    if len(Version(tag).release) <= 2:
                        p["installiert_art"] = "linie"
                        try:
                            referenz = p["abbild_ref"] if "abbild_ref" in p else name + ":" + tag
                            data = json_befehl(["docker", "image", "inspect", referenz])
                        except (OSError, ValueError):
                            # Externe Systemgrenze: der Tag belegt weiter eine
                            # Linie, aber keine genaue Fassung. Kein stiller Ersatz.
                            p["kanal_hinweis"] = "genaue Abbild-Fassung nicht lesbar; Abgleich nur gegen Tag-Linie " + tag
                            data = [{"Config": {}}]
                        config = data[0]["Config"]
                        labels = config.get("Labels") or {}
                        values = [e.split("=", 1)[1] for e in config.get("Env", [])
                                  if e.startswith(("PG_VERSION=", "REDIS_VERSION="))]
                        values += [v for k, v in labels.items() if k in {
                            "org.opencontainers.image.version", "com.clickhouse.build.version"}]
                        linie = Version(tag).release
                        verworfen = 0
                        for value in values:
                            version = _fassung(value)
                            if version and Version(version.split("-", 1)[0]).release[:len(linie)] == linie:
                                p.update(installiert=version.split("-", 1)[0], installiert_art="exakt",
                                         installiert_quelle="docker image inspect")
                                break
                            verworfen += 1
                        p["abbild_label_verworfen"] = verworfen

            if not p["installiert"] and (art == "npm-paket" or (art == "plugin" and p.get("paket"))):
                paket = p.get("paket") if art == "plugin" else name
                version, quelle = _npm_installation(_orte(root, weitere), paket)
                p.update(installiert=version, installiert_quelle=quelle)
                if quelle == "Sperrdatei":
                    p["installiert_art"] = "sperrdatei"

            # Registerdaten aus der Quellen-Auflösung weiterverwenden; bei expliziter
            # Zuordnung wurde das Register dort noch nicht gelesen.
            data = p.get("register_daten")
            if art == "bibliothek":
                p.update(neueste=pip.get(name, p["installiert"]), neueste_quelle="pip list --outdated",
                         neueste_fehler=pip_fehler)
                if pip_fehler:
                    p["neueste"] = None
                if "register_daten" not in p:
                    data = register_metadaten(p, register.pypi, name)
            elif art == "npm-paket" or name in CLI_NPM or (art == "plugin" and p.get("paket")):
                paket = CLI_NPM.get(name, p.get("paket") or name)
                globales = art == "werkzeug-cli" or (art == "npm-paket" and p["version"] is not None)
                if globales:
                    p.update(neueste=npm.get(paket, {}).get("latest", p["installiert"]),
                             neueste_quelle="npm outdated -g", neueste_fehler=npm_fehler)
                    if npm_fehler:
                        p["neueste"] = None
                else:
                    if data is None:
                        data = register_metadaten(p, register.npm, paket)
                    p.update(neueste=data.get("version") if data else None, neueste_quelle="npm latest")
            elif art == "mcp-server" and p.get("paket") and not p.get("dienst"):
                if data is None:
                    data = register_metadaten(p, register.pypi if p.get("paket_art") == "pypi"
                                             else register.npm, p["paket"])
                if data:
                    p.update(neueste=data.get("info", data).get("version"), neueste_quelle="Paketregister")
            elif art == "plugin":
                marketplace = name.rsplit("@", 1)[-1]
                if marketplace in marktplatz:
                    p["marktplatz_repo"] = marktplatz[marketplace]
                else:
                    p["neueste_fehler"] = "nicht prüfbar (Marktplatz nicht lesbar oder Verzeichnis)"

            if data:
                # PyPI liefert pro Version Upload-Zeiten; npm /latest keine historische
                # Zeit. Für diesen Grenzfall bleibt ohne Datum die laute Anker-Ausnahme.
                uploads = data.get("releases", {}).get(p["installiert"], [])
                daten = [r["upload_time_iso_8601"] for r in uploads if r.get("upload_time_iso_8601")]
                if daten:
                    p["register_datum"] = min(daten)
            if art in {"npm-paket", "plugin", "mcp-server"} and (art != "mcp-server" or p.get("paket_art") == "npm"):
                p["npm_register_paket"] = p.get("paket") or name

            produkt = zuordnung.get(name, {}).get("neueste")
            if art == "abbild":
                produkt = ABBILD_PRODUKTE.get(name.rsplit("/", 1)[-1])
            if art == "anwendung" and name == "blender":
                produkt = "blender"
            if produkt:
                eol = register.endoflife(produkt)
                rows = eol["result"]["releases"] if eol else []
                stable = [r for r in rows if not Version(r["latest"]["name"]).is_prerelease]
                if stable:
                    p.update(neueste=max((r["latest"]["name"] for r in stable), key=Version),
                             neueste_quelle="endoflife " + produkt)
                    if p["installiert"]:
                        release = Version(p["installiert"]).release
                        passend = [r for r in stable if release[:len(Version(r["name"]).release)] == Version(r["name"]).release]
                        if passend:
                            r = max(passend, key=lambda r: len(Version(r["name"]).release))
                            p.update(neueste_der_linie=r["latest"]["name"], linie=r["name"])
                else:
                    p["neueste_fehler"] = "endoflife nicht lesbar"
            if art == "abbild" and not produkt and not p["quelle"]:
                _docker_neueste(p, register, inv)
            if art == "anwendung" and name != "blender":
                p["neueste_fehler"] = "nicht prüfbar (keine maschinenlesbare Versionsquelle)"
            if not p["neueste"] and p["neueste_quelle"] in {"npm latest", "Paketregister"}:
                p["neueste_fehler"] = "neueste im Installations-Kanal nicht lesbar"
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            if not p["installiert"]:
                p["installiert_fehler"] = "Fundweg nicht erreichbar oder nicht lesbar"
            else:
                p["neueste_fehler"] = "neueste nicht lesbar (Fundweg oder Register)"
        if not p["installiert"] and not p["installiert_fehler"]:
            p["installiert_fehler"] = "Installation nicht belegt"
    _quellen_hinweise(inv)
    return inv


def _docker_neueste(p, register, inv):
    name = p["name"].removeprefix("docker.io/")
    if re.fullmatch(r"[0-9a-f]{12,64}", name) or "." in name.split("/", 1)[0] or ":" in name:
        return
    repo = name if "/" in name else "library/" + name
    tags = []
    for page in range(1, DOCKER_HUB_SEITEN + 1):
        inv["docker_hub_abrufe"] = inv.get("docker_hub_abrufe", 0) + 1
        data = register.json("https://hub.docker.com/v2/repositories/%s/tags?page_size=%d&page=%d&ordering=last_updated" % (
            repo, DOCKER_HUB_SEITENGROESSE, page))
        if not data:
            break
        tags.extend(r["name"] for r in data["results"] if re.fullmatch(r"v?\d+(\.\d+){1,3}", r["name"]))
        if not data.get("next"):
            break
    else:
        p["kanal_hinweis"] = ("Docker Hub: höchstens %d Seiten / %d Tags; ältere Tags nicht gelesen; "
                              "Urteil neueste möglicherweise unvollständig" % (
                                  DOCKER_HUB_SEITEN, DOCKER_HUB_SEITEN * DOCKER_HUB_SEITENGROESSE))
        inv["warnungen"].append({"text": p["name"] + ": " + p["kanal_hinweis"]})
        if p.get("installiert"):
            linie = Version(p["installiert"]).release
            if not any(Version(t).release[:len(linie)] == linie for t in tags):
                p["neueste_fehler"] = "installierte Linie in den höchstens 1000 Docker-Hub-Tags nicht gefunden; kein aktuell-Urteil"
    if tags:
        p.update(neueste=max(tags, key=Version), neueste_quelle="Docker Hub Tags")
        # Eine Versionsquelle ist noch keine Quelle für Neuerungs-Text.
        p["nur_versionsquelle"] = True


def _linien(p, data, warnings):
    try:
        installiert = Version(p["version"])
        linie = ".".join(map(str, installiert.release[:2]))
        releases = data["result"]["releases"]
        passend = next((r for r in releases if r["name"] == linie), None)
        if passend is None:
            warnings.append({"text": "keine Versionslinie: " + p["name"]})
            p["quelle"] = None
            return
        latest = passend["latest"]["name"]
        p["quelle"].update(linie=linie, neueste=latest)
        if p["quelle"]["adresse"] == "blender":
            p["quelle"]["hinweise"] = "https://developer.blender.org/docs/release_notes/%s/python_api/" % linie
        warnings.append({"text": "installiert %s → neueste der Linie %s: %s%s" % (
            p["version"], linie, latest, " (LTS)" if passend.get("isLts") else "")})
        neu = max(releases, key=lambda r: Version(r["latest"]["name"]))
        if Version(neu["latest"]["name"]) > Version(latest):
            warnings.append({"text": "neuere Linie: " + neu["latest"]["name"] +
                             " (Quelle: https://endoflife.date/api/v1/products/" + p["quelle"]["adresse"] + ")"})
    except (InvalidVersion, KeyError, TypeError, ValueError):
        p["quelle"] = None
        warnings.append({"text": "Versionslinie nicht lesbar: " + p["name"]})


# Server = alles zwischen erstem "mcp__" und letztem "__" (Unterstriche im Servernamen erlaubt).
TOOL_NAME = re.compile(r"mcp__([A-Za-z0-9_-]+)__([A-Za-z0-9_]+)")


def werkzeugnamen_zuordnen(root, inv, weitere=()):
    """Tool-Namen (`mcp__<server>__<tool>`) der zur Anwendung passenden MCP-Server.

    Fundweg nur im Repo (Projekt-Konfiguration, Regeln, Skripte); keine Home-Datei.
    Passend = Servername enthaelt das erste Wort des Anwendungsnamens. Ohne Fund
    laute Warnung statt stillem Wegfall des Abgleichs.
    """
    root = Path(root).resolve()
    anwendungen = [p for p in inv["programme"] if p["art"] == "anwendung"]
    if not anwendungen:
        return
    dateien = set()
    for basis in _orte(root, weitere):
        dateien.update((basis, basis / n) for n in ("opencode.json", ".mcp.json", "AGENTS.md"))
        for muster in (".claude/**/*", "regeln/**/*", "scripts/hooks/**/*", "scripts/*.py"):
            dateien.update((basis, p) for p in basis.glob(muster))
    gefunden = {}
    for root, pfad in sorted(dateien):
        if pfad.suffix.lower() not in {".md", ".py", ".json", ".toml", ".js", ".ts", ".yml", ".yaml", ".txt"}:
            continue
        if not pfad.is_file() or not pfad.resolve().is_relative_to(root):
            continue
        for server, tool in TOOL_NAME.findall(repo_text(root, pfad, [])):
            gefunden.setdefault(server.lower(), set()).add(tool)
    for p in anwendungen:
        stamm = p["name"].lower().split()[0]
        namen = sorted(t for s, ts in gefunden.items() if stamm in s for t in ts)
        p["tool_namen"] = namen
        if not namen:
            inv["warnungen"].append({"text": "keine MCP-Werkzeugnamen gefunden: %s (Abgleich nur gegen Dokumente)" % p["name"]})


def sammeln(root, befehle=None, register=None, werkstatt=None):
    start = time.monotonic()
    root = Path(root).resolve()
    befehle = befehle if befehle is not None else Befehle(root)
    register = register if register is not None else Register()
    # Werkzeug-Ort (`root`) und Auftrags-Ort; Quellen-Zuordnung vom Text-Ort.
    import worker_tafel
    auftrag = Path(worker_tafel.auftrag_ort_statt(root)).resolve()
    weitere = [o for o in _orte(root, [auftrag]) if o != root]
    inv = inventar(root, befehle, weitere)
    # Explizite Test-/Aufrufer-Orte bleiben verbindlich; nur die Vorgabe schaltet um.
    from worker_werte import text_ort, text_wurzel
    quellenort = Path(werkstatt).resolve() if werkstatt is not None else Path(text_wurzel(auftrag)).resolve()
    p = quellenort / "docs/worker/programm_quellen.json"
    if (quellenort != root or text_ort() == 'werkzeug') and not p.is_file():
        raise FileNotFoundError("Quellen-Zuordnung fehlt in Werkstatt bzw. Auftrags-Ort: %s" % p)
    raw = repo_text(quellenort, p, inv["warnungen"])
    zuordnung = json.loads(raw) if raw else {}
    quellen_aufloesen(inv, register, zuordnung)
    installiert_lesen(inv, befehle, zuordnung, register, root, weitere)
    werkzeugnamen_zuordnen(root, inv, weitere)
    inv["messung_sekunden"] = round(time.monotonic() - start, 3)
    return inv


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    import worker_tafel     # wie in `sammeln`; traegt dessen WorkerFehler
    try:
        from worker_werte import text_wurzel
        inv = sammeln(Path(__file__).resolve().parents[1], werkstatt=text_wurzel(worker_tafel.werkstatt_wurzel()))
    except (worker_tafel.WorkerFehler, FileNotFoundError) as exc:
        print("[programm_liste] Fehler: %s" % exc, file=sys.stderr)
        return 1
    print(json.dumps(inv, ensure_ascii=False, indent=None if args.json else 2))
    return 0 if inv["programme"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
