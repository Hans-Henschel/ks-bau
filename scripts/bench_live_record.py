"""bench_live_record.py — der EINZIGE Schreiber ins Roh-Lager (W-SBL-1).

Nur dieses Modul oeffnet/sperrt/dedupliziert/haengt an eine Lager-Datei.
`schema` und `import` fassen nie eine Lager-Datei an (ein Modul = eine
Verantwortlichkeit).

Schreibweg (Blocker 6, abhaengigkeitsfrei: Windows `msvcrt`, POSIX `fcntl.flock`):
    1. validate_event (raise -> nichts geschrieben; Producer-Payload OHNE
       event_hash/previous_event_hash — die haengt der Schreiber selbst an)
    2. lager-weite `.write.lock` ATOMAR anlegen (open "xb", kein exists()-Rennen)
    3. lock exklusiv sperren (msvcrt.locking bzw. fcntl.flock)
    4. NUR YYYY-MM.jsonl auf event_id scannen (Dedup ueber Monatsgrenzen) —
       IM SELBEN Scan-Durchlauf werden zusaetzlich alle bereits gehashten
       Ereignisse gesammelt; der Kettenkopf wird DANACH per
       `schema.chain_tip(...)` durch Verkettungs-Graph-Traversierung ermittelt
       (W-SBL-2 Haertung P1-2, NICHT durch die Datei-/Zeilen-Scan-Reihenfolge —
       ein rueckdatiertes, aber gueltiges Ereignis landet in der Monatsdatei
       seines `datum`-Feldes, nicht in der zuletzt gescannten Datei; die
       Scan-Reihenfolge selbst ist darum KEIN verlaesslicher Beweis fuer die
       echte Schreibreihenfolge). EIN Datei-Scan liefert weiterhin Dedup UND
       die Rohdaten fuer den Kettenkopf, kein zweiter Durchlauf, kein Race
       zwischen Kettenkopf-Ermittlung und Schreiben.
    5. Konfliktregel: gleiche id+Inhalt = No-op ; gleiche id+anderer Inhalt = Fehler
       (Inhaltsvergleich OHNE die vom Schreiber abgeleiteten Ketten-Felder)
    6. correction: supersedes_event_id muss auf existierendes Ereignis zeigen;
       finding-'bestaetigt' zusaetzlich >=2 unabhaengige existierende Befund-Laeufe,
       davon >=2, die die behauptete `bestaetigte_kategorie` teilen (Muster-/
       Kategorie-Bindung, Blocker 2) — Historienpruefung hier, nicht im Validator
    7. Hash-Kette (W-SBL-2): `previous_event_hash` = Kettenkopf aus Schritt 4
       (None falls noch kein Ereignis der Kette existiert — Genesis-Cutover,
       siehe bench_live_schema.py Docstring "Hash-Kette"); `event_hash` =
       `schema.compute_event_hash(event, previous_event_hash)`. Beide Felder
       werden dem Ereignis HIER, noch innerhalb des kritischen Lock-Abschnitts,
       angehaengt — kein zweiter Scan, keine Race zwischen Kettenkopf-Lesen und
       Schreiben. Eine bereits inkonsistente Kette (Verzweigung/Zyklus/
       Fragmente) laesst `schema.chain_tip` mit ValueError fehlschlagen — der
       Schreiber schreibt dann NICHTS (fail-closed, kein Rate-Fallback).
    8. genau EINE UTF-8-JSON-Zeile (inkl. Ketten-Felder) in die Monatsdatei
       anhaengen, flush + fsync

Lager (Default): Beleg-Ordner `bench_data/live/` unter der Papier-Wurzel
(`wurzeln.papier_basis`, nie der Code-Ort). `live_dir` ist fuer hermetische Tests
ueberschreibbar; Default bleibt das echte Lager.
"""

import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

try:                                      # Windows-Griff
    import msvcrt
except ImportError:                       # POSIX: flock, gleiche Warte-Regel
    msvcrt = None

import bench_live_schema as schema
import wurzeln

#: Warte-Regel der Datei-Sperre (Wert + Quelle + Folge): `msvcrt.LK_LOCK`
#: versucht 10-mal im Sekundenabstand und wirft dann `OSError` (Python-Doku
#: `msvcrt.locking`); der POSIX-Zweig haelt dasselbe (nicht blockierend in der
#: Schleife), sonst hinge ein Schreiber ewig. Kein stilles Limit: nach zehn
#: Fehlversuchen wirft der Aufruf laut, der Schreibweg endet sichtbar.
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
LOCK_NAME = ".write.lock"
OUTBOX_DIRNAME = "outbox"

