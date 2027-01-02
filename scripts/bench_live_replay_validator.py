"""bench_live_replay_validator.py — read-only Replay-Validator der Hash-Kette
(W-SBL-2, Panel-Sieger P3; Haertung P1-2/P1-3/P1-4/P1-5/P2-6, Codex-Review
2026-07-23).

Liest ALLE Monatsdateien im Lager, rechnet `event_hash`/`previous_event_hash`
nach (`bench_live_schema.compute_event_hash`) und meldet JEDEN Bruch mit
exakter Fundstelle. Schreibt NIE ins Lager (kein File-Open im "a"/"w"-Modus
auf eine JSONL-Datei) — analog zur Musterreinheit von
`bench_live_plan_import.py` (ein Modul = eine Verantwortlichkeit).

Rekorder-Mantra gilt auch hier: Quittungsstelle, nicht Richter. Kein
automatisches Reparieren, keine Bewertung — nur Befund.

Ehrlichkeit (bench_live_schema.py Docstring "Hash-Kette"): die Kette macht
Manipulation ERKENNBAR, nicht UNMOEGLICH — wer Schreibzugriff auf die JSONL-
Datei hat, kann grundsaetzlich die gesamte nachfolgende Kette neu berechnen.

Kettenrekonstruktion (Haertung P1-2, Regression 2026-07-23): die Kette wird
durch die `previous_event_hash`-VERKETTUNG selbst rekonstruiert (Genesis ->
Nachfolger ueber Hash-Links), NICHT durch Datei-Sortierung + Zeilenreihenfolge.
Ein Ereignis landet in der Monatsdatei, die zu SEINEM `datum`-Feld passt
(bench_live_record.append_event), nicht zwingend in der zuletzt gescannten
Datei — ein rueckdatierter, aber gueltiger Import (z.B. ein Juli-Ereignis
NACH einem bereits geschriebenen August-Ereignis) darf nicht als Bruch
erscheinen, nur weil die Juli-Datei alphabetisch vor der August-Datei steht.

Cutover (Haertung P1-3): NICHT mehr "erstes Ereignis mit event_hash" als
impliziter Umschaltpunkt, sondern ein FESTER Anker
(`schema.GENESIS_CUTOVER_EVENT_COUNT`, Default-Parameter `cutover_count`
dieses Moduls) — genau diese Anzahl ungehashter Zeilen (in Datei-Scan-
Reihenfolge) ist der erwartete Alt-Bestand. JEDE ungehashte Zeile darueber
hinaus (auch VOR dem ersten gehashten Ereignis) ist ein
`missing_hash_after_cutover`-Bruch.

Bruch-Arten (`ReplayBreak.kind`):
    invalid_json                 — Zeile ist kein valides JSON.
    invalid_hash_chain_field_form — event_hash/previous_event_hash haben eine
                                    ungueltige FORM (z.B. previous_event_hash
                                    ist int statt str/null) — wird NICHT
                                    stillschweigend zu None normalisiert
                                    (P1-5).
    hash_mismatch                 — der nachgerechnete event_hash weicht vom
                                    gespeicherten event_hash ab (Zeileninhalt
                                    wurde veraendert).
    chain_break                   — previous_event_hash zeigt auf keinen
                                    bekannten Vorgaenger in der Haupt-Kette,
                                    ODER die Kette verzweigt/hat mehrere
                                    Genesis-Kandidaten (Zeile geloescht/
                                    eingefuegt/manipuliert).
    duplicate_event_hash          — derselbe event_hash tritt mehrfach im
                                    Lager auf.
    missing_hash_after_cutover    — mehr ungehashte Zeilen als
                                    `cutover_count` erwartet (Schreiber
                                    moeglicherweise umgangen).
    cutover_undercount            — WENIGER ungehashte Zeilen im Lager als
                                    `cutover_count` erwartet UND kein
                                    `--verify-git-anchor` aktiv (zweite
                                    Haertungsrunde, Fund 3a, 2026-07-23): ohne
                                    Git-Anker ist eine geloeschte/verschwundene
                                    Alt-Zeile (bis hin zur kompletten
                                    Loeschung der Alt-Datei/des Lagers) im
                                    Normal-Lauf NICHT abschliessend
                                    verifizierbar — dieser Bruch macht die
                                    Luecke wenigstens sichtbar, statt sie als
                                    stillschweigend "gueltiges leeres Lager"
                                    durchzuwinken.

--verify-git-anchor (optionaler Zusatz-Baustein, Hans-Go, Panel-Delta 1
Option C; konsolidiert in der zweiten Haertungsrunde 2026-07-23, Fund 3b+3c):
vergleicht den VOLLSTAENDIGEN Referenz-Inhalt jeder im Referenz-Commit
(`schema.CUTOVER_REFERENCE_COMMIT`) vorhandenen Alt-Datei (`git show
<commit>:<pfad>`, Zeilen-MENGE) direkt gegen die aktuell im Lager
vorhandenen ungehashten Zeilen dieser Datei (Mengendifferenz, exakter
String-Vergleich) — jede Referenz-Zeile, die im aktuellen Bestand fehlt (ob
durch Loeschung ODER durch Ersetzung mit neuem Inhalt), ist ein
`deleted_line`-Bruch. Eine im Referenz-Commit vorhandene, im aktuellen Lager
aber KOMPLETT fehlende Datei ist ein eigener `missing_reference_file`-Bruch
(Fund 3b: die erwartete Dateiliste kommt aus `git ls-tree`, nicht aus den
aktuell vorhandenen Dateien — eine ganz geloeschte Alt-Datei taucht sonst nie
in der Pruefung auf). Dieser Mengenvergleich ersetzt den fruehreren
`git blame`+Zeilenzahl-Ansatz: `git blame` fragt den Commit ab, der den
AKTUELLEN Inhalt einer Zeile eingefuehrt hat — eine geloeschte und durch eine
ANDERE Zeile ersetzte Zeile bestaetigte sich damit selbst (Zirkelschluss),
weil ihr eigener aktueller Commit der Blame-Treffer war. Der
Referenz-Commit-Inhaltsvergleich hat diesen Zirkelschluss nicht: er prueft
gegen den FESTEN Referenz-Commit, nicht gegen den git-blame-Treffer der
aktuellen Zeile. KEIN Pflicht-Feature im Normal-Lauf, nur bei explizitem
Flag.

Ehrlichkeits-Grenze (Codex-Review-3, 2026-07-23): `--verify-git-anchor`
schuetzt NUR den ungehashten ALT-Bestand (Inhalt der Zeilen vor dem
Cutover-Punkt) gegen Loeschung/Ersetzung — er sagt NICHTS ueber den bereits
gehashten, laufenden Teil der Kette aus. Insbesondere schuetzt er NICHT
gegen das Entfernen der ALLERLETZTEN (neuesten) gehashten Zeile: diese Zeile
existiert im Referenz-Commit gar nicht (sie wurde ja NACH dem Cutover
geschrieben), also kann der Git-Anker-Vergleich ihr Fehlen nicht erkennen.
Diese Tip-Kuerzung ist ohne einen externen, unabhaengig gespeicherten
Kettenkopf-Referenzwert ("Tip-Anker") grundsaetzlich nicht erkennbar — siehe
bench_live_schema.py Docstring "Hash-Kette", Abschnitt "Dritte
Haertungsrunde". Ein Tip-Anker-Mechanismus ist NICHT Teil dieser Welle
(W-SBL-2) und bleibt offener Folge-Punkt.

Synchronisation gegen parallelen Append (Haertung P2-6): `replay()` erwirbt
kurz dieselbe `.write.lock`-Exklusiv-Sperre wie `bench_live_record.
append_event`, liest INNERHALB dieser Sperre einen Datei-Snapshot (Text aller
Monatsdateien) und gibt die Sperre sofort wieder frei — die eigentliche Hash-
Berechnung/-Traversierung UND der optionale Git-Anker-Check laufen AUSSERHALB
der Sperre (nur Lesen, kein Bedarf, den Schreiber laenger zu blockieren als
fuer den reinen Datei-Snapshot noetig).
"""

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

