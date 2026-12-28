"""Vollstaendige Pruef-Unterlagen fuer Graph und Hand-Audit (SYS-FIXDIENST-01)."""
from __future__ import annotations

import argparse
import codecs
from contextvars import ContextVar
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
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
# Quelle: #5815 Nachbesserung, Fund 3: auch fremde Test-Layouts erkennen.
# Konsequenz: nur Code-Endungen; Fixtures/Rohdaten sind keine Testdateien.
TEST_ORDNER = frozenset({"test", "tests", "__tests__", "spec"})
TEST_DATEI_MUSTER = ("test_*", "*_test.*", "*.test.*", "*.spec.*")
TEST_CODE_ENDUNGEN = CODE_ENDUNGEN - frozenset({
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties",
})
# Git-Einstellungen duerfen Inventar und Patch weder umformen noch umordnen.
GIT_DIFF_CONFIG = ("-c", "diff.renames=true",
                   "-c", "diff.relative=false", "-c", "core.quotePath=true")
GIT_DIFF_OPTIONEN = ("--no-ext-diff", "--no-textconv", "--no-color",
                     "--submodule=short", "--find-renames", "-O/dev/null")
# Vorhandener E3-Wert: Hinweis ab 200000 Zeichen, niemals Kappung.
E3_DIFF_GROSS_ZEICHEN = 200_000
# Ausgabe-Vertrag aus build.py: _zeige_bericht() und _cmd_build_inner().
# Nur Rahmen am Zeilenanfang zaehlen, nicht eingerueckter Modell-Inhalt.
ZUSTANDSBERICHT_MARKEN = ("--- Modell-Bericht (", "BAUER-MELDUNG (")
ZUSTANDSBERICHT_MUSTER = re.compile(
    r"^(?:" + "|".join(re.escape(m) for m in ZUSTANDSBERICHT_MARKEN) + r")",
    re.MULTILINE)
VOLLTEXT_PFAD_MUSTER = re.compile(
    r"^  …\[Anzeige gekappt bei \d+ von \d+ Zeichen — Volltext: ([^\r\n]+)\]$",
    re.MULTILINE)


def ist_bau_bericht(text: str, *, zustand=False, lauf_rolle="bauer") -> bool:
    """Ein Bericht-Vertrag fuer Anzeige und Datei; Altbestand ist Bauer."""
    if lauf_rolle != "bauer":
        return False
    if zustand:
        for zeile in text.split("\n"):
            if not ZUSTANDSBERICHT_MUSTER.match(zeile):
                continue
            rahmen, klammer, _inhalt = zeile.partition(")")
            if not klammer:
                continue
            if "Rohausgabe ohne verwertbaren Umschlag" in rahmen:
                continue
            rolle = re.search(r"; lauf_rolle=([^;)]+)", rahmen)
            if rolle is None or rolle.group(1) == "bauer":
                return True
        return False
    kopf = []
    for zeile in text.split("\n"):
        if not zeile.startswith("#"):
            break
        kopf.append(zeile)
    rollen = [z.removeprefix("# Lauf-Rolle: ") for z in kopf
              if z.startswith("# Lauf-Rolle: ")]
    return (all(rolle == "bauer" for rolle in rollen)
            and any(re.match(r"# Grund: (?:Bericht-Volltext|Bauer-Meldung ohne Dateien)(?:[ (]|$)", z)
                    for z in kopf))


def _erlaubte_ausgabe(pfad, wurzel, erlaubte_ordner) -> Path:
    """Vor JEDEM Zugriff UNC ablehnen; erst aufloesen, dann Ziel erlauben."""
    if PureWindowsPath(pfad).drive.startswith("\\\\"):
        raise ValueError("Netzwerkpfad nicht zugelassen")
    p = Path(pfad)
    if not p.is_absolute():
        p = Path(wurzel) / p
    p = p.resolve()
    if p.parent not in erlaubte_ordner or not p.match("build_*_out.txt"):
        raise ValueError("Ausgabepfad nicht zugelassen")
    return p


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
    if (p.parts[:2] in (("docs", "befunde"), ("docs", "vorhaben"))
            and endung in DOCS_ROHDATEN_ENDUNGEN):
        return "/".join(p.parts[:2]) + "/: Rohdaten-Endung " + endung
    if endung in ALLGEMEINE_ROHDATEN_ENDUNGEN:
        return "Rohdaten-Endung " + endung + " ausserhalb geschuetzter Ordner"
    return ""


