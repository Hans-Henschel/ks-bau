#!/usr/bin/env python3
"""Späher-Abweichungen melden; nur benannte Paare, niemals Dateien reparieren."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

if __package__:
    from .generate_recon_adapter import check as adapter_check, render
else:
    from generate_recon_adapter import check as adapter_check, render

ROOT = Path(__file__).resolve().parents[1]
ROLLEN_KLAMMER = {
    # Quelle: .opencode/agent/ks-recon-direktiven.md:34, Stand 2026-12-12.
    "ks-recon-direktiven": "[belegt|vermutet]",
    # Quelle: .opencode/agent/ks-recon-empirie.md:35, Stand 2026-12-12.
    "ks-recon-empirie": "[gemessen|behauptet|nicht prüfbar]",
}
KLAMMER = re.compile(r"\[[^\[\]\n]*\|[^\[\]\n]*\]")
REGELPFAD = re.compile(r"`(regeln/[^`\n]+\.md)`")
PARAGRAPH = re.compile(r"§\s*(\d+(?:\.\d+)*)")


def klammern(text: str) -> set[str]:
    """Leerraum innerhalb der Etiketten und um die Trenner ist bedeutungslos."""
    return {"[" + "|".join(" ".join(part.split()) for part in match[1:-1].split("|"))
            + "]" for match in KLAMMER.findall(text)}


def abschnitte(text: str) -> set[str]:
    """## 3. und dessen ungerückter Listenpunkt 1. ergeben §3 und §3.1."""
    found: set[str] = set()
    section = None
    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(\d+(?:\.\d+)*)(?:\.|\s|$)", line)
        if heading:
            section = heading[1]
            found.add(section)
        elif line.startswith("#"):
            section = None
        point = re.match(r"^(\d+)\.\s", line)
        if point and section is not None:
            found.add(f"{section}.{point[1]}")
    return found


def befund(datei: Path, marke: str, ist: str, soll: str, reparatur: str) -> str:
    return (f"ABWEICHUNG {datei} {marke}: Ist {ist}; Soll {soll}"
            f" · Reparatur: {reparatur}")


def check(spec_dir: Path, adapter_dir: Path, papier: Path) -> list[str]:
    """Liest alle Eingaben vor der Ausgabe; Eingabefehler dürfen nie grün sein."""
    for directory in (spec_dir, adapter_dir):
        if not directory.is_dir():
            raise ValueError(f"{directory}: Eingabe-Verzeichnis fehlt")
    sources = sorted(p for p in spec_dir.iterdir()
                     if p.match("ks-recon-*.md"))
    if not sources:
        raise ValueError(f"{spec_dir}: keine ks-recon-*.md Quellen")
    paper = papier.read_text(encoding="utf-8")
    paper_brackets = klammern(paper)
    if len(paper_brackets) != 1:
        raise ValueError(f"{papier}: genau eine Beleg-Klammer erwartet, Ist {sorted(paper_brackets)}")
    sections = abschnitte(paper)
    if not sections:
        raise ValueError(f"{papier}: keine nummerierten Abschnitte lesbar")
    expected_path = f"regeln/{papier.name}"
    texts = {p: p.read_text(encoding="utf-8") for p in sources}
    expected = {}
    for source in sources:
        target = adapter_dir / source.name
        # Der Generator meldet fehlende Adapter als Drift. Diese CLI unterscheidet
        # ausdrücklich fehlende/unlesbare Eingaben (Exit 2); daher vorher lesen.
        target.read_text(encoding="utf-8")
        expected[target] = render(source)
    problems = []
    for target, content in expected.items():
        for problem in adapter_check({target: content}):
            problems.append(befund(
                target, "Adapter", problem, "Erzeugnis der Spec",
                "python scripts/generate_recon_adapter.py --write"))
    for role in sorted(ROLLEN_KLAMMER.keys() - {p.stem for p in sources}):
        problems.append(befund(
            spec_dir / f"{role}.md", "ROLLEN_KLAMMER", "Rolle fehlt", role,
            f"Tafel ROLLEN_KLAMMER in scripts/recon_abweichung.py oder Spec {role} angleichen"))
    for source, text in texts.items():
        expected_brackets = paper_brackets
        repair = f"{source}: Beleg-Klammer an {papier} angleichen"
        if source.stem in ROLLEN_KLAMMER:
            expected_brackets = {ROLLEN_KLAMMER[source.stem]}
            repair = ("Tafel ROLLEN_KLAMMER in scripts/recon_abweichung.py "
                      f"oder Spec {source} angleichen")
        actual = klammern(text)
        if actual != expected_brackets:
            problems.append(befund(source, "Beleg-Klammer", repr(sorted(actual)),
                                   repr(sorted(expected_brackets)), repair))
        paths: set[str] = set()
        for line in text.splitlines():
            line_paths = REGELPFAD.findall(line)
            # Nur der Regelwerk-Vertrag, nicht beliebige andere Regel-Zitate.
            if not line_paths:
                continue
            if "Kanonisches Regelwerk" not in line and "§" not in line:
                continue
            paths.update(line_paths)
            for number in sorted(set(PARAGRAPH.findall(line)) - sections):
                problems.append(befund(
                    source, f"§{number}", f"§{number} fehlt in {papier}",
                    repr(sorted(sections)),
                    f"{source}: Ist §{number} durch vorhandenen Soll-Abschnitt "
                    f"aus {papier} ({', '.join('§' + n for n in sorted(sections))}) ersetzen "
                    "oder den vereinbarten Abschnitt im Papier ergänzen"))
        if paths != {expected_path}:
            problems.append(befund(
                source, "Regelwerk-Pfad", repr(sorted(paths)), expected_path,
                f"{source}: Ist {sorted(paths)} durch Soll {expected_path} ersetzen"))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec-dir", type=Path, default=ROOT / ".opencode/agent")
    parser.add_argument("--adapter-dir", type=Path, default=ROOT / ".claude/agents")
    parser.add_argument("--papier", type=Path, default=ROOT / "regeln/router_fuetter_fleet_spaeher.md")
    args = parser.parse_args(argv)
    try:
        problems = check(args.spec_dir, args.adapter_dir, args.papier)
    except OSError as error:
        print(f"FEHLER: {error.filename}: {error.strerror}", file=sys.stderr)
        return 2
    except (UnicodeError, ValueError) as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    return int(bool(problems))


if __name__ == "__main__":
    # CLI-Vertrag: Umlaute, § und Reparaturtrenner auch an Windows-Pipes als
    # UTF-8 ausgeben; main() verändert keine Streams des importierenden Prozesses.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
