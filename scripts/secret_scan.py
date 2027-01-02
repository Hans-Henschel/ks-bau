#!/usr/bin/env python3
"""SYS-03a Secret-Scan (Pre-Commit). Reine Stdlib, keine externe Abhaengigkeit.

Prueft nur die ZUM COMMIT angemeldeten, hinzugefuegten Zeilen (git diff --cached)
gegen Secret-Muster und blockiert den Commit (exit 1), wenn ein Secret auftaucht.

Guardrail, kein Tresor: 'git commit --no-verify' umgeht ihn bewusst.
Fail-closed: bei internem/Git-Fehler exit != 0 (kaputter Scanner != sauberer Commit).

v1-OUT (dokumentiert, kein stilles Limit): Shannon-Entropie, Base64-Entpacken,
Homoglyph-Vollnormalisierung, Mehrzeilen-Fenster, String-Konkatenation.
Detail/Genese: Spec `sys03a_secret_scan_spec.md` (Pfad in ALLOWLIST_PATHS).
"""
import hashlib
import importlib.util
import os
import re
import subprocess
import sys

_SKRIPTE_DIR = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)


def _lade_papier_pfade():
    """`papier_pfade` pfadgenau aus dem eigenen Ordner laden: der Scanner bleibt auch als
    `scripts.secret_scan` ladbar. Der Suchpfad der Importeure bekommt trotzdem den Skript-Ordner (siehe oben, fuer
    `start_hilfe`): die Fenster-Pruefung erkennt `verborgen_kwargs` nur ueber einen Modul-Import; `papier_pfade`
    bleibt davon unberuehrt pfadgenau geladen."""
    spec = importlib.util.spec_from_file_location(
        "_ks_lokal_papier_pfade_secret_scan",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "papier_pfade.py"))
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


# papier_pfade (nur os.path + re) statt wurzeln: der Commit-Riegel braucht den Namen, keinen Ort,
# und soll beim Laden keinen zusaetzlichen git-Aufruf ausfuehren.
papier_pfade = _lade_papier_pfade()

PRAGMA = "pragma: allowlist secret"

# Pfad-Allowlist: nur unsere eigenen Docs, die Beispiel-Muster im Klartext fuehren.
# Der Scanner selbst ist NICHT pauschal ausgenommen - siehe Pragma je Muster-Zeile.
ALLOWLIST_PATHS = {
    papier_pfade.VORHABEN_ROOT + "/_codex/sys03a_secret_scan_spec.md",   # repo-relativ (git diff)
    "docs/tech/SCRIPTS.md",
    # Der Katalog-Text liegt seit W2 (#2304) in Einzeldateien; nur dieser Abschnitt fuehrt die Beispiel-Muster.
    "docs/tech/scripts/2_secret_scan.md",
}

