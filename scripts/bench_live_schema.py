"""bench_live_schema.py — SYS-BENCH-LIVE-01 Welle 1 (W-SBL-1).

Reine Definitions- + Validierungsschicht des Live-Rekorders. Dieses Modul
schreibt NIE ins Lager (kein File-Open auf bench_data/live/*). Es kennt die
Feld-Vertraege, die Enums, die deterministischen ID-Ableitungen und die
Kanonisierung — und liefert `validate_event`, das ein Ereignis entweder
durchwinkt (None) oder mit ValueError abweist.

Architektur (ein Modul = eine Verantwortlichkeit):
    schema  = Definition/Validierung   (dieses Modul, kein Schreiber)
    record  = einziger Schreiber       (bench_live_record.py)
    import  = read-only Producer       (bench_live_plan_import.py)
Keine Rueckimporte aus record/import -> keine zirkulaeren Importe (Z.12).

Rekorder != Richter: dieses Modul leitet KEINE Wertung/Score ab. Es validiert
nur Form + Konsistenz (inkl. Kosten-Summenpruefung), erfindet nie Werte.

Ehrlichkeits-Tuersteher (W-SBL-1 Haertung 2026-07-16):
  - Deterministische IDs erzwungen: event_id/competition_id MUESSEN gleich der
    UUIDv5-Ableitung sein (kein Fremd-UUID durchlassen).
  - Eignung (ELIGIBLE_CANDIDATE_STATUS): nur ein eignungsfaehiger Kandidat mit
    belegter Identitaet darf Gewinner sein. `identity_unverified`/unbelegte
    Identitaet (modell/provider/cli == "unknown") gewinnt NIE.
  - Zahlen: bool ist keine Zahl, NaN/Infinity abgewiesen.
  - Datum: hart UTC (Offset +00:00 / "Z"), keine stille Zeitzonen-Konvertierung.
  - correction ist ein vollstaendiger eigener Vertrag mit eigener det. Identitaet.

Feld-Vertrag (Typ / Nullbarkeit / Format) — Ereignis-Ebene
-----------------------------------------------------------------------------
schema_version   str  nicht-null  == "live-bench/v1"
event_id         str  nicht-null  UUIDv5-String == deterministische Ableitung
event_type       str  nicht-null  in EVENT_TYPES
competition_id   str  nicht-null  UUIDv5-String == derive_competition_id(welle_id)
datum            str  nicht-null  ISO-8601 mit UTC ("...Z" / "+00:00") — hart
set              str  nicht-null  Set-Kuerzel (z.B. "ticket-9001")
art              str  nicht-null  in ART_VALUES
welle_id         str  nicht-null  Wellen-Kennung
prompt_version   str  nicht-null  Version/Hash des Briefs ("unknown" erlaubt = ehrlich)
gate_version     str  nicht-null  Gate-/Panel-Kennung
quelle           str  nicht-null  Herkunft des Ereignisses
event_status     str  nicht-null  in EVENT_STATUS_VALUES; competition/single: == derive
ausnahmegrund    str  nullbar     Grund fuer Abweichung vom Default (3 diverse Kandidaten)
modelle          list nicht-null  Kandidatenliste (je Eintrag REQUIRED_CANDIDATE_FIELDS)
gewinner         str|null         competition: "none"|kandidat_id ; single_run: null
score_urteil     any  nullbar     Produzenten-/Panel-Urteil (nie vom Rekorder erzeugt)
kosten           dict nicht-null  {brutto,nacharbeit,netto,waehrung,ermittlung}
latency_ms       int  nullbar     vom Produzenten geliefert (kein bool)
budget           any  nullbar     Budget-Angabe des Laufs
datenschutzklasse str nicht-null  in TRUST_ALLOWED (T0/T1); T2/T3 -> Abweisung Welle 1
comparison_eligible bool nicht-null  art=plan -> zwingend False (Welle 1)
eval_version     str|null         art=plan -> zwingend null (Welle 1)
competition_basis str nicht-null  art=plan -> "panel_lenses"
fairness_class   str  nicht-null  art=plan -> "non_model_comparable"
input_fingerprint str nullbar     Fingerprint des Input-/Ausgangsstands
matrix_write_blocked_reason str   nur art=plan Pflicht -> "P_CALIBRATION_PENDING"
supersedes_event_id str           nur event_type=correction Pflicht (nicht-leer)
korrektur_index  int              nur correction Pflicht (>=1) — Teil der det. Identitaet
correction_target_type str        nur correction Pflicht (in CORRECTION_TARGET_TYPES)

Feld-Vertrag — Kandidat-Ebene (REQUIRED_CANDIDATE_FIELDS)
-----------------------------------------------------------------------------
kandidat_id      str  nicht-null  eindeutig je Ereignis
modell/provider/cli str            nicht-leer; "unknown" erlaubt -> erzwingt identity_unverified
cli_version/modell_version str      nicht-leer
reasoning_stufe  dict {angefordert,bedient}  (nicht-leere Strings)
angefordert      dict {modell,provider,cli,reasoning_stufe}  (nicht-leere Strings)
bedient          dict {modell,provider,cli,reasoning_stufe,evidence_ref}  (nicht-leere Strings)
candidate_status str  in CANDIDATE_STATUS_VALUES
score_urteil     any  Produzenten-/Panel-Urteil
kosten           dict {brutto,nacharbeit,netto,waehrung,ermittlung}
latency_ms       int  nullbar (kein bool)
reissleine_flag  bool nicht-null

Entkopplung (W-SBL-Exec-1)
-----------------------------------------------------------------------------
`validate_event` prueft zuerst den gemeinsamen Minimal-Umschlag
(COMMON_EVENT_FIELDS) und verzweigt DANN pro event_type. Die Wettbewerbsfelder
(competition_id/modelle/gewinner/budget/comparison_eligible/...) sind KEINE
globale Pflicht mehr, sondern nur der Wettbewerbs-Familie (COMPETITION_FAMILY_FIELDS)
zugeordnet. `finding_recorded` hat einen eigenen Validator-Zweig.

Feld-Vertrag — finding_recorded (Ausfuehrungs-Befund, FINDING_REQUIRED_FIELDS)
-----------------------------------------------------------------------------
Umschlag  : schema_version · event_id · event_type · welle_id · datum(=Record-Zeit,
            UTC) · set · event_status(=="finding_"+status)
lauf_id          str  nicht-null  Befund-ID (z.B. BENCH-EXEC-001); Teil der det. event_id
welle            str  nicht-null  == welle_id (Umschlag-Konsistenz)
aufgabe          str  nicht-null  Kurzbeschreibung des Laufs
router           dict {cli,modell}                (nicht-leere Strings)
ausfuehrung      dict {cli,modell,adapter}        (nicht-leere Strings)
beobachtung      str  nicht-null  was passierte (ohne Deutung)
kandidaten       list [{kategorie in FINDING_CANDIDATE_CATEGORIES,
                        staerke in FINDING_STRENGTH_VALUES}]  (>=1, mehrere erlaubt)
belege           list nicht-leer  nicht-leere Strings (Logs/Tests/Schritte)
gegenbeleg       str  nicht-null  was funktionierte ("unknown" erlaubt)
wirkung          str  nicht-null  Zeit/Kosten/Blockade/Nacharbeit
status           str  in FINDING_STATUS_VALUES; Erst-Write NUR offen/eingegrenzt
harness_version  str  nicht-null  ("unknown" erlaubt)
zeit             str  nicht-null  Zeitpunkt des Laufs ("unknown" erlaubt) — != datum
kosten_quota     str|null  optional ("?" = unbekannt)

Rekorder = Quittungsstelle, nicht Richter (REFERENZ Z.11-12/Z.92): ein Befund
raet NIE eine Ursache, traegt KEIN Score/model_scores (FINDING_FORBIDDEN_FIELDS)
und aendert weder Modellwertung noch Prozessregel. `bestaetigt` ist ein
kuratierter Nachtrag ueber >=2 unabhaengige Laeufe (correction-artiger Status-Akt,
Historienpruefung im Schreiber), NIE ein Erst-Write-Check. Der 'bestaetigt'-Akt
traegt Pflichtfeld `bestaetigte_kategorie` (genau eine aus FINDING_CANDIDATE_
CATEGORIES) — und der Schreiber erlaubt die Hochstufung nur, wenn sich DIESE
Kategorie ueber >=2 der referenzierten Laeufe wiederholt (REFERENZ Z.29-31:
erst wiederholbare Belege duerfen eine Kandidaten-Kategorie zur Ursache erheben).

Hash-Kette (W-SBL-2 Haertung, Panel-Sieger P3, Hans-Go 2026-07-23)
-----------------------------------------------------------------------------
Additive, OPTIONALE Umschlagfelder `event_hash` (str, 64-stelliger sha256-hex)
und `previous_event_hash` (str|null, ebensolches Format) machen eine
nachtraegliche Aenderung ODER Loeschung einer Lager-Zeile ERKENNBAR — nicht
UNMOEGLICH. Wer Schreibzugriff auf die JSONL-Datei hat, kann grundsaetzlich
die gesamte nachfolgende Kette neu berechnen; die Kette ist ein
Erkennungsmechanismus, kein Schreibschutz (ehrlich benannt, kein
"Manipulationssicherheit"-Overpromise ohne diese Einschraenkung).

`compute_event_hash(event_without_hash_fields, previous_event_hash)` leitet
das Kettenglied ab: `sha256(canonical_json(event) + "|prev=" + (previous_event_hash
or ""))` — kanonisches JSON (ohne die Kettenfelder selbst, sonst zirkulaere
Verkettung), mit einem `"|prev="`-Praefix an den Vorgaenger-Hash gehaengt (leerer
String statt `previous_event_hash`, wenn dieses Genesis ist).
`validate_event` prueft NUR die FORM der Ketten-Felder (nicht-leerer hex-String
bzw. null) — die Verkettung selbst (previous_event_hash-Ermittlung, Nachrechnung
gegen den Kettenkopf) pruefen der Schreiber (bench_live_record.append_event) und
der Replay-Validator (bench_live_replay_validator.py), NICHT dieses Modul.

Kettenkopf-Ermittlung (W-SBL-2 Haertung P1-2, Regression 2026-07-23): der
Kettenkopf (welches Ereignis das naechste anzufuegende `previous_event_hash`
erhaelt) wird durch `chain_tip()` ueber die `previous_event_hash`-VERKETTUNG
selbst ermittelt (Graph-Traversierung von der Genesis bis zum losen Ende) —
NICHT durch die Datei-/Zeilen-Scan-Reihenfolge. Ein Ereignis landet in der
Monatsdatei, die zu SEINEM `datum`-Feld passt (nicht in der zuletzt
gescannten Datei) — ein rueckdatierter, aber gueltiger Import (z.B. ein
Juli-Ereignis NACH einem bereits geschriebenen August-Ereignis) darf die
Kette nicht als Bruch erscheinen lassen, nur weil seine Monatsdatei
alphabetisch frueher als eine bereits existierende spaetere Datei steht.

Cutover-Entscheidung (Hans-Go, GENESIS statt retroaktiv, Panel-Sieger P3 +
Delta 1): die Kette beginnt bei der ERSTEN nach diesem Bau (W-SBL-2,
2026-07-23) neu geschriebenen Zeile mit previous_event_hash=null. Der
komplette Alt-Bestand (Beleg-Lager bench_data/live, Datei 2026-07.jsonl, Stand
Commit f21ea036d295b2a23df54cff0293ab4e1bc6409f, 2026-07-23) bleibt
UNVERAENDERT und OHNE event_hash/previous_event_hash liegen — append-only
bleibt heilig, KEIN Rewrite der Historie fuer eine nachtraeglich berechnete
Schein-Vollstaendigkeit. Eine retroaktive Verkettung des Alt-Bestands wurde
bewusst VERWORFEN (Panel-Delta 1, Option B): sie wuerde nur beweisen
"unveraendert seit Migrations-Zeitpunkt", nicht seit Entstehung — mehr
Aufwand fuer eine Schein-Vollstaendigkeit, die der git-Historie (die den
Alt-Bestand bereits abdeckt) nichts hinzufuegt. Wer den Alt-Bestand pruefen
will, nutzt den optionalen `--verify-git-anchor`-Weg von
bench_live_replay_validator.py (Option C: vergleicht die ungehashten Zeilen
gegen den Git-Blame-Commit, der sie zuletzt unveraendert eingefuehrt hat),
NICHT die Hash-Kette.

Zweite Haertungsrunde (Codex-Review-2, 2026-07-23, 3 P1-Funde):
Fund 1 — `build_hash_chain_index`/`chain_tip` erkennen jetzt Hash-Duplikate/
-Kollisionen (zwei Ereignisse mit identischem `event_hash`, aber
unterschiedlichem `previous_event_hash`) explizit als ValueError, statt sie
via `by_hash[eh] = ev`-Ueberschreiben stillschweigend zu kollabieren und die
Vollstaendigkeitspruefung dann gegen die bereits kollabierte Groesse laufen
zu lassen (siehe `build_hash_chain_index`-Docstring). Fund 2 —
`build_hash_chain_index` ruft `validate_hash_chain_fields` jetzt auf JEDES
Ereignis mit gueltigem `event_hash` auf, BEVOR es in den Graph aufgenommen
wird — ein historisches Ereignis mit formfehlerhaftem `previous_event_hash`
(z.B. int statt str/null) blockiert damit auch den SCHREIBER (ueber
`chain_tip`), nicht nur den Replay-Validator (der seine eigene, unabhaengige
Formpruefung schon vorher hatte).

Dritte Haertungsrunde (Codex-Review-3, 2026-07-23, 1 Fix + 1 dokumentierte
Grenze):
Fix — `bench_live_record.append_event` filterte historische Ereignisse mit
BESCHAEDIGTEM `event_hash` (leer, null, falscher Typ) bislang still aus dem
Scan-Ergebnis heraus, BEVOR sie `chain_tip`/`validate_hash_chain_fields`
erreichten (der Truthy-Check `isinstance(eh, str) and eh` liess sie einfach
durchfallen). Ein manipuliertes letztes Kettenglied (z.B. `event_hash` auf
`""` gesetzt) wurde dadurch ignoriert statt erkannt — der Schreiber haette
unbemerkt auf dem verkuerzten Praefix weitergebaut. Der Schreiber ruft
`validate_hash_chain_fields` jetzt explizit auf jedes Objekt auf, das
mindestens einen der beiden Ketten-Schluessel TRAEGT (unabhaengig vom Wert),
aber keinen gueltigen `event_hash` hat — echte Alt-Ereignisse (die laut
Cutover-Vertrag GAR KEINEN der beiden Schluessel tragen) bleiben davon
unberuehrt.

Bekannte, inhaerente Grenze (keine Implementierungs-Luecke): die Kette macht
Aenderung, Einfuegung und (nach obigen Haertungen) so gut wie jede Loeschung
MITTEN in der Kette erkennbar. Das Entfernen der ALLERLETZTEN (neuesten)
gehashten Zeile ist ohne einen externen, unabhaengig gespeicherten
"Tip-Anker" (ein periodisch ausserhalb des Lagers notariertes Referenzwert
des aktuell gueltigen Kettenkopf-Hash) grundsaetzlich NICHT erkennbar — wer
Schreibzugriff hat, entfernt die letzte Zeile, und die verbleibende Kette
sieht vollstaendig und konsistent aus (sie ENDET einfach frueher, was von
innen nicht von "es gab nie mehr" zu unterscheiden ist). Das ist eine
bekannte, inhaerente Eigenschaft von Hash-Ketten ohne externe Verankerung,
keine Luecke dieser Implementierung. Ein Tip-Anker-Mechanismus ist NICHT
Teil dieser Welle (W-SBL-2) — er wuerde in Richtung der bereits verschobenen
Manifest-/Quarantaene-Wellen gehen und ist als Folge-Punkt offen, falls Hans
das spaeter will.

Review-Wettbewerb (W-SBL-5, additiv, Panel-Sieger P1 + Graft 1+2, 2026-07-24):
zusaetzliche, AUSSCHLIESSLICH bei `art="review"` erlaubte Felder fuer den
Review-Anschluss ans Live-Ledger (Codex-Direct-CLI-Runden + Router-Triage +
Auditor-Final-Gate, bereits laufender Prozess laut PROT_2026-07-23_set-c.md
Section2-4 -- kein neuer Dispatcher). Envelope: `winner_scope` (operational/
final) und `recall_status` (pending/closed) -- ein Erst-Write traegt IMMER
`operational`/`pending`; nur der dedizierte Ground-Truth-Nachtrag
(`correction`, `correction_target_type="review_competition_recorded"`) darf
auf `final`/`closed` flippen. Kandidat: optionale `funde`-Liste (je
gemeldetem Fund `{ort_ref, verifikation}`) plus optionales `recall`
(erst im Ground-Truth-Nachtrag erlaubt). `ort_ref` ist AUSSCHLIESSLICH ein
`datei:zeile`-Pointer (Graft 1, Kernel P0 "Keine Secrets lesen/kopieren") --
nie Volltext/Code-Ausschnitt/Diff. `verifikation.verifiziert_durch` ist eine
EXAKTE Gate-Lauf-Referenz (`<prefix>:<bezug>`, Graft 2) -- nie ein generisches
Label wie "der Auditor"/"Codex". Precision-/Tie-Break-Berechnung lebt im
Producer (bench_live_review_record.py), NICHT hier -- dieses Modul validiert
nur Form, es bleibt Quittungsstelle (Reissleine "Rekorder wird zur
Bewertungslogik aufgeblasen").
"""

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timedelta, timezone

