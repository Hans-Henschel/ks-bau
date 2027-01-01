"""Vollstaendige Pruef-Unterlagen fuer Graph und Hand-Audit (SYS-FIXDIENST-01)."""
from __future__ import annotations

import argparse
import codecs
import contextlib
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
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

# Quelle: #5815 / A3: Code-Endungen zur Erkennung neuer/geaenderter Tests.
TEST_CODE_ENDUNGEN = frozenset({
    ".py", ".pyi", ".pyw", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".cxx", ".hxx", ".cs", ".fs",
    ".go", ".rs", ".java", ".kt", ".kts", ".swift", ".scala", ".rb", ".php",
    ".r", ".lua", ".pl", ".pm", ".sh", ".bash", ".zsh", ".ps1", ".psm1",
    ".bat", ".cmd", ".sql", ".vue", ".svelte", ".ipynb",
})
# Quelle: #5815 Nachbesserung, Fund 3: auch fremde Test-Layouts erkennen.
# Konsequenz: nur Code-Endungen; Fixtures/Rohdaten sind keine Testdateien.
TEST_ORDNER = frozenset({"test", "tests", "__tests__", "spec"})
TEST_DATEI_MUSTER = ("test_*", "*_test.*", "*.test.*", "*.spec.*", "*Test.*", "*Tests.*")
# Auch bei einer Unterordner-Wurzel alle Dateien; keine Inhalts-Konvertierung.
GIT_DIFF_CONFIG = ("-c", "diff.relative=false")
GIT_DIFF_OPTIONEN = ("--no-ext-diff", "--no-textconv", "--no-color",
                     "--submodule=short", "--find-renames")
# Vorhandener E3-Wert: Hinweis ab 200000 Zeichen, niemals Kappung.
E3_DIFF_GROSS_ZEICHEN = 200_000
# Ausgabe-Vertrag aus build.py: _zeige_bericht() und _cmd_build_inner().
# Nur Rahmen am Zeilenanfang zaehlen, nicht eingerueckter Modell-Inhalt.
BAU_BERICHT_UEBERSCHRIFT = "## Bau-Bericht (build-Anzeige, ggf. Auszug; #3236)"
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
        if zeile == "# ---------------------------------------------------------" or not zeile.startswith("#"):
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
        # Der benannte Diff-Fehler bleibt unabhaengig von Schutz-/Inventaroptionen.
        befehl = f"diff {args[-1]}" if "diff" in args else ' '.join(args)
        raise RuntimeError(
            f"git {befehl} in {wurzel} fehlgeschlagen "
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


def _aenderungen(wurzel, bereich) -> list[Aenderung]:
    """Ein --numstat-Lauf mit --raw, beide NUL-separiert (auch Rename/Binaer)."""
    teile = _git(wurzel, *GIT_DIFF_CONFIG, "--no-optional-locks", "diff", *GIT_DIFF_OPTIONEN,
                 "--raw", "--numstat", "-z", bereich,
                 errors="surrogateescape").split("\0")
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
        any(teil.lower() in TEST_ORDNER for teil in p.parts[:-1])
        or any(p.match(muster) for muster in TEST_DATEI_MUSTER))


def _stand_zeit(wurzel, stand) -> tuple[str, int] | None:
    """(Commit, Autor-Datum) eines Stands; None heisst unklar."""
    if re.fullmatch(r"[0-9a-fA-F]{4,64}", stand):
        with contextlib.suppress(RuntimeError, ValueError):
            commit, zeit = _git(wurzel, "show", "-s", "--format=%H %at", stand + "^{commit}").split()
            return commit, int(zeit)
    return None