# Einmal registrierter Handler, aber aufruflokale Zaehler auch in Threads.
_DEKODIER_ZAHL: ContextVar[int] = ContextVar("pruef_unterlagen_dekodier_zahl")
_DEKODIER_HANDLER = __name__ + ".utf8_ersetzungen"


def _dekodier_fehler(exc: UnicodeDecodeError) -> tuple[str, int]:
    ersatz = codecs.replace_errors(exc)
    _DEKODIER_ZAHL.set(_DEKODIER_ZAHL.get() + 1)
    return ersatz


codecs.register_error(_DEKODIER_HANDLER, _dekodier_fehler)


def _dekodiere(roh: bytes) -> tuple[str, int]:
    """In einem Durchgang wie errors='replace' dekodieren und Fehler zaehlen."""
    token = _DEKODIER_ZAHL.set(0)
    try:
        text = roh.decode("utf-8", errors=_DEKODIER_HANDLER)
        return text, _DEKODIER_ZAHL.get()
    finally:
        _DEKODIER_ZAHL.reset(token)


def _lese_bau_ausgabe(pfad: Path) -> str:
    text, zahl = _dekodiere(pfad.read_bytes())
    # Wie read_text bisher: Universal Newlines, sonst unveraenderter Inhalt.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if zahl:
        text += f"\nUTF-8-Dekodierung Bau-Ausgabe {pfad}: {zahl} ersetzte Stellen.\n"
    return text


def _git(wurzel, *args, errors="strict", ersetzungen=None) -> str:
    result = subprocess.run(
        ["git", "-C", str(wurzel), *args], capture_output=True,
        stdin=subprocess.DEVNULL, **start_hilfe.verborgen_kwargs())
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} in {wurzel} fehlgeschlagen "
            f"(returncode={result.returncode}): "
            + result.stderr.decode("utf-8", errors="replace").strip())
    try:
        if errors == "replace":
            text, zahl = _dekodiere(result.stdout)
            if ersetzungen is not None:
                ersetzungen.append(zahl)
            return text
        return result.stdout.decode("utf-8", errors=errors)
    except UnicodeDecodeError as exc:
        raise RuntimeError(
            f"git {' '.join(args)} in {wurzel}: UTF-8-Dekodierung fehlgeschlagen: {exc}") from exc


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
    teile = _git(wurzel, *GIT_DIFF_CONFIG, "diff", *GIT_DIFF_OPTIONEN,
                 "--raw", "--numstat", "-z", bereich).split("\0")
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
    wurzel = Path(wurzel).resolve()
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
    diff = _git(wurzel, *GIT_DIFF_CONFIG, "diff", *GIT_DIFF_OPTIONEN,
                "--src-prefix=a/", "--dst-prefix=b/", bereich, errors="surrogateescape")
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
        abschnitt, ersetzte_stellen = _dekodiere(
            "\n".join(diff_zeilen[start:ende]).encode("utf-8", errors="surrogateescape"))
        if ersetzte_stellen:
            befehl = shlex.join(["git", "-C", str(wurzel), "diff", bereich, "--",
                                 ":(top,literal)" + a.vorher,
                                 *([":(top,literal)" + a.nachher] if a.vorher != a.nachher else [])])
            zeilen.append(f"\nUTF-8-Dekodierung Diff {a.nachher}: "
                          f"{ersetzte_stellen} ersetzte Stellen.\n  Ansehen: {befehl}")
        if not a.grund:
            behalten.append(abschnitt)
            if ende < len(diff_zeilen):
                behalten.append("\n")
    if i != len(anfaenge):
        raise RuntimeError("git diff: Patch/Inventar liefern verschiedene Dateizahlen")
    return "\n".join(zeilen), "".join(behalten), inventar