try:                                      # Windows-Griff
    import msvcrt
except ImportError:                       # POSIX: flock, gleiche Warte-Regel
    msvcrt = None

import wurzeln
import bench_live_schema as schema

#: Warte-Regel der Datei-Sperre (Wert + Quelle + Folge): `msvcrt.LK_LOCK`
#: versucht 10-mal im Sekundenabstand und wirft dann `OSError` (Python-Doku
#: `msvcrt.locking`); der POSIX-Zweig haelt dasselbe (nicht blockierend in der
#: Schleife), sonst hinge ein Leser ewig.
SPERRE_VERSUCHE = 10
SPERRE_TAKT_SEKUNDEN = 1.0


def _os_lock_blocking(fh) -> None:
    """Exklusive Sperre auf dem offenen Datei-Handle, Warte-Regel wie oben."""
    if msvcrt is not None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
        return
    import fcntl
    for versuch in range(SPERRE_VERSUCHE):
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if versuch + 1 >= SPERRE_VERSUCHE:
                raise OSError("Sperre nach %d Versuchen nicht frei" % SPERRE_VERSUCHE)
            time.sleep(SPERRE_TAKT_SEKUNDEN)


def _os_unlock(fh) -> None:
    """Sperre freigeben; Fehler bleiben beim Aufrufer (bestehender Vertrag)."""
    if msvcrt is not None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl
    fcntl.flock(fh, fcntl.LOCK_UN)

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LIVE_DIR = Path(wurzeln.papier_basis()) / wurzeln.REL_BELEGE / "bench_data" / "live"