SCHEMA_VERSION = "live-bench/v1"

# Fest erzeugte Namespace-UUID (einmalig generiert 2026-07-16, hart eingetragen).
NAMESPACE_KS = uuid.UUID("88f0143c-08c7-4635-84d6-aee378e2553e")

EVENT_TYPES = (
    "competition_recorded",
    "single_run_recorded",
    "correction",
    "finding_recorded",  # W-SBL-Exec-1: Ausfuehrungs-Befund (entkoppelter Vertrag).
)
ART_VALUES = ("plan", "bau", "review", "einzellauf")

# Ziel-Formen, die ein correction-Ereignis ersetzen kann (nicht "correction" selbst).
# W-SBL-Exec-1 Schaerfung 2: finding_recorded ist correction-faehig — die
# Hochstufung eines Befunds auf `bestaetigt` ist ein separater, append-only
# Status-Akt (correction-artig), KEIN Erst-Write-Ableiten.
CORRECTION_TARGET_TYPES = (
    "competition_recorded",
    "single_run_recorded",
    "finding_recorded",
    # W-SBL-5 additiv: Ground-Truth-Abschluss eines Review-Wettbewerbs
    # (correction auf ein art="review" competition_recorded-Ereignis).
    "review_competition_recorded",
)

# Trust-Level: T0 oeffentlich/synthetisch, T1 intern. T2/T3 in Welle 1 abgewiesen.
TRUST_ALL = ("T0", "T1", "T2", "T3")
TRUST_ALLOWED = ("T0", "T1")

# Zwei GETRENNTE Status-Enums (Blocker 9).
# W-SBL-Exec-1: finding_-Status ist die strukturell abgeleitete Ereignis-Ebene des
# Befund-Lebenszyklus (aus dem Domaenen-Feld `status` gemappt: "finding_"+status).
EVENT_STATUS_VALUES = (
    "recorded",
    "no_winner",
    "single_run_not_competition",
    "incomplete",
    "finding_offen",
    "finding_eingegrenzt",
    "finding_bestaetigt",
    "finding_verworfen",
)
CANDIDATE_STATUS_VALUES = (
    "success",
    "timeout",
    "abbruch",
    "invalid_output",
    "gate_red",
    "audit_red",
    "provider_unavailable",
    "quota_exceeded",
    "budget_aborted",
    "empty_output",
    "served_mismatch",
    "identity_unverified",
    "not_selected",
    "winner",
)

# Eignungs-Regel (Haertung Blocker 1+9): NUR ein Kandidat, der als Wettbewerbs-
# Teilnehmer platziert wurde ("winner"/"not_selected") UND belegte Identitaet hat,
# ist "geeignet". Ein roher `success` ohne Platzierung ist NICHT eignungsfaehig
# (kein Vergleichsteilnehmer) — deckt sich mit Testfall 7 ("kein Kandidat geeignet").
ELIGIBLE_CANDIDATE_STATUS = ("winner", "not_selected")

# --- Review-Wettbewerb (W-SBL-5, additiv) -----------------------------------
# Nur bei art="review" gesetzt/erlaubt (Validierungs-Guard in
# _validate_competition_family). Rekorder bleibt Quittungsstelle: die
# Precision-/Tie-Break-Berechnung lebt im Producer
# (bench_live_review_record.py), NICHT hier (Reissleine "Rekorder wird zur
# Bewertungslogik aufgeblasen").
VERIFIKATION_STATUS_VALUES = ("verified_true", "verified_false", "unverified")
WINNER_SCOPE_VALUES = ("operational", "final")
RECALL_STATUS_VALUES = ("pending", "closed")

# candidate.funde[].verifikation.verifiziert_durch (Graft 2, Panel W-SBL-5):
# muss eine EXAKTE, konkrete Gate-Lauf-Referenz sein, nie ein generisches
# Label ("der Auditor"/"Codex"). Geschlossene Praefix-Allowlist der heute
# belegten Gate-Laeufe (PROT_2026-07-23_set-c.md Abschnitt 2-4: Codex-Direct-
# CLI-Runde -> codex_post, Router-Triage -> router_triage, Auditor-Final-Gate
# -> auditor, gegencheck.py-Tor -> gegencheck, J2-Minderheitsbericht
# PANEL_W-SBL-5.md nennt gegencheck.py:278-301 konkret). Konsequenz eines
# unbekannten Praefixes: ValueError, nichts geschrieben -- kein stilles
# Durchlassen eines pauschalen Labels.
_VERIFIZIERT_DURCH_PREFIXES = ("auditor", "codex_post", "router_triage", "gegencheck")
_VERIFIZIERT_DURCH_RE = re.compile(
    r"^(?:%s):\S.*$" % "|".join(_VERIFIZIERT_DURCH_PREFIXES)
)
REQUIRED_VERIFIKATION_FIELDS = ("status", "verifiziert_durch", "zeitpunkt")