def _bau_ausgaben(runtime, wurzel, erlaubte_ordner) -> tuple[dict[Path, str], list[str]]:
    """Nur Werkstueck-Dateien und explizite Quittungs-Pfade; keine Steuerbaum-Suche.

    Altbestand ohne das optionale Feld ausgabe wird ausschliesslich gegen
    die uebrigen lokalen Dateien gezaehlt. Neue Quittungen werden einzeln geprueft.
    """
    lokale_ausgaben = set()
    hinweise = []
    for p in runtime.glob("build_*_out.txt"):
        try:
            lokale_ausgaben.add(_erlaubte_ausgabe(p, wurzel, erlaubte_ordner))
        except (OSError, ValueError) as exc:
            hinweise.append(f"Bau-Ausgabe nicht zugelassen: {p}: {exc}")
    dateien = dict.fromkeys(lokale_ausgaben, "bauer")
    zugeordnet = set()
    laeufe = erfolgreich = 0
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
                    rolle = eintrag.get("lauf_rolle", "bauer")
                    if "ausgabe" not in eintrag:
                        if rolle != "bauer":
                            continue
                        laeufe += 1
                        erfolgreich += int(eintrag["erfolg"])
                        continue
                    ausgabe = eintrag["ausgabe"]
                    if ausgabe is None:
                        if rolle != "bauer":
                            continue
                        hinweise.append(f"Bau-Bericht fehlt: {p}:{nummer}: ausgabe=null")
                    elif not isinstance(ausgabe, str) or not Path(ausgabe).is_absolute():
                        hinweise.append(f"Unlesbare Bau-Bericht-Zeile {p}:{nummer}: "
                                        "ausgabe muss ein absoluter Pfad oder null sein")
                    else:
                        try:
                            ziel = _erlaubte_ausgabe(ausgabe, wurzel, erlaubte_ordner)
                        except (OSError, ValueError) as exc:
                            hinweise.append(f"Bau-Ausgabe nicht zugelassen: {p}:{nummer}: "
                                            f"{ausgabe}: {exc}")
                            continue
                        zugeordnet.add(ziel)
                        if ziel.is_file():
                            dateien[ziel] = rolle
                        else:
                            hinweise.append(f"Bau-Bericht fehlt: {p}:{nummer}: "
                                            f"Ausgabedatei fehlt: {ziel}")
        except OSError as exc:
            hinweise.append(f"Bau-Bericht-Datei nicht lesbar: {p}: {exc}")
    ausgaben = len(lokale_ausgaben - zugeordnet)
    if laeufe > ausgaben:
        hinweise.append(f"{laeufe} Bau-Läufe, davon {erfolgreich} erfolgreich; "
                        f"{ausgaben} Bau-Ausgaben; Berichte fehlen. "
                        "Zuordnung einzelner Läufe zu Dateien nicht geprüft.")
    return dict(sorted(dateien.items(), key=lambda item: (item[0].name, str(item[0])))), hinweise


def _ist_testdatei(pfad: str) -> bool:
    p = PurePosixPath(pfad)
    return p.suffix.lower() in TEST_CODE_ENDUNGEN and (
        any(teil in TEST_ORDNER for teil in p.parts[:-1])
        or any(p.match(muster) for muster in TEST_DATEI_MUSTER))