# Identisch zur Monatsdatei-Konvention in bench_live_record.py (Blocker 13):
# exakt YYYY-MM.jsonl, nichts anderes. Eigene Kopie statt Import von record.py
# _month_files: der Replay-Validator ist read-only und bewusst NICHT an die
# internen Helfer des Schreibers gekoppelt (ein Modul = eine Verantwortlichkeit).
_MONTH_FILE = re.compile(r"^\d{4}-\d{2}\.jsonl$")

# Identisch zur Lock-Konvention in bench_live_record.py (P2-6): derselbe
# Dateiname im selben Lager-Verzeichnis, damit Schreiber und Validator sich
# gegenseitig respektieren.
LOCK_NAME = ".write.lock"


def _month_files(directory):
    return sorted(p for p in directory.glob("*.jsonl") if _MONTH_FILE.match(p.name))


def _live_dir(live_dir):
    return Path(live_dir) if live_dir is not None else DEFAULT_LIVE_DIR


def _ensure_lock_file(lock_path):
    """Lock-Datei atomar anlegen — identisch zu bench_live_record._ensure_lock_file
    (kein Import von record.py: der Validator bleibt bewusst nicht an den
    Schreiber gekoppelt: ein Modul = eine Verantwortlichkeit). Kein Lager-Write im
    Sinne des Moduldoc — die Lock-Datei ist Synchronisations-Infrastruktur,
    keine JSONL-Lager-Zeile."""
    try:
        with open(lock_path, "xb") as fh:
            fh.write(b"\0")
    except FileExistsError:
        return


def _read_locked_snapshot(directory):
    """P2-6: kurze Exklusiv-Sperre NUR um den reinen Datei-Lese-Scan — nicht
    um die Hash-Berechnung/den Git-Anker-Check (die laufen danach, ohne
    Sperre). Verhindert, dass ein Replay waehrend eines laufenden
    `bench_live_record.append_event` einen inkonsistenten Zwischenstand
    liest (halb geschriebene/gerade-noch-nicht-geflushte Zeile)."""
    lock_path = directory / LOCK_NAME
    _ensure_lock_file(lock_path)
    snapshots = []
    with open(lock_path, "r+b") as lock_fh:
        _os_lock_blocking(lock_fh)
        try:
            for path in _month_files(directory):
                snapshots.append((path, path.read_text(encoding="utf-8")))
        finally:
            _os_unlock(lock_fh)
    return snapshots


@dataclass(frozen=True)
class ReplayBreak:
    file: str
    line_no: int
    event_id: str
    kind: str
    detail: str


@dataclass(frozen=True)
class GitAnchorBreak:
    file: str
    line_no: int
    detail: str
    kind: str = "content_mismatch"