# Hauptordner-vs-Set-Worktree-Erkennung (W-SBL-Outbox-1 Aufgabe 1): denselben
# Kern wiederverwenden, den scripts/build.py:87-99 bereits fuer exakt dieselbe
# Unterscheidung nutzt (kein zweiter Erkennungsmechanismus, ks-architecture-
# guide "keine Doppelimplementierung"). GUARDED wie dort: laesst sich der Kern
# nicht laden, blockiert append_to_outbox() fail-closed statt zu raten.
sys.path.insert(0, str(Path(__file__).resolve().parent / "hooks"))
try:
    from checks.mainfolder import is_main_target as _is_main_target  # noqa: E402
    _MAINFOLDER_ERR = None
except Exception as _mf_exc:  # noqa: BLE001
    _is_main_target = None
    _MAINFOLDER_ERR = _mf_exc


def is_hauptordner():
    """True, wenn DIESES Modul (bench_live_record.py) aus einem gesperrten
    Hauptordner-Worktree (alter Ordner `01_agent` oder Bau-System-`main`;
    Verzeichnis-Segment exakt '01_agent' bzw. 'bau_system', SYS-BAUSYSTEM-01 PE6)
    geladen wird -- False in jedem Set-Worktree (…_set-<x>). Prueft
    die Identitaet des AUSFUEHRENDEN Worktrees ueber `__file__`/`_REPO_ROOT`,
    NICHT ueber `live_dir` (der bleibt fuer Tests frei ueberschreibbar und
    traegt selbst kein Worktree-Identitaets-Signal -- ein tmp_path-Fixture-
    Verzeichnis waere sonst faelschlich "Hauptordner", weil es unter keinem
    01_Agent_set-x-Pfad liegt). Raises RuntimeError, wenn der Erkennungskern
    nicht ladbar ist -- fail-closed, kein stilles Raten (Kernel P0 "keine
    stillen Limits")."""
    if _is_main_target is None:
        raise RuntimeError(
            "Hauptordner-Erkennung (checks.mainfolder) nicht ladbar: %r" % _MAINFOLDER_ERR
        )
    return _is_main_target(str(_REPO_ROOT))

# Monatsdatei-Konvention (Blocker 13): exakt YYYY-MM.jsonl, nichts anderes.
_MONTH_FILE = re.compile(r"^\d{4}-\d{2}\.jsonl$")

# Symmetrisches Ziel-Typ-Tor (W-SBL-5 Fix-Runde 2, REPRO B, Gegencheck Runde 2
# GLM-5.2): JEDER correction_target_type-Wert bekommt dieselbe Familien-
# Pruefung, die vorher nur den zwei Spezialfaellen finding_recorded und
# review_competition_recorded vorbehalten war. Ohne dieses Tor konnte eine
# rohe correction_target_type="competition_recorded"-Correction klaglos ein
# finding_recorded-Ereignis superseden (Familien-uebergreifende Typ-
# Verwechslung, live vom Pruefer bestaetigt: ACCEPTED statt REJECTED).
# Additiv, kein neuer Validator im Schema -- der Schreiber ist der einzige
# Ort, der das Lager kennt und die Ziel-Historie pruefen kann.
_CORRECTION_TARGET_FAMILY = {
    "competition_recorded": ("competition_recorded", "single_run_recorded"),
    "single_run_recorded": ("competition_recorded", "single_run_recorded"),
    "finding_recorded": ("finding_recorded",),
    "review_competition_recorded": ("competition_recorded", "single_run_recorded"),
}
# Art-Zwang je Ziel-Typ: "review" verlangt fuer den Review-Zweig (Ziel MUSS
# art="review" tragen -- unveraendert aus Fix P1-2), fuer die beiden
# Nicht-Review-Wettbewerbs-Zweige VERBOTEN (ein Ziel mit art="review" gehoert
# zur Review-Familie, nicht zur normalen Bau-/Plan-/Einzellauf-Familie) --
# finding_recorded traegt gar kein `art`-Feld und bleibt darum ohne Eintrag
# (kein Art-Zwang moeglich/noetig, Familien-Check oben reicht).
_CORRECTION_TARGET_ART_REQUIRED = {"review_competition_recorded": "review"}
_CORRECTION_TARGET_ART_FORBIDDEN = {
    "competition_recorded": "review",
    "single_run_recorded": "review",
}


@dataclass(frozen=True)
class AppendResult:
    status: str  # "appended" | "noop"
    event_id: str
    path: str


@dataclass(frozen=True)
class OutboxResult:
    status: str  # "queued" | "noop"
    event_id: str
    path: str


def _live_dir(live_dir):
    return Path(live_dir) if live_dir is not None else DEFAULT_LIVE_DIR


def _month_files(directory):
    """Sortierte Liste der echten Monatsdateien (YYYY-MM.jsonl) im Lager."""
    return sorted(p for p in directory.glob("*.jsonl") if _MONTH_FILE.match(p.name))