def validate_verifiziert_durch(vd, feld_ref):
    """Oeffentlicher Format-Check des 'verifiziert_durch'-Formatvertrags
    (Graft 2). Wiederverwendet von `_validate_verifikation` (candidate.funde
    [].verifikation.verifiziert_durch) UND vom Producer
    bench_live_review_record.close_review_ground_truth fuer
    score_urteil.ground_truth_verifiziert_durch -- Fix P1-1 (W-SBL-5
    Gegencheck Runde 1, Direct-CLI GLM-5.2): dieser Ground-Truth-Bezugsanker
    liegt in `score_urteil` (schema-frei, any-Feld) und umging den Regex
    bisher komplett; der Producer-Docstring versprach explizit "gleiches
    Format wie funde[].verifikation.verifiziert_durch" -- live bewiesen:
    ein generisches Label ('der Auditor') wurde klaglos uebernommen.

    `feld_ref`: bereits fertig formatierte Feldbezeichnung fuer die
    Fehlermeldung (z.B. 'candidate[0].funde[0].verifikation.verifiziert_durch'
    oder 'close_review_ground_truth(ground_truth_verifiziert_durch)').

    Raises ValueError bei ungueltigem Format -- fail-closed, keine stille
    Annahme.
    """
    if not isinstance(vd, str) or not _VERIFIZIERT_DURCH_RE.match(vd):
        raise ValueError(
            "%s muss eine exakte Gate-Lauf-Referenz sein "
            "('<prefix>:<konkreter-bezug>', prefix in %r; z.B. "
            "'auditor:<prot-anker>' / 'codex_post:<datei>') — kein generisches "
            "Label ('der Auditor'/'Codex'): %r"
            % (feld_ref, _VERIFIZIERT_DURCH_PREFIXES, vd)
        )

# candidate.funde[] — Graft 1 (Panel W-SBL-5): ort_ref speichert
# AUSSCHLIESSLICH einen datei:zeile-Pointer, NIE Volltext/Code-Ausschnitt/
# Diff-Inhalt (Kernel P0 "Keine Secrets lesen/kopieren", Datensparsamkeit).
# Format: "<pfad>:<zeile>" oder "<pfad>:<start>-<ende>"; Pfad ohne
# Leerzeichen/Doppelpunkt.
_ORT_REF_RE = re.compile(r"^[^\s:]+:\d+(?:-\d+)?$")
REQUIRED_FUND_FIELDS = ("ort_ref", "verifikation")

# Kandidaten-Felder, die NUR bei art="review" erlaubt sind (Validierungs-
# Guard, Aufgabe 1 Bullet 5). Bei jedem anderen art-Wert Abweisung.
REVIEW_ONLY_CANDIDATE_FIELDS = ("funde", "recall")

# Envelope-Felder, die NUR bei art="review" erlaubt sind. `round_index`
# (additiv, Codex-Selbstkorrektur waehrend des Baus dieser Welle): mehrere
# Review-Runden derselben `welle_id` brauchen eigene, kollisionsfreie
# `event_id`s -- der bestehende `derive_event_id("competition_recorded",
# welle_id)`-Vertrag (OHNE extra) erzwingt sonst GENAU EIN
# competition_recorded-Ereignis je welle_id, unabhaengig von `art` (das gilt
# unveraendert fort fuer art=plan/bau/einzellauf). Fuer art="review" liefert
# `round_index` den `extra`-Baustein (`derive_event_id(..., extra=
# "review-round-<N>")`), analog zum bereits etablierten Muster in
# bench_live_finding_import.py (extra=lauf_id).
REVIEW_ONLY_ENVELOPE_FIELDS = ("winner_scope", "recall_status", "round_index")

# Plan-Konstanten Welle 1 (fest, Blocker 15) — Brillen-Panels sind kein fairer
# Modellvergleich und werden dauerhaft als solcher markiert.
PLAN_EVAL_VERSION = None
PLAN_COMPARISON_ELIGIBLE = False
PLAN_MATRIX_WRITE_BLOCKED_REASON = "P_CALIBRATION_PENDING"
PLAN_COMPETITION_BASIS = "panel_lenses"
PLAN_FAIRNESS_CLASS = "non_model_comparable"

# W-SBL-Exec-1 Schaerfung 1 (Entkopplung): gemeinsamer Minimal-Umschlag, den JEDER
# Ereignistyp traegt. Die Wettbewerbsfelder wandern in den competition-Zweig, damit
# ein finding_recorded NICHT global competition_id/gewinner/modelle/... erzwingt.
COMMON_EVENT_FIELDS = (
    "schema_version",
    "event_id",
    "event_type",
    "welle_id",
    "datum",
    "set",
    "event_status",
)

# Pflichtfelder NUR fuer die Wettbewerbs-Familie (competition_recorded,
# single_run_recorded, correction auf diese Typen). Frueher global erzwungen.
COMPETITION_FAMILY_FIELDS = (
    "competition_id",
    "art",
    "prompt_version",
    "gate_version",
    "quelle",
    "ausnahmegrund",
    "modelle",
    "gewinner",
    "score_urteil",
    "kosten",
    "latency_ms",
    "budget",
    "datenschutzklasse",
    "comparison_eligible",
    "eval_version",
    "competition_basis",
    "fairness_class",
    "input_fingerprint",
)

# Rueckwaerts-kompatibler Voll-Satz der Wettbewerbs-Familie (Umschlag + Familie).
REQUIRED_EVENT_FIELDS = COMMON_EVENT_FIELDS + COMPETITION_FAMILY_FIELDS

# Hash-Kette (W-SBL-2): optionale Umschlagfelder, JEDEM Ereignistyp erlaubt
# (Umschlag-Ebene, nicht Wettbewerbs-/Befund-Familie). Siehe Modul-Docstring
# "Hash-Kette" fuer Cutover + Form-vs-Verkettung-Trennung.
HASH_CHAIN_FIELDS = ("event_hash", "previous_event_hash")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

# Cutover-Anker (W-SBL-2 Haertung P1-3, Hans-Go 2026-07-23): exakte Anzahl der
# Alt-Ereignisse im Lager ZUM ZEITPUNKT dieses Hash-Ketten-Baus (Referenz-
# Commit CUTOVER_REFERENCE_COMMIT unten, Lager bench_data/live, Datei
# 2026-07.jsonl, 2026-07-23 nachgezaehlt: 27 nicht-leere Zeilen). Der Replay-
# Validator akzeptiert GENAU diese Anzahl ungehashter Zeilen (in Datei-Scan-
# Reihenfolge) als legitimen Alt-Bestand — JEDE weitere ungehashte Zeile
# darueber hinaus (auch VOR dem ersten gehashten Ereignis) ist ein
# `missing_hash_after_cutover`-Bruch, kein stiller Altbestand. Ohne diesen
# festen Anker koennte jemand NACH diesem Commit, aber VOR dem ersten echten
# `append_event`-Aufruf, manuell eine ungehashte Zeile einfuegen und wuerde
# stillschweigend als "legitimer Altbestand" akzeptiert (Codex-Review P1-3,
# 2026-07-23). Jeder normale Import laeuft ausnahmslos ueber
# `bench_live_record.append_event`, das JEDES neue Ereignis sofort hasht —
# der Anker bleibt darum dauerhaft fest, keine Nachfuehrung noetig.
GENESIS_CUTOVER_EVENT_COUNT = 27

# Referenz-Commit fuer den Cutover-Anker: der Commit-Stand VOR diesem Hash-
# Ketten-Bau (W-SBL-2), gegen den `--verify-git-anchor` sowohl den Git-Blame-
# Content-Vergleich als auch den Zeilenzahl-Vergleich (P1-4, geloeschte
# Alt-Zeilen) fuehrt.
CUTOVER_REFERENCE_COMMIT = "f21ea036d295b2a23df54cff0293ab4e1bc6409f"

# In-Ledger-Transparenz-Marker (W-SBL-Ledger-1, Panel-Sieger P1 + Graft-Delta 2
# aus P3, Hans-Go 2026-07-24): dokumentiert JEDE nachtraegliche Ketten-Feld-
# Korrektur an bereits geschriebenen Lager-Zeilen an einem Ort, der auch OHNE
# Git-Historie einsehbar bleibt (ergaenzt den isolierten Reparatur-Commit,
# P1 Aufgabe A.4). Bewusst KEIN neues Event-Feld -- eine zusaetzliche
# JSONL-Zeile/ein neuer Schluessel in Zeile 29/30 wuerde entweder die
# geschlossene Feld-Allowlist (finding_recorded) verletzen oder inhaltliche
# Nutzdaten der betroffenen Ereignisse veraendern (Kernel P0 "keine Pflaster"
# UND Aufgabe-Vorgabe "keine inhaltlichen Feldwerte aendern") -- diese
# Doku-Konstante traegt den Beleg stattdessen analog zu CUTOVER_REFERENCE_
# COMMIT als Code-Konstante, nicht als Ledger-Inhalt.
#
# Bruch: Cross-Set-Merge (Commit 863ad33d) kombinierte zwei unabhaengig in
# getrennten Set-Worktrees geschriebene Ketten-Fragmente. Zeile 29 (W-VidRef-3)
# trug faelschlich previous_event_hash=null (zweites Genesis) statt an
# Zeile 28 (W-SBL-3) anzuschliessen; Zeile 30 (W-VidCard-AudioAxis-1)
# kettete bereits korrekt an Zeile 29. Reparatur (scripts/_scratch/
# rechain_2026-07.py, W-SBL-Ledger-1): NUR event_hash/previous_event_hash der
# beiden betroffenen Zeilen neu berechnet -- kein Nutzdaten-Feld veraendert
# (Diff-Beweis im Bau-Bericht). Praevention gegen eine Wiederholung: Merge-
# Zeit-Gate in scripts/welle_merge.py (Aufgabe B.5).
LEDGER_CHAIN_REPAIRS = (
    {
        "welle_id": "W-SBL-Ledger-1",
        "datum": "2026-07-24",
        "repaired_event_ids": (
            "5f49d266-7c9a-5785-8cff-38f548e7d2a5",  # W-VidRef-3
            "7c8dc8db-a4cc-5cfc-9524-8d7bf934951d",  # W-VidCard-AudioAxis-1
        ),
        "grund": (
            "Cross-Set-Merge (863ad33d) kombinierte zwei unabhaengig in "
            "getrennten Worktrees geschriebene Ketten-Fragmente; die erste "
            "der beiden Zeilen hatte previous_event_hash=null statt an die "
            "vorherige Zeile (W-SBL-3) anzuschliessen. NUR event_hash/"
            "previous_event_hash wurden neu berechnet (compute_event_hash) -- "
            "kein Nutzdaten-Feld geaendert. Reparatur-Commit isoliert vom "
            "Praeventions-Code (zwei getrennte Commits)."
        ),
    },
    {
        "welle_id": "W-BENCH-LEDGER-BRUCH-2",
        "datum": "2026-08-12",
        "repaired_event_ids": (
            # Veraltete Zweitfassung ENTFERNT (Ereignis bleibt in reparierter
            # Fassung aus W-SBL-Ledger-1 im Lager -- kein Ereignis verloren):
            "5f49d266-7c9a-5785-8cff-38f548e7d2a5",  # W-VidRef-3
            "7c8dc8db-a4cc-5cfc-9524-8d7bf934951d",  # W-VidCard-AudioAxis-1
            # Ans Kettenende NACHGETRAGEN, erstmals gueltig verkettet:
            "7a4a62c1-72d0-5d14-8323-85406146bbcc",  # W-SKILLS-6
            "ae043b4d-9d6f-5730-8d63-fe4a00c3f54b",  # W-SKILLS-KERN
        ),
        "grund": (
            "Commit de9adae36 (2026-08-12, 'Rueckstand abgeraeumt') schrieb "
            "2026-07.jsonl als EINEN Block neu (Diff-Hunk @@ -1,33 +1,37 @@) und "
            "zog dabei eine VERALTETE Kopie aus einem Set-Worktree herein "
            "(Ursprung f53cd07a7), aelter als die Reparatur W-SBL-Ledger-1 vom "
            "2026-07-24. Folge: 37 -> 41 Zeilen; 5f49d266 und 7c8dc8db standen "
            "je ZWEIMAL im Lager (repariert + Ursprungsform), was der Validator "
            "als 'mehrere Genesis-Ereignisse' meldete. Zusaetzlich schob die "
            "ungehasht eingefuegte Zeile 7a4a62c1 das legitime Alt-Ereignis "
            "9fc5380f ueber den Cutover-Anker (27). REPARATUR: die zwei "
            "VERALTETEN Zweitfassungen entfernt (beide Ereignisse bleiben in "
            "ihrer reparierten Fassung erhalten -- keine Tatsache geloescht, nur "
            "ein zweiter Abzug), die zwei echten Ereignisse ans "
            "Kettenende nachgetragen und erstmals gueltig verkettet "
            "(compute_event_hash) -- kein Nutzdaten-Feld geaendert, kein "
            "fremdes Ereignis neu berechnet, Cutover-Anker NICHT nachgefuehrt "
            "(faellt nach dem Nachtragen wieder exakt auf 27). Werkzeug: "
            "scripts/_scratch/rechain_ledger_2026-08-12.py (Einmal-Skript). "
            "ZWEITER Fall derselben Bauart nach W-SBL-Ledger-1 -- die Wurzel "
            "(hash-verkettete Anhaeng-Datei ist blockweise ueberschreibbar) ist "
            "NICHT mit dieser Welle behoben und liegt bei Set-D."
        ),
    },
)

