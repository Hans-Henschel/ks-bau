"""Vollstaendige Pruef-Unterlagen fuer Graph und Hand-Audit (SYS-FIXDIENST-01)."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile

import start_hilfe
from wurzeln import runtime_pfad

# Quelle: #5815 / PLAN_KOPIE A4, explizite Pfad-/Endungsregel des Bauauftrags.
# Konsequenz: nur diese Rohdaten werden referenziert; kein Laengenlimit.
GESCHUETZTE_ORDNER = frozenset({"tests", "config", "scripts", ".github"})
MARKDOWN_ENDUNGEN = frozenset({".md", ".markdown", ".mdx"})
CODE_ENDUNGEN = frozenset({
    ".py", ".pyi", ".pyw", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".cxx", ".hxx", ".cs", ".fs",
    ".go", ".rs", ".java", ".kt", ".kts", ".swift", ".scala", ".rb", ".php",
    ".r", ".lua", ".pl", ".pm", ".sh", ".bash", ".zsh", ".ps1", ".psm1",
    ".bat", ".cmd", ".sql", ".vue", ".svelte", ".ipynb",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties",
})
DOCS_ROHDATEN_ENDUNGEN = frozenset({
    ".txt", ".log", ".json", ".jsonl", ".csv", ".tsv", ".xml", ".html", ".svg",
})
ALLGEMEINE_ROHDATEN_ENDUNGEN = frozenset({".jsonl", ".csv", ".tsv", ".log"})
# Quelle: pytest.ini testpaths=tests, pytest-Standard python_files. Konsequenz:
# geaenderte Fixtures/Daten unter tests/ sind allein noch keine neuen Tests.
TEST_DATEI_MUSTER = ("test_*.py", "*_test.py")
# Vorhandener E3-Wert: Hinweis ab 200000 Zeichen, niemals Kappung.
E3_DIFF_GROSS_ZEICHEN = 200_000


def _stderr(text: str) -> None:
    """Systemgrenze Windows-Konsole: auch nicht-cp1252-Pfade laut melden."""
    encoding = sys.stderr.encoding or "utf-8"
    sys.stderr.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def rohdaten_grund(pfad: str) -> str:
    """Leerer Grund = vollstaendig im Diff, sonst begruendeter Verweis."""
    p = PurePosixPath(pfad)
    if p.parts[0] in GESCHUETZTE_ORDNER:
        return ""
    endung = p.suffix.lower()
    if endung in MARKDOWN_ENDUNGEN or endung in CODE_ENDUNGEN:
        return ""
    if p.parts[:2] == ("docs", "belege"):
        return "docs/belege/: weder Markdown noch Code"
    if p.parts[0] == "docs" and endung in DOCS_ROHDATEN_ENDUNGEN:
        return "docs/: Rohdaten-Endung " + endung
    if endung in ALLGEMEINE_ROHDATEN_ENDUNGEN:
        return "Rohdaten-Endung " + endung + " ausserhalb geschuetzter Ordner"
    return ""


def _git(wurzel, *args, errors="strict") -> str:
    result = subprocess.run(
        ["git", "-C", str(wurzel), *args], capture_output=True, text=True,
        encoding="utf-8", errors=errors, stdin=subprocess.DEVNULL,
        **start_hilfe.verborgen_kwargs())
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} in {wurzel} fehlgeschlagen "
            f"(returncode={result.returncode}): {result.stderr.strip()}")
    return result.stdout


@dataclass(frozen=True)
class Aenderung:
    art: str
    vorher: str
    nachher: str
    plus: str
    minus: str

    @property
    def grund(self) -> str:
        # Auch eine Umbenennung von/zu Code bleibt vollstaendig im Diff.
        alt = rohdaten_grund(self.vorher)
        neu = rohdaten_grund(self.nachher)
        return neu if alt and neu else ""


def _aenderungen(wurzel, bereich) -> list[Aenderung]:
    """Ein --numstat-Lauf mit --raw, beide NUL-separiert (auch Rename/Binaer)."""
    teile = _git(wurzel, "diff", "--raw", "--numstat", "-z", "--find-renames",
                 bereich).split("\0")
    i, raw = 0, []
    while teile[i].startswith(":"):
        art = teile[i].rsplit(" ", 1)[1]
        i += 1
        vorher = nachher = teile[i]
        i += 1
        if art[0] in ("R", "C"):
            nachher = teile[i]
            i += 1
        raw.append((art, vorher, nachher))
    stats = []
    while i < len(teile) and teile[i]:
        plus, minus, pfad = teile[i].split("\t", 2)
        i += 1
        if not pfad:  # Rename: leerer Name, dann zwei NUL-separierte Pfade
            vorher, nachher = teile[i:i + 2]
            i += 2
        else:
            vorher = nachher = pfad
        stats.append((vorher, nachher, plus, minus))
    if len(raw) != len(stats):
        raise RuntimeError("git diff: --raw/--numstat liefern verschiedene Dateizahlen")
    ergebnis = []
    for (art, alt, neu), (s_alt, s_neu, plus, minus) in zip(raw, stats):
        if (alt, neu) != (s_alt, s_neu):
            raise RuntimeError("git diff: --raw/--numstat liefern verschiedene Pfade")
        ergebnis.append(Aenderung(art, alt, neu, plus, minus))
    return ergebnis


def _diff_pfad(pfad: str) -> str:
    """Git-C-Quoting fuer Header (core.quotePath=true), ohne Pfadraten."""
    escapes = {7: r"\a", 8: r"\b", 9: r"\t", 10: r"\n", 11: r"\v",
               12: r"\f", 13: r"\r", 34: r'\"', 92: r"\\"}
    teile = []
    for byte in pfad.encode("utf-8"):
        if byte in escapes:
            teile.append(escapes[byte])
        elif byte < 32 or byte >= 127:
            teile.append(f"\\{byte:03o}")
        else:
            teile.append(chr(byte))
    text = "".join(teile)
    return '"' + text + '"' if text != pfad else text


def diff_aufteilen(wurzel, bereich="origin/main...HEAD") -> tuple[str, str, list[Aenderung]]:
    """Verweisblock, ungekappter Code-Diff, Inventar (auch fuer Gegenproben)."""
    inventar = _aenderungen(wurzel, bereich)
    roh = [a for a in inventar if a.grund]
    zeilen = ["## Nur als Verweis", ""]
    for a in roh:
        pfad = a.vorher if a.vorher == a.nachher else f"{a.vorher} -> {a.nachher}"
        binaer = " (Binaer; Zeilenzahl nicht bestimmbar)" if a.plus == "-" else ""
        befehl = shlex.join(["git", "-C", str(wurzel), "diff", bereich, "--",
                              ":(top,literal)" + a.vorher,
                              *([":(top,literal)" + a.nachher] if a.vorher != a.nachher else [])])
        zeilen.append(f"- {pfad}: +{a.plus}/-{a.minus}{binaer}; Art {a.art}; "
                      f"Grund: {a.grund}\n  Ansehen: {befehl}")
    if roh:
        plus = sum(int(a.plus) for a in roh if a.plus != "-")
        minus = sum(int(a.minus) for a in roh if a.minus != "-")
        binaer = sum(a.plus == "-" for a in roh)
        zeilen.append(f"\nSumme: {len(roh)} Dateien; +{plus}/-{minus} Textzeilen; "
                      f"{binaer} Binaerdateien (ohne Zeilenzahl).")
    else:
        zeilen.append("Keine Rohdaten: keine Dateien nur als Verweis.")
    # Keine pfadabhaengig wachsende Befehlszeile; auch aus Unterordnern alles.
    diff = _git(wurzel, "-c", "core.quotePath=true", "diff", "--find-renames",
                "--src-prefix=a/", "--dst-prefix=b/", bereich, errors="replace")
    # Nur LF trennt Git-Zeilen: splitlines() wuerde Code-Inhalte veraendern.
    diff_zeilen = diff.split("\n")
    anfaenge = [i for i, z in enumerate(diff_zeilen) if z.startswith("diff --git ")]
    if diff and (not anfaenge or anfaenge[0] != 0):
        raise RuntimeError("git diff: Patch/Inventar liefern verschiedene Dateizahlen")
    behalten = []
    i = 0
    for a in inventar:
        if i >= len(anfaenge):
            raise RuntimeError("git diff: Patch/Inventar liefern verschiedene Dateizahlen")
        start = anfaenge[i]
        kopf = f"diff --git {_diff_pfad('a/' + a.vorher)} {_diff_pfad('b/' + a.nachher)}"
        if diff_zeilen[start] != kopf:
            raise RuntimeError("git diff: Patch/Inventar liefern verschiedene Pfade/Reihenfolge")
        i += 1
        # Git stellt einen Typwechsel als Loeschung und Neuanlage dar:
        # zwei Patch-Abschnitte, aber genau ein --raw/--numstat-Eintrag.
        if a.art == "T" and i < len(anfaenge) and diff_zeilen[anfaenge[i]] == kopf:
            i += 1
        ende = anfaenge[i] if i < len(anfaenge) else len(diff_zeilen)
        if not a.grund:
            behalten.append("\n".join(diff_zeilen[start:ende]))
            if ende < len(diff_zeilen):
                behalten.append("\n")
    if i != len(anfaenge):
        raise RuntimeError("git diff: Patch/Inventar liefern verschiedene Dateizahlen")
    return "\n".join(zeilen), "".join(behalten), inventar


def _bau_lauf_hinweise(runtime, ausgaben) -> list[str]:
    """Dateisystem-/JSONL-Grenze: fehlende und unlesbare Belege nur benennen."""
    laeufe = erfolgreich = 0
    hinweise = []
    for p in sorted((runtime / "bau_berichte").glob("*.jsonl")):
        try:
            with p.open("rb") as datei:
                for nummer, roh in enumerate(datei, 1):
                    if not roh.strip():
                        continue
                    try:
                        eintrag = json.loads(roh.decode("utf-8"))
                        # Schema: _schreibe_bau_bericht() in build.py.
                        if not isinstance(eintrag, dict) or type(eintrag.get("erfolg")) is not bool:
                            raise ValueError("erfolg muss ein Boolean sein")
                    except (UnicodeError, ValueError) as exc:
                        hinweise.append(f"Unlesbare Bau-Bericht-Zeile {p}:{nummer}: {exc}")
                        continue
                    laeufe += 1
                    erfolgreich += int(eintrag["erfolg"])
        except OSError as exc:
            hinweise.append(f"Bau-Bericht-Datei nicht lesbar: {p}: {exc}")
    if laeufe > ausgaben:
        hinweise.append(f"{laeufe} Bau-Läufe, davon {erfolgreich} erfolgreich; "
                        f"{ausgaben} Bau-Ausgaben; Berichte fehlen. "
                        "Zuordnung einzelner Läufe zu Dateien nicht geprüft.")
    return hinweise


def _bericht_block(wurzel, bau_bericht, inventar) -> str:
    runtime = runtime_pfad(wurzel).resolve()
    # Wie build._rohausgabe_pfad(): Steuerbaum an __file__, nicht am CWD.
    steuer_runtime = runtime_pfad(Path(__file__).resolve().parent.parent).resolve()
    suchorte = list(dict.fromkeys((runtime, steuer_runtime)))
    dateien = sorted({p.resolve() for ort in suchorte
                      for p in ort.glob("build_*_out.txt")},
                     key=lambda p: (p.name, str(p)))
    teile = []
    if bau_bericht.strip():
        teile.append(bau_bericht)
        if dateien:
            teile.append("Bau-Ausgaben (nur Pfade; Bericht oben):\n" +
                         "\n".join(str(p) for p in dateien))
    else:
        teile.extend(_bau_lauf_hinweise(runtime, len(dateien)))
        hat_bericht = False
        for p in dateien:
            text = p.read_text(encoding="utf-8", errors="replace")
            hat_bericht = hat_bericht or bool(text.strip())
            teile.append(f"### {p.name}\n\nFundort: {p}\n"
                         "Zuordnung zum geprüften Kopf nicht geprüft\n\n" + text)
        if not hat_bericht:
            hat_tests = any(a.art[0] != "D" and
                            PurePosixPath(a.nachher).parts[0] == "tests" and
                            any(PurePosixPath(a.nachher).match(muster)
                                for muster in TEST_DATEI_MUSTER)
                            for a in inventar)
            if hat_tests:
                teile.append("PRUEFBLOCKADE: Bau-Bericht fehlt; Pflichtfeld nicht pruefbar.")
            else:
                teile.append("Bau-Bericht fehlt; der Diff enthält keinen neuen oder "
                             "geänderten Test; die Testfrage entfällt deshalb.")
            teile.append("Gesucht: übergebener Bau-Bericht und " +
                         ", ".join(str(ort / "build_*_out.txt") for ort in suchorte))
    return "\n\n".join(teile)


def auftrag_text(prompt_file: str, wurzel: str, beispiele_text: str = "",
                  rueckverfolgung_text: str = "", bau_bericht: str = "", *,
                  diff_gross_zeichen: int = E3_DIFF_GROSS_ZEICHEN) -> str:
    verweise, diff, inventar = diff_aufteilen(wurzel)
    if len(diff) > diff_gross_zeichen:
        _stderr("[PRUEFEN] Hinweis: Bau-Diff ist gross (%d Zeichen, Schwelle %d, "
                "Quelle: im Bau gesetzt, E3_DIFF_GROSS_ZEICHEN); er geht "
                "ungekuerzt an die Pruefer.\n" % (len(diff), diff_gross_zeichen))
    basis = _git(wurzel, "merge-base", "origin/main", "HEAD").strip()
    kopf = _git(wurzel, "rev-parse", "HEAD").strip()
    if not basis or not kopf:
        raise RuntimeError("Audit-Bereich nicht lesbar: leere Basis oder Kopf")
    commits = _git(wurzel, "log", "--format=%h %s", "origin/main..HEAD")
    auftrag = Path(prompt_file).read_text(encoding="utf-8")
    auftrag += ("\n\n## Audit-Bereich (#3236)\n\n"
                f"Basis: {basis}\nKopf: {kopf}\nWerkstueck: {wurzel}\n"
                "Bericht-Fundort: build-Anzeige, ggf. Auszug, im folgenden Block; "
                "bei Kappung steht der Volltext-Fundort dort hinter 'Volltext:'. "
                "Weitere Bau-Ausgaben mit Fundort.\n\n"
                "## Commits im geprueften Bereich\n\n" +
                (commits if commits.strip() else "Keine Commits im Bereich.\n"))
    auftrag += "\n" + verweise
    auftrag += "\n\n## Bau-Diff des Werkstuecks (git diff origin/main...HEAD)\n\n" + diff
    auftrag += "\n\n## Bau-Bericht (build-Anzeige, ggf. Auszug; #3236)\n\n"
    auftrag += _bericht_block(wurzel, bau_bericht, inventar)
    for block in (beispiele_text, rueckverfolgung_text):
        if block:
            auftrag += "\n\n" + block + "\n"
    return auftrag


def auftrag_mit_diff(prompt_file: str, wurzel: str, beispiele_text: str = "",
                     rueckverfolgung_text: str = "", bau_bericht: str = "", *,
                     diff_gross_zeichen: int = E3_DIFF_GROSS_ZEICHEN) -> str:
    text = auftrag_text(prompt_file, wurzel, beispiele_text, rueckverfolgung_text,
                        bau_bericht, diff_gross_zeichen=diff_gross_zeichen)
    fd, pfad = tempfile.mkstemp(prefix="pruef_auftrag_", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    except BaseException:
        os.unlink(pfad)  # eigene, nie versionierte Temp-Datei
        raise
    return pfad


_BERICHT_KOPF = re.compile(
    r"^## (?:Bau-Runde \d+ \(Exit -?\d+; Stand [^\n]+\)|"
    r"Bau-Nachlauf \(Exit -?\d+\) · Runde \d+ · Stand [^\n]+)\n\n", re.MULTILINE)


def bau_bericht_anhaengen(alt: str, neu: str, exit_code: int, stand: str) -> str:
    """Chronik ohne Verdraengen und ohne wortgleiche Ausgabe doppelt zu fuehren."""
    if not neu.strip():
        return alt if alt.strip() else neu
    koepfe = list(_BERICHT_KOPF.finditer(alt))
    inhalte = []
    for i, kopf in enumerate(koepfe):
        ende = koepfe[i + 1].start() - 2 if i + 1 < len(koepfe) else len(alt)
        inhalte.append(alt[kopf.end():ende])
    # Alt-Berichte ohne Rundenkopf (auch aus dem Neustart-Erbe) bleiben erhalten.
    vorlauf = alt[:koepfe[0].start()] if koepfe else alt
    if vorlauf.startswith("[BERICHT]"):
        vorlauf = vorlauf.partition("\n")[2]
    if neu in inhalte or neu == vorlauf:
        return alt
    runde = len(koepfe) + 1 + int(bool(vorlauf.strip()))
    if exit_code == 0:
        kopf = f"## Bau-Runde {runde} (Exit {exit_code}; Stand {stand})\n\n"
    else:
        kopf = f"## Bau-Nachlauf (Exit {exit_code}) · Runde {runde} · Stand {stand}\n\n"
    return (alt + "\n\n" if alt.strip() else "") + kopf + neu


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-file", required=True)
    parser.add_argument("--wurzel", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        text = auftrag_text(args.prompt_file, args.wurzel)
        Path(args.out).write_text(text, encoding="utf-8", newline="")
    except (OSError, UnicodeError, RuntimeError, subprocess.SubprocessError) as exc:
        _stderr(f"FEHLER: Pruef-Unterlagen nicht erstellt: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