def _gelandete_auslagern(wurzel, runtime, bericht, koepfe, hinweise) -> str:
    """Gelandete Runden in eine Datei legen, im Text nur auflisten; Zweifel bleibt."""
    zweig = _git(wurzel, "branch", "--show-current").strip()
    basis = _git(wurzel, "merge-base", "origin/main", "HEAD").strip()
    log = _git(wurzel, "log", "--first-parent", "--merges", "--format=%P%x00%s",
               basis, errors="replace").split("\n") if zweig else []
    eltern = next((e.split() for e, _, betreff in (z.partition("\0") for z in log)
                   if len(e.split()) == 2 and betreff.startswith("Merge pull request #")
                   and betreff.endswith("/" + zweig)), [])
    # Ohne Merge-Commits: ein Aktualisierungs-Merge traegt ein spaeteres Datum.
    daten = eltern and _git(wurzel, "log", "--no-merges", "--format=%at",
                            f"{eltern[0]}..{eltern[1]}").split()
    if not daten:
        return bericht
    grenze = max(map(int, daten))
    # Cherry-pick und Rebase behalten das Datum nicht gelandeter Arbeit.
    offen = set(map(int, _git(wurzel, "log", "--format=%at", f"{basis}..HEAD").split()))
    namen = [k["stand"] or k["nachlauf_stand"] for k in koepfe]
    zeiten = {n: _stand_zeit(wurzel, n) for n in set(namen)}
    enden = [k.start() for k in koepfe[1:]] + [len(bericht)]
    nummern = [int(k["runde"] or k["nachlauf_runde"]) for k in koepfe]
    texte = [bericht[k.start():ende] for k, ende in zip(koepfe, enden)]
    gelandet = set()
    for i, eigen in enumerate(zeiten[n] for n in namen):
        if eigen and eigen[1] >= grenze:
            break  # Die Chronik waechst nur hinten an: ab hier alles offen.
        if eigen:
            # Ergebnis der Runde ist der naechste ANDERE Stand der Chronik.
            ziel = next((zeiten[n] for n in namen[i + 1:]
                         if not zeiten[n] or zeiten[n][0] != eigen[0]), None)
            if ziel and ziel[1] <= grenze and ziel[1] not in offen:
                gelandet.add(i)
    for i, k in enumerate(koepfe):
        verweis = re.fullmatch(r"Ausgabe wortgleich mit Runde (\d+)", bericht[k.end():enden[i]].strip())
        if verweis and i not in gelandet:
            gelandet -= {j for j, n in enumerate(nummern) if n == int(verweis[1])}
    if not gelandet:
        return bericht
    roh = "".join(texte[i] for i in sorted(gelandet)).encode("utf-8", errors="backslashreplace")
    ziel = runtime / "bau_berichte" / f"gelandet_{hashlib.sha256(roh).hexdigest()[:12]}.md"
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(roh)
    except OSError as exc:
        hinweise.append(f"Gelandete Runden nicht ausgelagert, alle bleiben im Volltext: {exc}")
        return bericht
    liste = ["### Gelandete Bau-Runden (nur als Liste)\n", f"Gelandeter Kopf: {eltern[1]}", f"Wortlaut: {ziel}"]
    for i in sorted(gelandet):
        exit_code = koepfe[i]["exit"] or koepfe[i]["nachlauf_exit"]
        liste += [f"- Runde {nummern[i]} (Exit {exit_code}; Stand {namen[i]})",
                  *(f"  Volltext: {p}" for p in VOLLTEXT_PFAD_MUSTER.findall(texte[i]))]
    rest = "".join(text for i, text in enumerate(texte) if i not in gelandet)
    return bericht[:koepfe[0].start()] + "\n".join(liste) + "\n\n" + rest


def bau_bericht_pruefen(wurzel, bau_bericht, inventar=None, *,
                        graph_einlass=False) -> tuple[str, str | None]:
    """Bericht-Block und strukturierter Blockade-Grund fuer Graph und Hand-Audit.

    Ohne Inventar wird derselbe Audit-Diff gelesen. Der Grund entsteht aus
    Berichtsuche und Test-Inventar, niemals aus dem fertigen Auftragstext.
    Am Graph-Einlass bindet auch eine leere Chronik die Suche ausschliesslich
    an ihren Inhalt und ihre Volltext-Pfade. Hand-Audit-Text bleibt unveraendert.
    """
    if inventar is None:
        inventar = _aenderungen(wurzel, "origin/main...HEAD")
    blockade = None
    git_wurzel = _git(wurzel, "rev-parse", "--show-toplevel").strip()
    runtime = runtime_pfad(git_wurzel).resolve()
    erlaubte_ordner = {runtime, runtime_pfad(Path(__file__).resolve().parent.parent).resolve()}
    if graph_einlass:
        dateien, hinweise = {}, []
    else:
        dateien, hinweise = _bau_ausgaben(runtime, git_wurzel, erlaubte_ordner)
    teile = []
    koepfe = list(_BERICHT_KOPF.finditer(bau_bericht))
    # Nur die Ausgabe wird kuerzer; alle Urteile unten lesen die volle Chronik.
    anzeige = bau_bericht
    if koepfe and not graph_einlass:
        anzeige = _gelandete_auslagern(git_wurzel, runtime, bau_bericht, koepfe, hinweise)
    offene_volltexte = set(VOLLTEXT_PFAD_MUSTER.findall(anzeige))
    if anzeige.strip():
        teile.append(anzeige)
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
    volltexte, ausgelagert = set(), set()
    volltext_hat_bericht = False
    for match in VOLLTEXT_PFAD_MUSTER.finditer(bau_bericht):
        p = match.group(1)
        try:
            p = _erlaubte_ausgabe(p, git_wurzel, erlaubte_ordner)
        except (OSError, ValueError) as exc:
            teile.append(f"Volltext-Pfad nicht zugelassen: {p}: {exc}")
            continue
        nur_liste = match.group(1) not in offene_volltexte
        try:
            if p in volltexte or (nur_liste and p in ausgelagert):
                continue
            (ausgelagert if nur_liste else volltexte).add(p)
            text = _lese_bau_ausgabe(p)
        except (OSError, ValueError) as exc:
            teile.append(f"Bau-Volltext nicht lesbar: {p}: {exc}")
            continue
        volltext_hat_bericht = volltext_hat_bericht or ist_bau_bericht(
            text, lauf_rolle=dateien.get(p, "bauer"))
        if not nur_liste:
            teile.append(f"### {p.name}\n\nFundort: {p}\n\n" + text)
    volltexte |= ausgelagert  # auch nicht als lose Bau-Ausgabe erneut einbetten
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
            hat_tests = any(a.art[0] != "D"
                            and not (a.art == "R100" and _ist_testdatei(a.vorher))
                            and (a.art[0] in ("A", "R", "T") or (a.plus, a.minus) != ("0", "0"))
                            and _ist_testdatei(a.nachher) for a in inventar)
            if hat_tests:
                blockade = "PRUEFBLOCKADE: Bau-Bericht fehlt; Pflichtfeld nicht pruefbar."
                teile.append(blockade)
            else:
                teile.append("Bau-Bericht fehlt; der Diff enthält keinen neuen oder "
                             "geänderten Test; die Testfrage entfällt deshalb.")
            if graph_einlass:
                teile.append("Gesucht: Bau-Chronik (übergebener Bau-Bericht) und "
                             "ihre Volltext-Pfade: " +
                             (", ".join(match.group(1) for match in
                                        VOLLTEXT_PFAD_MUSTER.finditer(bau_bericht))
                              or "keine angegeben") +
                             "; andere Dateien in _runtime zählen nicht.")
            else:
                teile.append("Gesucht: übergebener Bau-Bericht, " +
                             str(runtime / "build_*_out.txt") + " und ausgabe-Pfade aus " +
                             str(runtime / "bau_berichte" / "*.jsonl"))
            if blockade is not None:
                blockade += "\n" + teile[-1]
    return "\n\n".join(teile), blockade