# --- finding_recorded (W-SBL-Exec-1) — eigener, entkoppelter Ereignis-Vertrag ----
# Feld-Vertrag aus REFERENZ_SYS-BENCH-01_Ausfuehrungsbefunde.md (Lesart-Tabelle +
# "Geplanter Set-D-Andockpunkt"-Mindestfelder). `set` ist Teil des Umschlags oben.
# Design-Entscheidung (Skeptiker-Empfehlung, W-SBL-Exec-1): das REFERENZ-Feld
# "Ergebnis" ist bewusst in `beobachtung` (was passierte, ohne Deutung) + `wirkung`
# (Zeit/Kosten/Blockade/Nacharbeit) zerlegt — es gibt KEIN separates `ergebnis`-Feld.
# Die geschlossene Allowlist (_FINDING_ALLOWED_TOP_LEVEL) weist ein `ergebnis`
# darum gewollt ab; das ist kein Loch, sondern die dokumentierte Zerlegung.
FINDING_REQUIRED_FIELDS = (
    "lauf_id",
    "welle",
    "aufgabe",
    "router",        # {cli, modell}
    "ausfuehrung",   # {cli, modell, adapter}
    "beobachtung",
    "kandidaten",    # [{kategorie, staerke}]
    "belege",        # [str]
    "gegenbeleg",
    "wirkung",
    "status",        # offen|eingegrenzt|bestaetigt|verworfen
    "harness_version",
    "zeit",          # Zeitpunkt des Laufs (nicht datum=Record-Zeit); "unknown" erlaubt
)
# Optional (Vertrag erlaubt "?" fuer unbekannte Quota).
# datum_herkunft (W-SBL-Exec-1 Fix 3): ehrlicher Herkunfts-Anker fuer `datum`, wenn
# dieses NICHT gemessen, sondern aus einem Dokument-/Import-Stand uebernommen wurde
# (z.B. "import_referenz_stand"). Verhindert vorgetaeuschte Mess-Praezision.
FINDING_OPTIONAL_FIELDS = ("kosten_quota", "datum_herkunft")

# Reissleine (Schaerfung 3): ein Befund traegt NIE Wertungs-/Wettbewerbsfelder.
# Ihr Auftreten auf einem finding-Ereignis wird abgewiesen (kein Score/model_scores).
FINDING_FORBIDDEN_FIELDS = (
    "model_scores",
    "score_urteil",
    "gewinner",
    "modelle",
    "comparison_eligible",
    "competition_id",
)

FINDING_STATUS_VALUES = ("offen", "eingegrenzt", "bestaetigt", "verworfen")
# Erst-Aufnahme IMMER offen/eingegrenzt (Schaerfung 2): bestaetigt/verworfen sind
# kuratierte Nachtraege ueber den correction-artigen Status-Akt, nie ein Erst-Write.
FINDING_FIRSTWRITE_STATUS = ("offen", "eingegrenzt")
FINDING_CANDIDATE_CATEGORIES = ("modell", "cli_harness", "prozess", "unbekannt")
FINDING_STRENGTH_VALUES = ("hoch", "mitwirkend", "offen", "kein_beleg")
_FINDING_ROUTER_KEYS = ("cli", "modell")
_FINDING_AUSFUEHRUNG_KEYS = ("cli", "modell", "adapter")
# correction-Felder duerfen auf einem Erst-Write-Befund NICHT vorkommen.
# bestaetigte_kategorie (W-SBL-Exec-1 Blocker 2): die EINE Verdaechtigen-Kategorie,
# die der 'bestaetigt'-Statusakt zur Ursache erhebt — nur im correction-Nachtrag,
# nie im Erst-Write. REFERENZ Z.29-31: erst wiederholbare Belege ueber mehrere
# Laeufe DÜRFEN eine Kandidaten-Kategorie zur Ursache erheben.
_FINDING_CORRECTION_FIELDS = (
    "supersedes_event_id",
    "korrektur_index",
    "correction_target_type",
    "referenz_laeufe",
    "bestaetigte_kategorie",
)

# Geschlossene Allowlist (W-SBL-Exec-1 Fix 1 — BLOCKER): die EINZIGEN erlaubten
# Top-Level-Felder eines Befund-Ereignisses. Alles andere (budget/borda/scores/
# score/wertung/eval_version/fairness_class/competition_basis/kosten/... und jeder
# Alias) wird abgewiesen — die Verbots-Liste (FINDING_FORBIDDEN_FIELDS) bleibt nur
# als redundanter Doppel-Guertel. Die correction-/Nachtrags-Felder sind hier mit
# erlaubt; ihr Verbot auf dem Erst-Write erzwingt separat _validate_finding_record.
# W-SBL-2: HASH_CHAIN_FIELDS ist hier mit erlaubt — der Schreiber haengt
# event_hash/previous_event_hash NACH der Producer-Validierung an ein bereits
# gueltiges finding_recorded-Ereignis an (siehe bench_live_record.append_event);
# die geschlossene Allowlist wuerde diese additiven Umschlagfelder sonst
# faelschlich als "unerlaubtes Zusatzfeld" abweisen.
_FINDING_ALLOWED_TOP_LEVEL = frozenset(
    COMMON_EVENT_FIELDS
    + FINDING_REQUIRED_FIELDS
    + FINDING_OPTIONAL_FIELDS
    + _FINDING_CORRECTION_FIELDS
    + HASH_CHAIN_FIELDS
)

REQUIRED_CANDIDATE_FIELDS = (
    "kandidat_id",
    "modell",
    "provider",
    "cli",
    "cli_version",
    "modell_version",
    "reasoning_stufe",
    "angefordert",
    "bedient",
    "candidate_status",
    "score_urteil",
    "kosten",
    "latency_ms",
    "reissleine_flag",
)

_KOSTEN_FIELDS = ("brutto", "nacharbeit", "netto", "waehrung", "ermittlung")
_IDENTITY_FIELDS = ("modell", "provider", "cli")


# ---------------------------------------------------------------------------
#  Deterministische IDs + Kanonisierung
# ---------------------------------------------------------------------------

def derive_competition_id(welle_id):
    """UUIDv5 der Wettbewerbs-Identitaet aus dem festen Namespace + welle_id."""
    return str(uuid.uuid5(NAMESPACE_KS, "sys-panel-01|" + welle_id))


def derive_event_id(event_type, welle_id, extra=""):
    """UUIDv5 der Ereignis-Identitaet. Ein Panel-Import = ein competition_recorded.

    `extra` erlaubt eindeutige IDs fuer Einzellaeufe, ohne die feste Formel fuer
    den Panel-Import zu veraendern. Fuer `correction` nutzt der Schreiber-Pfad die
    dedizierte `derive_correction_id`.
    """
    key = "sys-panel-01|" + event_type + "|" + welle_id
    if extra:
        key += "|" + extra
    return str(uuid.uuid5(NAMESPACE_KS, key))


def derive_correction_id(supersedes_event_id, korrektur_index):
    """Deterministische Zusatz-Identitaet eines correction-Ereignisses (Blocker 3+5).

    Aus dem ersetzten Ereignis + Korrektur-Zaehler abgeleitet: zwei Korrekturen
    desselben Ereignisses kollidieren nicht, und eine erfundene ID faellt beim
    Gleichheits-Check durch.
    """
    key = "sys-panel-01|correction|" + str(supersedes_event_id) + "|" + str(korrektur_index)
    return str(uuid.uuid5(NAMESPACE_KS, key))