def _ensure_lock_file(lock_path):
    """Lock-Datei atomar anlegen (Blocker 6): kein Check-then-create-Rennen.

    open(..., "xb") schlaegt fehl, wenn die Datei schon existiert — der einzige
    benigne Fall (ein Parallel-Prozess kam zuvor). Kein stiller Daten-Fallback.
    """
    try:
        with open(lock_path, "xb") as fh:
            fh.write(b"\0")  # >=1 Byte fuer msvcrt.locking
    except FileExistsError:
        return  # Lock-Datei existiert bereits — erwartetes Parallel-Anlege-Ergebnis


def find_event(event_id, live_dir=None):
    """Read-only Lookup EINES Ereignisses nach event_id (W-SBL-3 Fix-Runde 2,
    Blocker 1 -- Nachtrags-Korrektur braucht das urspruengliche Ereignis, um zu
    pruefen ob es noch unattribuiert ist, BEVOR ein correction-Ereignis gebaut
    wird). Best-Effort-Lesen OHNE Lock (analog zu bench_live_replay_validator.py,
    das ebenfalls lock-frei liest) -- die verbindliche Existenzpruefung von
    `supersedes_event_id` gegen das Lager passiert weiterhin ausschliesslich
    innerhalb des kritischen Lock-Abschnitts von `append_event` oben. Ein Rennen
    zwischen diesem Lookup und einem parallelen Schreiber ist unschaedlich: der
    nachfolgende `append_event`-Aufruf validiert erneut, fail-closed.

    Returns das erste Ereignis-Dict mit passender event_id, oder None wenn kein
    Lager-Verzeichnis existiert oder keine Zeile passt."""
    directory = _live_dir(live_dir)
    if not directory.is_dir():
        return None
    for path in _month_files(directory):
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("event_id") == event_id:
                    return obj
    return None