@dataclass(frozen=True)
class ReplayResult:
    total_events: int
    hashed_events: int
    unhashed_events: int
    breaks: list
    git_anchor_breaks: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.breaks and not self.git_anchor_breaks


def replay(live_dir=None, verify_git_anchor=False, repo_root=None, cutover_count=None):
    """Rechnet die Hash-Kette ueber das gesamte Lager nach.

    Sammelt ALLE Brueche (nicht nur den ersten) — jede Fundstelle traegt
    Datei + Zeile + event_id + Art des Bruchs (siehe Modul-Docstring).
    Schreibt nichts, repariert nichts, bewertet nichts.

    `cutover_count`: Anzahl der als legitimer Alt-Bestand akzeptierten
    ungehashten Zeilen (Default `schema.GENESIS_CUTOVER_EVENT_COUNT`, an den
    ECHTEN Alt-Bestand gebunden). Ueberschreibbar fuer hermetische Tests
    gegen ein isoliertes `tmp_path`-Lager, das nicht denselben Alt-Bestand
    traegt (P1-3).
    """
    if cutover_count is None:
        cutover_count = schema.GENESIS_CUTOVER_EVENT_COUNT

    directory = _live_dir(live_dir)
    # Fund 3a (zweite Haertungsrunde 2026-07-23): frueher wurde ein fehlendes
    # Lager-Verzeichnis mit einem stillen "0 Ereignisse, keine Brueche"
    # quittiert (`return ReplayResult(0, 0, 0, [])`) — eine VOLLSTAENDIGE
    # Loeschung des Lagers waere damit unsichtbar geblieben. Der Scan laeuft
    # jetzt auch bei fehlendem Verzeichnis weiter (mit leerem Snapshot), damit
    # die cutover_undercount-Pruefung unten (und, bei --verify-git-anchor,
    # der missing_reference_file-Check) diesen Fall wie jede andere
    # Unterzaehlung behandelt statt ihn vorzeitig zu uebergehen.
    file_snapshots = _read_locked_snapshot(directory) if directory.exists() else []

    breaks = []
    total = 0
    hashed = 0
    unhashed = 0
    unhashed_index = 0
    # Fuer --verify-git-anchor: pro Datei die ungehashten Zeilen (Zeilen-Nr +
    # Rohtext), damit sowohl der Blame-Content-Check als auch der P1-4-
    # Zeilenzahl-Vergleich sie pruefen koennen.
    unhashed_lines_by_file = {}
    # Bereits gehashte Ereignisse fuer die Verkettungs-Graph-Traversierung
    # (P1-2) — Rohdaten, Traversierung passiert NACH dem vollstaendigen Scan.
    hashed_nodes = []

    for path, text in file_snapshots:
        raw_lines = text.splitlines()
        for idx, raw in enumerate(raw_lines, start=1):
            line = raw.strip()
            if not line:
                continue
            total += 1
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                breaks.append(ReplayBreak(str(path), idx, "?", "invalid_json", str(exc)))
                continue
            eid = obj.get("event_id", "?")

            # P1-5/Symmetrie-Fix (W-SBL-2, 2026-07-23): Formvalidierung der
            # Ketten-Umschlagfelder VOR jeder Nutzung von previous_event_hash
            # — ein ungueltiger Typ (z.B. int statt str/null) wird als eigener
            # Bruch gemeldet, NICHT stillschweigend zu None (Genesis)
            # normalisiert. Nutzt `validate_hash_chain_envelope_complete`
            # (nicht die schwaechere `validate_hash_chain_fields`), damit der
            # Replay-Validator dieselbe Paar-Vollstaendigkeits-Pruefung wie
            # der Schreiber (bench_live_record.py) anwendet: ein Ereignis mit
            # NUR `previous_event_hash` (fuer sich genommen formal gueltig)
            # aber OHNE `event_hash`-Schluessel ist ein struktureller Bruch
            # (manipulierter Umschlag), nicht ein unauffaelliges Alt-Ereignis.
            try:
                schema.validate_hash_chain_envelope_complete(obj)
            except ValueError as exc:
                breaks.append(ReplayBreak(
                    str(path), idx, eid, "invalid_hash_chain_field_form", str(exc),
                ))
                eh_raw = obj.get("event_hash")
                if isinstance(eh_raw, str) and eh_raw:
                    hashed += 1
                    # Formfehler bei previous_event_hash: Knoten NICHT in die
                    # Verkettungs-Traversierung aufnehmen (unzuverlaessiger
                    # Link) — sein evtl. Nachfolger wird ueber chain_break
                    # sichtbar (kein bekannter Vorgaenger erreichbar).
                else:
                    unhashed += 1
                    unhashed_index += 1
                    unhashed_lines_by_file.setdefault(str(path.resolve()), []).append((idx, raw))
                continue

            eh = obj.get("event_hash")
            peh = obj.get("previous_event_hash")
            if not (isinstance(eh, str) and eh):
                unhashed += 1
                unhashed_index += 1
                unhashed_lines_by_file.setdefault(str(path.resolve()), []).append((idx, raw))
                # P1-3: fester Cutover-Anker statt impliziter "erstes gehashtes
                # Ereignis"-Erkennung — jede ungehashte Zeile UEBER dem Anker
                # hinaus ist ein Bruch, unabhaengig davon, ob schon ein
                # gehashtes Ereignis gesehen wurde.
                if unhashed_index > cutover_count:
                    breaks.append(ReplayBreak(
                        str(path), idx, eid, "missing_hash_after_cutover",
                        "ungehashte Zeile Nr. %d im Lager liegt ueber dem Cutover-Anker "
                        "(cutover_count=%d) — Schreiber moeglicherweise umgangen"
                        % (unhashed_index, cutover_count),
                    ))
                continue

            hashed += 1
            hashed_nodes.append({
                "path": path, "idx": idx, "eid": eid, "eh": eh,
                "peh": peh if isinstance(peh, str) and peh else None,
                "obj": obj,
            })

    # P1-2: Kette per Verkettungs-Graph rekonstruieren (Genesis -> Nachfolger
    # ueber event_hash-Links), NICHT per Datei-/Zeilen-Scan-Reihenfolge.
    breaks.extend(_walk_chain(hashed_nodes))

    # Fund 3a (zweite Haertungsrunde 2026-07-23): WENIGER ungehashte Zeilen
    # als der Cutover-Anker erwartet ist im Normal-Lauf (ohne --verify-git-
    # anchor) technisch nicht abschliessend aufloesbar (kein Hash-Anker fuer
    # ungehashte Alt-Daten) — statt das stillschweigend als "gueltiges
    # kleineres/leeres Lager" durchzuwinken, wird die Unterzaehlung ehrlich
    # als Warnsignal gemeldet. Mit --verify-git-anchor uebernimmt der
    # praezisere Referenz-Commit-Inhaltsvergleich (missing_reference_file/
    # deleted_line) diese Rolle — kein doppelter, schwaecherer Befund dann.
    if not verify_git_anchor and unhashed_index < cutover_count:
        breaks.append(ReplayBreak(
            str(directory), 0, "?", "cutover_undercount",
            "Nur %d ungehashte Alt-Ereignisse im Lager gefunden, erwartet "
            "cutover_count=%d — ohne --verify-git-anchor nicht abschliessend "
            "verifizierbar (kein Hash-Anker fuer ungehashte Alt-Daten), eine "
            "Luecke (geloeschte/fehlende Alt-Zeilen bis hin zu einer komplett "
            "geloeschten Alt-Datei/einem geloeschten Lager) ist moeglich"
            % (unhashed_index, cutover_count),
        ))

    git_anchor_breaks = []
    if verify_git_anchor:
        git_anchor_breaks = _verify_git_anchor(unhashed_lines_by_file, directory, repo_root)

    return ReplayResult(total, hashed, unhashed, breaks, git_anchor_breaks)