def canonical_json(event):
    """Byte-stabile JSON-Repraesentation (sort_keys) fuer Dedup + Konfliktvergleich.

    `allow_nan=False` (Haertung Blocker 10): NaN/Infinity werden nie kanonisiert.
    """
    return json.dumps(
        event, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def compute_event_hash(event_without_hash_fields, previous_event_hash):
    """Berechnet das Kettenglied:
    sha256(canonical_json(event) + "|prev=" + (previous_event_hash or "")).

    `event_without_hash_fields` darf `event_hash`/`previous_event_hash` selbst
    NICHT enthalten — sonst waere die Verkettung zirkulaer (der Hash ginge in
    sich selbst ein). `previous_event_hash` ist `None` fuer das Genesis-
    Ereignis der Kette (siehe Modul-Docstring "Hash-Kette"/Cutover).

    Wiederverwendet die bestehende `canonical_json`-Kanonisierung (Wurzel-
    Prinzip: keine zweite, abweichende Serialisierung erfinden).
    """
    if "event_hash" in event_without_hash_fields or "previous_event_hash" in event_without_hash_fields:
        raise ValueError(
            "compute_event_hash: event_without_hash_fields darf event_hash/"
            "previous_event_hash nicht selbst enthalten (zirkulaere Verkettung)"
        )
    if previous_event_hash is not None and not _HEX64_RE.match(previous_event_hash):
        raise ValueError(
            "compute_event_hash: previous_event_hash muss null oder ein "
            "64-stelliger hex-sha256-String sein"
        )
    canon = canonical_json(event_without_hash_fields)
    link = canon + "|prev=" + (previous_event_hash if previous_event_hash is not None else "")
    return hashlib.sha256(link.encode("utf-8")).hexdigest()


def validate_hash_chain_fields(event):
    """Formvalidierung der Hash-Ketten-Umschlagfelder (optional, additiv, W-SBL-2).

    Prueft NUR die FORM (nicht-leerer 64-stelliger hex-sha256-String bei
    `event_hash`; null oder ebensolcher String bei `previous_event_hash`) —
    KEINE Verifikation gegen das Lager (bleibt Aufgabe des Schreibers/
    Replay-Validators, siehe Modul-Docstring).

    Oeffentlich (W-SBL-2 Haertung P1-5): der Replay-Validator ruft diese
    Formvalidierung explizit auf JEDES Ereignis auf, BEVOR er
    `previous_event_hash` liest — ein ungueltiger Typ (z.B. int statt str/null)
    darf nicht stillschweigend zu `None` (Genesis) normalisiert werden, sondern
    ist ein eigener Formfehler-Bruch.
    """
    if "event_hash" in event:
        eh = event["event_hash"]
        if not isinstance(eh, str) or not _HEX64_RE.match(eh):
            raise ValueError("event_hash muss ein 64-stelliger hex-sha256-String sein")
    if "previous_event_hash" in event:
        peh = event["previous_event_hash"]
        if peh is not None and (not isinstance(peh, str) or not _HEX64_RE.match(peh)):
            raise ValueError(
                "previous_event_hash muss null oder ein 64-stelliger hex-sha256-String sein"
            )


def validate_hash_chain_envelope_complete(event):
    """Prueft, dass die beiden Ketten-Umschlagfelder ein UNTEILBARER Umschlag
    sind (W-SBL-2 Haertung Runde 4, Codex-Review-4).

    `validate_hash_chain_fields` prueft `event_hash`/`previous_event_hash`
    JEWEILS UNABHAENGIG voneinander — nur wenn ein Schluessel vorhanden ist,
    wird seine Form geprueft. Das laesst eine Luecke offen: ein Objekt mit
    NUR `previous_event_hash` (gueltige Form) aber OHNE `event_hash`-
    Schluessel besteht die Formpruefung widerspruchsfrei, obwohl genau das
    ein manipuliertes Kettenglied beschreibt, dem `event_hash` entfernt
    wurde. Diese Funktion schliesst die Luecke, indem sie zuerst die
    PAAR-Vollstaendigkeit erzwingt, dann die Form delegiert:

    - Beide Schluessel fehlen -> echtes Alt-Ereignis (vor dem Cutover),
      kein Fehler.
    - Beide Schluessel vorhanden -> Form wird an `validate_hash_chain_fields`
      delegiert (deckt weiterhin den Fall "event_hash vorhanden, aber
      strukturell ungueltig" ab, Runde 3).
    - GENAU EINER der beiden Schluessel vorhanden -> ValueError
      (unvollstaendiger/manipulierter Umschlag), UNABHAENGIG davon, ob der
      vorhandene Wert fuer sich genommen formal gueltig waere — ein fuer
      sich gueltiger `previous_event_hash` ohne `event_hash` ist trotzdem
      ein Bruch, weil der Umschlag als Paar definiert ist.
    """
    has_eh = "event_hash" in event
    has_peh = "previous_event_hash" in event
    if has_eh != has_peh:
        raise ValueError(
            "Hash-Ketten-Umschlag unvollstaendig: event_hash und "
            "previous_event_hash sind ein unteilbares Paar — vorhanden: "
            "event_hash=%s previous_event_hash=%s" % (has_eh, has_peh)
        )
    if has_eh:
        validate_hash_chain_fields(event)


def build_hash_chain_index(events):
    """Baut den Verkettungs-Graph (previous_event_hash-Links) aus bereits
    GEHASHTEN Ereignis-Dicts (W-SBL-2 Haertung P1-2). Reine In-Memory-Operation
    auf bereits eingelesenen Objekten — kein Datei-IO (schema bleibt IO-frei:
    ein Modul = eine Verantwortlichkeit).

    Returns (by_hash, by_prev, raw_hashed_count):
      - `by_hash[event_hash] -> event`-Dict (bei einem Hash-Duplikat/einer
        Hash-Kollision gewinnt der zuletzt gesehene Eintrag — diese
        Kollabierung ist NICHT die Duplikat-Erkennung selbst, siehe unten).
      - `by_prev[previous_event_hash_or_None] -> [event, ...]`-Liste (mehrere
        Eintraege je Schluessel zeigen eine Verzweigung an, die der Aufrufer
        selbst bewerten muss — dieses Modul entscheidet nicht, ob eine
        Verzweigung ein Fehler ist).
      - `raw_hashed_count`: Gesamtzahl der ROH-Ereignisse mit gueltigem
        `event_hash`, VOR jeder Kollabierung durch `by_hash`. Zweite
        Haertungsrunde 2026-07-23 (Codex-Review-2, Fund 1): `by_hash` selbst
        kollabiert zwei Ereignisse mit IDENTISCHEM `event_hash`, aber
        UNTERSCHIEDLICHEM `previous_event_hash` stillschweigend zu einem
        Eintrag — ein `len(by_hash)`-basierter Vollstaendigkeits-Check (wie
        vormals in `chain_tip`) sieht das Duplikat darum NIE, weil er bereits
        gegen die kollabierte Groesse vergleicht. `chain_tip` vergleicht
        stattdessen `raw_hashed_count` (roh, unkollabiert) gegen `len(by_hash)`
        und weist eine Abweichung als Hash-Duplikat/-Kollision zurueck, BEVOR
        er ueberhaupt traversiert.

    Jede Formvalidierung (P1-5-Haertung, Fund 2 zweite Runde): JEDES Ereignis
    mit gueltigem `event_hash` durchlaeuft hier `validate_hash_chain_fields`
    (previous_event_hash-FORM), BEVOR es in `by_hash`/`by_prev` aufgenommen
    wird — ein historisches Ereignis mit einem formfehlerhaften
    `previous_event_hash` (z.B. int statt str/null) darf NICHT stillschweigend
    zu `None` (Genesis) normalisiert werden. `validate_hash_chain_fields`
    wirft in diesem Fall ValueError, die Funktion propagiert sie ungefangen —
    fail-closed: eine bereits formfehlerhafte Kette bekommt keinen neuen
    Anhang (weder ueber `chain_tip` im Schreiber noch ueber jeden weiteren
    Aufrufer dieser zentralen Stelle). Ereignisse OHNE gueltigen `event_hash`
    werden weiterhin ignoriert (kein Formzwang auf ungehashte Alt-Zeilen).
    """
    by_hash = {}
    by_prev = {}
    raw_hashed_count = 0
    for ev in events:
        eh = ev.get("event_hash")
        if not (isinstance(eh, str) and eh):
            continue
        validate_hash_chain_fields(ev)
        raw_hashed_count += 1
        by_hash[eh] = ev
        peh = ev.get("previous_event_hash")
        key = peh if isinstance(peh, str) and peh else None
        by_prev.setdefault(key, []).append(ev)
    return by_hash, by_prev, raw_hashed_count


def chain_tip(events):
    """Ermittelt den Kettenkopf (event_hash des ZULETZT geschriebenen Glieds
    in echter Schreibreihenfolge) durch Verkettungs-Graph-Traversierung —
    NICHT durch Datei-/Scan-Reihenfolge (W-SBL-2 Haertung P1-2, Regression
    2026-07-23: rueckdatierte Ereignisse landen in einer Monatsdatei, die zu
    ihrem `datum`-Feld passt, nicht in der zuletzt gescannten Datei).

    `events` = bereits im Lager vorhandene, gehashte Ereignis-Dicts (der
    Aufrufer sammelt sie waehrend seines eigenen Scans; dieses Modul liest
    keine Dateien). Liefert `None`, wenn noch kein gehashtes Ereignis
    existiert (naechstes Ereignis ist Genesis).

    Raise ValueError bei ambiger Verkettung (kein/mehrere Genesis-Kandidaten,
    Verzweigung, Zyklus, losgeloeste Fragmente, Hash-Duplikat/-Kollision oder
    formfehlerhaftem previous_event_hash in einem historischen Ereignis) — ein
    Schreiber darf bei einer bereits inkonsistenten Kette nicht raten, welcher
    Kopf der echte ist; das ist ein Lager-Integritaetsfehler, kein
    Schreibfehler dieses Aufrufs.
    """
    by_hash, by_prev, raw_hashed_count = build_hash_chain_index(events)
    if not by_hash:
        return None
    if raw_hashed_count != len(by_hash):
        raise ValueError(
            "Hash-Kette inkonsistent: %d Roh-Ereignis(se) mit event_hash gefunden, "
            "aber nur %d distinkte event_hash-Werte — Hash-Duplikat/-Kollision "
            "(mindestens zwei Ereignisse teilen denselben event_hash, evtl. mit "
            "unterschiedlichem previous_event_hash)" % (raw_hashed_count, len(by_hash))
        )
    genesis = by_prev.get(None, [])
    if len(genesis) != 1:
        raise ValueError(
            "Hash-Kette inkonsistent: %d Genesis-Kandidat(en) "
            "(previous_event_hash=null) gefunden, erwartet genau 1" % len(genesis)
        )
    current = genesis[0]["event_hash"]
    visited = {current}
    while True:
        nxt = by_prev.get(current, [])
        if len(nxt) > 1:
            raise ValueError(
                "Hash-Kette inkonsistent: Verzweigung nach event_hash=%s — "
                "mehrere Ereignisse verketten auf denselben Vorgaenger" % current
            )
        if not nxt:
            break
        current = nxt[0]["event_hash"]
        if current in visited:
            raise ValueError(
                "Hash-Kette inkonsistent: Zyklus erkannt bei event_hash=%s" % current
            )
        visited.add(current)
    if len(visited) != len(by_hash):
        raise ValueError(
            "Hash-Kette inkonsistent: %d gehashte Ereignisse im Lager, aber nur "
            "%d ueber die Haupt-Kette erreichbar (verwaiste/losgeloeste "
            "Ketten-Fragmente)" % (len(by_hash), len(visited))
        )
    return current


def _is_number(v):
    """Echte endliche Zahl — bool ist KEINE Zahl, NaN/Infinity sind es auch nicht."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_int(v):
    """Echtes int (bool ausgeschlossen)."""
    return isinstance(v, int) and not isinstance(v, bool)


def _parse_utc(datum):
    """Parsen + hart erzwingen, dass der Zeitstempel UTC ist (Blocker 11).

    Keine stille Zeitzonen-Konvertierung: ein Nicht-UTC-Offset wird abgewiesen.
    """
    if not isinstance(datum, str) or not datum.strip():
        raise ValueError("datum fehlt oder ist kein String")
    s = datum
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)  # ValueError bei Formatfehler
    if dt.tzinfo is None:
        raise ValueError("datum ohne Zeitzone (UTC erforderlich): %s" % datum)
    if dt.utcoffset() != timedelta(0):
        raise ValueError("datum muss UTC sein (Offset +00:00 / 'Z'): %s" % datum)
    return dt.astimezone(timezone.utc)


def month_of(datum):
    """Monatsschluessel 'YYYY-MM' aus dem UTC-datum (fuer Monats-Rollover)."""
    dt = _parse_utc(datum)
    return "%04d-%02d" % (dt.year, dt.month)


# ---------------------------------------------------------------------------
#  Eignung + Status-Ableitung (aus Kandidaten + Ereignistyp — keine Wertung!)
# ---------------------------------------------------------------------------

def _candidate_eligible(cand):
    """True wenn der Kandidat eignungsfaehig (platziert + belegte Identitaet) ist.

    Defense-in-depth: unbelegte Identitaet (`unknown`) oder ein nicht-platzierter
    Status ist NIE eignungsfaehig — unabhaengig davon, was der Importer setzt.
    """
    if not isinstance(cand, dict):
        return False
    if cand.get("candidate_status") not in ELIGIBLE_CANDIDATE_STATUS:
        return False
    for f in _IDENTITY_FIELDS:
        if cand.get(f) in (None, "unknown"):
            return False
    return True


def _derive_competition_status(event):
    kandidaten = event.get("modelle") or []
    for c in kandidaten:
        if not isinstance(c, dict) or any(f not in c for f in REQUIRED_CANDIDATE_FIELDS):
            return "incomplete"  # Pflichtfelder fehlen
    gewinner = event.get("gewinner")
    if gewinner and gewinner != "none":
        return "recorded"
    # gewinner == "none": zwischen "kein geeigneter Kandidat" und "geeignet aber
    # (noch) kein Gewinner gekuert" widerspruchsfrei unterscheiden (Blocker 9).
    if any(_candidate_eligible(c) for c in kandidaten):
        return "incomplete"  # geeignete Kandidaten vorhanden, aber kein Gewinner
    return "no_winner"       # kein Kandidat geeignet


def derive_event_status(event):
    """Leitet den Ereignis-Status strukturell ab (Aggregationsregel Blocker 9).

    competition_recorded -> 'recorded' (>=1 geeigneter Kandidat + Gewinner);
                            'no_winner' (kein Kandidat geeignet);
                            'incomplete' (Pflichtfelder fehlen ODER geeignete
                            Kandidaten aber kein Gewinner gekuert).
    single_run_recorded  -> 'single_run_not_competition'.
    finding_recorded     -> 'finding_'+status (Befund-Lebenszyklus, keine Wertung).
    correction           -> nach correction_target_type abgeleitet (kein Freibrief).
    """
    et = event.get("event_type")
    if et == "finding_recorded":
        return "finding_" + str(event.get("status"))
    if et == "single_run_recorded":
        return "single_run_not_competition"
    if et == "correction":
        tgt = event.get("correction_target_type")
        if tgt == "finding_recorded":
            return "finding_" + str(event.get("status"))
        if tgt == "single_run_recorded":
            return "single_run_not_competition"
        return _derive_competition_status(event)
    return _derive_competition_status(event)


# ---------------------------------------------------------------------------
#  Validierung
# ---------------------------------------------------------------------------

def _require_nonempty_str(event, field):
    v = event.get(field)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("%s muss nicht-leerer String sein" % field)


def _require_str_keys(d, keys, where):
    for k in keys:
        if k not in d:
            raise ValueError("%s.%s fehlt" % (where, k))
        v = d[k]
        if not isinstance(v, str) or not v.strip():
            raise ValueError("%s.%s muss nicht-leerer String sein" % (where, k))


def _validate_kosten(kosten, where):
    if not isinstance(kosten, dict):
        raise ValueError("%s.kosten muss dict sein" % where)
    for f in _KOSTEN_FIELDS:
        if f not in kosten:
            raise ValueError("%s.kosten.%s fehlt" % (where, f))
    for f in ("brutto", "nacharbeit", "netto"):
        v = kosten[f]
        if v is not None and not _is_number(v):
            raise ValueError(
                "%s.kosten.%s muss endliche Zahl (kein bool/NaN/Infinity) oder null sein"
                % (where, f)
            )
    if kosten["waehrung"] is not None and (
        not isinstance(kosten["waehrung"], str) or not kosten["waehrung"].strip()
    ):
        raise ValueError("%s.kosten.waehrung muss nicht-leerer String oder null sein" % where)
    if not isinstance(kosten["ermittlung"], str) or not kosten["ermittlung"].strip():
        raise ValueError("%s.kosten.ermittlung muss nicht-leerer String sein" % where)
    b, n, net = kosten["brutto"], kosten["nacharbeit"], kosten["netto"]
    if all(_is_number(x) for x in (b, n, net)):
        # Rekorder validiert Summen nur, erfindet sie nie (netto = brutto + nacharbeit).
        if round(net, 6) != round(b + n, 6):
            raise ValueError(
                "%s.kosten Summen-Inkonsistenz: netto %s != brutto %s + nacharbeit %s"
                % (where, net, b, n)
            )


def _validate_verifikation(v, where):
    """Formvertrag eines Review-Fund-Urteils (W-SBL-5, additiv, nur art="review").

    Rekorder quittiert nur, was Router/Auditor bereits entschieden haben
    (Konzept Prinzip 2, "Kein neues Richter-Modell") — dieses Modul leitet
    KEIN Urteil ab, es prueft nur Form.
    """
    if not isinstance(v, dict):
        raise ValueError("%s muss dict sein" % where)
    missing = [f for f in REQUIRED_VERIFIKATION_FIELDS if f not in v]
    if missing:
        raise ValueError("%s Pflichtfelder fehlen: %s" % (where, missing))
    extra = sorted(k for k in v if k not in REQUIRED_VERIFIKATION_FIELDS)
    if extra:
        raise ValueError("%s unerlaubte Zusatzfelder (Allowlist): %s" % (where, extra))
    if v["status"] not in VERIFIKATION_STATUS_VALUES:
        raise ValueError(
            "%s.status unbekannt: %r (erlaubt %r)"
            % (where, v["status"], VERIFIKATION_STATUS_VALUES)
        )
    # W-SBL-5 Fix P1-1: wiederverwendet den oeffentlichen Formatvertrag
    # (siehe validate_verifiziert_durch oben), damit Fund-Verifikation UND
    # Ground-Truth-Bezugsanker (Producer) exakt denselben Regex/dieselbe
    # Fehlermeldungs-Form teilen -- keine zweite, driftende Kopie.
    validate_verifiziert_durch(v["verifiziert_durch"], "%s.verifiziert_durch" % where)
    _require_nonempty_str(v, "zeitpunkt")
    _parse_utc(v["zeitpunkt"])  # hart UTC, analog datum (Ehrlichkeits-Tuersteher)


def _validate_review_fund(fund, where):
    """Formvertrag eines gemeldeten Review-Funds (candidate.funde[], W-SBL-5).

    ort_ref ist AUSSCHLIESSLICH ein datei:zeile-Pointer (Graft 1) — kein
    Volltext, kein Code-Ausschnitt, kein Diff-Inhalt.
    """
    if not isinstance(fund, dict):
        raise ValueError("%s muss dict sein" % where)
    missing = [f for f in REQUIRED_FUND_FIELDS if f not in fund]
    if missing:
        raise ValueError("%s Pflichtfelder fehlen: %s" % (where, missing))
    extra = sorted(k for k in fund if k not in REQUIRED_FUND_FIELDS)
    if extra:
        raise ValueError("%s unerlaubte Zusatzfelder (Allowlist): %s" % (where, extra))
    ort_ref = fund["ort_ref"]
    if not isinstance(ort_ref, str) or not _ORT_REF_RE.match(ort_ref):
        raise ValueError(
            "%s.ort_ref muss ein reiner datei:zeile-Pointer sein (kein "
            "Volltext/Code-Ausschnitt/Diff, Kernel P0 Datensparsamkeit): %r"
            % (where, ort_ref)
        )
    _validate_verifikation(fund["verifikation"], "%s.verifikation" % where)


def _is_served_mismatch(cand):
    ang = cand.get("angefordert") or {}
    bed = cand.get("bedient") or {}
    for k in ("modell", "provider", "cli", "reasoning_stufe"):
        a, b = ang.get(k), bed.get(k)
        if a in (None, "unknown") or b in (None, "unknown"):
            continue
        if a != b:
            return True
    return False


def _validate_candidate(cand):
    if not isinstance(cand, dict):
        raise ValueError("Kandidat muss dict sein")
    missing = [f for f in REQUIRED_CANDIDATE_FIELDS if f not in cand]
    if missing:
        raise ValueError("Kandidat Pflichtfelder fehlen: %s" % missing)
    for f in ("kandidat_id", "modell", "provider", "cli", "cli_version", "modell_version"):
        if not isinstance(cand[f], str) or not cand[f].strip():
            raise ValueError("candidate.%s muss nicht-leerer String sein" % f)
    if cand["candidate_status"] not in CANDIDATE_STATUS_VALUES:
        raise ValueError("candidate_status unbekannt: %r" % cand["candidate_status"])
    if not isinstance(cand["reissleine_flag"], bool):
        raise ValueError("reissleine_flag muss bool sein")
    if cand["latency_ms"] is not None and not _is_int(cand["latency_ms"]):
        raise ValueError("candidate.latency_ms muss int (kein bool) oder null sein")
    for f in ("reasoning_stufe", "angefordert", "bedient"):
        if not isinstance(cand[f], dict):
            raise ValueError("candidate.%s muss dict sein" % f)
    # Tiefe Provenienz-Pruefung (Blocker 4): Pflichtschluessel + nicht-leere Strings.
    _require_str_keys(cand["reasoning_stufe"], ("angefordert", "bedient"),
                      "candidate.reasoning_stufe")
    _require_str_keys(cand["angefordert"], ("modell", "provider", "cli", "reasoning_stufe"),
                      "candidate.angefordert")
    _require_str_keys(cand["bedient"],
                      ("modell", "provider", "cli", "reasoning_stufe", "evidence_ref"),
                      "candidate.bedient")
    _validate_kosten(cand["kosten"], "candidate")
    # Unknown-Kopplung (Blocker 1+4): unbelegte Identitaet MUSS identity_unverified sein.
    if any(cand[f] == "unknown" for f in _IDENTITY_FIELDS) and \
            cand["candidate_status"] != "identity_unverified":
        raise ValueError(
            "unbelegte Identitaet (modell/provider/cli=='unknown') muss "
            "candidate_status 'identity_unverified' sein"
        )
    # Evidence-Kopplung (W-SBL-1 Haertung 2026-07-16): unbelegte Herkunft
    # (bedient.evidence_ref "none"/leer/fehlend) ist keine gueltige Identitaet und
    # MUSS identity_unverified sein. So kann ein Kandidat mit bekannten Modell-
    # Feldern, aber ohne verifizierbaren Beleg, schema-seitig NIE Gewinner werden.
    _ev = cand["bedient"].get("evidence_ref")
    if (not isinstance(_ev, str) or _ev.strip() in ("", "none")) and             cand["candidate_status"] != "identity_unverified":
        raise ValueError(
            "unbelegte Herkunft (bedient.evidence_ref 'none'/leer/fehlend) muss "
            "candidate_status 'identity_unverified' sein"
        )
    # Identitaets-Ehrlichkeit: angefordert != bedient MUSS markiert sein.
    if _is_served_mismatch(cand) and cand["candidate_status"] not in (
        "served_mismatch",
        "identity_unverified",
    ):
        raise ValueError(
            "angefordert != bedient muss als served_mismatch/identity_unverified markiert sein"
        )


def _validate_competition(event, kandidaten, ids):
    if len(kandidaten) < 2:
        raise ValueError("competition_recorded braucht >=2 Kandidaten")
    gewinner = event["gewinner"]
    if not isinstance(gewinner, str):
        raise ValueError("competition_recorded: gewinner muss String sein ('none'|kandidat_id)")
    if gewinner != "none":
        if gewinner not in ids:
            raise ValueError("gewinner %r ist keine vorhandene kandidat_id" % gewinner)
        wcand = next(c for c in kandidaten if c["kandidat_id"] == gewinner)
        if wcand["candidate_status"] != "winner":
            raise ValueError("Gewinner-Kandidat muss candidate_status 'winner' haben")
        # Blocker 1 (Defense-in-depth im Schema): ein nicht eignungsfaehiger Kandidat
        # (disqualifizierter Status ODER unbelegte Identitaet) darf NIE gewinnen.
        if not _candidate_eligible(wcand):
            raise ValueError(
                "Gewinner-Kandidat %r ist nicht eignungsfaehig "
                "(Status/Identitaet nicht belegt)" % gewinner
            )
    for c in kandidaten:
        if c["candidate_status"] == "winner" and c["kandidat_id"] != gewinner:
            raise ValueError("candidate_status 'winner' nur beim gewinner erlaubt")
    _validate_competition_shape(event, kandidaten)


def _validate_competition_shape(event, kandidaten):
    n = len(kandidaten)
    ausnahme = event.get("ausnahmegrund")
    if n == 2 and not ausnahme:
        raise ValueError("2 Kandidaten (unter Default 3) brauchen einen ausnahmegrund")
    if n >= 3:
        provider = {c.get("provider") for c in kandidaten}
        known = {p for p in provider if p and p != "unknown"}
        if len(provider) == 1 and known and not ausnahme:
            raise ValueError(
                "3+ Kandidaten desselben Providers brauchen einen Diversitaets-ausnahmegrund"
            )


def _validate_single_run(event, kandidaten):
    if len(kandidaten) != 1:
        raise ValueError("single_run_recorded braucht genau 1 Kandidat")
    if event["gewinner"] is not None:
        raise ValueError("single_run_recorded: gewinner muss null sein (kein Wettbewerb)")


def _validate_correction(event, kandidaten, ids):
    """correction ist ein vollstaendiger eigener Vertrag (Blocker 3+5).

    Nicht jeder Payload darf 'correction' heissen: supersedes_event_id +
    korrektur_index + correction_target_type sind Pflicht, und der Ersatz-Payload
    wird nach der Ziel-Form (competition/single) hart mitvalidiert.
    """
    sid = event.get("supersedes_event_id")
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("correction braucht supersedes_event_id (nicht-leerer String)")
    ki = event.get("korrektur_index")
    if not _is_int(ki) or ki < 1:
        raise ValueError("correction braucht korrektur_index (int >= 1)")
    tgt = event.get("correction_target_type")
    if tgt not in CORRECTION_TARGET_TYPES:
        raise ValueError(
            "correction_target_type muss in %r sein" % (CORRECTION_TARGET_TYPES,)
        )
    if tgt == "single_run_recorded":
        _validate_single_run(event, kandidaten)
    elif tgt == "competition_recorded":
        _validate_competition(event, kandidaten, ids)
    elif tgt == "review_competition_recorded":
        # W-SBL-5 additiv: Ground-Truth-Abschluss eines Review-Wettbewerbs ist
        # strukturell ein Wettbewerb (>=2 Kandidaten, Gewinner-Eignungs-
        # Pruefung) — dieselbe Form wie competition_recorded, kein zweiter
        # Validator noetig.
        if event.get("art") != "review":
            raise ValueError(
                "correction_target_type='review_competition_recorded' "
                "verlangt art='review' (hat %r)" % event.get("art")
            )
        _validate_competition(event, kandidaten, ids)
    else:  # finding_recorded wird im eigenen Zweig behandelt, erreicht family nie.
        raise ValueError(
            "correction_target_type %r nicht im Wettbewerbs-Zweig behandelbar" % tgt
        )


# ---------------------------------------------------------------------------
#  finding_recorded — eigener, entkoppelter Ereignis-Vertrag (W-SBL-Exec-1)
# ---------------------------------------------------------------------------

def _reject_extra_keys(d, allowed, where):
    """Geschlossene Allowlist auf Unterobjekt-Ebene (W-SBL-Exec-1 Fix 1).

    Jeder Schluessel ausserhalb `allowed` -> raise. So rutscht kein verschachteltes
    Zusatzfeld (z.B. router.budget, ausfuehrung.score, kandidat.wertung) durch.
    """
    extra = sorted(k for k in d if k not in allowed)
    if extra:
        raise ValueError("%s: unerlaubte Zusatz-Schluessel (Allowlist): %s" % (where, extra))


def _validate_finding_subdict(d, keys, where):
    if not isinstance(d, dict):
        raise ValueError("%s muss dict sein" % where)
    _require_str_keys(d, keys, where)
    _reject_extra_keys(d, keys, where)  # geschlossene Allowlist (keine Extra-Schluessel)


_FINDING_KANDIDAT_KEYS = ("kategorie", "staerke")


def _validate_finding_kandidaten(kandidaten):
    if not isinstance(kandidaten, list) or not kandidaten:
        raise ValueError("finding.kandidaten muss eine nicht-leere Liste sein")
    for c in kandidaten:
        if not isinstance(c, dict):
            raise ValueError("finding.kandidaten-Eintrag muss dict sein")
        _reject_extra_keys(c, _FINDING_KANDIDAT_KEYS, "finding.kandidat")
        if c.get("kategorie") not in FINDING_CANDIDATE_CATEGORIES:
            raise ValueError(
                "finding.kandidat.kategorie unbekannt: %r (erlaubt %r)"
                % (c.get("kategorie"), FINDING_CANDIDATE_CATEGORIES)
            )
        if c.get("staerke") not in FINDING_STRENGTH_VALUES:
            raise ValueError(
                "finding.kandidat.staerke unbekannt: %r (erlaubt %r)"
                % (c.get("staerke"), FINDING_STRENGTH_VALUES)
            )


def _validate_finding_payload(event, allow_curated_status):
    """Gemeinsamer Feld-Vertrag eines Befund-Payloads (Erst-Write + Status-Akt).

    Reissleine (Schaerfung 3): keinerlei Wertungs-/Wettbewerbsfeld — weder
    Score/model_scores noch gewinner/modelle. `allow_curated_status=False`
    (Erst-Aufnahme) erlaubt NUR offen/eingegrenzt.
    """
    missing = [f for f in FINDING_REQUIRED_FIELDS if f not in event]
    if missing:
        raise ValueError("finding_recorded Pflichtfelder fehlen: %s" % missing)
    # Geschlossene Allowlist (Fix 1 — die WAHRHEIT): NUR erlaubte Top-Level-Felder.
    # Faengt budget/borda/scores/score/wertung/eval_version/fairness_class/
    # competition_basis/kosten und jeden Alias ab (Zusatzfelder generell verboten).
    extra = sorted(f for f in event if f not in _FINDING_ALLOWED_TOP_LEVEL)
    if extra:
        raise ValueError(
            "finding_recorded: unerlaubte Zusatzfelder (geschlossene Allowlist): %s" % extra
        )
    # Doppel-Guertel (redundant zur Allowlist, bleibt als Reissleine bestehen).
    forbidden = [f for f in FINDING_FORBIDDEN_FIELDS if f in event]
    if forbidden:
        raise ValueError(
            "finding_recorded Reissleine: verbotene Wertungs-/Wettbewerbsfelder: %s"
            % forbidden
        )
    for f in ("lauf_id", "welle", "aufgabe", "beobachtung", "wirkung",
              "gegenbeleg", "harness_version", "zeit"):
        _require_nonempty_str(event, f)  # "unknown" erlaubt (ehrlich, nie erfunden)
    # Umschlag-Konsistenz: die Befund-Welle == welle_id des Umschlags.
    if event["welle"] != event["welle_id"]:
        raise ValueError(
            "finding: welle %r != welle_id %r (Umschlag muss konsistent sein)"
            % (event["welle"], event["welle_id"])
        )
    _validate_finding_subdict(event["router"], _FINDING_ROUTER_KEYS, "finding.router")
    _validate_finding_subdict(
        event["ausfuehrung"], _FINDING_AUSFUEHRUNG_KEYS, "finding.ausfuehrung"
    )
    _validate_finding_kandidaten(event["kandidaten"])
    belege = event["belege"]
    if not isinstance(belege, list) or not belege or any(
        not isinstance(b, str) or not b.strip() for b in belege
    ):
        raise ValueError("finding.belege muss nicht-leere Liste nicht-leerer Strings sein")
    if "kosten_quota" in event:
        kq = event["kosten_quota"]
        if kq is not None and (not isinstance(kq, str) or not kq.strip()):
            raise ValueError("finding.kosten_quota muss String (z.B. '?') oder null sein")
    # Fix 3: wenn datum aus einem Dokument-/Import-Stand stammt (nicht gemessen),
    # deklariert datum_herkunft das ehrlich — nicht-leerer String, sonst raise.
    if "datum_herkunft" in event:
        dh = event["datum_herkunft"]
        if not isinstance(dh, str) or not dh.strip():
            raise ValueError("finding.datum_herkunft muss nicht-leerer String sein")
    st = event["status"]
    if st not in FINDING_STATUS_VALUES:
        raise ValueError("finding.status unbekannt: %r" % st)
    if not allow_curated_status and st not in FINDING_FIRSTWRITE_STATUS:
        raise ValueError(
            "finding Erst-Aufnahme nur 'offen'/'eingegrenzt' — Hochstufung auf %r nur "
            "ueber correction-Statusakt (kuratierter Nachtrag ueber >=2 Laeufe)" % st
        )
    expected_status = derive_event_status(event)
    if event["event_status"] != expected_status:
        raise ValueError(
            "finding event_status %r != abgeleitet %r"
            % (event["event_status"], expected_status)
        )


def _validate_finding_record(event):
    """Erst-Write eines Befunds: eigener Zweig, keine correction-Felder erlaubt."""
    corr = [f for f in _FINDING_CORRECTION_FIELDS if f in event]
    if corr:
        raise ValueError(
            "finding Erst-Aufnahme darf keine correction-/Nachtrags-Felder tragen: %s" % corr
        )
    _validate_finding_payload(event, allow_curated_status=False)
    expected_id = derive_event_id("finding_recorded", event["welle_id"], extra=event["lauf_id"])
    if event["event_id"] != expected_id:
        raise ValueError(
            "finding event_id nicht deterministisch (welle_id + lauf_id) abgeleitet"
        )


def _validate_finding_correction(event):
    """Status-Akt auf einem Befund (correction-artig, Schaerfung 2).

    `bestaetigt` verlangt hier NUR die FORM (referenz_laeufe: >=2 verschiedene
    Laeufe). Die EXISTENZ + Unabhaengigkeit dieser Laeufe im Lager prueft der
    Schreiber (bench_live_record) — validate_event sieht nur EIN Ereignis und darf
    `bestaetigt` NICHT allein aus dem Einzel-Record ableiten.
    """
    sid = event.get("supersedes_event_id")
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("finding-correction braucht supersedes_event_id (nicht-leerer String)")
    ki = event.get("korrektur_index")
    if not _is_int(ki) or ki < 1:
        raise ValueError("finding-correction braucht korrektur_index (int >= 1)")
    _validate_finding_payload(event, allow_curated_status=True)
    if event["status"] == "bestaetigt":
        # Muster-/Kategorie-Bindung (Blocker 2): der 'bestaetigt'-Akt erhebt GENAU
        # EINE Verdaechtigen-Kategorie zur Ursache (Enum). Die FORM verlangt sie hier;
        # dass diese Kategorie sich ueber >=2 der referenzierten Laeufe WIEDERHOLT,
        # prueft der Schreiber (Historie ueber mehrere Laeufe, nicht ein Einzel-Record).
        bk = event.get("bestaetigte_kategorie")
        if bk not in FINDING_CANDIDATE_CATEGORIES:
            raise ValueError(
                "finding 'bestaetigt' braucht bestaetigte_kategorie (genau eine aus %r)"
                % (FINDING_CANDIDATE_CATEGORIES,)
            )
        refs = event.get("referenz_laeufe")
        if not isinstance(refs, list):
            raise ValueError("finding 'bestaetigt' braucht referenz_laeufe (Liste)")
        distinct = {r for r in refs if isinstance(r, str) and r.strip()}
        if len(distinct) < 2:
            raise ValueError(
                "finding 'bestaetigt' braucht >=2 VERSCHIEDENE Referenz-Laeufe (Form) — "
                "Existenz+Unabhaengigkeit prueft der Schreiber, nicht len(belege)"
            )
    elif "bestaetigte_kategorie" in event:
        # eingegrenzt/verworfen als Nachtrag erheben KEINE Ursache-Kategorie.
        raise ValueError(
            "bestaetigte_kategorie ist nur bei status=bestaetigt erlaubt (nicht bei %r)"
            % event["status"]
        )
    expected_id = derive_correction_id(sid, ki)
    if event["event_id"] != expected_id:
        raise ValueError("finding-correction event_id nicht deterministisch abgeleitet")


# ---------------------------------------------------------------------------
#  Wettbewerbs-Familie (competition_recorded / single_run_recorded / correction)
# ---------------------------------------------------------------------------

def _validate_competition_family(event, et):
    missing = [f for f in COMPETITION_FAMILY_FIELDS if f not in event]
    if missing:
        raise ValueError("Pflichtfelder fehlen: %s" % missing)
    if event["art"] not in ART_VALUES:
        raise ValueError("art unbekannt: %r" % event["art"])
    for f in ("competition_id", "prompt_version", "gate_version", "quelle"):
        _require_nonempty_str(event, f)
    dk = event["datenschutzklasse"]
    if dk not in TRUST_ALL:
        raise ValueError("datenschutzklasse unbekannt: %r" % dk)
    if dk not in TRUST_ALLOWED:
        raise ValueError("datenschutzklasse %s in Welle 1 abgewiesen (nur T0/T1)" % dk)
    if not isinstance(event["comparison_eligible"], bool):
        raise ValueError("comparison_eligible muss bool sein")
    if event["latency_ms"] is not None and not _is_int(event["latency_ms"]):
        raise ValueError("latency_ms muss int (kein bool) oder null sein")
    _validate_kosten(event["kosten"], "event")

    kandidaten = event["modelle"]
    if not isinstance(kandidaten, list):
        raise ValueError("modelle muss eine Liste sein")
    ids = []
    for c in kandidaten:
        _validate_candidate(c)
        ids.append(c["kandidat_id"])
    if len(set(ids)) != len(ids):
        raise ValueError("kandidat_id nicht eindeutig innerhalb des Ereignisses")

    # --- Review-Wettbewerb Validierungs-Guard (W-SBL-5, additiv) --------------
    # verifikation/funde/recall/winner_scope/recall_status sind AUSSCHLIESSLICH
    # bei art="review" erlaubt (Aufgabe 1 Bullet 5) — bei jedem anderen
    # art-Wert Abweisung, kein stilles Ignorieren.
    is_review = event["art"] == "review"
    if not is_review:
        for c in kandidaten:
            present = [f for f in REVIEW_ONLY_CANDIDATE_FIELDS if f in c]
            if present:
                raise ValueError(
                    "candidate-Feld(er) %s nur bei art='review' erlaubt "
                    "(Validierungs-Guard, W-SBL-5)" % present
                )
        for f in REVIEW_ONLY_ENVELOPE_FIELDS:
            if event.get(f) is not None:
                raise ValueError(
                    "Envelope-Feld %r nur bei art='review' erlaubt "
                    "(Validierungs-Guard, W-SBL-5)" % f
                )

    # Deterministische competition_id (Blocker 3) — fuer die Wettbewerbs-Familie.
    if event["competition_id"] != derive_competition_id(event["welle_id"]):
        raise ValueError("competition_id ist nicht deterministisch aus welle_id abgeleitet")

    if event["art"] == "plan":
        if event["eval_version"] is not None:
            raise ValueError("art=plan: eval_version muss null sein (Welle 1)")
        if event["comparison_eligible"] is not False:
            raise ValueError("art=plan: comparison_eligible muss False sein (Welle 1)")
        if event.get("matrix_write_blocked_reason") != PLAN_MATRIX_WRITE_BLOCKED_REASON:
            raise ValueError(
                "art=plan: matrix_write_blocked_reason muss %r sein"
                % PLAN_MATRIX_WRITE_BLOCKED_REASON
            )
        if event["competition_basis"] != PLAN_COMPETITION_BASIS:
            raise ValueError("art=plan: competition_basis muss %r sein" % PLAN_COMPETITION_BASIS)
        if event["fairness_class"] != PLAN_FAIRNESS_CLASS:
            raise ValueError("art=plan: fairness_class muss %r sein" % PLAN_FAIRNESS_CLASS)

    if is_review:
        ws = event.get("winner_scope")
        if ws not in WINNER_SCOPE_VALUES:
            raise ValueError(
                "art=review: winner_scope muss in %r sein" % (WINNER_SCOPE_VALUES,)
            )
        rs = event.get("recall_status")
        if rs not in RECALL_STATUS_VALUES:
            raise ValueError(
                "art=review: recall_status muss in %r sein" % (RECALL_STATUS_VALUES,)
            )
        if "round_index" in event and event["round_index"] is not None:
            ri = event["round_index"]
            if not isinstance(ri, int) or isinstance(ri, bool) or ri < 1:
                raise ValueError("round_index muss int >= 1 sein, wenn gesetzt")
        is_ground_truth_close = (
            et == "correction"
            and event.get("correction_target_type") == "review_competition_recorded"
        )
        if is_ground_truth_close:
            if ws != "final":
                raise ValueError(
                    "review_competition_recorded-correction: winner_scope muss "
                    "'final' sein (operational->final nur ueber diesen Nachtrag)"
                )
            if rs != "closed":
                raise ValueError(
                    "review_competition_recorded-correction: recall_status muss "
                    "'closed' sein"
                )
        else:
            # Erst-Write (competition_recorded/single_run_recorded) UND jede
            # sonstige correction auf art=review: winner_scope/recall_status
            # duerfen NIE direkt auf final/closed gesetzt werden — das ist
            # dem dedizierten review_competition_recorded-Nachtrag vorbehalten
            # (Fertig-Kriterium "operational -> final nur ueber
            # close_review_ground_truth, nie direkt").
            if ws != "operational":
                raise ValueError(
                    "art=review (kein Ground-Truth-Abschluss): winner_scope "
                    "muss 'operational' sein — 'final' nur ueber "
                    "close_review_ground_truth"
                )
            if rs != "pending":
                raise ValueError(
                    "art=review (kein Ground-Truth-Abschluss): recall_status "
                    "muss 'pending' sein — 'closed' nur ueber "
                    "close_review_ground_truth"
                )
        recall_allowed = is_ground_truth_close
        for c in kandidaten:
            for fund in (c.get("funde") or []):
                _validate_review_fund(fund, "candidate.funde[]")
            if "recall" in c and c["recall"] is not None:
                if not recall_allowed:
                    raise ValueError(
                        "candidate.recall darf erst gesetzt sein, wenn dieses "
                        "Ereignis winner_scope='final'/recall_status='closed' "
                        "traegt (close_review_ground_truth) — vorher "
                        "recall_status='pending' erzwungen, nirgends eine "
                        "Recall-Zahl (Ehrlichkeits-Tuersteher)"
                    )
                r = c["recall"]
                if not _is_number(r) or not (0.0 <= r <= 1.0):
                    raise ValueError("candidate.recall muss Zahl in [0,1] sein")

    if et == "competition_recorded":
        _validate_competition(event, kandidaten, ids)
        if is_review:
            # W-SBL-5: mehrere Review-Runden derselben welle_id brauchen
            # eigene event_ids -- round_index ist hier Pflicht (oben nur
            # formgeprueft), die alte No-Extra-Formel gilt weiter
            # UNVERAENDERT fuer art=plan/bau/einzellauf (else-Zweig).
            if not isinstance(event.get("round_index"), int) or isinstance(event.get("round_index"), bool)                     or event["round_index"] < 1:
                raise ValueError(
                    "art=review competition_recorded: round_index (int >= 1) "
                    "ist Pflicht fuer die deterministische event_id-Ableitung"
                )
            expected_event_id = derive_event_id(
                "competition_recorded", event["welle_id"],
                extra="review-round-%d" % event["round_index"],
            )
        else:
            expected_event_id = derive_event_id("competition_recorded", event["welle_id"])
        if event["event_id"] != expected_event_id:
            raise ValueError("event_id ist nicht deterministisch abgeleitet")
        expected = derive_event_status(event)
        if event["event_status"] != expected:
            raise ValueError(
                "event_status %r != abgeleitet %r" % (event["event_status"], expected)
            )
    elif et == "single_run_recorded":
        _validate_single_run(event, kandidaten)
        if event["event_id"] != derive_event_id("single_run_recorded", event["welle_id"]):
            raise ValueError("event_id ist nicht deterministisch abgeleitet")
        if event["event_status"] != "single_run_not_competition":
            raise ValueError("single_run_recorded: event_status muss single_run_not_competition sein")
    elif et == "correction":
        _validate_correction(event, kandidaten, ids)
        expected_id = derive_correction_id(
            event["supersedes_event_id"], event["korrektur_index"]
        )
        if event["event_id"] != expected_id:
            raise ValueError("correction event_id ist nicht deterministisch abgeleitet")
        expected = derive_event_status(event)
        if event["event_status"] != expected:
            raise ValueError(
                "correction event_status %r != abgeleitet %r"
                % (event["event_status"], expected)
            )

    return None


def validate_event(event):
    """Prueft ein Ereignis gegen den Schema-Vertrag. None wenn gueltig, sonst raise.

    Schreibt nichts. Die Existenz-Pruefung von supersedes_event_id (und der
    >=2-unabhaengige-Laeufe-Nachweis fuer finding 'bestaetigt') gegen das Lager
    passiert im Schreiber (bench_live_record), nicht hier.

    Entkopplung (W-SBL-Exec-1 Schaerfung 1): zuerst der gemeinsame Minimal-Umschlag,
    dann pro Ereignistyp der eigene Pflichtfeld-Vertrag. finding_recorded und ein
    finding-gerichtetes correction laufen in eigenen Zweigen — sie erzwingen NIE die
    Wettbewerbsfelder (competition_id/modelle/gewinner/...).
    """
    if not isinstance(event, dict):
        raise ValueError("event muss dict sein")
    # 1) Gemeinsamer Minimal-Umschlag (jeder Ereignistyp).
    missing = [f for f in COMMON_EVENT_FIELDS if f not in event]
    if missing:
        raise ValueError("Umschlag-Pflichtfelder fehlen: %s" % missing)
    if event["schema_version"] != SCHEMA_VERSION:
        raise ValueError("schema_version muss %r sein" % SCHEMA_VERSION)
    et = event["event_type"]
    if et not in EVENT_TYPES:
        raise ValueError("event_type unbekannt: %r" % et)
    for f in ("event_id", "set", "welle_id"):
        _require_nonempty_str(event, f)
    _parse_utc(event["datum"])
    if event["event_status"] not in EVENT_STATUS_VALUES:
        raise ValueError("event_status unbekannt: %r" % event["event_status"])
    # W-SBL-2: Hash-Ketten-Umschlagfelder sind optional UND jedem Ereignistyp
    # erlaubt (Umschlag-Ebene) — Form NUR, keine Lager-Verifikation hier.
    validate_hash_chain_fields(event)

    # 2) Pro-Typ-Vertrag (entkoppelte Zweige).
    if et == "finding_recorded":
        _validate_finding_record(event)
        return None
    if et == "correction" and event.get("correction_target_type") == "finding_recorded":
        _validate_finding_correction(event)
        return None
    _validate_competition_family(event, et)
    return None