def append_event(event, live_dir=None):
    """Validiert und haengt genau EIN Ereignis append-only ans Roh-Lager an.

    `event` traegt selbst KEINE event_hash/previous_event_hash-Felder (Producer-
    Vertrag) — der Schreiber leitet beide innerhalb des kritischen Lock-
    Abschnitts ab (W-SBL-2, siehe Modul-Docstring Schritt 7).

    Returns AppendResult("appended"|"noop", ...). Wirft ValueError bei
    Schema-Verstoss, ID-Inhalts-Konflikt oder unbekanntem supersedes_event_id —
    in allen Fehlerfaellen wird nichts geschrieben.
    """
    schema.validate_event(event)
    event_id = event["event_id"]
    canon = schema.canonical_json(event)
    month = schema.month_of(event["datum"])

    directory = _live_dir(live_dir)
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / LOCK_NAME
    _ensure_lock_file(lock_path)

    with open(lock_path, "r+b") as lock_fh:
        _os_lock_blocking(lock_fh)
        try:
            seen_ids = set()
            # W-SBL-Exec-1 Schaerfung 2: Historie der Befund-Laeufe (Erst-Writes).
            # Die Hochstufung eines Befunds auf `bestaetigt` verlangt >=2 unabhaengige,
            # im Lager EXISTIERENDE Laeufe — das prueft der Schreiber, nicht der
            # Validator (der sieht nur EIN Ereignis) und NICHT len(belege).
            finding_laeufe = set()
            # Fix 2: Typ- + Bezugssicherung eines finding-Status-Nachtrags. Wir merken
            # uns je event_id den event_type (Typ-Tor) und je finding-event_id die
            # lauf_id (Bezug: superseded Ziel-Lauf muss unter den Referenzen sein).
            seen_event_type = {}
            seen_finding_lauf = {}
            # Fix P1-2 (W-SBL-5 Gegencheck Runde 1, Direct-CLI GLM-5.2): je
            # event_id auch das `art`-Feld merken -- eine review-Correction
            # muss NICHT nur einen event_type der Wettbewerbs-Familie treffen,
            # sondern auch wirklich art="review" sein (ein rohes
            # correction_target_type="review_competition_recorded" durfte
            # bisher klaglos ein art="plan"/"bau"/"einzellauf"-Ereignis
            # superseden -- live nachgestellt, kein Blocker aber Merge-Auflage).
            seen_event_art = {}
            # REPRO D (W-SBL-5 Fix-Runde 2, Gegencheck Runde 2 GLM-5.2): je
            # superseded event_id merken, OB bereits eine
            # review_competition_recorded-Correction existiert (Wert = deren
            # event_id, nur fuer die Fehlermeldung). `close_review_ground_truth`
            # verwendet zwar hart `korrektur_index=1`, das Schema selbst erlaubt
            # aber `korrektur_index>=1` beliebig -- eine rohe zweite
            # review_competition_recorded-Correction mit korrektur_index=2 und
            # ANDERER Ground-Truth ging bisher am Producer vorbei durch den
            # Schreiber (zwei konkurrierende Abschluesse derselben Runde
            # moeglich). Echte "hoechstens einmal"-Garantie hier im
            # Ein-Werkzeug-Chokepoint, nicht nur im Producer.
            seen_review_correction_target = {}
            # Blocker 2 (Muster-/Kategorie-Bindung): je Befund-Lauf die Menge der
            # Verdaechtigen-Kategorien (kandidaten[].kategorie). Die 'bestaetigt'-
            # Hochstufung verlangt, dass sich die behauptete Ursache-Kategorie ueber
            # >=2 der referenzierten Laeufe wiederholt (REFERENZ Z.29-31) — sonst
            # kann ein Ziel-Lauf + beliebiger sachfremder Befund-Lauf 'bestaetigt'
            # erschleichen.
            finding_lauf_kategorien = {}
            # W-SBL-2 Haertung P1-2: alle bereits gehashten Ereignisse werden im
            # Scan gesammelt; der Kettenkopf wird NACH dem Scan durch
            # `schema.chain_tip(...)` per Verkettungs-Graph ermittelt — NICHT
            # durch die Datei-/Zeilen-Scan-Reihenfolge (siehe Modul-Docstring
            # Schritt 4). Bleibt leer, solange kein Ereignis der Kette existiert
            # (Alt-Bestand traegt keinen event_hash -> Genesis-Cutover).
            hashed_events_seen = []
            # Gefundenes Ereignis mit identischer event_id (Dedup-Kandidat) —
            # Entscheidung faellt ERST NACH dem Scan (siehe unten), damit der
            # Kettenkopf in JEDEM Fall vollstaendig ermittelt ist.
            existing_match = None
            existing_match_path = None
            for existing in _month_files(directory):
                with open(existing, "r", encoding="utf-8") as ef:
                    for line in ef:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise ValueError(
                                "Beschaedigte Lager-Zeile in %s: %s" % (existing, exc)
                            )
                        oid = obj.get("event_id")
                        seen_ids.add(oid)
                        seen_event_type[oid] = obj.get("event_type")
                        seen_event_art[oid] = obj.get("art")
                        if (
                            obj.get("event_type") == "correction"
                            and obj.get("correction_target_type") == "review_competition_recorded"
                        ):
                            seen_review_correction_target[obj.get("supersedes_event_id")] = oid
                        eh = obj.get("event_hash")
                        if "event_hash" in obj or "previous_event_hash" in obj:
                            # W-SBL-2 Haertung Runde 4 (Codex-Review-4): die
                            # beiden Ketten-Schluessel sind ein UNTEILBARER
                            # Umschlag, nicht zwei unabhaengig pruefbare
                            # Felder. `validate_hash_chain_fields` prueft
                            # jedes Feld nur, WENN es vorhanden ist — ein
                            # Objekt mit NUR `previous_event_hash` (gueltige
                            # Form) aber OHNE `event_hash`-Schluessel bestand
                            # die reine Formpruefung widerspruchsfrei, wurde
                            # aber trotzdem (weil `eh` fehlte) NICHT in
                            # hashed_events_seen aufgenommen — ein
                            # manipuliertes Kettenglied, dem NUR `event_hash`
                            # entfernt wurde, aber `previous_event_hash`
                            # stehen blieb, lief so unbemerkt als "Alt-
                            # Ereignis" durch. `validate_hash_chain_envelope_
                            # complete` erzwingt zuerst die Paar-
                            # Vollstaendigkeit (beide da oder beide weg),
                            # DANN die Form (Runde 3 bleibt abgedeckt) —
                            # fail-closed: ValueError, append_event schreibt
                            # nichts.
                            schema.validate_hash_chain_envelope_complete(obj)
                        if isinstance(eh, str) and eh:
                            hashed_events_seen.append(obj)
                        if obj.get("event_type") == "finding_recorded":
                            lauf = obj.get("lauf_id")
                            if lauf:
                                finding_laeufe.add(lauf)
                                seen_finding_lauf[oid] = lauf
                                kats = set()
                                for k in obj.get("kandidaten") or []:
                                    if isinstance(k, dict) and k.get("kategorie"):
                                        kats.add(k["kategorie"])
                                finding_lauf_kategorien[lauf] = kats
                        if oid == event_id:
                            existing_match = obj
                            existing_match_path = existing
            if existing_match is not None:
                # Inhaltsvergleich OHNE die vom Schreiber abgeleiteten Ketten-Felder
                # (event_hash/previous_event_hash sind kein Bestandteil der Producer-
                # Nutzlast — ein identischer Retry desselben logischen Ereignisses
                # darf nicht an ihnen scheitern; `canon` oben ist bereits ohne sie).
                stripped_match = {
                    k: v for k, v in existing_match.items()
                    if k not in schema.HASH_CHAIN_FIELDS
                }
                if schema.canonical_json(stripped_match) == canon:
                    return AppendResult("noop", event_id, str(existing_match_path))
                raise ValueError(
                    "event_id %s existiert mit anderem Inhalt — Aenderung nur "
                    "ueber neues correction-Ereignis" % event_id
                )
            if event["event_type"] == "correction":
                sid = event["supersedes_event_id"]
                if sid not in seen_ids:
                    raise ValueError(
                        "supersedes_event_id %s zeigt auf kein existierendes Ereignis" % sid
                    )
                tgt_type = event.get("correction_target_type")

                # REPRO B (W-SBL-5 Fix-Runde 2, Gegencheck Runde 2 GLM-5.2):
                # generisches Ziel-Typ-Tor fuer ALLE correction_target_type-
                # Werte (vorher nur finding_recorded + review_competition_
                # recorded bewacht -- competition_recorded blieb luecken-
                # haft ungeprueft und konnte ein finding_recorded-Ereignis
                # superseden). `schema.validate_event` prueft nur die Form
                # DIESES einen Correction-Ereignisses, hat aber KEINEN
                # Lager-Zugriff und kann darum nicht sehen, was das ZIEL-
                # Ereignis wirklich ist -- das bleibt Aufgabe des Schreibers.
                family = _CORRECTION_TARGET_FAMILY.get(tgt_type)
                if family is not None:
                    target_event_type = seen_event_type.get(sid)
                    if target_event_type not in family:
                        raise ValueError(
                            "correction_target_type=%r darf nur ein Ereignis der "
                            "Familie %r superseden; Ziel-Ereignis %s ist "
                            "event_type=%r" % (tgt_type, family, sid, target_event_type)
                        )
                    target_art = seen_event_art.get(sid)
                    required_art = _CORRECTION_TARGET_ART_REQUIRED.get(tgt_type)
                    if required_art is not None and target_art != required_art:
                        raise ValueError(
                            "correction_target_type=%r verlangt ein Ziel-Ereignis mit "
                            "art=%r; Ziel-Ereignis %s ist art=%r"
                            % (tgt_type, required_art, sid, target_art)
                        )
                    forbidden_art = _CORRECTION_TARGET_ART_FORBIDDEN.get(tgt_type)
                    if forbidden_art is not None and target_art == forbidden_art:
                        raise ValueError(
                            "correction_target_type=%r darf kein Ziel-Ereignis mit "
                            "art=%r superseden (gehoert zur Review-Familie); "
                            "Ziel-Ereignis %s" % (tgt_type, forbidden_art, sid)
                        )

                # REPRO D (W-SBL-5 Fix-Runde 2, Gegencheck Runde 2 GLM-5.2):
                # hoechstens EINE review_competition_recorded-Correction je
                # Ziel-Ereignis -- echte "genau einmal"-Garantie statt der
                # Producer-seitigen Index-1-Spezialfall-Pruefung (die eine
                # rohe zweite Correction mit korrektur_index=2 nicht sieht).
                if tgt_type == "review_competition_recorded":
                    prior_correction_id = seen_review_correction_target.get(sid)
                    if prior_correction_id is not None:
                        raise ValueError(
                            "hoechstens eine review_competition_recorded-Correction je "
                            "Ziel-Ereignis erlaubt; %s ist bereits final abgeschlossen "
                            "durch %s" % (sid, prior_correction_id)
                        )

                if event.get("correction_target_type") == "finding_recorded":
                    # Befund-Hochstufung 'bestaetigt': Historienpruefung ueber >=2
                    # verschiedene, im Lager existierende Befund-Laeufe (Schaerfung 2).
                    if event.get("status") == "bestaetigt":
                        refs = event.get("referenz_laeufe") or []
                        present = {r for r in refs if r in finding_laeufe}
                        if len(present) < 2:
                            raise ValueError(
                                "finding 'bestaetigt' verlangt >=2 unabhaengige, im Lager "
                                "existierende Referenz-Laeufe (Historienpruefung) — "
                                "vorhanden: %s" % sorted(present)
                            )
                        # Fix 2 (b) Bezugs-Tor: 2 Laeufe DESSELBEN Befund-Musters, nicht
                        # 2 beliebige — der superseded Ziel-Lauf muss unter den
                        # referenzierten (existierenden Befund-)Laeufen sein.
                        target_lauf = seen_finding_lauf.get(sid)
                        if target_lauf is None or target_lauf not in present:
                            raise ValueError(
                                "finding 'bestaetigt': der superseded Ziel-Lauf %r muss "
                                "unter den referenzierten Befund-Laeufen %s sein "
                                "(2 unabhaengige Laeufe DESSELBEN Musters)"
                                % (target_lauf, sorted(present))
                            )
                        # Blocker 2 (Muster-/Kategorie-Bindung): die behauptete Ursache-
                        # Kategorie muss sich ueber >=2 der referenzierten, im Lager
                        # existierenden Befund-Laeufe WIEDERHOLEN. Sonst erhebt der Akt
                        # eine Ursache, die nur ein einziger Lauf stuetzt (REFERENZ
                        # Z.29-31) — Ziel-Lauf + sachfremder Lauf reicht NICHT.
                        bk = event.get("bestaetigte_kategorie")
                        runs_mit_kat = {
                            r for r in present
                            if bk in finding_lauf_kategorien.get(r, set())
                        }
                        if len(runs_mit_kat) < 2:
                            raise ValueError(
                                "finding 'bestaetigt': die behauptete Ursache-Kategorie "
                                "%r wiederholt sich nicht ueber >=2 der referenzierten "
                                "Befund-Laeufe (traegt sie: %s) — eine Kategorie darf erst "
                                "zur Ursache erhoben werden, wenn sie sich ueber mehrere "
                                "Laeufe wiederholt" % (bk, sorted(runs_mit_kat))
                            )

            # W-SBL-2 Haertung P1-2: previous_event_hash = Kettenkopf, ermittelt
            # per Verkettungs-Graph-Traversierung ueber die im Scan gesammelten
            # gehashten Ereignisse (None -> Genesis, noch kein gehashtes
            # Ereignis im Lager). Fail-closed bei bereits inkonsistenter Kette
            # (ValueError, kein Rate-Fallback auf einen der Kandidaten).
            # event_hash = sha256(canonical_json(event) + "|prev=" + previous_event_hash).
            # Beide Felder werden HIER, noch innerhalb desselben kritischen
            # Lock-Abschnitts wie der Scan, berechnet und angehaengt — kein
            # zweiter Scan-Durchlauf, kein Race zwischen Kettenkopf-Ermittlung
            # und Schreiben (Risiko aus dem Panel-Sieger-Plan explizit adressiert).
            try:
                previous_event_hash = schema.chain_tip(hashed_events_seen)
            except ValueError as exc:
                raise ValueError(
                    "Hash-Kette im Lager bereits inkonsistent — Kettenkopf nicht "
                    "eindeutig ermittelbar, es wird nichts geschrieben: %s" % exc
                )
            event_hash = schema.compute_event_hash(event, previous_event_hash)
            final_event = dict(event)
            final_event["event_hash"] = event_hash
            final_event["previous_event_hash"] = previous_event_hash
            # Formvalidierung der Ketten-Felder (billig, additiv) — faengt einen
            # zukuenftigen Vertragsbruch (z.B. falsches Hash-Format) VOR dem
            # Schreiben, statt eine kaputte Zeile ins append-only Lager zu haengen.
            schema.validate_event(final_event)
            final_canon = schema.canonical_json(final_event)

            target = directory / ("%s.jsonl" % month)
            with open(target, "a", encoding="utf-8") as tf:
                tf.write(final_canon + "\n")
                tf.flush()
                os.fsync(tf.fileno())
            return AppendResult("appended", event_id, str(target))
        finally:
            _os_unlock(lock_fh)


