"""Abgleich-Skript der Ort-Unabhaengigkeit (W-KSBAU-8, Etappen 8.3 bis 8.7, Ticket #3608).

Laien-Ebene: Zieht das System an einen anderen Ort, haengt ausserhalb des Ordners noch
vieles am alten (Git-Verweise, Aufgaben, Ueberwachung, Benutzer-Einstellungen,
Umgebungen). Dieses Skript rechnet aus der EINEN Ort-Einstellung alles Noetige aus,
bringt die Git-Schicht ins Soll und legt den Rest als fertige Dateien und eine
Handgriff-Liste ab. Was nur Hans darf (Aufgaben anlegen, Benutzer-Einstellungen,
Ueberwachung, Orca), fuehrt das Skript nie selbst aus.

Technik (Modi): `erzeugen` schreibt ausschliesslich nach `--ziel`; `pruefen` liest nur
(Exit 1 bei Abweichung); `anwenden` = `erzeugen` + Git-Schicht (`ks_ort_git`, am echten
Hauptordner nur mit `--ja-echt`), idempotent, mit Protokoll `<ziel>/protokoll.jsonl`.
Einzige Orts-Quelle: `wurzeln.systemorte()` (`--ort`, Vorgabe `KS_SYSTEM_ORT`); kein
zweiter Schalter. Teile nach Bauplan 8.3: (1) Git-Schicht, (2) Aufgaben-Dateien aus
`docs/worker/*.task.xml` (Platzhalter `{KS_SYSTEM_ORT}`) und `zeitplan.json`
(`<Hauptordner>`), (3) Ueberwachungs-Regelpfad, (4) Benutzer-Hooks, Benutzer-PATH,
Codex-Trockenlauf, (5) Runner-Sperrpfad, (6) Umgebungs-Rezepte und Handgriff-Liste;
dazu 8.4 Orca-Befehlsliste und 8.7 Fremd-Arbeitskopien. Schreibt nie in Taskplaner,
`C:\\ProgramData\\Prometheus` (Haupt-PC; andere Rechner: `C:\\prometheus`),
Orca-Daten, Home-Konfiguration, Benutzer-/Rechner-Umgebung oder
Runner-Ordner; Zugangsdaten-Dateien werden nie gelesen.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import glob
import json
import os
import re
import subprocess
import sys
from xml.sax.saxutils import escape as xml_escape

try:
    from scripts import wurzeln
    from scripts import orte
    from scripts import ks_ort_git as og
    from scripts import ks_aussen_bindungen as ab
except ImportError:  # Aufruf als `python scripts/ks_ort_abgleich.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from scripts import wurzeln
    from scripts import orte
    from scripts import ks_ort_git as og
    from scripts import ks_aussen_bindungen as ab
from scripts import worker_werte  # noqa: E402
from scripts import laufwerke  # noqa: E402  (eine Quelle der ueberwachten Laufwerke, #4205)
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

PLATZHALTER_ORT = "{KS_SYSTEM_ORT}"     # Aufgaben-Vorlagen (Ort, ohne `Bau_System`)
PLATZHALTER_HAUPT = "<Hauptordner>"      # zeitplan.json (Bestand, `worker_automationen.soll_wecker`)
PLATZHALTER_REPO = "@@KS_REPO@@"         # prometheus.yml.vorlage (Bestand, tools/monitoring/README.md)
VORLAGEN_REL = ("docs", "worker")
PROM_VORLAGE_REL = ("tools", "monitoring", "prometheus", "prometheus.yml.vorlage")
PROM_REGELN_REL = "tools/monitoring/prometheus/ks_gruppen.rules.yml"
GRUNDKOPIE = "_haupt"                    # Quelle: scripts/ticket_sitzung.py GRUNDKOPIE
PROJEKT_DATEI = "ks-projekt.json"        # Quelle: scripts/ticket_sitzung.py PROJEKT_DATEI
# Quelle: docs/worker/newsfeed.md:54 (`KS-Worker-<name>`) und Bauplan 8.3 (`KS-Herzschlag-Anmeldung`).
AUFGABEN_NAMEN = {
    "cockpit_uebersetzer": "KS_cockpit_uebersetzer",  # Ticket #5209
    "herzschlag_anmeldung": "KS-Herzschlag-Anmeldung",
    "modell_hinweise": "KS-Modell-Hinweise",
}
# Quelle: Messung 8.0 (i) (Ticket #3608): `uv` 3-6x schneller bei gleichen Paketen. Konsequenz: das Rezept nennt
# `uv` zuerst und `venv` + `pip` darunter als Rueckfall (Systemgrenze neuer Rechner ohne `uv`); die Wahl trifft
# der Benutzer beim Ausfuehren, das Skript fragt den Rechner nicht ab (Dateien bleiben ortsgleich, A11).
_CODEX_ZEIT = 60    # Wartezeit lokaler Aufruf ohne Netz, kein Produkt-Limit (⚠ BAUCH)
_PROTOKOLL = "protokoll.jsonl"
_HANDGRIFF_DATEI = "handgriffe.md"
# Wert · Quelle: BAUPLAN_SYS-KSBAU-01, W-KSBAU-6 Etappe 6.1 (K1-A).
# Folge: main dieses Repos wird installiert; Tests ersetzen die URL per Parameter/CLI.
KS_BAU_URL = "https://github.com/%s.git" % wurzeln.CODE_REPO


class AbgleichFehler(RuntimeError):
    """Laut benannter Abbruch."""


# --- Orts-Formen ----------------------------------------------------------------

def ort_win(pfad: str) -> str:
    """Windows-Schreibweise (Backslash) fuer Aufgaben/PowerShell; ohne Laufwerk unveraendert."""
    return pfad.replace("/", "\\") if re.match(r"^[A-Za-z]:", pfad) else pfad


def ort_slash(pfad: str) -> str:
    return pfad.replace("\\", "/")


def _text(pfad: str) -> str:
    with open(pfad, encoding="utf-8", newline=None) as f:   # Zeilenenden vereinheitlicht (LF)
        return f.read()


# --- Soll berechnen (nichts schreiben) ---------------------------------------------

def aufgaben_dateien(repo: str, ort: str, zeitplan_repo=None) -> dict:
    """{relpfad: text}: Vorlagen mit eingesetztem Ort. `KS_CURRENT_USER_PLACEHOLDER` und die
    Programm-Platzhalter bleiben (Konto und Interpreter setzt Hans beim Anlegen, Anleitung
    docs/tech/scripts/16_herzschlag.md)."""
    try:
        worker_werte.werkstatt_pruefen(repo)
    except worker_werte.WorkerFehler as exc:
        raise AbgleichFehler(str(exc)) from exc
    vorlagen = sorted(glob.glob(os.path.join(repo, *VORLAGEN_REL, "*.task.xml")))
    if not vorlagen:
        raise AbgleichFehler('Keine Aufgaben-Vorlagen *.task.xml in %s/docs/worker' % repo)
    erg = {}
    for p in vorlagen:
        t = _vorlage(p)
        if PLATZHALTER_ORT not in t:
            raise AbgleichFehler("Vorlage ohne Platzhalter %s: %s" % (PLATZHALTER_ORT, p))
        # XML-Ziel: der Ort wird als XML-Text maskiert (`&`, `<`, `>`), sonst ist die Datei nicht registrierbar
        erg["aufgaben/" + os.path.basename(p)] = t.replace(PLATZHALTER_ORT, xml_escape(ort_win(ort)))
    zp = os.path.join(repo if zeitplan_repo is None else zeitplan_repo, *VORLAGEN_REL, "zeitplan.json")
    if not os.path.isfile(zp):
        raise AbgleichFehler('Vorlage fehlt: %s' % zp)
    t = _vorlage(zp)
    if PLATZHALTER_HAUPT not in t:
        raise AbgleichFehler("zeitplan.json ohne Platzhalter %s" % PLATZHALTER_HAUPT)
    o = ort_slash(ort).rstrip("/")
    # Abgeleiteter Hauptordner wie in wurzeln: auch nach dem Umbenennen der Grundkopie.
    haupt = wurzeln.grundkopie_ort(o + "/" + wurzeln.HAUPTORDNER_NAME,
                                   "%s/%s/%s" % (o, wurzeln.PAPIER_ORDNERNAME, GRUNDKOPIE))
    erg["aufgaben/zeitplan.json"] = t.replace(PLATZHALTER_HAUPT, haupt)
    return erg


def _vorlage(pfad):
    try:
        return worker_werte.einsetzen(_text(pfad), pfad)
    except worker_werte.WorkerFehler as exc:
        raise AbgleichFehler(str(exc)) from exc


def aufgaben_name(dateiname: str) -> str:
    stamm = dateiname[:-len(".task.xml")]
    return AUFGABEN_NAMEN.get(stamm, "KS-Worker-" + stamm)


# Aufgaben ohne Vorlage in `docs/worker/` (z. B. KS_kurzlebig, KS_cockpit_takt, KS_wartezeit): ihr XML wird LESEND aus dem
# Taskplaner geholt (`schtasks /query /xml`), der alte Ort durch den neuen ersetzt, das Ergebnis als Datei abgelegt.
# Quelle: Audit Bau 4 Runde 1 (Nachbesserung 5). Konsequenz: nur Aufgaben, deren XML den alten Ort nennt, bekommen Datei + Handgriff.
REGISTRIERT_REL = "aufgaben_registriert"
SICHERUNG_REL = "sicherung"
AUFGABEN_PRAEFIXE = ("KS_", "KS-")      # oberste Ebene des Taskplaners, Namensanfang
_SCHTASKS_ZEIT = 60                     # Wartezeit lokaler Aufruf ohne Netz, kein Produkt-Limit (⚠ BAUCH)
_NUR_LAUFWERK = re.compile(r"^[A-Za-z]:[\\/]*$")


def aufgaben_namen_aus_csv(csv_text: str) -> list:
    """Namen der obersten Ebene mit KS-Anfang aus `schtasks /query /fo csv /nh` (Spalte 1, ohne fuehrenden Backslash)."""
    erg = []
    for zeile in csv.reader(csv_text.splitlines()):
        if not zeile:
            continue
        name = zeile[0].strip()
        if not name.startswith("\\") or "\\" in name[1:]:
            continue                      # Unterordner des Taskplaners oder Kopfzeile: nicht Teil dieser Liste
        name = name[1:]
        if name.startswith(AUFGABEN_PRAEFIXE) and name not in erg:
            erg.append(name)
    return erg


def _schtasks(args: list) -> str:
    try:
        p = subprocess.run(["schtasks"] + args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=_SCHTASKS_ZEIT, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise AbgleichFehler("schtasks nicht ausfuehrbar (nur lesende Abfrage): %s" % exc) from exc
    if p.returncode != 0:
        raise AbgleichFehler("schtasks %s endete mit Exit %d: %s" % (" ".join(args[:2]), p.returncode, p.stderr.strip()))
    return p.stdout


def registrierte_abfragen() -> dict:
    """{name: xml} aller KS-Aufgaben der obersten Ebene; NUR lesende Abfragen (`/query`)."""
    namen = aufgaben_namen_aus_csv(_schtasks(["/query", "/fo", "csv", "/nh"]))
    return {n: _schtasks(["/query", "/tn", n, "/xml"]) for n in namen}


def registrierte_aus_ordner(ordner: str) -> dict:
    """{name: xml} aus eingespeisten Dateien `<Name>.xml` (Test, oder `schtasks /query /tn <Name> /xml > <Name>.xml`)."""
    if not os.path.isdir(ordner):
        raise AbgleichFehler("--aufgaben-xml-ordner ist kein Ordner: %s" % ordner)
    erg = {}
    for f in sorted(os.listdir(ordner)):
        if f.lower().endswith(".xml"):
            pfad = os.path.join(ordner, f)
            try:
                with open(pfad, "rb") as fh:
                    roh = fh.read()
            except OSError as exc:
                raise AbgleichFehler("Aufgaben-XML nicht lesbar: %s (%s)" % (pfad, exc)) from exc
            erg[f[:-4]] = roh.decode("utf-16" if roh[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    return erg


def _ort_formen(alt_ort: str) -> list:
    """Schreibweisen eines alten Orts im Aufgaben-XML (Windows, Slash; jeweils auch XML-maskiert), laengste zuerst."""
    o = alt_ort.rstrip("\\/")
    formen = {ort_win(o), ort_slash(o)}
    formen |= {xml_escape(f) for f in formen}
    return sorted(formen, key=len, reverse=True)


def ort_ersetzen(xml_text: str, alt: list, ort: str) -> tuple:
    """(neuer Text, Zahl Ersetzungen): jeder alte Ort (nur Eintraege mit Pfad, nie ein blosses Laufwerk) wird durch den
    neuen ersetzt, in der Schreibweise der Fundstelle (Backslash oder Slash), ohne Gross-/Kleinschreibung."""
    n = 0
    neu_win, neu_slash = ort_win(ort).rstrip("\\/"), ort_slash(ort).rstrip("/")
    for a in alt:
        if not a or _NUR_LAUFWERK.match(a):
            continue
        for form in _ort_formen(a):
            def ers(m):
                nonlocal n
                n += 1
                wert = neu_slash if "/" in m.group(0) else neu_win
                return xml_escape(wert)    # im XML-Text immer maskiert (`&` im Ort)
            # Pfadgrenze: danach muss Trenner, Anfuehrungszeichen, `<`, `&quot;`/`&apos;` oder Zeilenende folgen (`alt_ort_backup` bleibt)
            xml_text = re.sub(re.escape(form) + r"(?=[/\\\"'<]|&quot;|&apos;|[ \t]*\r?$)", ers, xml_text,
                              flags=re.IGNORECASE | re.MULTILINE)
    return xml_text, n


def registrierte_dateien(xmls: dict, ort: str, alt: list, vorlagen_namen: set) -> tuple:
    """({relpfad: text}, [(relpfad, name)], hinweise, {name: status}) fuer ALLE registrierten KS-Aufgaben OHNE Vorlage.
    Soll = Ist-XML mit Ort-Ersetzung; nennt das XML den alten Ort nicht (mehr), ist die Ersetzung ein No-op und der Status
    `im Soll`, die Aufgabe bleibt aber in Menge und Handgriff-Liste (stabile Menge: `pruefen` vor und nach der Registrierung
    liefert dieselbe Tabelle, nur der Status wechselt `umzustellen` -> `im Soll`; Audit Bau 4 Runde 2)."""
    dateien, namen, hinweise, status = {}, [], [], {}
    for name in sorted(xmls):
        if name in vorlagen_namen:
            continue                      # hat eine Vorlage: kommt aus `docs/worker`
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", name):
            hinweise.append("Aufgabe %s: Name mit Sonderzeichen, nicht erzeugt (von Hand umstellen)" % name)
            continue
        text, n = ort_ersetzen(xmls[name], alt, ort)
        status[name] = "umzustellen" if n else "im Soll"
        # Die Datei wird als UTF-8 abgelegt wie die Vorlagen; die UTF-16-Angabe von `schtasks /query /xml` passt dazu nicht.
        text = re.sub(r'(<\?xml[^>]*encoding=")[^"]*(")', r"\1UTF-8\2", text.lstrip("\ufeff"), count=1)
        rel = "%s/%s.xml" % (REGISTRIERT_REL, name)
        dateien[rel] = text.replace("\r\n", "\n")
        namen.append((rel, name))
    return dateien, namen, hinweise, status


REGELN_ERZEUGT_REL = "ueberwachung/ks_gruppen.rules.yml"
# Quelle: `tools/monitoring/prometheus/ks_gruppen.rules.yml` (Laufwerks-Filter der Latenzregeln) und
# `laufwerke.laufwerke_fuer` (C: + Laufwerk des Orts + Zusatz). Konsequenz: die erzeugte Regeldatei
# traegt genau diese Buchstaben (Vorlage darf eine Obermenge tragen; regeln_text ersetzt sie ganz).
VOLUME_FILTER_RE = re.compile(r'volume=~"\[([A-Za-z]+)\]:"')


def laufwerks_buchstaben(laufwerke: list) -> str:
    return "".join(dict.fromkeys(lw.rstrip(":").upper() for lw in laufwerke if lw))


def regeln_text(repo: str, laufwerke: list) -> str:
    """Regeldatei des Repos mit dem Laufwerks-Filter aus dem Ort (nur der Filter wird ersetzt)."""
    pfad = os.path.join(repo, *PROM_REGELN_REL.split("/"))
    try:
        with open(pfad, encoding="utf-8", newline="") as f:
            t = f.read()
    except OSError as exc:
        raise AbgleichFehler("Regeldatei nicht lesbar: %s (%s)" % (pfad, exc)) from exc
    buchst = laufwerks_buchstaben(laufwerke) or "C"
    return VOLUME_FILTER_RE.sub(lambda m: 'volume=~"[%s]:"' % buchst, t)


def ueberwachung_dateien(ort: str, repo: str, laufwerke: list) -> dict:
    """rule_files nennt die ERZEUGTE Regeldatei (Hans legt sie dort ab, Handgriff); sie traegt die Laufwerke aus dem Ort."""
    return {"ueberwachung/prometheus_rule_files.yml":
            "# Ersetzt den Block `rule_files` der laufenden Konfiguration (Handgriff, ausserhalb des Repos).\n"
            "# Die Regeldatei dazu: ueberwachung/ks_gruppen.rules.yml aus diesem Ordner an genau diesen Pfad kopieren.\n"
            "rule_files:\n  - '%s/%s'\n" % (ort_slash(ort), REGELN_ERZEUGT_REL),
            REGELN_ERZEUGT_REL: regeln_text(repo, laufwerke)}


def _satz(art: str, ort: str) -> str:
    return ab.VORBEREITET_SATZ % (art, ort_win(ort))


# Muster: Hauptordner-Pfad eines Hook-/PATH-Eintrags, ohne den alten Ort zu nennen (Quelle: der Hauptordner
# heisst `Bau_System` oder `kalter-stern/_haupt`, Wurzel-Vertrag; `Bau_System.worktrees`/`.fremd` zaehlen
# nicht dazu: Lookahead).
_PS_HAUPT_MUSTER = r"(?i)[A-Za-z]:[\\/]+(?:[^\"\\/]+[\\/]+)*?(?:Bau_System|kalter-stern[\\/]+_haupt)(?=[\\/\"]|$)"


def benutzer_hooks_text(ort: str, haupt: str) -> str:
    return "\n".join([
        "# " + _satz("benutzer_hooks", ort),
        "# Handgriff (Hans): Hook-Befehle in der Benutzer-Datei auf den neuen Hauptordner umstellen.",
        "# Zeigt zuerst die Zahl der Treffer, legt vor dem Schreiben eine Sicherungskopie daneben.",
        "$datei = Join-Path $env:USERPROFILE '.claude\\settings.json'",
        "$neu = '%s'" % ort_slash(haupt),
        "$muster = '%s'" % _PS_HAUPT_MUSTER.replace("'", "''"),
        "$text = Get-Content -LiteralPath $datei -Raw -Encoding UTF8",
        "$treffer = [regex]::Matches($text, $muster).Count",
        "Write-Host \"Treffer: $treffer\"",
        "if ($treffer -eq 0) { return }",
        "Copy-Item -LiteralPath $datei -Destination ($datei + '.ks-sicherung-' + (Get-Date -Format yyyyMMdd-HHmmss))",
        "[IO.File]::WriteAllText($datei, [regex]::Replace($text, $muster, $neu.Replace('$', '$$')), (New-Object Text.UTF8Encoding($false)))",
        ""])


def benutzer_path_text(ort: str, haupt: str) -> str:
    return "\n".join([
        "# " + _satz("benutzer_path", ort),
        "# Handgriff (Hans): Benutzer-Umgebung auf den neuen Ort. Schreibt nur Benutzer-Variablen, nie Rechner-Variablen.",
        "$ort = '%s'" % ort_win(ort),
        "$neu = '%s'" % ort_slash(haupt),
        "[Environment]::SetEnvironmentVariable('KS_SYSTEM_ORT', $ort, 'User')   # Handgriff 6.1: einmalig; KS_BAU_HOME wird abgeleitet",
        "$alt = [Environment]::GetEnvironmentVariable('Path', 'User')",
        "$alt | Out-File -LiteralPath (Join-Path $env:TEMP 'ks-path-sicherung.txt') -Encoding utf8",
        "$muster = '%s'" % _PS_HAUPT_MUSTER.replace("'", "''"),
        "# RTS-BR-Eintraege: Ticket-Wegwerf-Ordner eines Fremd-Projekts, Empfehlung entfernen statt umschreiben (Set-Ermessen, rueckholbar: Sicherung oben)",
        "$eintraege = foreach ($e in ($alt -split ';' | Where-Object { $_ })) {",
        "  if ($e -match 'RTS-BR') { continue }",
        "  [regex]::Replace($e, $muster, $neu.Replace('$', '$$'))",
        "}",
        "[Environment]::SetEnvironmentVariable('Path', ($eintraege -join ';'), 'User')",
        "# Programm-Orte (nur Namen, nie Werte): bei Rechner-Wechsel neu setzen",
        "foreach ($n in 'KS_TEST_PYTHON', 'KS_ORCA_BIN', 'KS_GH_BIN') {",
        "  $w = [Environment]::GetEnvironmentVariable($n, 'Machine'); if (-not $w) { $w = [Environment]::GetEnvironmentVariable($n, 'User') }",
        "  if ($w -and -not (Test-Path -LiteralPath $w)) { Write-Host \"FEHLT: $n zeigt auf keine vorhandene Datei, neu setzen\" }",
        "}",
        ""])


def runner_sperrpfad_text(ort: str) -> str:
    return "\n".join([
        "# " + _satz("runner_sperrpfad", ort),
        "# Handgriff (Hans, Administrator; wie Karte W3b E3b.2): Rechner-Variable und Schreibsperre am neuen Ort.",
        "# Die Runner-Konfiguration wird nie gelesen. Befehlsform: Windows-icacls-Syntax; die Originalzeile von E3b.2",
        "# liegt nicht im Repo (git grep icacls): vorher gegen die bestehende Sperre am alten Ort vergleichen.",
        "$ort = '%s'" % ort_win(ort),
        "[Environment]::SetEnvironmentVariable('KS_RUNNER_SPERRPFAD', $ort, 'Machine')",
        "# Konto sprachneutral ueber die SID S-1-5-20 (Netzwerkdienst/NETWORK SERVICE); ein Kontoname wuerde auf",
        "# deutschem Windows nicht aufloesen (Audit Bau 3).",
        "# Rechteargument vollstaendig zitiert: ungezitiert wertet PowerShell `(OI)` als Befehl aus (Audit Bau 3, Runde 2).",
        "icacls $ort /deny '*S-1-5-20:(OI)(CI)W'",
        ""])


def _pip_audit_version() -> str:
    try:
        from scripts import worker_pakete
        return str(worker_pakete.PIP_AUDIT_VERSION)
    except Exception as exc:   # laut ausgewiesen (Hinweis), kein stiller Wert
        raise AbgleichFehler("PIP_AUDIT_VERSION aus scripts/worker_pakete.py nicht lesbar: %s" % exc) from exc


KLASSE_AUSSEN = "ausserhalb"   # Klasse K2: liegt ausserhalb des Orts, bleibt bei einem Umzug auf demselben Rechner bestehen
KLASSE_UNTER = "unter_ort"     # liegt unter dem Ort (Fremd-Ordner): Schritt 1 kopiert sie nicht mit, sonst `.alt` + Rezept


def umgebungen(haupt: str, fremd: str) -> list:
    """[(name, pfad, installieren, klasse)]: nicht kopierbare Umgebungen (venv: 'inherently non-portable',
    docs.python.org/3/library/venv.html, Abruf 2026-12-04). `installieren` = Argumente nach `-r`/Paket.
    `klasse` (Audit Bau 4 Runde 2): KLASSE_AUSSEN = fester Pfad ausserhalb des Orts (C:\\ks-runner-py,
    %LOCALAPPDATA%\\ks-worker-venv); KLASSE_UNTER = unter dem Fremd-Ordner des Orts."""
    reqs = ort_slash(haupt) + "/"
    erg = [("ks-runner-py", "C:\\ks-runner-py", ("-r", reqs + "requirements-ci-hosted.txt"), KLASSE_AUSSEN),
           ("ks-worker-venv", "$env:LOCALAPPDATA\\ks-worker-venv", ("pip-audit==" + _pip_audit_version(),), KLASSE_AUSSEN)]
    proj = os.path.join(fremd, "RTS-BR")
    gefunden = sorted(glob.glob(os.path.join(proj, GRUNDKOPIE, "requirements*.txt")))
    erg.append(("RTS-BR/_jev_venv", ort_win(os.path.join(proj, "_jev_venv")),
                tuple(x for f in gefunden[:1] for x in ("-r", ort_slash(f))) or None,   # None: keine Datei gefunden, laut im Rezept
                KLASSE_UNTER))
    return erg


def rezepte_text(haupt: str, fremd: str) -> str:
    z = ["# Umgebungs-Neuaufbau (Rezepte, nie ausgefuehrt, alte Umgebungen werden nie geloescht, nur rueckholbar umbenannt).",
         "# Primaer `uv` (Messung 8.0 (i)); ohne `uv` darunter `python -m venv` + `pip` (neuer Rechner).",
         "# Klasse K2 (ausserhalb des Orts): bei Umzug auf demselben Rechner KEIN Neuaufbau, nur Pruefung von `home`.",
         "# Unter dem Ort: eine mitkopierte Umgebung wird vorher zu <name>.alt umbenannt (besser: Schritt 1 kopiert sie nicht mit)."]
    for name, pfad, inst, klasse in umgebungen(haupt, fremd):
        z += ["", "# %s (%s)" % (name, "Klasse K2, ausserhalb des Orts" if klasse == KLASSE_AUSSEN else "unter dem Ort")]
        if inst is None:     # kein Platzhalter im ausfuehrbaren Text: laut als Kommentar, Rezept entsteht erst mit der Datei
            z.append("# FEHLT: keine requirements*.txt in %s gefunden; Rezept fuer %s erst nach dem Kopieren der Grundkopie erzeugen." % (GRUNDKOPIE, pfad))
            continue
        z += rezept_klasse(pfad, inst, klasse)
    return "\n".join(z) + "\n"


def rezept_klasse(pfad: str, inst: tuple, klasse: str) -> list:
    """Rezept je Klasse (Audit Bau 4 Runde 2, Nachbesserung 2); jeder Zweig laeuft genau einmal pro Umgebung.
    KLASSE_AUSSEN: Ordner da und `home` der pyvenv.cfg existiert -> kein Neuaufbau; Ordner fehlt (Rechner-Wechsel) ->
    Rezept; `home` zeigt ins Leere -> rueckholbar zu `<name>.alt`, dann Rezept.
    KLASSE_UNTER: ein vorhandener (mitkopierter) Ordner wird rueckholbar zu `<name>.alt`, dann Rezept."""
    q, alt = '"%s"' % pfad, '"%s.alt"' % pfad
    umbenennen = ['    if (Test-Path -LiteralPath %s) { throw "%s.alt existiert schon, nie ueberschrieben: von Hand pruefen" }' % (alt, pfad),
                  "    Rename-Item -LiteralPath %s -NewName ((Split-Path -Leaf %s) + '.alt')" % (q, q)]
    rezept = ["    " + x for x in rezept_umgebung(pfad, inst)]
    if klasse == KLASSE_AUSSEN:
        pruef = ["$cfg = Join-Path %s 'pyvenv.cfg'" % q, "$bleibt = $false",
                 "if (Test-Path -LiteralPath $cfg) {",
                 r"    $zeile = Get-Content -LiteralPath $cfg | Where-Object { $_ -match '^home\s*=' } | Select-Object -First 1",
                 "    if ($zeile) { $bleibt = Test-Path -LiteralPath (($zeile -split '=', 2)[1].Trim()) }",
                 '    if ($bleibt) { Write-Host "OK: %s besteht, kein Neuaufbau (home vorhanden)" }' % pfad,
                 "    else {"] + ["    " + x for x in umbenennen] + ["    }", "}"]
        return pruef + ["if (-not $bleibt) {"] + rezept + ["}"]
    # Idempotent (Audit nach f186cd2fd5, Nachbesserung 2): eine Umgebung, die schon HIER gebaut wurde (activate.bat nennt den eigenen
    # Pfad, ein mitkopierte nennt den alten Ort) und `pip check` besteht, wird uebersprungen; sonst rueckholbar `.alt`, dann Rezept.
    py = '"%s\\Scripts\\python.exe"' % pfad
    act = '"%s\\Scripts\\activate.bat"' % pfad
    fertig = ["$fertig = $false",
              "if ((Test-Path -LiteralPath %s) -and (Test-Path -LiteralPath %s)) {" % (py, act),
              # `uv venv` legt kein pip an: mit uv prueft `uv pip check`, sonst `python -m pip check`
              "    $mitUv = Get-Command uv -ErrorAction SilentlyContinue",
              "    if ($mitUv) { uv pip check --python %s *> $null }" % py,
              "    else { & %s -m pip check *> $null }" % py,
              "    $pipOk = ($LASTEXITCODE -eq 0)",
              "    $eigen = [bool](Select-String -LiteralPath %s -SimpleMatch '%s' -Quiet)" % (act, pfad),
              "    $fertig = $pipOk -and $eigen",
              "}",
              'if ($fertig) { Write-Host "OK: %s ist schon neu gebaut (pip check ok), uebersprungen" }' % pfad,
              "elseif (Test-Path -LiteralPath %s) {" % q] + umbenennen + ["}"]
    return fertig + ["if (-not $fertig) {"] + rezept + ["}"]


def rezept_umgebung(pfad: str, inst: tuple) -> list:
    """Rezept-Zeilen EINER Umgebung (Quelle fuer `rezepte.ps1` und fuer die Probe-Zeile 6, die genau diesen Text
    ausfuehrt). Existenz-Sperre VOR jedem venv-Befehl: `uv venv` ersetzt eine vorhandene Umgebung (uv help venv), `venv --clear`
    ebenso; Umgebungen werden nur an einem NEUEN Ort gebaut, ein vorhandener Ordner bricht laut ab."""
    py = '"%s\\Scripts\\python.exe"' % pfad
    argumente = " ".join('"%s"' % x if (("/" in x or "\\" in x) and not x.startswith("-")) else x for x in inst)
    pruef = '    if ($LASTEXITCODE -ne 0) { throw "Befehl fehlgeschlagen (Exit $LASTEXITCODE)" }'
    return ['$ErrorActionPreference = "Stop"',
            'if (Test-Path -LiteralPath "%s") { throw "Umgebung existiert schon, nie ueberschrieben: %s" }' % (pfad, pfad),
            "# Genau EIN Weg laeuft: uv, wenn vorhanden, sonst venv + pip (nie beide hintereinander).",
            "if (Get-Command uv -ErrorAction SilentlyContinue) {",
            '    uv venv "%s"' % pfad, pruef,
            "    uv pip install %s --python %s" % (argumente, py), pruef,
            "} else {",
            '    python -m venv "%s"' % pfad, pruef,
            "    & %s -m pip install %s" % (py, argumente), pruef,
            "}"]


def fremd_projekte(fremd: str) -> list:
    """Fremd-Arbeitskopien (8.7): je Projekt `_haupt` (Grundkopie) und Werkstuecke. Nur lesend."""
    erg = []
    if not os.path.isdir(fremd):
        return erg
    for proj in sorted(os.listdir(fremd)):
        pfad = os.path.join(fremd, proj)
        if not os.path.isdir(pfad):
            continue
        haupt = os.path.join(pfad, GRUNDKOPIE)
        werk = [os.path.join(pfad, n) for n in sorted(os.listdir(pfad))
                if n != GRUNDKOPIE and not n.startswith("_") and os.path.exists(os.path.join(pfad, n, ".git"))]
        erg.append({"projekt": proj, "haupt": haupt if os.path.isdir(os.path.join(haupt, ".git")) else None,
                    "werkstuecke": werk, "projekt_datei": os.path.join(haupt, PROJEKT_DATEI)})
    return erg


def _code_klon_ergaenzen(fremd: list, klon: str, dach: str) -> None:
    """Die umbenannte ks-bau-Grundkopie (`<Ort>/ks-bau/_haupt`) liegt ausserhalb der Fremd-Ablage und
    gehoert trotzdem zum Abgleich; eine noch in der Ablage stehende bleibt, wie gefunden. Ticket-Ordner
    am neuen Ort (`dach`/<Ziffern>) zaehlen als ihre Werkstuecke, auch bei Grundkopie am alten Ort."""
    git_klon = os.path.join(klon, ".git")
    if not (wurzeln.pfad_steht(git_klon) and os.path.isdir(git_klon)):
        return
    eintrag = next((f for f in fremd if f["projekt"] == wurzeln.CODE_ORDNERNAME), None)
    if eintrag is None:
        eintrag = {"projekt": wurzeln.CODE_ORDNERNAME, "haupt": None, "werkstuecke": []}
        fremd.append(eintrag)
    if eintrag["haupt"] is None:
        eintrag.update(haupt=os.path.normpath(klon), projekt_datei=os.path.join(os.path.normpath(klon), PROJEKT_DATEI))
    if wurzeln.pfad_steht(dach) and os.path.isdir(dach):
        for name in sorted(os.listdir(dach)):
            ordner = os.path.normpath(os.path.join(dach, name))
            git_ordner = os.path.join(ordner, ".git")
            if name.isdigit() and wurzeln.pfad_steht(git_ordner) and os.path.exists(git_ordner):
                eintrag["werkstuecke"].append(ordner)


def _git_ort(p: "Plan", ordner: str):
    """Der Ort gilt nur fuer Hauptordner und ks-bau-Grundkopie; andere Fremd-Projekte behalten ihre
    Grenze (Projekt-Ordner, `ks_ort_git.ort_von`)."""
    return p.ableitung["system_ort"] if ordner in (p.ableitung["hauptordner"], *p.code_klone) else None


def _mit_ort(p: "Plan") -> tuple:
    """Grundkopien, deren Schritt-0-Befehl `--ort` nennt (wie `_git_ort`): ks-bau und der Hauptordner,
    wenn er die umbenannte Papier-Grundkopie ist; am alten Ort bleibt sein Befehl ohne."""
    haupt = p.ableitung["hauptordner"]
    neu = os.path.join(p.ableitung["system_ort"], wurzeln.PAPIER_ORDNERNAME, GRUNDKOPIE)
    umbenannt = os.path.normcase(os.path.abspath(haupt)) == os.path.normcase(os.path.abspath(neu))
    return p.code_klone + ((haupt,) if umbenannt else ())


def orca_text(haupt: str, arbeitsordner: list, fremd: list) -> str:
    """Befehlsliste (8.0 (c): `orca repo add --path`, `orca repo hide`, `orca project setup-existing-folder`).
    Wird nie ausgefuehrt; die `profile-state.db` wird nie beschrieben."""
    z = ["# Orca-Umstellung (Handgriff, Befehle aus der Messung 8.0 (c), Ticket #3608). Das Skript fuehrt nichts aus.",
         "# Die Projekt-Kennung steht in der Orca-Projektliste (`orca project list --json`) und wird beim Aufruf uebergeben:",
         "#   powershell -File orca_befehle.ps1 -ProjektId <Kennung> [-FremdProjektId <Kennung>]",
         "param([Parameter(Mandatory)][string]$ProjektId, [string]$FremdProjektId = $ProjektId)",
         'orca repo add --path "%s"' % ort_win(haupt)]
    for a in arbeitsordner:
        z.append('orca project setup-existing-folder --project $ProjektId --host local --path "%s"' % ort_win(a))
    for f in fremd:
        if f["haupt"]:
            z.append('orca repo add --path "%s"' % ort_win(f["haupt"]))
        for w in f["werkstuecke"]:
            z.append('orca project setup-existing-folder --project $FremdProjektId --host local --path "%s"' % ort_win(w))
    z.append("# Alte Eintraege am alten Ort danach in der App ausblenden: orca repo hide <alter Eintrag> (Sichtprobe in der App)")
    return "\n".join(z) + "\n"


def werkzeug_klon(so) -> str:
    """Von dort laufen die Codex-Haken (`<Fremd-Ordner>/ks-bau/_haupt`, umbenannt `<Ort>/ks-bau/_haupt`)."""
    return wurzeln.code_grundkopie(so.fremd_ordner, system_ort=so.system_ort, env={})


def codex_trockenlauf(repo: str, klon: str, datei) -> str:
    """JSON-Text des Trockenlaufs von `scripts/codex_haken_einrichten.py` (nie `--schreiben`)."""
    skript = os.path.join(repo, "scripts", "codex_haken_einrichten.py")
    if not os.path.isfile(skript):
        return json.dumps({"exit": None, "ausgabe": "Einrichter fehlt: %s" % skript}, indent=1)
    # Ohne Angabe nur die System-Datei (Vorgabe des Einrichters): `pruefen` darf nicht am Live-Inhalt
    # der Orca-Ordner haengen.
    if datei is None:
        from scripts.codex_haken_einrichten import system_datei
        pfad = system_datei()
        if pfad is None:
            return json.dumps({"exit": None, "ausgabe": "System-Ort nicht bestimmbar: die Variable ProgramData ist leer"},
                              indent=1)
        datei = str(pfad)
    args = ["--ohne-diff", "--datei", datei]   # Ablage ohne fremde Zeilen der Zieldatei
    argv = [sys.executable, "-B", skript] + args   # -B: kein Bytecode neben das Repo
    env = dict(os.environ, KS_CODEX_HAUPTORDNER=klon)   # Naht des Einrichters: Befehle nennen den Soll-Werkzeug-Klon
    try:
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=_CODEX_ZEIT, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise AbgleichFehler("Trockenlauf des Codex-Einrichters nicht ausfuehrbar: %s" % exc) from exc
    return json.dumps({"befehl": ["codex_haken_einrichten.py"] + args,
                       "exit": p.returncode, "ausgabe": p.stdout, "fehler": p.stderr.strip()},
                      ensure_ascii=True, indent=1) + "\n"


ALT_PLATZHALTER = "<ALTER-ORT>"    # die erzeugte Handgriff-Datei nennt den alten Ort nie (Dateien unterscheiden sich nur im neuen Ort)


def sicherung_befehl(name: str, z: str) -> str:
    """Sicherung der BESTEHENDEN Aufgabe vor jedem `schtasks /create ... /f` (das `/f` ersetzt sie unter demselben Namen)."""
    return ('New-Item -ItemType Directory -Force "%s\\%s" | Out-Null; schtasks /query /tn "%s" /xml > "%s\\%s\\%s.xml"'
            % (z, SICHERUNG_REL, name, z, SICHERUNG_REL, name))


def rueckweg_aufgabe(name: str, z: str) -> str:
    return ('schtasks /create /tn "%s" /xml "%s\\%s\\%s.xml" /f (stellt die gesicherte Definition wieder her; '
            'war die Aufgabe vorher nicht angelegt, ist die Sicherung leer: dann `schtasks /delete /tn "%s" /f`, nur Hans)'
            % (name, z, SICHERUNG_REL, name, name))


def schritt0_zeilen(schritt0: list, ort: str = "", mit_ort: tuple = ()) -> list:
    """Schritt 0 der Umzugs-Anleitung je Grundkopie mit Arbeitsordnern (Hauptordner UND jede Fremd-`_haupt`): die absoluten
    Git-Verweise AM ALTEN ORT relativ stellen, bevor kopiert wird (sonst bricht `anwenden` am neuen Ort an fremden Arbeitsordnern ab).
    `schritt0`: [(pfad, fremd)]; Quelle der Liste: der Abgleich mit `--ort <alter Ort>` (lesend).
    Pfade in `mit_ort` (`_mit_ort`) nennen `--ort`: ihre Arbeitsordner liegen ausserhalb des Projekt-Ordners."""
    erg = []
    for pfad, fremd in schritt0:
        w = ort_win(pfad)
        opt = ' --hauptordner "%s"%s%s' % (w, " --fremd" if fremd else "",
                                           ' --ort "%s"' % ort_win(ort) if pfad in mit_ort else "")
        erg.append({
            "befehl": "python scripts/ks_ort_git.py anwenden --ja-echt" + opt,
            "vorbereitet": "Schritt 0, AM ALTEN ORT vor dem Kopieren (%s): Git-Verweise relativ; danach `python scripts/ks_ort_git.py pruefen%s` Exit 0"
                           % ("Fremd-Grundkopie" if fremd else "Hauptordner", opt),
            "grund": "echter Umzug #3517, nur Hans oder Sitzung auf Hans' Wort; sonst bricht `anwenden` am neuen Ort an den alten absoluten Verweisen ab",
            "rueckweg": "python scripts/ks_ort_git.py anwenden --no-relative-paths --ja-echt" + opt})
    return erg


def handgriffe(ort: str, ziel_text: str, namen: list, haupt: str, alt: str = ALT_PLATZHALTER, registriert: list = (),
               schritt0: list = (), mit_ort: tuple = ()) -> list:
    """[{befehl, vorbereitet, grund, rueckweg[, sicherung]}] je Handgriff (Bauplan 8.3, Tabelle `Handgriffe`).
    `registriert`: [(relpfad, name)] registrierter Aufgaben ohne Vorlage (Datei unter `aufgaben_registriert/`)."""
    z = ort_win(ziel_text) if ziel_text != "<ZIEL>" else ziel_text
    zeilen = schritt0_zeilen(schritt0, ort, mit_ort)
    aufgaben = [(name, "aufgaben/" + datei) for datei, name in namen] + [(name, rel) for rel, name in registriert]
    for name, rel in aufgaben:
        pfad = "%s\\%s" % (z, rel.replace("/", "\\"))
        zeilen.append({
            # Befehl direkt ausfuehrbar, Pfad = die gerenderte Datei (B-e, Audit Bau 2).
            "sicherung": sicherung_befehl(name, z),
            "befehl": 'schtasks /create /tn "%s" /xml "%s" /f' % (name, pfad),
            "vorbereitet": "%s (Ort eingesetzt; Erzeugnis NIE ändern: Kopie `<Datei>.registriert.xml` anlegen, Konto-/Interpreter-Platzhalter nur dort setzen und den Dateinamen im Befehl durch die Kopie ersetzen; meldet schtasks einen Kodierungsfehler, UTF-16-Kopie laut docs/tech/scripts/16_herzschlag.md); ZUERST die Sicherung der bestehenden Aufgabe, denn /f ersetzt sie" % pfad,
            "grund": ("Aufgabe ohne Vorlage im Repo: ersetzt eine bestehende, Hans entscheidet"
                      if (rel, name) in registriert else
                      "Geplante Aufgabe: die Sitzung legt sie nach Hans' Ja im Chat selbst an"),
            "rueckweg": rueckweg_aufgabe(name, z)})
    zeilen += [
        {"befehl": "Zeile rule_files in der laufenden Prometheus-Konfiguration ersetzen",
         "vorbereitet": "%s\\ueberwachung\\prometheus_rule_files.yml; Regeldatei %s\\ueberwachung\\ks_gruppen.rules.yml an den dort genannten Pfad kopieren" % (z, z),
         "grund": "liegt ausserhalb des Repos (Haupt-PC: C:\\ProgramData\\Prometheus; andere Rechner: C:\\prometheus), das Skript schreibt dort nie",
         "rueckweg": "vorher angelegte Sicherungskopie von prometheus.yml zurücklegen, Dienst neu starten"},
        {"befehl": 'powershell -File "%s\\benutzer\\benutzer_hooks.ps1"' % z,
         "vorbereitet": "benutzer_hooks.ps1: Hook-Befehle der Benutzer-Datei auf den neuen Hauptordner, mit Sicherungskopie",
         "grund": "Hook-Aenderung am Konto, nur Hans (Home-Konfiguration)",
         "rueckweg": "Sicherungskopie ~/.claude/settings.json.ks-sicherung-* zurücklegen"},
        {"befehl": 'powershell -File "%s\\benutzer\\benutzer_path.ps1"' % z,
         "vorbereitet": "benutzer_path.ps1: KS_SYSTEM_ORT setzen, Benutzer-PATH (RTS-BR-Eintraege entfernen), Programm-Orte pruefen",
         "grund": "Benutzer-Umgebung, Konto-Einstellung (Handgriff 6.1)",
         "rueckweg": "alten Benutzer-PATH aus %TEMP%\\ks-path-sicherung.txt zurücksetzen; KS_SYSTEM_ORT auf den alten Ort setzen oder entfernen"},
        {"befehl": "python scripts/codex_haken_einrichten.py --schreiben",
         "vorbereitet": "%s\\codex\\trockenlauf.json (Trockenlauf des vorhandenen Einrichters, zeigt nur die System-Datei der Haken); "
                        "Aufruf im Werkzeug-Klon %s; nach dem Setzen von KS_SYSTEM_ORT erst eine neue Shell öffnen"
                        % (z, ort_win(wurzeln.grundkopie_ort(   # `ort` muss hier noch nicht stehen
                            os.path.join(ort, wurzeln.HAUPTORDNER_NAME + wurzeln.FREMD_ENDUNG, *wurzeln.KLON_PAAR),
                            os.path.join(ort, wurzeln.CODE_ORDNERNAME, wurzeln.KLON_PAAR[1])))),
         "grund": "--schreiben schreibt die System-Datei, nimmt danach die KS-Einträge aus den Benutzer-Dateien und "
                  "setzt die zwei Fensterwerte in der System-config.toml, nur Hans",
         "rueckweg": "neu angelegte System-Datei beiseitelegen, bestand sie schon: ihre Sicherungskopie zurücklegen "
                     "(gilt für hooks.json und config.toml); Sicherungskopien der Benutzer-Dateien zurücklegen"},
        {"befehl": 'powershell -File "%s\\orca\\orca_befehle.ps1"' % z,
         "vorbereitet": "orca_befehle.ps1: Projekte und Arbeitsordner am neuen Ort (aus git worktree und Fremd-Ordner)",
         "grund": "Orca-Daten werden nie vom Skript geschrieben; Sichtprobe in der App",
         "rueckweg": "Projekte am alten Ort in der App wieder hinzufügen"},
        {"befehl": 'powershell -File "%s\\runner\\runner_sperrpfad.ps1" (als Administrator)' % z,
         "vorbereitet": "runner_sperrpfad.ps1: KS_RUNNER_SPERRPFAD und Deny-ACE am neuen Ort",
         "grund": "Rechner-Variable und Zugriffsrechte, Hans wie bei W3b E3b.2; Runner-Konfiguration nie lesen",
         "rueckweg": "icacls <neuer Ort> /remove:d '*S-1-5-20' und KS_RUNNER_SPERRPFAD auf den alten Wert zurücksetzen"},
        {"befehl": 'powershell -File "%s\\umgebungen\\rezepte.ps1" (Zeilen je Umgebung)' % z,
         "vorbereitet": "rezepte.ps1: uv venv + uv pip install, Rueckfall python -m venv + pip",
         "grund": "Ausfuehren ist Handgriff oder Teil der Probe 8.9; alte Umgebungen loescht nur Hans auf ausdrueckliches Go",
         "rueckweg": "neue Umgebung verwerfen (Löschung nur auf Hans' Wort); die alten Umgebungen bleiben unberührt"},
        {"befehl": 'python scripts/ks_claude_verlauf.py pruefen --alt-ort "%s" --neu-ort "%s"' % (ort_win(alt), ort_win(ort)),
         "vorbereitet": "pruefen zeigt die Liste alt -> neu der Claude-Verlauf-Ordner und die Zahl (nur lesend); danach kopieren --ja-echt",
         "grund": "echter Umzug #3517: Kopie statt Verschieben, der alte Verlauf bleibt; schreibt in den Claude-Projekte-Ordner im Home, nur Hans",
         "rueckweg": "entfällt (pruefen liest nur)"},
        {"befehl": 'python scripts/ks_claude_verlauf.py kopieren --alt-ort "%s" --neu-ort "%s" --ja-echt' % (ort_win(alt), ort_win(ort)),
         "vorbereitet": "Verlauf-Ordner unter neuem Namen als Kopie; vorhandene Ziele werden nie ueberschrieben, alte Ordner nie geloescht",
         "grund": "Claude-Projekte-Ordner im Home (Messung 8.0 (e)); echter Umzug ist #3517",
         "rueckweg": "neu angelegte Verlauf-Ordner entfernen (nur auf Hans' Wort); die alten Verläufe bleiben immer"},
        {"befehl": "python scripts/ks_ort_abgleich.py anwenden --ja-echt",
         "vorbereitet": "pruefen zeigt Soll/Ist der Git-Schicht von Hauptordner, Arbeitsordnern und Fremd-Arbeitskopien",
         "grund": "echter Umzug ist #3517, nie in W-KSBAU-8; ohne --ja-echt verweigert das Skript",
         "rueckweg": "python scripts/ks_ort_git.py anwenden --no-relative-paths --ja-echt"},
    ]
    return zeilen


def handgriff_tabelle(zeilen: list) -> str:
    def zelle(s):
        return s.replace("|", "\\|").replace("\n", " ")
    z = ["| Befehl | Vorbereitet | Grund | Rückweg |", "|---|---|---|---|"]
    z += ["| %s | %s | %s | %s |" % (zelle(("ZUERST: %s; DANN: " % h["sicherung"] if "sicherung" in h else "") + h["befehl"]),
                                     zelle(h["vorbereitet"]), zelle(h["grund"]), zelle(h["rueckweg"])) for h in zeilen]
    return "\n".join(z) + "\n"


# --- Plan ---------------------------------------------------------------------------

class Plan:
    def __init__(self):
        self.dateien: dict = {}
        self.handgriffe: list = []
        self.hinweise: list = []
        self.git_ziele: list = []     # [(ordner, hooks)]
        self.fremd: list = []
        self.ableitung: dict = {}
        self.registriert: list = []   # [(relpfad, name)] registrierte Aufgaben ohne Vorlage
        self.registriert_status: dict = {}   # {name: umzustellen | im Soll}
        self.schritt0: list = []      # [(pfad, fremd)] Grundkopien mit Arbeitsordnern fuer Schritt 0 am alten Ort
        self.code_klone: tuple = ()   # ks-bau-Grundkopie (Arbeitsordner auch ausserhalb ihres Projekt-Ordners)
        self.install_url: str = KS_BAU_URL


def plane(ort: str, repo: str, *, alt: list, haupt: str | None = None, codex_datei=None,
          registriert: dict | None = None, install_url: str | None = None, vorlagen_repo=None, zeitplan_repo=None) -> Plan:
    """Rechnet alles aus dem EINEN Ort aus; schreibt nichts."""
    so = wurzeln.systemorte(system_ort=ort, env={})
    haupt = haupt or so.hauptordner
    p = Plan()
    p.install_url = KS_BAU_URL if install_url is None else install_url
    p.ableitung = {"system_ort": so.system_ort, "hauptordner": haupt, "arbeitsordner_dach": so.arbeitsordner_dach,
                   "fremd_ordner": so.fremd_ordner, "installierte_kopie": so.installierte_kopie,
                   # Quelle: `laufwerke.laufwerke_fuer` (C: + Laufwerk des Orts + Zusatz, #4205)
                   "laufwerke": list(laufwerke.laufwerke_fuer(so.system_ort))}
    p.dateien.update(aufgaben_dateien(repo if vorlagen_repo is None else vorlagen_repo, ort,
                                     zeitplan_repo=zeitplan_repo))
    p.dateien.update(ueberwachung_dateien(ort, repo, p.ableitung["laufwerke"]))
    p.dateien["benutzer/benutzer_hooks.ps1"] = benutzer_hooks_text(ort, haupt)
    p.dateien["benutzer/benutzer_path.ps1"] = benutzer_path_text(ort, haupt)
    p.dateien["runner/runner_sperrpfad.ps1"] = runner_sperrpfad_text(ort)
    p.dateien["codex/trockenlauf.json"] = codex_trockenlauf(repo, werkzeug_klon(so), codex_datei)
    p.dateien["umgebungen/rezepte.ps1"] = rezepte_text(haupt, so.fremd_ordner)
    p.fremd = fremd_projekte(so.fremd_ordner)
    _code_klon_ergaenzen(p.fremd, wurzeln.code_grundkopie(so.fremd_ordner, system_ort=ort, env={}),
                         wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME, system_ort=ort, env={}))
    p.code_klone = tuple(f["haupt"] for f in p.fremd if f["haupt"] and f["projekt"] == wurzeln.CODE_ORDNERNAME)
    arbeit = []
    if os.path.isdir(os.path.join(haupt, ".git")):
        p.git_ziele.append((haupt, True))
        arbeit = [e["ordner"] for e in og.eintraege(haupt, ort=ort) if e["ordner"]]
    else:
        p.hinweise.append("Git-Schicht Hauptordner uebersprungen: kein .git-Verzeichnis in %s" % haupt)
    for f in p.fremd:
        if f["haupt"]:
            p.git_ziele.append((f["haupt"], False))
        else:
            p.hinweise.append("Fremd-Projekt %s: keine Grundkopie mit .git (%s), Git-Schicht uebersprungen" % (f["projekt"], GRUNDKOPIE))
    p.dateien["orca/orca_befehle.ps1"] = orca_text(haupt, arbeit, p.fremd)
    namen = vorlagen_namen(p)
    if registriert is not None:
        d, p.registriert, h, p.registriert_status = registrierte_dateien(registriert, ort, alt, {n for _d, n in namen})
        p.dateien.update(d)
        p.hinweise += h
    else:
        p.hinweise.append("Registrierte Aufgaben ohne Vorlage nicht erfasst (--aufgaben-abfragen liest sie lesend aus dem Taskplaner)")
    p.schritt0 = ([(haupt, False)] if os.path.isdir(os.path.join(haupt, ".git")) else []) + [(f["haupt"], True) for f in p.fremd if f["haupt"]]
    p.handgriffe = handgriffe(ort, "<ZIEL>", namen, haupt, registriert=p.registriert, schritt0=p.schritt0,
                              mit_ort=_mit_ort(p))
    p.dateien[_HANDGRIFF_DATEI] = ("# Handgriff-Liste (Pfade relativ zum Ziel-Ordner `<ZIEL>`)\n\n" + handgriff_tabelle(p.handgriffe))
    return p


def vorlagen_namen(p: Plan) -> list:
    return [(os.path.basename(r), aufgaben_name(os.path.basename(r))) for r in sorted(p.dateien) if r.endswith(".task.xml")]


def ks_projekt_befunde(p: Plan, soll: str, alt: list) -> list:
    """8.7: `ks-projekt.json` je Projekt lesen und auf Ortsbindung pruefen (Treffer = alter Ort oder
    System-Pfad ausserhalb des Soll-Orts)."""
    erg = []
    for f in p.fremd:
        datei = f["projekt_datei"]
        if not os.path.isfile(datei):
            erg.append({"projekt": f["projekt"], "status": "keine %s" % PROJEKT_DATEI, "treffer": 0})
            continue
        text = ab._lies_text(datei)
        if text is None:
            erg.append({"projekt": f["projekt"], "status": "nicht lesbar", "treffer": 0})
            continue
        z = ab.zaehle_text(text, soll, alt)
        erg.append({"projekt": f["projekt"], "status": "gelesen", "treffer": z.treffer})
    return erg


# --- Schreiben (nur nach --ziel) ----------------------------------------------------------

def _echter_haupt() -> set:
    return og._echte_hauptordner()


def pruefe_ziel(ziel: str) -> str:
    z = os.path.realpath(ziel)
    if og._norm(z) in _echter_haupt() or any(og._unter(z, h) for h in _echter_haupt()):
        raise AbgleichFehler("--ziel liegt im echten Hauptordner (nie von Hand/Skript beschreiben): %s" % ziel)
    return z


def _inhalt(p: Plan, rel: str, ziel: str) -> str:
    """Inhalt je Datei; die Dateien tragen nur den Ort, nie den Ziel-Ordner (Handgriff-Datei: `<ZIEL>`)."""
    return p.dateien[rel]


def schreibpfad(wurzel: str, rel: str) -> str:
    """Pruefung fuer erzeugte Dateien und Protokoll: der aufgeloeste Pfad (Verweise/Junctions
    aufgeloest) muss unter `--ziel` liegen, sonst Abbruch. Ausnahme: die installierte Kopie
    `<Ort>/ks-bau-installiert` entsteht ausserhalb von `--ziel`; sie ist durch `_install_schutz`
    und die Ueberlappungspruefung gesichert. Die Git-Schicht hat ihren eigenen Schutz."""
    ziel_pfad = os.path.realpath(os.path.join(wurzel, *rel.split("/")))
    if not ziel_pfad.startswith(wurzel.rstrip("\\/") + os.sep):
        raise AbgleichFehler("Schreiben ausserhalb --ziel verweigert: %s" % rel)
    return ziel_pfad


def erzeuge(p: Plan, ziel: str) -> list:
    """Schreibt jede Datei nur bei Aenderung (idempotent); Rueckgabe: Liste der geaenderten relativen Pfade."""
    wurzel = pruefe_ziel(ziel)
    geaendert = []
    for rel in sorted(p.dateien):
        ziel_pfad = schreibpfad(wurzel, rel)
        neu = _inhalt(p, rel, ziel).encode("utf-8")
        try:
            with open(ziel_pfad, "rb") as f:
                if f.read() == neu:
                    continue
        except OSError:
            pass
        os.makedirs(os.path.dirname(ziel_pfad), exist_ok=True)
        with open(ziel_pfad, "wb") as f:
            f.write(neu)
        geaendert.append(rel)
    return geaendert


def abweichungen(p: Plan, ziel: str, soll: str, alt: list) -> tuple:
    """(abweichungen, nicht_messbar) Soll gegen Ist, nur lesend."""
    abw, nm = [], []
    zustand, grund = installierte_pruefen(p)
    if zustand != "passt":
        abw.append("Installierte Kopie %s: %s" % (p.ableitung["installierte_kopie"], grund))
    wurzel = os.path.realpath(ziel)
    for rel in sorted(p.dateien):
        pfad = os.path.join(wurzel, *rel.split("/"))
        try:
            with open(pfad, "rb") as f:
                ist = f.read()
        except OSError:
            abw.append("Datei fehlt im Ziel: %s" % rel)
            continue
        if ist != _inhalt(p, rel, ziel).encode("utf-8"):
            abw.append("Datei weicht vom Soll ab: %s" % rel)
    for ordner, hooks in p.git_ziele:
        try:
            abw += ["git %s: %s" % (ordner, a)
                    for a in og.soll_ist(ordner, hooks=hooks, ort=_git_ort(p, ordner))]
        except og.OrtGitFehler as exc:
            nm.append("git %s: %s" % (ordner, exc))
    for b in ks_projekt_befunde(p, soll, alt):
        if b["treffer"]:
            abw.append("%s von %s nennt %d Orts-Bindung(en) ausserhalb des Soll-Orts" % (PROJEKT_DATEI, b["projekt"], b["treffer"]))
    return abw, nm


def installierte_pruefen(p: Plan, pfad: str | None = None) -> tuple:
    """(fehlt | passt | abweichung, Grund), ausschliesslich lokale Lese-Aufrufe."""
    pfad = p.ableitung["installierte_kopie"] if pfad is None else pfad
    if not os.path.lexists(pfad):
        return "fehlt", "fehlt"
    if not os.path.isdir(pfad) or not os.path.isdir(os.path.join(pfad, ".git")):
        return "abweichung", "kein Git-Klon mit eigenem .git-Verzeichnis"
    try:
        top = og.git_lauf(["rev-parse", "--show-toplevel"], pfad)
        if top.returncode or og._norm(top.stdout.strip()) != og._norm(pfad):
            return "abweichung", "kein Git-Arbeitsbaum an diesem Pfad"
        origin = og.git_lauf(["config", "--local", "--get-all", "remote.origin.url"], pfad)
        # #6506: nur die Vorgabe gilt unter beiden Repo-Namen; eine gesetzte andere Adresse bleibt exakt.
        vorgaben = ["https://github.com/%s.git" % r for r in wurzeln.code_repo_varianten(wurzeln.CODE_REPO)]
        erlaubt = vorgaben if p.install_url in vorgaben else [p.install_url]
        if origin.returncode or origin.stdout.strip() not in erlaubt:
            return "abweichung", "origin fehlt, ist mehrdeutig oder stimmt nicht mit der Herkunft ueberein"
        branch = og.git_lauf(["symbolic-ref", "--quiet", "HEAD"], pfad)
        if branch.returncode or branch.stdout.strip() != "refs/heads/main":
            return "abweichung", "nicht auf main (oder abgeloester HEAD)"
        commit = og.git_lauf(["rev-parse", "--verify", "HEAD^{commit}"], pfad)
        if commit.returncode:
            return "abweichung", "main hat keinen lesbaren Commit"
    except (OSError, subprocess.SubprocessError) as exc:
        return "abweichung", "Git-Pruefung nicht ausfuehrbar: %s" % exc
    return "passt", ""


def _install_schutz(p: Plan, ja_echt: bool) -> None:
    # Eigener Schutz: auch ohne .git im Hauptordner darf am echten Ort kein Klon entstehen.
    haupt = p.ableitung["hauptordner"]
    if not ja_echt and og._norm(haupt) in _echter_haupt():
        raise og.OrtGitFehler("Installierte Kopie am echten Ort nur mit --ja-echt")


def git_anwenden(p: Plan, ja_echt: bool) -> list:
    _install_schutz(p, ja_echt)
    schritte = []
    zustand, grund = installierte_pruefen(p)
    if zustand == "abweichung":
        raise AbgleichFehler("Installierte Kopie: %s; bleibt unberuehrt" % grund)
    for ordner, hooks in p.git_ziele:
        for s in og.anwenden(ordner, ja_echt=ja_echt, hooks=hooks, ort=_git_ort(p, ordner)):
            schritte.append("%s: %s" % (ordner, s))
    if zustand == "fehlt":
        pfad = p.ableitung["installierte_kopie"]
        # Git legt den Geschwister-Ordner selbst an und raeumt ihn bei Klon-Fehler weg.
        # Ein vorhandener Pfad (auch leer oder ein defekter Verweis) bleibt unberuehrt.
        geschwister = "%s.anlage-%d" % (pfad, os.getpid())
        if os.path.lexists(geschwister):
            raise AbgleichFehler("Abweichung: Anlage-Pfad existiert bereits: %s; bleibt unberuehrt" % geschwister)
        try:
            # Wert None · Quelle: Kern, Lebenszeichen vor Stoppuhr.
            # Folge: Netz-Klon ohne willkuerliche Stoppuhr; lokale Pruefungen behalten og-Vorgabe.
            klon = og.git_lauf(["clone", "--branch", "main", p.install_url, geschwister],
                               p.ableitung["system_ort"], timeout=None)
        except (OSError, subprocess.SubprocessError) as exc:
            rest = ("; Anlage-Pfad bleibt zur Pruefung stehen: %s; Entfernen nur auf Hans' Wort" % geschwister
                    if os.path.lexists(geschwister) else "")
            raise AbgleichFehler("Klon fehlgeschlagen: %s%s" % (exc, rest)) from exc
        if klon.returncode:
            rest = ("; Anlage-Pfad bleibt zur Pruefung stehen: %s; Entfernen nur auf Hans' Wort" % geschwister
                    if os.path.lexists(geschwister) else "")
            raise AbgleichFehler("Klon fehlgeschlagen (Exit %d): %s%s"
                                 % (klon.returncode, klon.stderr.strip(), rest))
        rest, grund = installierte_pruefen(p, geschwister)
        if rest != "passt":
            raise AbgleichFehler("Installierte Kopie nach Klon: %s; Anlage-Pfad bleibt stehen: %s; "
                                 "Entfernen nur auf Hans' Wort" % (grund, geschwister))
        try:
            if os.path.lexists(pfad):
                raise FileExistsError("Ziel existiert inzwischen: %s" % pfad)
            os.rename(geschwister, pfad)
        except OSError as exc:
            raise AbgleichFehler("Abweichung beim Umbenennen: %s; Ziel bleibt unberuehrt; "
                                 "Anlage-Pfad bleibt stehen: %s; Entfernen nur auf Hans' Wort"
                                 % (exc, geschwister)) from exc
        schritte.append("%s: git clone --branch main (geprueft und umbenannt aus %s)" % (pfad, geschwister))
    return schritte


def protokoll(ziel: str, eintrag: dict) -> None:
    wurzel = pruefe_ziel(ziel)
    os.makedirs(wurzel, exist_ok=True)
    pfad = schreibpfad(wurzel, _PROTOKOLL)
    eintrag = dict(eintrag, zeit=datetime.datetime.now().isoformat(timespec="seconds"))
    with open(pfad, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(eintrag, ensure_ascii=True) + "\n")


# --- CLI ---------------------------------------------------------------------------------

def _repo_vorgabe() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def vorgabe_ziel(ort: str) -> str:
    """Ziel ohne `--ziel`: `<Zweck erzeugt>/ks_ort_abgleich` (Orts-Liste), ausserhalb des Hauptordners: ein Ziel im
    echten Hauptordner verweigert `pruefe_ziel`. Uebergang: Liegt nur der fruehere Ordner `<Ort>/ks_ort_abgleich`
    vor, bleibt es bei ihm (sonst waere `pruefen` rot und die Rueckweg-Sicherungen laegen getrennt); die Zeile dazu
    geht auf stderr, damit `--json` auf stdout lesbar bleibt. Ein gesetztes `KS_ORT_ERZEUGT` gilt immer."""
    neu = os.path.join(orte.zweck_ordner("erzeugt", ort=ort, anlegen=False), "ks_ort_abgleich")
    alt = os.path.join(ort, "ks_ort_abgleich")
    if not os.environ.get("KS_ORT_ERZEUGT") and os.path.isdir(alt) and not os.path.lexists(neu):
        print("Uebergang: Vorgabe bleibt %s, bis der Ordner nach %s verschoben ist" % (alt, neu), file=sys.stderr)
        return alt
    return neu


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("modus", choices=("pruefen", "erzeugen", "anwenden"))
    ap.add_argument("--ort", default=None, help="Soll-Ort; Vorgabe: KS_SYSTEM_ORT (wurzeln), sonst Lage des Hauptordners")
    ap.add_argument("--alt-ort", action="append", default=None, help="alter Ort fuer die Pruefung von ks-projekt.json (mehrfach)")
    ap.add_argument("--ziel", default=None, help="Ordner fuer erzeugte Dateien; Vorgabe: <Ort>/_sicherung/ks_ort_abgleich laut Orts-Liste (Zweck erzeugt)")
    ap.add_argument("--repo", default=None, help="Repo mit Code, Vorlagen UND Zeitplan; ohne --repo: Code vom Skript-Repo, Vorlagen vom Text-Ort, Zeitplan vom --ort-Hauptordner mit docs/worker, sonst Werkstatt")
    ap.add_argument("--hauptordner", default=None, help="nur Pruef-Gegenstand: muss dem aus --ort abgeleiteten Hauptordner entsprechen, sonst Abbruch")
    ap.add_argument("--codex-datei", default=None, help="Datei fuer den Codex-Trockenlauf (Vorgabe: System-Datei des Einrichters, nur gelesen)")
    quelle = ap.add_mutually_exclusive_group()
    quelle.add_argument("--aufgaben-abfragen", action="store_true",
                        help="registrierte KS-Aufgaben ohne Vorlage lesend aus dem Taskplaner holen (schtasks /query, schreibt nie)")
    quelle.add_argument("--aufgaben-xml-ordner", default=None,
                        help="statt Abfrage: Ordner mit <Name>.xml (Ausgabe von schtasks /query /tn <Name> /xml)")
    ap.add_argument("--ja-echt", action="store_true", help="anwenden auch gegen den echten Hauptordner (echter Umzug: #3517)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ks-bau-url", default=None, help="Herkunft des main-Klons; Testnaht fuer lokales bare-Repo")
    a = ap.parse_args(argv)
    try:
        repo = a.repo or _repo_vorgabe()
        ort = a.ort or wurzeln.systemorte().system_ort
        # erzeugen, pruefen und die No-op-Wiederholung ohne `--ziel` nutzen denselben Ordner.
        ziel = a.ziel or vorgabe_ziel(ort)
        abgeleitet = wurzeln.systemorte(system_ort=ort, env={}).hauptordner
        try:
            if a.repo is not None:
                zeitplan_repo = a.repo
            elif a.ort is not None and os.path.isdir(os.path.join(abgeleitet, 'docs', 'worker')):
                # Beim Umzug koennen die geerbten Einstellungen noch zum alten Ort zeigen.
                zeitplan_repo = worker_werte.werkstatt_wurzel(env={'KS_AUFTRAG_ORT': abgeleitet})
            else:
                zeitplan_repo = worker_werte.werkstatt_wurzel()
            vorlagen_repo = a.repo if a.repo is not None else worker_werte.text_wurzel(zeitplan_repo)
        except worker_werte.WorkerFehler as exc:
            raise AbgleichFehler(str(exc)) from exc
        alt = a.alt_ort or ab._alt_vorgabe()
        if a.hauptordner and os.path.normcase(os.path.abspath(a.hauptordner)) != os.path.normcase(os.path.abspath(abgeleitet)):
            # A11: genau EIN Orts-Schalter (`--ort`); `--hauptordner` ist nur noch Pruef-Gegenstand.
            raise AbgleichFehler("--hauptordner %s stimmt nicht mit dem aus --ort abgeleiteten Hauptordner %s ueberein"
                                 % (a.hauptordner, abgeleitet))
        registriert = (registrierte_abfragen() if a.aufgaben_abfragen
                       else registrierte_aus_ordner(a.aufgaben_xml_ordner) if a.aufgaben_xml_ordner else None)
        p = plane(ort, repo, alt=alt, codex_datei=a.codex_datei, registriert=registriert,
                  install_url=a.ks_bau_url, vorlagen_repo=vorlagen_repo, zeitplan_repo=zeitplan_repo)
        ergebnis = {"modus": a.modus, "ort": ort, "ziel": ziel, "vorlagen_repo": str(vorlagen_repo),
                    "ableitung": p.ableitung, "hinweise": p.hinweise,
                    "handgriffe": handgriffe(ort, ziel, vorlagen_namen(p), p.ableitung["hauptordner"],
                                             alt=alt[0] if alt else ALT_PLATZHALTER, registriert=p.registriert,
                                             schritt0=p.schritt0, mit_ort=_mit_ort(p)),
                    "schritt0": [{"pfad": x, "fremd": fr} for x, fr in p.schritt0],
                    "registriert_status": p.registriert_status,
                    "fremd": [{"projekt": f["projekt"], "grundkopie": bool(f["haupt"]), "werkstuecke": len(f["werkstuecke"])} for f in p.fremd],
                    "ks_projekt": ks_projekt_befunde(p, ort, alt)}
        code = 0
        if a.modus == "pruefen":
            abw, nm = abweichungen(p, ziel, ort, alt)
            ergebnis.update(abweichungen=abw, nicht_messbar=nm)
            code = 1 if abw else 0
        else:
            kopie = p.ableitung["installierte_kopie"]
            if og._unter(ziel, kopie) or og._unter(kopie, ziel):
                raise AbgleichFehler("--ziel und installierte Kopie duerfen sich nicht ueberlappen")
            if a.modus == "anwenden":
                _install_schutz(p, a.ja_echt)
                zustand, grund = installierte_pruefen(p)
                if zustand == "abweichung":
                    ergebnis.update(abweichungen=["Installierte Kopie %s: %s; bleibt unberuehrt" % (kopie, grund)])
                    if a.json:
                        print(json.dumps(ergebnis, ensure_ascii=True, indent=1))
                    else:
                        print(ergebnis["abweichungen"][0])
                    return 1
            geaendert = erzeuge(p, ziel)
            schritte = git_anwenden(p, a.ja_echt) if a.modus == "anwenden" else []
            ergebnis.update(geaendert=geaendert, git_schritte=schritte)
            protokoll(ziel, {"modus": a.modus, "ort": ort, "geaendert": geaendert, "git_schritte": schritte})
    except (AbgleichFehler, og.OrtGitFehler, wurzeln.WurzelFehler, orte.OrteFehler, ab.AussenFehler, OSError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(ergebnis, ensure_ascii=True, indent=1))
    else:
        print("Abgleich Modus=%s Ort=%s Ziel=%s Vorlagen=%s" % (a.modus, ort, ziel, vorlagen_repo))
        for k in ("abweichungen", "nicht_messbar", "geaendert", "git_schritte", "hinweise"):
            for z in ergebnis.get(k, []):
                print("%s: %s" % (k, z))
        print("\nHandgriff-Liste (nur Hans):\n" + handgriff_tabelle(ergebnis["handgriffe"]))
        print("OK" if code == 0 else "ABWEICHUNG: %d" % len(ergebnis["abweichungen"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