def _walk_chain(hashed_nodes):
    """Traversiert den previous_event_hash-Verkettungs-Graph ab der Genesis
    (P1-2). Meldet hash_mismatch fuer jeden Knoten mit falsch nachgerechnetem
    event_hash, chain_break fuer Verzweigungen/mehrere Genesis-Kandidaten und
    fuer Knoten, die von der Genesis aus nicht erreichbar sind (geloeschter/
    eingefuegter Vorgaenger), sowie duplicate_event_hash bei doppelt
    vergebenen Hashes."""
    out = []

    by_hash = {}
    dup_hashes = set()
    for node in hashed_nodes:
        if node["eh"] in by_hash:
            dup_hashes.add(node["eh"])
        else:
            by_hash[node["eh"]] = node
    for node in hashed_nodes:
        if node["eh"] in dup_hashes:
            out.append(ReplayBreak(
                str(node["path"]), node["idx"], node["eid"], "duplicate_event_hash",
                "event_hash %s tritt mehrfach im Lager auf" % node["eh"],
            ))

    by_prev = {}
    for node in hashed_nodes:
        if node["eh"] in dup_hashes:
            continue  # ambige Knoten nicht in die Verkettung aufnehmen
        by_prev.setdefault(node["peh"], []).append(node)

    genesis_nodes = by_prev.get(None, [])
    if len(genesis_nodes) > 1:
        for extra in genesis_nodes[1:]:
            out.append(ReplayBreak(
                str(extra["path"]), extra["idx"], extra["eid"], "chain_break",
                "mehrere Genesis-Ereignisse (previous_event_hash=null) — Kette "
                "ist mehrdeutig",
            ))

    visited = set()
    current = genesis_nodes[0] if genesis_nodes else None
    while current is not None:
        node_key = (str(current["path"]), current["idx"])
        visited.add(node_key)
        stripped = {
            k: v for k, v in current["obj"].items() if k not in schema.HASH_CHAIN_FIELDS
        }
        try:
            recomputed = schema.compute_event_hash(stripped, current["peh"])
        except ValueError as exc:
            out.append(ReplayBreak(
                str(current["path"]), current["idx"], current["eid"], "hash_mismatch",
                "Hash konnte nicht nachgerechnet werden: %s" % exc,
            ))
        else:
            if recomputed != current["eh"]:
                out.append(ReplayBreak(
                    str(current["path"]), current["idx"], current["eid"], "hash_mismatch",
                    "gespeicherter event_hash=%s != nachgerechnet=%s (Zeileninhalt "
                    "wurde veraendert)" % (current["eh"], recomputed),
                ))

        successors = by_prev.get(current["eh"], [])
        if len(successors) > 1:
            for extra in successors[1:]:
                out.append(ReplayBreak(
                    str(extra["path"]), extra["idx"], extra["eid"], "chain_break",
                    "Verzweigung: mehrere Ereignisse verketten auf denselben "
                    "previous_event_hash=%s" % current["eh"],
                ))
        current = successors[0] if successors else None

    for node in hashed_nodes:
        if node["eh"] in dup_hashes:
            continue
        node_key = (str(node["path"]), node["idx"])
        if node_key not in visited:
            out.append(ReplayBreak(
                str(node["path"]), node["idx"], node["eid"], "chain_break",
                "previous_event_hash=%r zeigt auf keinen bekannten Vorgaenger in "
                "der Haupt-Kette (Zeile geloescht/eingefuegt oder losgeloestes "
                "Fragment)" % node["peh"],
            ))

    return out