def append_to_outbox(event, live_dir=None, set_id=None):
    """Set-Worktree-Schreibweg (W-SBL-Outbox-1 Aufgabe 1, Panel-Sieger P2
    "wellenspezifisch"): schreibt ein validiertes Ereignis OHNE Ketten-Felder
    in eine EIGENE, kollisionsfreie Outbox-Datei je (set_id, event_id) --
    NIE in die geteilte Monats-Lager-Datei. Zwei Set-Worktrees, die im selben
    Zeitfenster schreiben, landen dadurch nie mehr in derselben Zeile/Datei,
    also nie mehr in einem Git-Zeilen-Merge-Konflikt (der empirische Schmerz-
    punkt aus dem Kontext-Brief: 4 handgeloeste Konflikte in 8 Tagen).

    NUR fuer Set-Worktrees gedacht (Guard: is_hauptordner() muss False
    sein) -- der Hauptordner schreibt weiterhin direkt ueber append_event,
    weil er als einziger Prozess den echten globalen Kettenzustand sieht.
    Bei Aufruf aus dem Hauptordner: ValueError, NICHTS geschrieben
    (fail-closed, kein stiller Doppel-Pfad).

    event traegt wie bei append_event KEINE event_hash/previous_event_hash-
    Felder (Producer-Vertrag) -- diese Funktion leitet sie NICHT ab (das
    bleibt allein append_event()s Aufgabe, aufgerufen aus
    consolidate_outbox(); kein zweiter Ketten-Ableitungs-Code, Panel-
    Sieger-Plan Aufgabe 2 / Kernel "Ein-Werkzeug-Prinzip").

    set_id ist PFLICHT (kein Default/Raten -- der Dateiname
    outbox/<set_id>-<event_id>.jsonl haengt direkt davon ab; ein falscher
    Default wuerde zwei verschiedene Sets in dieselbe Datei schreiben lassen
    und den Kollisionsfreiheits-Zweck genau dieser Funktion unterlaufen).

    Konfliktregel identisch zu append_event (Schritt 5 im Modul-Docstring):
    gleiche (set_id, event_id) + identischer Inhalt = No-op; gleiche
    (set_id, event_id) + anderer Inhalt = Fehler, nichts geschrieben.

    Returns OutboxResult("queued"|"noop", event_id, path). Wirft ValueError
    bei Schema-Verstoss, fehlender set_id, Ketten-Feldern in der Producer-
    Payload, Hauptordner-Aufruf oder Inhalts-Konflikt -- in allen
    Fehlerfaellen wird nichts geschrieben."""
    if is_hauptordner():
        raise ValueError(
            "append_to_outbox() ist NUR fuer Set-Worktrees gedacht (der "
            "strukturelle Schreibweg gegen Git-Zeilen-Merge-Konflikte, "
            "W-SBL-Outbox-1 Aufgabe 1) -- der Hauptordner schreibt "
            "weiterhin direkt ueber append_event() (er sieht als einziger "
            "Prozess den echten globalen Kettenzustand)."
        )
    if not set_id:
        raise ValueError(
            "append_to_outbox() braucht set_id (kein Default/Raten -- der "
            "kollisionsfreie Dateiname outbox/<set_id>-<event_id>.jsonl "
            "haengt direkt davon ab)"
        )
    schema.validate_event(event)
    if any(k in event for k in schema.HASH_CHAIN_FIELDS):
        raise ValueError(
            "append_to_outbox(): Producer-Payload darf event_hash/"
            "previous_event_hash nicht selbst tragen -- die Ketten-Felder "
            "werden ausschliesslich in consolidate_outbox() -> "
            "append_event() abgeleitet (Ein-Werkzeug-Prinzip, kein "
            "zweiter Ableitungs-Code)."
        )
    event_id = event["event_id"]
    canon = schema.canonical_json(event)

    directory = _live_dir(live_dir) / OUTBOX_DIRNAME
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / ("%s-%s.jsonl" % (set_id, event_id))

    if target.exists():
        existing = target.read_text(encoding="utf-8").strip()
        if existing == canon:
            return OutboxResult("noop", event_id, str(target))
        raise ValueError(
            "Outbox-Datei %s existiert bereits mit anderem Inhalt -- "
            "Aenderung nur ueber neues correction-Ereignis" % target
        )

    with open(target, "w", encoding="utf-8") as tf:
        tf.write(canon + "\n")
        tf.flush()
        os.fsync(tf.fileno())
    return OutboxResult("queued", event_id, str(target))