def _bericht_block(wurzel, bau_bericht, inventar) -> str:
    git_wurzel = _git(wurzel, "rev-parse", "--show-toplevel").strip()
    runtime = runtime_pfad(git_wurzel).resolve()
    erlaubte_ordner = {runtime, runtime_pfad(Path(__file__).resolve().parent.parent).resolve()}
    dateien, hinweise = _bau_ausgaben(runtime, git_wurzel, erlaubte_ordner)
    teile = []
    if bau_bericht.strip():
        teile.append(bau_bericht)
    koepfe = list(_BERICHT_KOPF.finditer(bau_bericht))
    runden_mit_bericht = {}
    if koepfe and bau_bericht[:koepfe[0].start()].strip():
        runden_mit_bericht[1] = ist_bau_bericht(bau_bericht[:koepfe[0].start()], zustand=True)
    for i, kopf in enumerate(koepfe):
        ende = koepfe[i + 1].start() if i + 1 < len(koepfe) else len(bau_bericht)
        inhalt = bau_bericht[kopf.end():ende]
        verweis = re.fullmatch(r"Ausgabe wortgleich mit Runde (\d+)", inhalt.strip())
        hat_rundenbericht = (runden_mit_bericht.get(int(verweis.group(1)), False)
                            if verweis else ist_bau_bericht(inhalt, zustand=True))
        nummer = int(kopf.group("runde") or kopf.group("nachlauf_runde"))
        runden_mit_bericht[nummer] = hat_rundenbericht
        if not hat_rundenbericht:
            runde = kopf.group("runde") or kopf.group("nachlauf_runde")
            exit_code = kopf.group("exit") or kopf.group("nachlauf_exit")
            hinweise.append(f"Bau-Runde {runde} (Exit {exit_code}): "
                            "kein Modell-Bericht enthalten")
    if hinweise:
        teile.append("### Hinweise zu Bau-Berichten\n\n" + "\n".join(hinweise))
    hat_bericht = ist_bau_bericht(bau_bericht, zustand=True)
    volltexte = set()
    volltext_hat_bericht = False
    for match in VOLLTEXT_PFAD_MUSTER.finditer(bau_bericht):
        p = match.group(1)
        try:
            p = _erlaubte_ausgabe(p, git_wurzel, erlaubte_ordner)
        except (OSError, ValueError) as exc:
            teile.append(f"Volltext-Pfad nicht zugelassen: {p}: {exc}")
            continue
        try:
            if p in volltexte:
                continue
            volltexte.add(p)
            text = _lese_bau_ausgabe(p)
        except (OSError, ValueError) as exc:
            teile.append(f"Bau-Volltext nicht lesbar: {p}: {exc}")
            continue
        volltext_hat_bericht = volltext_hat_bericht or ist_bau_bericht(
            text, lauf_rolle=dateien.get(p, "bauer"))
        teile.append(f"### {p.name}\n\nFundort: {p}\n\n" + text)
    if hat_bericht:
        uebrige = [p for p in dateien if p not in volltexte]
        if uebrige:
            teile.append("Bau-Ausgaben (nur Pfade; Bericht oben):\n" +
                         "\n".join(str(p) for p in uebrige))
    else:
        hat_bericht = volltext_hat_bericht
        for p in dateien:
            if p in volltexte:
                continue
            try:
                text = _lese_bau_ausgabe(p)
            except OSError as exc:
                teile.append(f"Bau-Ausgabe nicht lesbar: {p}: {exc}")
                continue
            # Nur der von build.py gesicherte Bericht-Kopf ist ein Bericht,
            # nicht beliebiger Inhalt oder eine gescheiterte Adapter-Ausgabe.
            hat_bericht = hat_bericht or ist_bau_bericht(text, lauf_rolle=dateien[p])
            teile.append(f"### {p.name}\n\nFundort: {p}\n"
                         "Zuordnung zum geprüften Kopf nicht geprüft\n\n" + text)
        if not hat_bericht:
            hat_tests = any(a.art[0] != "D" and a.art != "R100"
                            and (a.art[0] == "A" or (a.plus, a.minus) != ("0", "0"))
                            and _ist_testdatei(a.nachher) for a in inventar)
            if hat_tests:
                teile.append("PRUEFBLOCKADE: Bau-Bericht fehlt; Pflichtfeld nicht pruefbar.")
            else:
                teile.append("Bau-Bericht fehlt; der Diff enthält keinen neuen oder "
                             "geänderten Test; die Testfrage entfällt deshalb.")
            teile.append("Gesucht: übergebener Bau-Bericht, " +
                         str(runtime / "build_*_out.txt") + " und ausgabe-Pfade aus " +
                         str(runtime / "bau_berichte" / "*.jsonl"))
    return "\n\n".join(teile)