def _referenz_rel_dir(root, rel_dir, commit):
    """Pfad des Lager-Verzeichnisses IM Referenz-Commit (POSIX-String) oder None.

    W-ABBAU-10 (#1008) hat den Elternordner des Lagers umbenannt;
    der Referenz-Commit ist fest und kennt nur seinen damaligen Pfad. Ohne diese
    Zuordnung liefert `git ls-tree` dort eine leere Liste und der Anker prueft still
    nichts. Ermittelt ueber git statt ueber eine zweite Pfad-Konstante:
      - existiert `rel_dir` im Commit, gilt es unveraendert;
      - sonst gilt das EINE Verzeichnis im Commit mit gleicher Tiefe und gleichen
        Namen ab der dritten Pfad-Stufe (heute `bench_data/live`);
      - kein oder mehr als ein Kandidat -> None (Aufrufer meldet: kein Git-Anker).
    """
    rel = rel_dir.as_posix()
    probe = subprocess.run(["git", "cat-file", "-e", "%s:%s" % (commit, rel)],
                           cwd=str(root), capture_output=True)
    if probe.returncode == 0:
        return rel
    teile = rel_dir.parts
    if len(teile) < 3:
        return None
    liste = subprocess.run(["git", "ls-tree", "-r", "-d", "--name-only", commit],
                           cwd=str(root), capture_output=True)
    if liste.returncode != 0:
        return None
    kandidaten = []
    for zeile in liste.stdout.decode("utf-8").splitlines():
        k = tuple(zeile.strip().split("/"))
        if len(k) == len(teile) and k[2:] == tuple(teile[2:]):
            kandidaten.append("/".join(k))
    return kandidaten[0] if len(kandidaten) == 1 else None