def consolidate_outbox(live_dir=None):
    """Konsolidierungs-Funktion (W-SBL-Outbox-1 Aufgabe 2, Panel-Sieger P2):
    liest ALLE outbox/*.jsonl-Dateien, sortiert sie deterministisch (Feld
    datum, Tie-Break event_id) und haengt sie EINZELN, in dieser Reihen-
    folge, ueber den bestehenden append_event()-Pfad an das echte Lager an
    -- Ketten-Felder werden dort abgeleitet (Ein-Werkzeug-Prinzip:
    append_event bleibt die EINZIGE Stelle, die event_hash/
    previous_event_hash berechnet, kein zweiter Ableitungs-Code hier).
    Nach jedem erfolgreichen Anhang wird die verarbeitete Outbox-Datei
    geloescht.

    Bewusst betrieblich (nicht Laufzeit-erzwungen) auf den Hauptordner-
    main-Stand beschraenkt (Panel-Sieger-Plan Aufgabe 2): live_dir ist fuer
    hermetische Tests frei ueberschreibbar und traegt selbst KEIN Worktree-
    Identitaets-Signal (anders als append_to_outbox(), das ueber
    is_hauptordner() den AUSFUEHRENDEN Worktree prueft) -- ein Laufzeit-
    Guard hier wuerde entweder den Test-Seam sperren oder, bei einer
    Pruefung gegen live_dir statt gegen den ausfuehrenden Worktree, nichts
    Zuverlaessiges pruefen (ein tmp_path-Verzeichnis ist nie "Hauptordner").
    Die Beschraenkung ist darum eine dokumentierte betriebliche Konvention
    (der duenne CLI-Einstiegspunkt bench_live_record.py consolidate wird
    nur vom Ledger-Owner/aus dem Hauptordner heraus aufgerufen), kein
    stilles Limit: jeder Aufrufer sieht diesen Docstring.

    Idempotent bei einem Abbruch mitten in der Schleife: eine bereits
    angehaengte, aber noch nicht geloeschte Outbox-Datei wird beim naechsten
    Lauf erneut an append_event() gereicht, das sie -- weil bereits
    inhaltsgleich im Lager vorhanden (Vergleich OHNE Ketten-Felder, siehe
    append_event-Docstring Schritt 5) -- als "noop" behandelt; die Datei
    wird danach trotzdem geloescht (verarbeitet).

    Returns Liste der AppendResult-Objekte in Konsolidierungs-Reihenfolge
    (leer, wenn keine Outbox existiert oder sie leer ist). Wirft ValueError
    bei einer beschaedigten Outbox-Zeile oder wenn append_event() selbst
    fehlschlaegt (z.B. Hash-Kette bereits inkonsistent) -- in letzterem
    Fall bleiben die NOCH NICHT verarbeiteten Outbox-Dateien unangetastet
    liegen (fail-closed, kein Teil-Verlust: die bereits erfolgreich
    angehaengten wurden schon geloescht, der Rest wartet auf den naechsten
    Lauf)."""
    directory = _live_dir(live_dir) / OUTBOX_DIRNAME
    if not directory.is_dir():
        return []

    entries = []
    for path in sorted(directory.glob("*.jsonl")):
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("Beschaedigte Outbox-Datei %s: %s" % (path, exc))
        # Fail-closed VOR dem Sortieren (Kernel P0 "keine stillen Limits"):
        # `datum`/`event_id` sind Pflichtfelder (append_to_outbox validiert
        # sie vor jedem Schreiben) -- ein fehlendes/leeres Feld hier bedeutet
        # eine beschaedigte/manipulierte Outbox-Datei, kein legitimer
        # Sortier-Randfall. Ohne diese Pruefung wuerde ein fehlendes `datum`
        # entweder (a) mit einem stillen ""-Default in der Sortierung
        # verschwinden, oder (b) den Sort-Vergleich mit einer kryptischen
        # TypeError abbrechen statt mit einer klaren, dateibezogenen
        # Fehlermeldung.
        try:
            schema.validate_event(obj)
        except ValueError as exc:
            raise ValueError("Beschaedigte Outbox-Datei %s (Schema-Verstoss): %s" % (path, exc))
        entries.append((obj, path))

    # Deterministische Reihenfolge (Panel-Sieger-Plan Aufgabe 2 + Test-
    # Anforderung Aufgabe 6): Feld datum, Tie-Break event_id -- NICHT die
    # Verzeichnis-Scan-/Dateinamens-Reihenfolge (die haengt vom zufaelligen
    # Merge-Zeitpunkt der Outbox-Dateien ab, nicht von der echten
    # Entstehungsreihenfolge der Ereignisse). Beide Felder sind durch die
    # obige validate_event()-Pruefung bereits als vorhanden/nicht-leer
    # garantiert -- kein Default noetig.
    entries.sort(key=lambda pair: (pair[0]["datum"], pair[0]["event_id"]))

    results = []
    for obj, path in entries:
        result = append_event(obj, live_dir=live_dir)
        results.append(result)
        path.unlink()
    return results


