#!/usr/bin/env python3
"""Synchronisiert Recon-task-Deny und Claude-Adapter; Default prueft nur, --write erzeugt."""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QUELLE_DIR = REPO_ROOT / ".opencode/agent"
ZIEL_DIR = REPO_ROOT / ".claude/agents"


def render(path: Path) -> bytes:
    """Liest das feste Kopf-Format, ohne allgemeines YAML zu interpretieren."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{path}: YAML-Kopf fehlt oder ist nicht geschlossen")
    end = lines.index("---", 1)
    fields: dict[str, str] = {}
    tools: dict[str, bool] = {}
    block = ""
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            match = re.fullmatch(r"([a-z_]+):(?: (.*))?", line)
            if not match:
                raise ValueError(f"{path}: unlesbares Kopf-Feld: {line!r}")
            key, value = match.groups()
            if key in fields:
                raise ValueError(f"{path}: doppeltes Kopf-Feld {key}")
            fields[key] = "" if value is None else value
            block = key
        elif block == "tools":
            match = re.fullmatch(r"  ([a-z_]+): (true|false)", line)
            if not match:
                raise ValueError(f"{path}: tools erwartet boolesche Felder: {line!r}")
            key, value = match.groups()
            if key in tools:
                raise ValueError(f"{path}: doppeltes tools-Feld {key}")
            tools[key] = value == "true"
    if not fields.get("description") or "tools" not in fields:
        raise ValueError(f"{path}: Pflichtfeld description/tools fehlt oder ist leer")
    if fields["tools"] or not {"bash", "webfetch"} <= tools.keys():
        raise ValueError(f"{path}: tools muss einen Block mit bash/webfetch enthalten")

    body = lines[end + 1:]
    if "## Reissleinen" not in body:
        raise ValueError(f"{path}: Eskalation: ## Reissleinen fehlt; keine Leitplanken erfinden")
    start = body.index("## Reissleinen") + 1
    stop = next((i for i in range(start, len(body)) if body[i].startswith("## ")), len(body))
    guardrails = [line for line in body[start:stop] if line.strip()]
    for required in ("Least Privilege", "Keine Schlüssel- oder Anmeldedateien"):
        if not any(required in line for line in guardrails):
            raise ValueError(f"{path}: Eskalation: Reissleinen ohne {required}; keine Leitplanken erfinden")

    rights = ["Read", "Grep", "Glob"]
    if tools["bash"]:
        rights.append("Bash")
    if tools["webfetch"]:
        rights.extend(["WebFetch", "WebSearch"])
    name = path.stem
    source = f".opencode/agent/{name}.md"
    text = (
        f"---\nname: {name}\ndescription: {fields['description']}\n"
        f"tools: {', '.join(rights)}\n---\n\n"
        f"**Deine vollständige Rollen-Spec liegt in `{source}`**. "
        "Lies sie ZUERST — sie ist die kanonische Substanz. "
        f'Bestätige im Bericht: "Spec `{source}` gelesen ✓".\n\n'
        "**Rote Leitplanken (bindend, auch ohne Nachlesen):**\n"
        + "".join(f"- {line}\n" for line in guardrails)
        + "- Der Router entscheidet, dein Output bleibt Befund — Quelle: "
        "`regeln/router_fuetter_fleet_spaeher.md` §3 (nach §3.5).\n"
    )
    return text.encode("utf-8")


def source_with_task_denied(path: Path) -> bytes:
    """Keep OpenCode recon sources closed to helpers that do not inherit rights."""
    text = path.read_text(encoding="utf-8")
    start, header, body = text.split("---", 2)
    if start or "permission:\n" not in header:
        raise ValueError(f"{path}: permission-Block fehlt")
    if re.search(r"(?m)^[ \t]*[\"']task[\"'][ \t]*:", header):
        raise ValueError(f"{path}: zitierter task-Eintrag im Kopf")
    if re.search(r"(?m)^  task:[^\n]*\n(?:[ \t]*\n|[ \t]*#.*\n)*[ \t]{3,}\S", header):
        raise ValueError(f"{path}: task-Eintrag mit eingerueckten Unterzeilen")
    if len(re.findall(r"(?m)^[ \t]*task:", header)) > 1:
        raise ValueError(f"{path}: doppelter task-Eintrag im Kopf")
    block = re.search(r"(?m)^permission:\n(?:[ \t]*\n|[ \t]*#.*\n|  .*\n)*", header)
    if block is None:
        raise ValueError(f"{path}: permission-Block unlesbar")
    permission = block.group()
    if re.search(r"(?m)^  task:", permission):
        permission = re.sub(r"(?m)^  task:.*$", "  task: deny", permission)
    else:
        permission = permission.replace("permission:\n", "permission:\n  task: deny\n", 1)
    header = header[:block.start()] + permission + header[block.end():]
    return ("---" + header + "---" + body).encode("utf-8")


def check(expected: dict[Path, bytes]) -> list[str]:
    problems = []
    for path, content in expected.items():
        try:
            actual = path.read_bytes()
        except FileNotFoundError:
            problems.append(f"{path}: Erzeugnis fehlt")
            continue
        # Checkout-Grenze: .gitattributes (* text=auto) liefert am Windows-Runner
        # CRLF; nur \r\n -> \n auf beiden Seiten angleichen. Sonstige Bytes
        # bleiben streng verglichen; --write schreibt weiterhin LF.
        if actual.replace(b"\r\n", b"\n") != content.replace(b"\r\n", b"\n"):
            problems.append(f"{path}: Abweichung (Kopf oder Rumpf)")
    return problems


def write(path: Path, content: bytes) -> None:
    """Pro Datei atomar, LF unveraendert; keine Mehrdatei-Transaktion."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true", help="Nur pruefen (Default)")
    parser.add_argument("--quelle-dir", type=Path, default=QUELLE_DIR)
    parser.add_argument("--ziel-dir", type=Path, default=ZIEL_DIR)
    args = parser.parse_args(argv)
    if args.write and args.check:
        parser.error("--write und --check schliessen sich aus")
    try:
        if not args.quelle_dir.is_dir():
            raise ValueError(f"{args.quelle_dir}: Quell-Verzeichnis fehlt")
        sources = sorted(args.quelle_dir.glob("ks-recon-*.md"))
        if not sources:
            raise ValueError(f"{args.quelle_dir}: keine ks-recon-*.md Quellen")
        # Alle Quellen validieren, bevor die erste Datei geschrieben wird.
        expected = {args.ziel_dir / p.name: render(p) for p in sources}
        expected.update({p: source_with_task_denied(p) for p in sources})
        if args.write:
            for path, content in expected.items():
                write(path, content)
        problems = check(expected)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 2
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    print(f"OK -- {len(sources)} Recon-Adapter synchron.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