def _expected_reference_files(root, directory, commit):
    """Fund 3b (zweite Haertungsrunde 2026-07-23): die VOLLSTAENDIGE erwartete
    Dateiliste aus dem Referenz-Commit (`git ls-tree`) — NICHT aus den aktuell
    vorhandenen Dateien im Lager. `unhashed_lines_by_file` (der Datei-Scan in
    `replay()`) kennt naturgemaess nur Dateien, die JETZT noch existieren; eine
    Alt-Datei, die seit dem Referenz-Commit KOMPLETT geloescht wurde, taucht
    dort nie auf und wuerde ohne diesen eigenen Schritt niemals geprueft.
    Liefert eine sortierte Liste der Monatsdatei-Namen (YYYY-MM.jsonl), die im
    Referenz-Commit unter `directory` lagen."""
    try:
        rel_dir = directory.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    ref_dir = _referenz_rel_dir(root, rel_dir, commit)
    if ref_dir is None:
        return None
    result = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", commit, "--", ref_dir],
        cwd=str(root), capture_output=True,
    )
    if result.returncode != 0:
        return None
    names = set()
    for line in result.stdout.decode("utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        fname = Path(line).name
        if _MONTH_FILE.match(fname):
            names.add(fname)
    return sorted(names)


def _verify_git_anchor(unhashed_lines_by_file, directory, repo_root, commit=None):
    """Konsolidierter Referenz-Commit-Inhaltsvergleich (Fund 3c, zweite
    Haertungsrunde 2026-07-23 — ersetzt den fruehreren getrennten
    `git blame`+Zeilenzahl-Ansatz, siehe Modul-Docstring
    "--verify-git-anchor" fuer die Zirkelschluss-Begruendung).

    Fuer JEDE im Referenz-Commit (`schema.CUTOVER_REFERENCE_COMMIT`) unter
    `directory` vorhandene Alt-Datei (Fund 3b: ermittelt ueber `git ls-tree`,
    nicht ueber die aktuell vorhandenen Dateien):
      - fehlt die Datei im aktuellen Lager KOMPLETT -> `missing_reference_file`.
      - sonst: `git show <commit>:<pfad>` liefert den VOLLSTAENDIGEN
        historischen Inhalt; die MENGE seiner nicht-leeren Zeilen wird gegen
        die MENGE der aktuell im Lager vorhandenen ungehashten Zeilen dieser
        Datei verglichen (exakter String-Vergleich, kein Blame/keine
        Zeilennummern-Zuordnung). Jede Referenz-Zeile, die im aktuellen
        Bestand fehlt — ob geloescht oder durch eine ANDERE Zeile ersetzt —
        ist ein `deleted_line`-Bruch.

    `root` muss das Git-Repo-Root sein, gegen das der Referenz-Commit
    aufgeloest werden kann."""
    root = Path(repo_root if repo_root is not None else wurzeln.arbeitsbaum())
    commit = commit or schema.CUTOVER_REFERENCE_COMMIT
    out = []

    expected_names = _expected_reference_files(root, directory, commit)
    if expected_names is None:
        out.append(GitAnchorBreak(
            str(directory), 0,
            "Lager-Verzeichnis %s liegt ausserhalb des Git-Repo-Roots %s ODER "
            "'git ls-tree %s' ist fehlgeschlagen — kein Git-Anker moeglich"
            % (directory, root, commit),
        ))
        return out

    current_names = {p.name for p in _month_files(directory)}
    rel_dir = directory.resolve().relative_to(root.resolve())
    # Pfad im Referenz-Commit (W-ABBAU-10); _expected_reference_files hat ihn schon aufgeloest.
    ref_dir = Path(_referenz_rel_dir(root, rel_dir, commit))

    for fname in expected_names:
        rel_path = ref_dir / fname
        show = subprocess.run(
            ["git", "show", "%s:%s" % (commit, rel_path.as_posix())],
            cwd=str(root), capture_output=True,
        )
        if show.returncode != 0:
            out.append(GitAnchorBreak(
                str(directory / fname), 0,
                "git show %s:%s fehlgeschlagen: %s"
                % (commit, rel_path, show.stderr.decode("utf-8", errors="replace").strip()),
            ))
            continue
        # Explizit UTF-8 dekodieren (Windows-Fix, aus dem fruehreren Blame-
        # Ansatz uebernommen): subprocess mit text=True dekodiert sonst mit der
        # System-Locale (z.B. cp1252) und mangelt jedes Nicht-ASCII-Zeichen
        # (Em-Dash/Umlaute in den JSONL-Zeilen).
        ref_lines = {
            l.strip() for l in show.stdout.decode("utf-8").splitlines() if l.strip()
        }

        if fname not in current_names:
            out.append(GitAnchorBreak(
                str(directory / fname), 0,
                "Referenz-Commit %s enthielt %s (%d Zeile(n)), im aktuellen "
                "Lager fehlt die Datei VOLLSTAENDIG" % (commit, fname, len(ref_lines)),
                kind="missing_reference_file",
            ))
            continue

        entries = unhashed_lines_by_file.get(str((directory / fname).resolve()), [])
        actual_lines = {raw.strip() for _idx, raw in entries if raw.strip()}
        missing = ref_lines - actual_lines
        for missing_line in sorted(missing):
            out.append(GitAnchorBreak(
                str(directory / fname), 0,
                "Referenz-Zeile aus Commit %s fehlt im aktuellen Bestand von %s "
                "(geloescht oder durch eine andere Zeile ersetzt): %s"
                % (commit, fname, missing_line[:200]),
                kind="deleted_line",
            ))

    return out


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Replay-Validator der Hash-Kette (W-SBL-2) — Quittungsstelle, "
        "kein Reparatur-Tool.",
    )
    parser.add_argument(
        "--check", action="store_true",
        help="Kette nachrechnen und Ergebnis ausgeben (Default-Aktion dieses Skripts).",
    )
    parser.add_argument(
        "--verify-git-anchor", action="store_true",
        help="Zusaetzlich ungehashte Alt-Zeilen gegen den Git-Blame-Anker und den "
        "Referenz-Commit-Zeilenzahl-Vergleich pruefen (optional, kein Pflicht-Feature "
        "im Normal-Lauf).",
    )
    parser.add_argument(
        "--live-dir", default=None,
        help="Alternatives Lager-Verzeichnis (Default: %s)." % DEFAULT_LIVE_DIR,
    )
    parser.add_argument(
        "--cutover-count", type=int, default=None,
        help="Test-Seam (W-SBL-Ledger-1): Cutover-Anker ueberschreiben (Default: "
        "schema.GENESIS_CUTOVER_EVENT_COUNT, an den echten Alt-Bestand gebunden). "
        "NUR fuer isolierte Fixture-Lager ohne den echten Alt-Bestand (z.B. "
        "scripts/welle_merge.py-Gate-Selftests) -- der Produktions-Lauf ohne "
        "dieses Flag ist unveraendert.",
    )
    args = parser.parse_args(argv)

    result = replay(live_dir=args.live_dir, verify_git_anchor=args.verify_git_anchor,
                    cutover_count=args.cutover_count)
    print(
        "Ereignisse gesamt: %d (gehasht: %d, ungehasht/vor Cutover: %d)"
        % (result.total_events, result.hashed_events, result.unhashed_events)
    )
    for b in result.breaks:
        print("BRUCH [%s] %s:%d event_id=%s — %s" % (b.kind, b.file, b.line_no, b.event_id, b.detail))
    for gb in result.git_anchor_breaks:
        print("GIT-ANKER-BRUCH [%s] %s:%d — %s" % (gb.kind, gb.file, gb.line_no, gb.detail))
    if result.ok:
        print("Kette verifiziert: keine Brueche gefunden.")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