def _cli_consolidate(live_dir=None):
    """Duenner CLI-Einstiegspunkt (W-SBL-Outbox-1 Aufgabe 3, Panel-Sieger-
    Plan: 'manuell/ueber einen duennen CLI-Einstiegspunkt', NICHT als
    Zwangsschritt in welle_merge.py verdrahtet -- bei 3-4 Events/Tag lohnt
    sich noch kein automatischer Zwangsaufruf bei JEDEM Merge, siehe Plan-
    Abschnitt 'Bewusst anders' Punkt 3). Druckt eine Zeile je konsolidiertem
    Ereignis + eine Abschlusszeile, Exit-Code 0 bei Erfolg (auch bei leerer
    Outbox), 1 bei ValueError (Beschaedigung/Ketten-Konflikt -- fail-loud,
    kein stilles Verschlucken)."""
    try:
        results = consolidate_outbox(live_dir=live_dir)
    except ValueError as exc:
        print("[consolidate] FEHLER: %s" % exc)
        return 1
    for r in results:
        print("[consolidate] %s event_id=%s -> %s" % (r.status, r.event_id, r.path))
    print("[consolidate] OK %d Ereignis(se) konsolidiert." % len(results))
    return 0


def main():
    import argparse

    parser = argparse.ArgumentParser(
        prog="bench_live_record",
        description="Roh-Lager-Schreiber (W-SBL-1) -- Outbox-Konsolidierung "
                    "(W-SBL-Outbox-1).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_c = sub.add_parser(
        "consolidate",
        help="Alle outbox/*.jsonl des Lagers (bench_data/live) in die "
             "kanonische Lager-Datei uebernehmen (Ketten-Felder via "
             "append_event), verarbeitete Outbox-Dateien loeschen.",
    )
    p_c.add_argument("--live-dir", default=None,
                     help="Test-Seam: Lager-Root-Override (Default: echtes Lager).")
    args = parser.parse_args()
    if args.cmd == "consolidate":
        return _cli_consolidate(live_dir=args.live_dir)
    parser.print_help()
    return 1


if __name__ == "__main__":
    import sys as _sys
    _sys.exit(main())