# (Name, kompiliertes Regex). Jede Zeile traegt das Pragma, damit der Scanner sich
# beim Scan seiner selbst nicht blockt (Selbstreferenz). 'GENERIC' wird gesondert
# mit Wert-Pruefung behandelt (Laerm-Unterdrueckung).
PATTERNS = [
    ("aws-access-key",      re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),                                                        # pragma: allowlist secret
    ("aws-secret-assign",   re.compile(r"(?i)\bAWS_(?:SECRET_ACCESS_KEY|SESSION_TOKEN)\b\s*[=:]\s*[\"']?[A-Za-z0-9/+=]{32,}")),    # pragma: allowlist secret
    # ghs_: neues zustandsloses Format ghs_APPID_JWT, ~520 Zeichen, Laenge variabel (GitHub-Changelog 2026-04-23 + 2026-10-02);
    # Zeichenvorrat nicht dokumentiert -> fail-closed Base64url-Obermenge [A-Za-z0-9_.-], Untergrenze 36 (altes Format), keine Obergrenze, kein End-\b.
    ("github-token",        re.compile(r"\bghs_[A-Za-z0-9_.-]{36,}|\bgh[pour]_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b")),   # pragma: allowlist secret
    ("openai-anthropic",    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}\b")),                                                    # pragma: allowlist secret
    ("google-api-key",      re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),                                                            # pragma: allowlist secret
    ("slack-token",         re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),                                                      # pragma: allowlist secret
    ("stripe-key",          re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}\b|\bwhsec_[A-Za-z0-9]{20,}\b")),                            # pragma: allowlist secret
    ("authorization-bearer",re.compile(r"(?i)\bauthorization\b\s*[:=]\s*[\"']?bearer\s+[A-Za-z0-9._~+/=-]{20,}")),                 # pragma: allowlist secret
    ("jwt",                 re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),                     # pragma: allowlist secret
    ("db-url-password",     re.compile(r"(?i)\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss)://[^:\s/@]+:[^@\s/]{3,}@")),  # pragma: allowlist secret
    ("gcp-service-account", re.compile(r"(?i)\"type\"\s*:\s*\"service_account\"|\"private_key_id\"\s*:\s*\"[a-f0-9]{32,40}\"|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.iam\.gserviceaccount\.com")),  # pragma: allowlist secret
    ("private-key-block",   re.compile(r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----|PuTTY-User-Key-File-\d+:")),  # pragma: allowlist secret
    ("provider-env-assign", re.compile(r"(?i)\b(?:OPENAI|ANTHROPIC|GOOGLE|GEMINI|FAL|REPLICATE|RUNWAY|KLING|TOPAZ|MAGNIFIC|SUPABASE|STRIPE|HUGGINGFACE|HF|AZURE|AWS|SENDGRID|TWILIO|DATABASE|REDIS|POSTGRES|KIE)_[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PWD)\b\s*=\s*[\"']?[^\"'\s#]{12,}")),  # pragma: allowlist secret
    ("replicate-token",     re.compile(r"\br8_[A-Za-z0-9]{32,}\b")),                                                              # pragma: allowlist secret
    ("huggingface-token",   re.compile(r"\bhf_[A-Za-z0-9]{30,}\b")),                                                              # pragma: allowlist secret
    ("supabase-token",      re.compile(r"\b(?:sbp_[A-Za-z0-9_=-]{20,}|sb_secret_[A-Za-z0-9_=-]{20,})\b")),                         # pragma: allowlist secret
    ("azure-secret",        re.compile(r"(?i)\b(?:AZURE_CLIENT_SECRET|AccountKey)\b\s*[=:]\s*[\"']?[A-Za-z0-9+/=]{30,}|\bSharedAccessSignature=.*\bsig=")),  # pragma: allowlist secret
    ("sendgrid-key",        re.compile(r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\b")),                                        # pragma: allowlist secret
    ("gitlab-npm-token",    re.compile(r"\b(?:glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{30,})\b")),                                 # pragma: allowlist secret
]

# Gesondert: generische Zuweisung. Nur blocken, wenn der WERT echt aussieht.
GENERIC = re.compile(r"(?i)\b(?:api[_-]?key|secret|token|access[_-]?key|auth|client[_-]?secret)\b\s*[=:]\s*[\"']([^\"']{16,})[\"']")  # pragma: allowlist secret
PLACEHOLDER = re.compile(r"(?i)(changeme|example|dummy|sample|fake|placeholder|your[_-]|xxx+|none|null|redacted|<[^>]+>|\.\.\.|\$\{|%\(|test[_-]?(?:key|token|secret))")  # pragma: allowlist secret
ZERO_WIDTH = re.compile("[" + "".join(map(chr, (0x200b,0x200c,0x200d,0x200e,0x200f,0x202a,0x202b,0x202c,0x202d,0x202e,0x2066,0x2067,0x2068,0x2069,0xfeff))) + "]")


def sh(args):
    """Git-Aufruf; wirft bei Fehler (fail-closed faengt es oben ab)."""
    res = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError("git fehlgeschlagen: %s\n%s" % (" ".join(args), res.stderr))
    return res.stdout


def staged_files():
    out = sh(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"])
    return [f for f in out.split("\0") if f]


def added_lines(path):
    """Liste (zeilennr_neu, text) der hinzugefuegten Zeilen einer Datei."""
    out = sh(["git", "diff", "--cached", "--unified=0", "--", path])
    result = []
    lineno = 0
    seen_hunk = False
    for ln in out.split("\n"):
        if ln.startswith("@@"):
            seen_hunk = True
            m = re.search(r"\+(\d+)", ln)
            lineno = int(m.group(1)) if m else lineno
            continue
        if not seen_hunk:
            continue  # diff/index/---/+++ Header ueberspringen
        if ln.startswith("+"):
            result.append((lineno, ln[1:]))
            lineno += 1
        # '-' (entfernt) und '\' (No newline) zaehlen NICHT in der neuen Datei
    return result


def looks_real(value):
    if len(value) < 20:
        return False
    if PLACEHOLDER.search(value):
        return False
    has_alpha = re.search(r"[A-Za-z]", value)
    has_digit = re.search(r"[0-9]", value)
    return bool(has_alpha and has_digit)


def mask(s):
    s = s.strip()
    if len(s) <= 8:
        return "****"
    return s[:4] + "..." + s[-4:]


def scan():
    findings = []
    pragma_skips = 0
    for path in staged_files():
        if path in ALLOWLIST_PATHS:
            continue
        for lineno, raw in added_lines(path):
            text = ZERO_WIDTH.sub("", raw)
            if PRAGMA in text:
                pragma_skips += 1
                continue
            for name, rx in PATTERNS:
                m = rx.search(text)
                if m:
                    findings.append((path, lineno, name, mask(m.group(0))))
            gm = GENERIC.search(text)
            if gm and looks_real(gm.group(1)):
                findings.append((path, lineno, "generic-assignment", mask(gm.group(1))))
    return findings, pragma_skips


def scan_text(text, source="text", immer_fenster=False):
    """STRENGER Secret-Scan ueber beliebigen Text (SYS-08-A: vor Extern-Send).

    Anders als scan() (Commit-Pruefung): KEIN Pragma-Skip, KEINE Pfad-Allowlist.
    Diese Klappen sind nur fuer Commit-Falsch-Alarme gedacht, NICHT als Freibrief,
    ein Secret an einen externen Dienst (z.B. OpenAI/Codex) zu senden. Die einzige
    bewusste Umgehung liegt beim Aufrufer (Adapter --allow-secrets), nicht hier.
    Nutzt dieselben PATTERNS/GENERIC wie die Commit-Pruefung (eine Muster-Quelle).

    Zwei Durchgaenge (Codex-Build-Review): (1) pro Zeile; (2) 2-Zeilen-Sliding-Window
    gegen zeilenuebergreifend gesplittete Tokens ('sk-ant-' am Zeilenende + Rest in
    der Folgezeile) — nur benannte PATTERNS, nur Treffer, die die Zeilen-Grenze
    ueberspannen (kein Doppel mit dem Per-Zeile-Pass).

    immer_fenster (SYS-REPO-RUNTIME-01 V4, Gegencheck-Runde 3 gpt-5.6-sol):
    Der Fenster-Pass lief bisher NUR, wenn der Zeilen-Pass leer blieb. Fuer den
    Commit-Riegel richtig (der Commit ist ohnehin blockiert), fuer einen
    BESTANDS-Scan ein Loch: ein einzelner Fehlalarm ueberspringt die
    Fenster-Pruefung komplett — wird der Fehlalarm dann triagiert, geht der Blob
    grün durch, obwohl ein zerrissenes echtes Secret nie geprueft wurde.
    Mit True laufen BEIDE Durchgaenge immer. Preis: dasselbe Secret kann doppelt
    gemeldet werden (normal + '-split'). Bewusst — doppelt gemeldet ist folgenlos,
    uebersehen nicht. Default False laesst pre-commit und cli_adapter unveraendert.

    Returns: Liste (source, lineno, name, masked).
    """
    findings = []
    lines = [ZERO_WIDTH.sub("", raw) for raw in text.splitlines()]
    for lineno, line in enumerate(lines, start=1):
        for name, rx in PATTERNS:
            m = rx.search(line)
            if m:
                findings.append((source, lineno, name, mask(m.group(0))))
        gm = GENERIC.search(line)
        if gm and looks_real(gm.group(1)):
            findings.append((source, lineno, "generic-assignment", mask(gm.group(1))))
    # Sliding-Window NUR wenn der Per-Zeile-Pass nichts fand (Codex-Re-Check): sonst
    # blockt der Prompt ohnehin schon, und das Zusammenkleben eines vollstaendigen
    # Tokens mit der Folgezeile erzeugt falsche/doppelte -split-Treffer.
    if immer_fenster or not findings:
        for i in range(len(lines) - 1):
            left = lines[i].rstrip()
            joined = left + lines[i + 1].lstrip()
            boundary = len(left)
            for name, rx in PATTERNS:
                for m in rx.finditer(joined):
                    # echter Grenz-Ueberspann: beginnt VOR und endet NACH der Grenze
                    # (m.end() exklusiv -> strikt > boundary, nicht ==)
                    if m.start() < boundary < m.end():
                        findings.append((source, i + 1, name + "-split", mask(m.group(0))))
    return findings


# ---------------------------------------------------------------------------
# SYS-REPO-RUNTIME-01 V4 — Bestands-Modus
#
# Warum ueberhaupt: scan() prueft nur den Commit-Vorraum (git diff --cached). Ein
# ARCHIV-Bestand laesst sich damit nicht pruefen. Hans-Entscheid E2: vor der
# Archivierung von ~1.800 Protokolldateien laeuft ein Scan ueber den Bestand.
#
# Der tragende Bau-Gedanke (gemessen 2026-08-05): alle 15 Arbeitskopien sind
# worktrees DESSELBEN Repos und teilen EINEN Objektspeicher. 22.847 Index-
# Eintraege ueber 14 Bereiche enthalten nur 1.954 verschiedene Inhalte (77 MB
# statt 933 MB), alle von hier lesbar. Der Scan liest deshalb Blobs lokal per
# `git cat-file` statt 14 Dateibaeume abzulaufen — gleiche Abdeckung, 12x weniger
# Arbeit, kein Zugriff auf fremde Arbeitsverzeichnisse, unabhaengig davon ob ein
# fremder Bereich gerade blockiert ist oder arbeitet.
#
# Vollstaendiger Entwurf inkl. der 9 eingearbeiteten Gegencheck-Einwaende:
# BAUPLAN_SYS-REPO-RUNTIME-01_teilA.md (Vorhaben-Archiv), "V4 · Bauentwurf".
# ---------------------------------------------------------------------------

BESTAND_KLASSEN = ("WEGWERF", "BLEIBT", "BETRIEB", "HAND")
TRIAGE_URTEILE = ("echt", "fehlalarm")
TRIAGE_AUFLOESUNGEN = ("geschwaerzt", "von_loeschliste_gestrichen")
TRIAGE_SPALTEN = ("blob", "zeile", "fundklasse", "urteil", "aufloesung",
                  "beleg", "begruendung")


class BestandsFehler(Exception):
    """Fail-closed: jeder Vertragsbruch bricht ab, nichts wird stillgeschwiegen.

    Die Meldung traegt NIE Fund-Inhalt — nur Blob-Kennung, Pfad, Fundklasse.
    """


def _git(args, cwd=None):
    """Git-Aufruf mit Rueckgabe (rc, stdout). Wirft NICHT — der Aufrufer riegelt."""
    import git_lesen
    res = subprocess.run(["git"] + args, cwd=cwd, capture_output=True,
                         text=True, encoding="utf-8", errors="replace", env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    return res.returncode, res.stdout, res.stderr


def _canon(pfad):
    return os.path.abspath(pfad).replace("\\", "/").rstrip("/")


ARBEITSBAUM_MARKE = "@arbeitsbaum"


def _blob_id(daten):
    """Git-Blob-Fingerabdruck eines Byte-Puffers — identisch zu `git hash-object`.

    Gegencheck-Runde 1 (gpt-5.6-sol), Blocker 2: Arbeitsbaum-Funde bekamen als
    Schluessel den Platzhalter '-'. Damit haette EINE fehlalarm-Zeile alle
    Arbeitsbaum-Funde derselben Zeile/Fundklasse in BELIEBIGEN anderen Dateien
    mit freigegeben. Ein echter Inhalts-Fingerabdruck macht den Schluessel wieder
    so eindeutig wie bei Index-Blobs.
    """
    return hashlib.sha1(b"blob %d\0" % len(daten) + daten).hexdigest()  # noqa: S324 - Git-Objekt-Hash fuer gespeicherte Fundschluessel, kein Passwort-Hash


def _aktueller_blob(bereich, dateipfad):
    """Fingerabdruck des Inhalts, der HEUTE an dieser Stelle liegt (oder None).

    Fuer '<bereich>@arbeitsbaum' die Datei auf der Platte, sonst der Index-Eintrag.
    """
    if bereich.endswith(ARBEITSBAUM_MARKE):
        echt = bereich[:-len(ARBEITSBAUM_MARKE)]
        voll = os.path.join(echt, dateipfad)
        if not os.path.isfile(voll):
            return None
        with open(voll, "rb") as fh:
            return _blob_id(fh.read())
    rc, out, _ = _git(["ls-files", "-s", "--", dateipfad], cwd=bereich)
    if rc != 0 or not out.strip():
        return None
    kopf = out.split("\t", 1)[0].split()
    return kopf[1] if len(kopf) >= 3 else None


def lade_bereiche(pfad, eigener_common_dir):
    """Bereichs-Liste einlesen (S6a).

    NICHT ueber pfadliste.py: das Werkzeug traegt repo-relative DATEI-Pfade und
    weist genau die Form ab, die eine Worktree-Wurzel hat — absoluter Pfad
    (pfadliste.py:153), Schluss-'/' (:169), '..' (:173). Ein Versuch waere beim
    ersten Aufruf gescheitert (Gegencheck-Runde 2, gpt-5.6-sol, nachgemessen).

    Eigener enger Vertrag: UTF-8, eine Zeile = eine absolute Worktree-Wurzel,
    Backslash -> Schraegstrich, Leerzeilen uebersprungen. Jeder Eintrag wird
    geprueft; die --git-common-dir-Pruefung BELEGT zur Laufzeit, dass der Bereich
    wirklich eine Arbeitskopie desselben Repos ist — die Annahme, auf der der
    ganze Blob-Ansatz ruht, wird damit je Lauf nachgewiesen statt geglaubt.
    """
    try:
        with open(pfad, encoding="utf-8-sig") as fh:
            roh = fh.read()
    except OSError as exc:
        raise BestandsFehler("Bereichs-Liste %r nicht lesbar: %s" % (pfad, exc))

    bereiche = []
    gesehen = set()
    for nr, zeile in enumerate(roh.split("\n"), start=1):
        text = zeile.strip().replace("\\", "/")
        if not text:
            continue
        ort = "%s:%d" % (pfad, nr)
        if not os.path.isdir(text):
            raise BestandsFehler("%s — %r ist kein Verzeichnis." % (ort, text))
        rc, out, _ = _git(["rev-parse", "--show-toplevel"], cwd=text)
        if rc != 0:
            raise BestandsFehler("%s — %r ist kein Git-Arbeitsbaum." % (ort, text))
        rc, common, _ = _git(["rev-parse", "--path-format=absolute",
                              "--git-common-dir"], cwd=text)
        if rc != 0:
            raise BestandsFehler(
                "%s — gemeinsamer Objektspeicher von %r nicht ermittelbar." % (ort, text))
        if _canon(common.strip()) != eigener_common_dir:
            raise BestandsFehler(
                "%s — %r gehoert zu einem ANDEREN Repo (%s statt %s). Der "
                "Blob-Ansatz traegt nur innerhalb eines Objektspeichers."
                % (ort, text, _canon(common.strip()), eigener_common_dir))
        schluessel = _canon(text)
        if schluessel in gesehen:
            raise BestandsFehler("%s — Bereich %r doppelt." % (ort, text))
        gesehen.add(schluessel)
        bereiche.append(text.rstrip("/"))

    if not bereiche:
        raise BestandsFehler("Bereichs-Liste %r ist leer." % pfad)
    return bereiche


def sammle_eintraege(bereiche, praefix):
    """Index-Eintraege aller Bereiche einsammeln -> {blob: [(bereich, pfad), ...]}.

    Riegel gegen 'gruen, weil nichts geprueft wurde' (S6c, Gegencheck-Runde 2):
    `git ls-files -- <praefix>/gibt_es_nicht` liefert 0 Eintraege mit Erfolgs-Code
    (selbst nachgemessen). Ein Tippfehler im Praefix waere ohne diesen Riegel ein
    gruener Lauf gewesen. Deshalb: 0 Eintraege in EINEM Bereich = Abbruch.
    """
    karte = {}
    eintraege_gesamt = 0
    for bereich in bereiche:
        rc, out, err = _git(["ls-files", "-s", "--", praefix], cwd=bereich)
        if rc != 0:
            raise BestandsFehler("ls-files in %r fehlgeschlagen: %s" % (bereich, err.strip()))
        n = 0
        for zeile in out.split("\n"):
            if not zeile.strip():
                continue
            kopf, _, dateipfad = zeile.partition("\t")
            teile = kopf.split()
            if len(teile) < 3:
                raise BestandsFehler(
                    "unlesbarer ls-files-Eintrag in %r: %r" % (bereich, zeile))
            blob = teile[1]
            karte.setdefault(blob, []).append((bereich, dateipfad))
            n += 1
        if n == 0:
            raise BestandsFehler(
                "Bereich %r hat 0 Eintraege unter %r. Entweder ist das Praefix "
                "falsch geschrieben oder der Bereich ist der falsche — still "
                "uebersprungen wird hier nichts." % (bereich, praefix))
        eintraege_gesamt += n

    if not karte:
        raise BestandsFehler("Keine Blobs gefunden — nichts zu pruefen ist kein Ergebnis.")
    return karte, eintraege_gesamt


def sammle_arbeitsbaum(bereiche, praefix):
    """Versionierte, aber im Arbeitsbaum GEAENDERTE Dateien (S8.1b).

    Der Objektspeicher kennt nur die eingetragene Fassung. Gemessen 2026-08-05:
    genau 1 solche Datei im Pruefbereich. Weil es so wenige sind, werden
    sie mitgeprueft statt als Grenze weggeschrieben.
    Liest mit `-z` (NUL-getrennt). Gegencheck-Runde 1 (gpt-5.6-sol), Blocker 3:
    die Textform quotet Pfade mit Nicht-ASCII-Zeichen im C-Stil (core.quotePath).
    Ein selbstgebautes Entfernen der Anfuehrungszeichen dekodiert das NICHT — die
    Datei waere als nicht existent behandelt und STILL uebersprungen worden, bei
    weiterhin moeglichem Exit 0. Mit -z gibt es kein Quoting.

    Rueckgabe: Liste (bereich, pfad, text, blob_id).
    """
    treffer = []
    for bereich in bereiche:
        rc, out, err = _git(["status", "--porcelain", "-z", "--untracked-files=no",
                             "--", praefix], cwd=bereich)
        if rc != 0:
            raise BestandsFehler("status in %r fehlgeschlagen: %s" % (bereich, err.strip()))
        felder = out.split("\0")
        i = 0
        while i < len(felder):
            eintrag = felder[i]
            i += 1
            if len(eintrag) < 4:
                continue
            status, dateipfad = eintrag[:2], eintrag[3:]
            if "R" in status or "C" in status:
                # Umbenennung/Kopie: der Quellpfad folgt als EIGENES NUL-Feld.
                # Geprueft wird der Zielpfad (= dieses Feld), die Quelle wird
                # uebersprungen, nicht als weiterer Eintrag missverstanden.
                i += 1
            voll = os.path.join(bereich, dateipfad)
            if not os.path.isfile(voll):                 # geloescht: nichts zu lesen
                continue
            try:
                with open(voll, "rb") as fh:
                    roh = fh.read()
            except OSError as exc:
                raise BestandsFehler(
                    "Arbeitsbaum-Datei %s/%s nicht lesbar: %s" % (bereich, dateipfad, exc))
            treffer.append((bereich, dateipfad, roh.decode("utf-8", "replace"),
                            _blob_id(roh)))
    return treffer


def lies_blobs(hashes):
    """Blob-Inhalte per `git cat-file --batch` -> {blob: text}.

    Dekodiert IMMER mit errors='replace' (S4a): im Pruefbereich liegen 42
    PNG-Eintraege (.gitattributes:11 fuehrt *.png als binary). Ein harter
    Dekodierfehler wuerde den Vollscan dauerhaft blockieren — mit 'replace' kann
    er gar nicht auftreten. Binaeres wird MITGEPRUEFT, nicht uebersprungen: ein
    Secret in Bild-Metadaten steht als ASCII drin.
    Grenze, ehrlich: was 'replace' zerstoert, ist weg (z.B. UTF-16-Ablage).
    """
    if not hashes:
        raise BestandsFehler("Keine Blobs zu lesen.")
    eingabe = ("\n".join(hashes) + "\n").encode("ascii")
    res = subprocess.run(["git", "cat-file", "--batch"], input=eingabe,
                         capture_output=True)
    if res.returncode != 0:
        raise BestandsFehler("cat-file fehlgeschlagen: %s"
                             % res.stderr.decode("utf-8", "replace").strip())

    inhalte = {}
    binaer = 0
    daten = res.stdout
    pos = 0
    for erwartet in hashes:
        ende = daten.find(b"\n", pos)
        if ende < 0:
            raise BestandsFehler("cat-file-Strom bricht bei %s ab." % erwartet)
        kopf = daten[pos:ende].decode("ascii", "replace").split()
        if len(kopf) < 3 or kopf[1] != "blob":
            raise BestandsFehler(
                "Blob %s nicht lesbar (%s) — fail-closed, nicht '0 Funde'."
                % (erwartet, " ".join(kopf) or "leer"))
        groesse = int(kopf[2])
        start = ende + 1
        roh = daten[start:start + groesse]
        if b"\0" in roh[:8000]:
            binaer += 1
        inhalte[kopf[0]] = roh.decode("utf-8", "replace")
        pos = start + groesse + 1                        # +1 = Trenn-Newline
    return inhalte, binaer


def lade_triage(pfad):
    """Triage-Liste einlesen -> {(blob, zeile, fundklasse): zeile_dict}.

    Kein Pfad = keine Triage (leere Menge). Jede Zeile muss vollstaendig sein;
    eine Zeile ohne Begruendung ist UNGUELTIG und bricht ab — nicht 'gilt
    trotzdem'. Damit kostet Wegklicken genauso viel Tipparbeit wie ein ehrlicher
    Satz, und beides steht mit Autor in der Git-Historie.
    """
    if not pfad:
        return {}
    if not os.path.isfile(pfad):
        raise BestandsFehler("Triage-Liste %r fehlt." % pfad)
    with open(pfad, encoding="utf-8-sig") as fh:
        roh = fh.read()

    eintraege = {}
    for nr, zeile in enumerate(roh.split("\n"), start=1):
        text = zeile.rstrip("\r")
        if not text.strip() or text.lstrip().startswith("#"):
            continue
        felder = text.split("\t")
        ort = "%s:%d" % (pfad, nr)
        if felder[0].strip() == "blob":                  # Kopfzeile
            continue
        if len(felder) != len(TRIAGE_SPALTEN):
            raise BestandsFehler(
                "%s — %d Spalten statt %d (%s)."
                % (ort, len(felder), len(TRIAGE_SPALTEN), " · ".join(TRIAGE_SPALTEN)))
        d = dict(zip(TRIAGE_SPALTEN, (f.strip() for f in felder)))
        if d["urteil"] not in TRIAGE_URTEILE:
            raise BestandsFehler("%s — urteil %r ist weder %s."
                                 % (ort, d["urteil"], " noch ".join(TRIAGE_URTEILE)))
        if not d["begruendung"]:
            raise BestandsFehler(
                "%s — Begruendung fehlt. Eine Triage-Zeile ohne Grund ist "
                "ungueltig; sie gilt NICHT trotzdem." % ort)
        if d["urteil"] == "echt":
            if d["aufloesung"] not in TRIAGE_AUFLOESUNGEN:
                raise BestandsFehler(
                    "%s — urteil 'echt' braucht eine aufloesung aus %s "
                    "(Bauplan: genau zwei Wege, kein dritter)."
                    % (ort, " | ".join(TRIAGE_AUFLOESUNGEN)))
            if d["aufloesung"] == "geschwaerzt" and not d["beleg"]:
                raise BestandsFehler(
                    "%s — 'geschwaerzt' ohne Beleg-Fingerabdruck der "
                    "Ersatzfassung ist eine Behauptung, kein Nachweis." % ort)
        else:
            if d["aufloesung"]:
                raise BestandsFehler(
                    "%s — 'fehlalarm' traegt keine aufloesung." % ort)
        try:
            schluessel = (d["blob"], int(d["zeile"]), d["fundklasse"])
        except ValueError:
            raise BestandsFehler("%s — zeile %r ist keine Zahl." % (ort, d["zeile"]))
        # Code-Gegencheck Runde 3 (gpt-5.6-sol): ein doppelter Schluessel
        # ueberschrieb still den frueheren Eintrag. Die Liste schreibt ein Mensch
        # von Hand waehrend er sich durch ~900 Berichtszeilen arbeitet — eine
        # versehentlich kopierte Zeile ist Alltag, und ein spaeteres 'fehlalarm'
        # haette ein frueheres 'echt' lautlos freigegeben.
        if schluessel in eintraege:
            raise BestandsFehler(
                "%s — Schluessel (%s, %s, %s) steht schon in Zeile %s. Doppelte "
                "Eintraege werden NICHT stillschweigend zusammengefasst: der "
                "zweite wuerde den ersten verdecken."
                % (ort, d["blob"][:12], d["zeile"], d["fundklasse"],
                   eintraege[schluessel]["_zeile_nr"]))
        d["_zeile_nr"] = nr
        eintraege[schluessel] = d
    return eintraege


def lade_klassifikation(pfad):
    """A0-Klassifikationsliste -> {pfad: klasse}. Ohne sie ist die Aufloesung
    'von_loeschliste_gestrichen' NICHT belegbar (dann Abbruch beim Pruefen).

    Code-Gegencheck Runde 2 — von BEIDEN Pruefern unabhaengig gefunden: die
    Vorfassung las fail-OPEN. Sie nahm jede zweite Spalte ungeprueft, uebersprang
    verkuerzte Zeilen still, und die Pruefung verglich nur auf exakt 'WEGWERF'.
    Folge: Kleinschreibung ('wegwerf'), eine erfundene Klasse oder eine kaputte
    Zeile galten als 'nicht mehr WEGWERF' und machten die Streichung gruen, ohne
    dass sie belegt war. BESTAND_KLASSEN war definiert und ungenutzt.
    Jetzt: jede Zeile muss vollstaendig und die Klasse bekannt sein, sonst Abbruch.
    """
    if not pfad:
        return None
    if not os.path.isfile(pfad):
        raise BestandsFehler("Klassifikationsliste %r fehlt." % pfad)
    karte = {}
    with open(pfad, encoding="utf-8-sig") as fh:
        for nr, zeile in enumerate(fh, start=1):
            text = zeile.rstrip("\n").rstrip("\r")
            if not text.strip() or text.lstrip().startswith("#"):
                continue
            felder = text.split("\t")
            ort = "%s:%d" % (pfad, nr)
            if felder[0].strip() == "pfad":                     # Kopfzeile
                continue
            if len(felder) < 2:
                raise BestandsFehler(
                    "%s — Zeile hat weniger als 2 Spalten (pfad\\tklasse). Eine "
                    "unlesbare Zeile wird NICHT uebersprungen: sie wuerde den "
                    "Pfad als 'nicht mehr WEGWERF' erscheinen lassen." % ort)
            klasse = felder[1].strip()
            if klasse not in BESTAND_KLASSEN:
                raise BestandsFehler(
                    "%s — unbekannte Klasse %r (bekannt: %s). Eine unbekannte "
                    "Klasse ist kein Beleg fuer eine Streichung."
                    % (ort, klasse, " | ".join(BESTAND_KLASSEN)))
            dateipfad = felder[0].strip()
            if dateipfad in karte and karte[dateipfad] != klasse:
                raise BestandsFehler(
                    "%s — Pfad %r steht schon mit Klasse %r in der Liste. Welche "
                    "gilt, wird nicht geraten." % (ort, dateipfad, karte[dateipfad]))
            karte[dateipfad] = klasse
    if not karte:
        raise BestandsFehler("Klassifikationsliste %r enthaelt keine Zeile." % pfad)
    return karte


def pruefe_schwaerzung(original, ersatz, fundzeilen):
    """Ist `ersatz` die geschwaerzte Fassung von `original` — oder nur irgendein
    sauberer Text?

    Code-Gegencheck Runde 1, Blocker 1: es genuegte IRGENDEIN fundfreier Blob.
    Runde 2 zeigte, dass der erste Fix zu weit ging: er verlangte, dass die
    Fundstelle im Baum bereits ersetzt ist — dann traegt der Index den belasteten
    Blob aber gar nicht mehr, es gibt keinen Fund mehr, und die Regel war ein
    TOTES Gruen. Ein unerreichbarer Gruen-Zustand ist derselbe Fehler wie ein
    falsches Gruen (KS-Regel: 'Gruen muss erreichbar sein').

    Der Bauplan (Zeilen 1094-1099) meint mit 'geschwaerzte Archivfassung liegt
    vor', dass die Datei auf der Loeschliste BLEIBT und ins Archiv eine bereinigte
    Fassung wandert. Die Fundstelle im Baum bleibt also stehen — sie wird ohnehin
    geloescht. Pruefbar ist damit genau eines: dass der Ersatz WIRKLICH aus dem
    Original hervorgeht und nur an den Fundstellen abweicht.

    Returns: (ok, grund)
    """
    o = original.split("\n")
    e = ersatz.split("\n")
    if len(o) != len(e):
        return False, ("Ersatzfassung hat %d Zeilen statt %d — das ist ein anderer "
                       "Text, keine Schwaerzung" % (len(e), len(o)))
    abweichend = {i + 1 for i, (a, b) in enumerate(zip(o, e)) if a != b}
    if not abweichend:
        return False, "Ersatzfassung ist mit dem Original identisch — nichts geschwaerzt"
    fremd = sorted(abweichend - set(fundzeilen))
    if fremd:
        return False, ("Ersatzfassung aendert Zeile(n) ohne Fund: %s — eine "
                       "Schwaerzung fasst nur die Fundstellen an"
                       % ", ".join(str(z) for z in fremd[:5]))
    nicht_angefasst = sorted(set(fundzeilen) - abweichend)
    if nicht_angefasst:
        return False, ("Fundzeile(n) unveraendert geblieben: %s"
                       % ", ".join(str(z) for z in nicht_angefasst[:5]))

    # Zeilenweiser Abgleich allein reicht NICHT: bei einer einzeiligen Datei
    # erfuellt jeder beliebige fremde Text die Bedingung (eigener Test hat es
    # gezeigt). Deshalb wird die Fundzeile selbst gebunden: alles VOR und NACH
    # der Fundstelle muss woertlich stehen bleiben, geschwaerzt wird nur der Fund.
    # Genommen wird die ENGSTE passende Musterstelle — sie laesst am meisten
    # Kontext stehen und macht die Pruefung damit am schaerfsten.
    for zeilennr in sorted(fundzeilen):
        if zeilennr > len(o):
            continue
        alt, neu = o[zeilennr - 1], e[zeilennr - 1]
        spanne = _engste_fundstelle(alt)
        if spanne is None:                     # Fund kam aus dem Zwei-Zeilen-Fenster
            continue                           # -> keine Spanne in dieser Zeile
        start, ende = spanne
        vorher, nachher = alt[:start], alt[ende:]
        if not (neu.startswith(vorher) and neu.endswith(nachher)):
            return False, ("Zeile %d wurde ganz ersetzt statt geschwaerzt — der "
                           "Text um die Fundstelle herum steht nicht mehr da"
                           % zeilennr)
    return True, ""


def _engste_fundstelle(zeile):
    """Kuerzeste Musterstelle in einer Zeile -> (start, ende) oder None.

    Die kuerzeste, weil sie den meisten Kontext stehen laesst: 'AWS_KEY = AKIA…'
    trifft sowohl provider-env-assign (ganze Zeile) als auch aws-access-key (nur
    der Schluessel). Nimmt man die ganze Zeile, ist ringsum nichts zu erhalten und
    die Pruefung liefe leer.
    """
    beste = None
    text = ZERO_WIDTH.sub("", zeile)
    for _name, rx in PATTERNS:
        for m in rx.finditer(text):
            if beste is None or (m.end() - m.start()) < (beste[1] - beste[0]):
                beste = (m.start(), m.end())
    gm = GENERIC.search(text)
    if gm and looks_real(gm.group(1)):
        spanne = gm.span(1)
        if beste is None or (spanne[1] - spanne[0]) < (beste[1] - beste[0]):
            beste = spanne
    return beste


def pruefe_aufloesung(eintrag, fund_blob, fundstellen, klassifikation,
                      original_text=None, fundzeilen=()):
    """Belegt die Triage-Aufloesung — oder nicht (V4-E2, Hans 2026-08-05).

    Der Einwand aus Plan-Gegencheck-Runde 4 (gpt-5.6-sol) woertlich: 'Ein Textfeld
    kann derzeit "erledigt" behaupten und die Archivierung freigeben, obwohl das
    Geheimnis weiterhin unveraendert kopiert oder geloescht wuerde.' Beide
    erlaubten Aufloesungen sind maschinell pruefbar — also werden sie geprueft.

    Returns: (ok: bool, grund: str)
    """
    if eintrag["aufloesung"] == "geschwaerzt":
        beleg = eintrag["beleg"]
        rc, _, _ = _git(["cat-file", "-e", beleg + "^{blob}"])
        if rc != 0:
            return False, "Ersatzfassung %s existiert nicht" % beleg
        inhalte, _ = lies_blobs([beleg])
        rest = scan_text(inhalte[beleg], source=beleg, immer_fenster=True)
        if rest:
            return False, ("Ersatzfassung %s ist selbst nicht fundfrei (%d Treffer)"
                           % (beleg, len(rest)))

        if beleg == fund_blob:
            return False, "Beleg IST die belastete Fassung"
        if original_text is None:
            return False, "Originaltext zum Fund nicht verfuegbar — nicht pruefbar"
        return pruefe_schwaerzung(original_text, inhalte[beleg], fundzeilen)

    # von_loeschliste_gestrichen
    if klassifikation is None:
        raise BestandsFehler(
            "Aufloesung 'von_loeschliste_gestrichen' verlangt die "
            "A0-Klassifikationsliste (--klassifikation). Ohne sie ist sie nicht "
            "belegbar — 'gilt trotzdem' gibt es hier nicht.")
    # Fail-closed in BEIDE Richtungen (Code-Gegencheck Runde 2): ein Pfad, der in
    # der Klassifikation gar nicht auftaucht, ist NICHT gestrichen — er ist
    # unbekannt. Unbekannt als Beleg zu werten waere genau das fail-open, das
    # beide Pruefer gefunden haben.
    offen = []
    for _bereich, dateipfad in fundstellen:
        klasse = klassifikation.get(dateipfad)
        if klasse is None:
            offen.append("%s steht gar nicht in der Klassifikation" % dateipfad)
        elif klasse == "WEGWERF":
            offen.append("%s steht weiter als WEGWERF" % dateipfad)
    if offen:
        return False, "; ".join(sorted(set(offen))[:3])
    return True, ""


def cmd_bestand(argv):
    """Bestands-Geheimnis-Scan ueber alle Bereiche der T0-Liste."""
    import argparse
    import wurzeln  # spaet: leichter stdlib-Import (E5d-3 #1399)
    _PFAD_PRAEFIX_VORGABE = wurzeln.RUNTIME_ORDNER + "/temp_reports"
    p = argparse.ArgumentParser(
        prog="secret_scan.py bestand",
        description="Geheimnis-Scan ueber den versionierten Bestand aller "
                    "Bereiche der T0-Liste (SYS-REPO-RUNTIME-01 V4).")
    p.add_argument("--bereiche", required=True,
                   help="Datei mit je einer absoluten Worktree-Wurzel pro Zeile")
    p.add_argument("--out", required=True, help="Bericht (TSV)")
    p.add_argument("--triage", default="", help="Triage-Liste (TSV), optional")
    p.add_argument("--klassifikation", default="",
                   help="A0-Klassifikationsliste (TSV) — noetig fuer die "
                        "Aufloesung 'von_loeschliste_gestrichen'")
    p.add_argument("--pfad-praefix", default=_PFAD_PRAEFIX_VORGABE,
                   help="Pruefbereich (Vorgabe: %s)" % _PFAD_PRAEFIX_VORGABE)
    a = p.parse_args(argv)

    rc, common, err = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if rc != 0:
        raise BestandsFehler("eigener Objektspeicher nicht ermittelbar: %s" % err.strip())
    eigener = _canon(common.strip())

    bereiche = lade_bereiche(a.bereiche, eigener)
    karte, eintraege_gesamt = sammle_eintraege(bereiche, a.pfad_praefix)
    hashes = sorted(karte)
    sys.stderr.write("bestands-scan: %d Bereich(e) · %d Index-Eintrag/-Eintraege · "
                     "%d eindeutige Fassung(en)\n"
                     % (len(bereiche), eintraege_gesamt, len(hashes)))

    inhalte, binaer = lies_blobs(hashes)
    if len(inhalte) != len(hashes):
        raise BestandsFehler("nur %d von %d Blobs gelesen — fail-closed."
                             % (len(inhalte), len(hashes)))

    triage = lade_triage(a.triage)
    klassifikation = lade_klassifikation(a.klassifikation)

    # (bereich, pfad, zeile, fundklasse, blob)
    funde = []
    for blob in hashes:
        for _, zeilennr, name, _masked in scan_text(inhalte[blob], source=blob,
                                                    immer_fenster=True):
            for bereich, dateipfad in karte[blob]:
                funde.append((bereich, dateipfad, zeilennr, name, blob))

    arbeitsbaum = sammle_arbeitsbaum(bereiche, a.pfad_praefix)
    for bereich, dateipfad, text, blob_id in arbeitsbaum:
        inhalte.setdefault(blob_id, text)
        for _, zeilennr, name, _masked in scan_text(text, source=dateipfad,
                                                    immer_fenster=True):
            funde.append((bereich + ARBEITSBAUM_MARKE, dateipfad, zeilennr,
                          name, blob_id))
    funde.sort()

    # Code-Gegencheck Runde 2 (gpt-5.6-sol): der Arbeitsbaum wurde einmal
    # eingesammelt und danach nicht mehr angesehen. Eine Datei, die waehrend des
    # Laufs geaendert wird, bliebe ungescannt — und Exit 0 waere weiter moeglich.
    # Zweiter Blick nach dem Scan; jede Abweichung ist ein Abbruch, kein Hinweis.
    for bereich, dateipfad, _text, blob_id in arbeitsbaum:
        jetzt = _aktueller_blob(bereich + ARBEITSBAUM_MARKE, dateipfad)
        if jetzt != blob_id:
            raise BestandsFehler(
                "%s/%s hat sich waehrend des Laufs geaendert (%s -> %s). Der "
                "Scan beschreibt einen Stand, den es nicht mehr gibt — "
                "wiederholen." % (bereich, dateipfad, blob_id[:12],
                                  (jetzt or "geloescht")[:12]))

    # Fundzeilen je Blob — die Schwaerzungs-Pruefung braucht sie vollstaendig,
    # sonst wuerde eine Ersatzfassung, die eine ANDERE Fundzeile stehen laesst,
    # als saubere Schwaerzung durchgehen.
    zeilen_je_blob = {}
    for _b, _p, zeilennr, _n, blob in funde:
        zeilen_je_blob.setdefault(blob, set()).add(zeilennr)

    offen = []
    for bereich, dateipfad, zeilennr, name, blob in funde:
        eintrag = triage.get((blob, zeilennr, name))
        if eintrag is None:
            offen.append((bereich, dateipfad, zeilennr, name, "nicht triagiert"))
            continue
        if eintrag["urteil"] == "fehlalarm":
            continue
        fundstellen = karte.get(blob) or [(bereich, dateipfad)]
        ok, grund = pruefe_aufloesung(eintrag, blob, fundstellen, klassifikation,
                                      original_text=inhalte.get(blob),
                                      fundzeilen=zeilen_je_blob.get(blob, ()))
        if not ok:
            offen.append((bereich, dateipfad, zeilennr, name, grund))

    bytes_gesamt = sum(len(t.encode("utf-8", "replace")) for t in inhalte.values())
    # Der Summen-Fingerabdruck bindet den Bericht an ALLES Gepruefte — inkl. der
    # Arbeitsbaum-Fassungen (Code-Gegencheck Runde 2: vorher nur Index-Blobs).
    gebunden = sorted(set(hashes) | {b for _x, _y, _z, b in arbeitsbaum})
    summen = hashlib.sha256("\n".join(gebunden).encode("ascii")).hexdigest()
    zeilen = [
        "# SYS-REPO-RUNTIME-01 V4 — Bestands-Geheimnis-Scan",
        "# bereiche\t%d" % len(bereiche),
        "# index_eintraege\t%d" % eintraege_gesamt,
        "# eindeutige_blobs\t%d" % len(hashes),
        "# binaer_gelesen\t%d" % binaer,
        "# bytes\t%d" % bytes_gesamt,
        "# blob_summe\t%s" % summen,
        "# funde\t%d" % len(funde),
        "# offen\t%d" % len(offen),
        "#",
        "# blob_summe bindet diesen Bericht an genau die geprueften Fassungen.",
        "# T2 vergleicht die archivierte Blob-Menge dagegen; weicht sie ab, ist",
        "# der Scan veraltet und wird wiederholt (S4b).",
        "# Der Bericht traegt KEINEN Fund-Wert — nur den Fundort.",
        "\t".join(("bereich", "pfad", "zeile", "fundklasse", "blob")),
    ]
    for bereich, dateipfad, zeilennr, name, blob in funde:
        zeilen.append("\t".join((bereich, dateipfad, str(zeilennr), name, blob)))
    verzeichnis = os.path.dirname(os.path.abspath(a.out))
    if verzeichnis and not os.path.isdir(verzeichnis):
        os.makedirs(verzeichnis)
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(zeilen) + "\n")

    sys.stderr.write("bestands-scan: %d Treffer, davon %d offen · Bericht: %s\n"
                     % (len(funde), len(offen), a.out))
    if offen:
        sys.stderr.write("\nOFFEN — Archivierung blockiert:\n")
        for bereich, dateipfad, zeilennr, name, grund in offen[:20]:
            sys.stderr.write("  %s/%s:%s  [%s]  %s\n"
                             % (bereich, dateipfad, zeilennr, name, grund))
        if len(offen) > 20:
            sys.stderr.write("  … und %d weitere (vollstaendig im Bericht)\n"
                             % (len(offen) - 20))
        return 2
    return 0


def main():
    if sys.argv[1:] in (["--help"], ["-h"]):
        print("secret_scan.py [bestand [Optionen]]\n"
              "Ohne Argument: Commit-Riegel; bestand --help: Bestands-Scan.")
        return 0
    if len(sys.argv) > 1:
        if sys.argv[1] != "bestand":
            sys.stderr.write("secret-scan: unbekannter Unterbefehl %r "
                             "(bekannt: bestand; ohne Argument = Commit-Riegel)\n"
                             % sys.argv[1])
            return 1
        try:
            return cmd_bestand(sys.argv[2:])
        except BestandsFehler as exc:                    # fail-closed, ohne Fund-Wert
            sys.stderr.write("bestands-scan: ABBRUCH -> %s\n" % exc)
            return 1
        except SystemExit:
            raise
        except Exception as exc:                         # fail-closed
            sys.stderr.write("bestands-scan: interner Fehler (%s: %s) -> Abbruch.\n"
                             % (type(exc).__name__, exc))
            return 1

    try:
        findings, pragma_skips = scan()
    except Exception as exc:  # fail-closed
        sys.stderr.write("secret-scan: interner Fehler -> Commit blockiert (fail-closed).\n%s\n" % exc)
        return 1
    if pragma_skips:
        sys.stderr.write("secret-scan: %d Zeile(n) per Inline-Pragma uebersprungen.\n" % pragma_skips)
    if findings:
        sys.stderr.write("\nsecret-scan: moegliche Secrets in den angemeldeten Aenderungen -> Commit BLOCKIERT:\n")
        for path, lineno, name, masked in findings:
            sys.stderr.write("  %s:%s  [%s]  %s\n" % (path, lineno, name, masked))
        sys.stderr.write("\nEcht? -> Secret entfernen (nie committen). Falsch-Alarm? -> Zeile mit '# %s' markieren\n" % PRAGMA)
        sys.stderr.write("oder (bewusst, selten): 'git commit --no-verify'.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