def _bericht_block(wurzel, bau_bericht, inventar) -> str:
    """Hand-Audit-Text unveraendert aus der gemeinsamen Bericht-Entscheidung."""
    block, _grund = bau_bericht_pruefen(wurzel, bau_bericht, inventar)
    return block


def auftrag_text(prompt_file: str, wurzel: str, beispiele_text: str = "",
                  rueckverfolgung_text: str = "", bau_bericht: str = "", *,
                  diff_gross_zeichen: int = E3_DIFF_GROSS_ZEICHEN) -> str:
    wurzel = str(Path(wurzel).resolve())
    inventar = _aenderungen(wurzel, "origin/main...HEAD")
    diff_befehl = [*GIT_DIFF_CONFIG, "diff", *GIT_DIFF_OPTIONEN, "origin/main...HEAD"]
    diff_ersetzungen = []
    diff = _git(wurzel, *diff_befehl, errors="replace", ersetzungen=diff_ersetzungen)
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
    # Byte-Identitaet bleibt im Inventar erhalten (auch beim Rename).
    # Jeden betroffenen Namen einmal zaehlen, nicht raw/numstat doppelt.
    fremde_namen = {name for a in inventar for name in (a.vorher, a.nachher)
                    if any("\udc80" <= zeichen <= "\udcff" for zeichen in name)}
    if fremde_namen:
        auftrag += (f"\nUTF-8-Dekodierung Inventar: {len(fremde_namen)} Namen "
                    "mit ersetzten Zeichen.\n")
    if diff_ersetzungen[0]:
        befehl = shlex.join(["git", "-C", wurzel, *diff_befehl])
        auftrag += (f"\nUTF-8-Dekodierung Diff: {diff_ersetzungen[0]} ersetzte Stellen."
                    f"\n  Ansehen: {befehl}\n")
    auftrag += "\n\n## Bau-Diff des Werkstuecks (git diff origin/main...HEAD)\n\n" + diff
    auftrag += "\n\n" + BAU_BERICHT_UEBERSCHRIFT + "\n\n"
    auftrag += _bericht_block(wurzel, bau_bericht, inventar)
    for block in (beispiele_text, rueckverfolgung_text):
        if block:
            auftrag += "\n\n" + block + "\n"
    # Ausgabegrenze fuer Graph-Datei, Hand-Audit und Konsole: Surrogate aus
    # fremden Dateinamen/Berichten sichtbar escapen, gueltiges UTF-8 erhalten.
    return auftrag.encode("utf-8", errors="backslashreplace").decode("utf-8")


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
    r"^## (?:Bau-Runde (?P<runde>\d+) \(Exit (?P<exit>-?\d+); Stand (?P<stand>[^\n]+)\)|"
    r"Bau-Nachlauf \(Exit (?P<nachlauf_exit>-?\d+)\) · Runde "
    r"(?P<nachlauf_runde>\d+) · Stand (?P<nachlauf_stand>[^\n]+))\n\n", re.MULTILINE)


def bau_bericht_anhaengen(alt: str, neu: str, exit_code: int, stand: str) -> str:
    """Chronik ohne Verdraengen und ohne wortgleiche Ausgabe doppelt zu fuehren."""
    if not alt.strip() and not neu.strip():
        return neu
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