def auftrag_text(prompt_file: str, wurzel: str, beispiele_text: str = "",
                  rueckverfolgung_text: str = "", bau_bericht: str = "", *,
                  diff_gross_zeichen: int = E3_DIFF_GROSS_ZEICHEN) -> str:
    wurzel = str(Path(wurzel).resolve())
    verweise, diff, inventar = diff_aufteilen(wurzel)
    if len(diff) > diff_gross_zeichen:
        _stderr("[PRUEFEN] Hinweis: Bau-Diff ist gross (%d Zeichen, Schwelle %d, "
                "Quelle: im Bau gesetzt, E3_DIFF_GROSS_ZEICHEN); er geht "
                "ungekuerzt an die Pruefer.\n" % (len(diff), diff_gross_zeichen))
    basis = _git(wurzel, "merge-base", "origin/main", "HEAD").strip()
    kopf = _git(wurzel, "rev-parse", "HEAD").strip()
    if not basis or not kopf:
        raise RuntimeError("Audit-Bereich nicht lesbar: leere Basis oder Kopf")
    titel_ersetzungen = []
    commits = _git(wurzel, "log", "--format=%h %s", "origin/main..HEAD", errors="replace",
                   ersetzungen=titel_ersetzungen)
    if titel_ersetzungen[0]:
        commits += (f"\nUTF-8-Dekodierung Commit-Titel: {titel_ersetzungen[0]} "
                    "ersetzte Stellen.\n")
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
    r"^## (?:Bau-Runde (?P<runde>\d+) \(Exit (?P<exit>-?\d+); Stand [^\n]+\)|"
    r"Bau-Nachlauf \(Exit (?P<nachlauf_exit>-?\d+)\) · Runde "
    r"(?P<nachlauf_runde>\d+) · Stand [^\n]+)\n\n", re.MULTILINE)


def bau_bericht_anhaengen(alt: str, neu: str, exit_code: int, stand: str) -> str:
    """Chronik ohne Verdraengen und ohne wortgleiche Ausgabe doppelt zu fuehren."""
    koepfe = list(_BERICHT_KOPF.finditer(alt))
    inhalte = []
    for i, kopf in enumerate(koepfe):
        ende = koepfe[i + 1].start() - 2 if i + 1 < len(koepfe) else len(alt)
        nummer = int(kopf.group("runde") or kopf.group("nachlauf_runde"))
        inhalte.append((nummer, alt[kopf.end():ende]))
    # Alt-Berichte ohne Rundenkopf (auch aus dem Neustart-Erbe) bleiben erhalten.
    vorlauf = alt[:koepfe[0].start()].removesuffix("\n\n") if koepfe else alt
    if vorlauf.startswith("[BERICHT]"):
        vorlauf = vorlauf.partition("\n")[2]
    if vorlauf.strip():
        inhalte.insert(0, (1, vorlauf))
    if not neu.strip():
        neu = "keine Ausgabe"
    else:
        for nummer, inhalt in inhalte:
            if neu == inhalt:
                neu = f"Ausgabe wortgleich mit Runde {nummer}"
                break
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
        text = auftrag_text(args.prompt_file, str(Path(args.wurzel).resolve()))
        Path(args.out).write_text(text, encoding="utf-8", newline="")
    except (OSError, UnicodeError, RuntimeError, subprocess.SubprocessError) as exc:
        _stderr(f"FEHLER: Pruef-Unterlagen nicht erstellt: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
