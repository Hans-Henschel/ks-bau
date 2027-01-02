"""bench_live_review_record.py — Producer fuer den Review-Wettbewerb (W-SBL-5).

Schwester zu bench_live_plan_import.py/bench_live_finding_import.py. Oeffnet
KEINE Lager-Datei: baut `competition_recorded`(art="review")- bzw. daraus
abgeleitete `correction`-Ereignisse und uebergibt sie ausschliesslich dem
einzigen Schreiber `bench_live_record.append_event` (Ein-Werkzeug-Prinzip;
ein Modul = eine Verantwortlichkeit).

Andockt an den BEREITS LAUFENDEN Review-Prozess (Codex-Direct-CLI-Runden +
Router-Triage + Auditor-Final-Gate, siehe
archiviertes Protokoll PROT_2026-07-23_set-c, Abschnitt 2-4) -- kein neuer
Dispatcher, kein neues Richter-Modell (Konzept-Prinzip 2 "Kein neues
Richter-Modell"). Der Producer erfindet nichts: `record_review_round`
quittiert nur, was Router/Auditor je gemeldetem Fund bereits per
`verifikation` entschieden haben; die einzige Eigenleistung dieses Moduls ist
die DETERMINISTISCHE Tie-Break-Berechnung (Precision -> Kosten -> Latenz ->
Reissleine-Flag), die bewusst HIER lebt und nicht im Rekorder/Schema
(Reissleine "Rekorder wird zur Bewertungslogik aufgeblasen",
bench_live_schema.py Modul-Docstring "Review-Wettbewerb").

Zwei Funktionen, zwei reale Andockpunkte (Panel-Plan P1, Aufgabe 3):
  - `record_review_round(...)` -- direkt NACH jeder Codex-Direct-CLI-Runde +
    Router-Triage. Schreibt EIN `competition_recorded`(art="review")-Ereignis
    mit `winner_scope="operational"`/`recall_status="pending"`.
  - `close_review_ground_truth(...)` -- direkt NACH dem finalen Auditor-Gruen
    vor Merge (WFB-AUDIT-02). Schreibt EIN `correction`-Ereignis
    (`correction_target_type="review_competition_recorded"`), das
    `winner_scope` auf "final" flippt und je Kandidat `recall` nachtraegt.

Interpretations-Entscheidung (Panel-Plan nennt `close_review_ground_truth
(competition_id, ...)`; `competition_id` haengt aber schema-seitig NUR an
`welle_id`, nicht an einer einzelnen Review-Runde -- mehrere Runden derselben
Welle wuerden sonst kollidieren): diese Implementierung schliesst GENAU EINE
benannte Runde (`welle_id` + `round_index`), nicht die ganze Welle auf einmal
-- der Router uebergibt die Runde, deren operativer Gewinner ground-truth-
geprueft werden soll (typischerweise die LETZTE Runde vor dem Auditor-Final-
Gate). Diese Abweichung von der woertlichen Plan-Signatur ist im Bau-Bericht
W-SBL-5 explizit als Interpretationsentscheidung dokumentiert.

Ehrlicher Realitaets-Anschluss (kein Blocker, siehe Bau-Bericht W-SBL-5): der
tatsaechliche Aufruf dieser beiden Funktionen NACH dem jeweiligen realen
Prozess-Moment (Router-Triage / Auditor-Final-Gate) ist heute ein manueller/
Router-seitiger Vorgang -- es gibt (noch) keinen automatischen Hook, der einen
Codex-Lauf oder ein Auditor-Urteil selbststaendig abfaengt und diese
Funktionen aufruft. Diese Welle liefert die vollstaendig fertige, getestete
Andock-Logik; der Router ruft sie an den beiden benannten Momenten manuell auf
-- exakt wie `panel_tally.py` bereits `record_from_tally` manuell/
skriptgetrieben aufruft (kein Praezedenzfall-Bruch).
"""

import hashlib
import json

import bench_live_record as record
import bench_live_schema as schema
import set_schalter  # noqa: E402 (EINE Kennung, seit W-ABBAU-11)

_IDENTITY_FIELDS = ("modell", "provider", "cli")


def _validate_set_id(set_id, context):
    """Fail-closed Kennungs-Pruefung (identische Konvention zu
    bench_live_plan_import.py::_validate_set_id -- bewusst dupliziert statt
    Cross-Import, damit dieses Modul unabhaengig vom Panel-Importer bleibt,
    siehe dessen Docstring-Begruendung fuer denselben Trade-off: kein
    Zirkel-/Kopplungs-Import zwischen zwei Producer-Geschwistern).
    W-ABBAU-11: nur `ticket-<nr>` ist gueltig."""
    if not set_schalter.ist_ticket_kennung(set_id):
        raise ValueError(
            "%s: set_id %r ist keine gueltige Kennung (nur ticket-<nr>) -- "
            "fail-closed, kein stiller Fallback." % (context, set_id)
        )
    return set_id


def _identity_belegt(cand):
    return all(cand.get(f) not in (None, "unknown") for f in _IDENTITY_FIELDS)


def _precision(cand):
    """Precision = verified_true / gemeldet. 0 gemeldete Funde -> Precision 0.0
    (definierte Rechenregel, kein stiller Fallback: ein Kandidat, der NICHTS
    meldet, hat keine bestaetigten Treffer und darf im Tie-Break nicht wie ein
    perfekter Kandidat behandelt werden)."""
    funde = cand.get("funde") or []
    if not funde:
        return 0.0
    verified_true = sum(
        1 for f in funde
        if isinstance(f, dict) and (f.get("verifikation") or {}).get("status") == "verified_true"
    )
    return verified_true / len(funde)


def _tie_break_key(cand):
    """Deterministischer Sortier-Schluessel (Panel-Plan Aufgabe 2): Precision
    (hoch zuerst) -> Kosten (niedrig zuerst) -> Latenz (niedrig zuerst) ->
    Reissleine-Flag (False vor True). Fehlende Kosten/Latenz werten als
    schlechtestmoeglich (unendlich), NIE als 0/best (kein stiller Vorteil fuer
    fehlende Angaben)."""
    kosten = cand.get("kosten")
    netto = kosten.get("netto") if isinstance(kosten, dict) else None
    netto = netto if isinstance(netto, (int, float)) and not isinstance(netto, bool) else float("inf")
    latency = cand.get("latency_ms")
    latency = latency if isinstance(latency, int) and not isinstance(latency, bool) else float("inf")
    reissleine = 1 if cand.get("reissleine_flag") else 0
    return (-_precision(cand), netto, latency, reissleine)


def _select_winner(kandidaten):
    """Waehlt den Gewinner deterministisch aus den Kandidaten, die
    `candidate_status == "success"` UND belegte Identitaet (modell/provider/
    cli != None/"unknown") tragen -- der Rest (z.B. bereits disqualifizierte
    timeout/abbruch-Kandidaten) bleibt unangetastet, dieser Producer erhebt
    keinen dieser Kandidaten zum Gewinner.

    Returns (gewinner_kandidat_id_oder_None, teilnehmer_ids_sortiert_bester_zuerst).
    """
    eligible = [c for c in kandidaten if c.get("candidate_status") == "success" and _identity_belegt(c)]
    if not eligible:
        return None, []
    ranked = sorted(eligible, key=_tie_break_key)
    return ranked[0]["kandidat_id"], [c["kandidat_id"] for c in ranked]


def _input_fingerprint_mem(payload):
    """Content-Fingerprint des IM SPEICHER liegenden Inputs (kein Datei-Reread
    -- dieser Producer liest keine Dateien, analog
    bench_live_plan_import._input_fingerprint_mem)."""
    data = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()[:16]


def record_review_round(
    welle_id,
    kandidaten,
    round_index,
    code_snapshot_ref,
    set_id,
    quelle,
    gate_version,
    prompt_version,
    datum,
    ausnahmegrund=None,
    live_dir=None,
):
    """Erfasst EINE Review-Runde (z.B. einen Codex-Direct-CLI-Lauf + Router-
    Triage) als EIN `competition_recorded`(art="review")-Ereignis.

    `kandidaten`: Liste bereits vollstaendiger Kandidaten-Dicts (alle
    REQUIRED_CANDIDATE_FIELDS aus bench_live_schema, siehe dort). Ein
    Kandidat, der noch "im Wettbewerb" ist, traegt `candidate_status=
    "success"` -- dieser Producer entscheidet daraus Gewinner/nicht-gewaehlt
    und ueberschreibt NUR bei diesen Kandidaten den Status
    ("winner"/"not_selected"); bereits disqualifizierte Kandidaten
    (timeout/abbruch/gate_red/provider_unavailable/...) traegt der Aufrufer
    mit ihrem tatsaechlichen Status, unveraendert. Jeder Kandidat kann eine
    optionale `funde`-Liste tragen (je gemeldetem Fund
    `{"ort_ref": "<datei:zeile>", "verifikation": {...}}`) -- `verifikation`
    kommt vollstaendig vom Aufrufer (Router, nach dessen Triage); dieser
    Producer erfindet KEIN Urteil, er berechnet nur den deterministischen
    Tie-Break daraus (Precision -> Kosten -> Latenz -> Reissleine).

    `round_index` (int >= 1): die Nte Review-Runde dieser Welle (Codex-Runde
    1, 2, 3, ...) -- macht `event_id` je Runde eindeutig (`derive_event_id
    (..., extra=...)`-Pattern, analog `bench_live_finding_import.py`s
    `extra=lauf_id` fuer denselben Zweck: `derive_event_id` haengt sonst NUR
    an `welle_id`, mehrere Runden derselben Welle wuerden sonst kollidieren).

    `code_snapshot_ref`: welcher Code-Stand geprueft wurde (z.B. Commit-Hash/
    Branch-Name) -- rein informativ in `score_urteil`, KEIN Fundort-Feld
    (Graft 1 betrifft ausschliesslich `funde[].ort_ref`).

    `ausnahmegrund`: wird durchgereicht, NIE erraten -- greift der
    Schema-Formzwang (2 Kandidaten oder 3+ desselben Providers brauchen einen
    ausnahmegrund, bench_live_schema.py::_validate_competition_shape) und
    fehlt er, schlaegt `append_event` fail-closed mit ValueError fehl.

    Returns bench_live_record.AppendResult. Idempotent: identischer Retry
    liefert status="noop" (deterministische ID + kanonischer
    Inhaltsvergleich, siehe bench_live_record.append_event).
    """
    resolved_set_id = _validate_set_id(set_id, "record_review_round(%r)" % welle_id)
    if not isinstance(round_index, int) or isinstance(round_index, bool) or round_index < 1:
        raise ValueError("round_index muss int >= 1 sein (hat %r)" % (round_index,))
    if not isinstance(kandidaten, list) or len(kandidaten) < 2:
        raise ValueError(
            "record_review_round braucht >=2 Kandidaten (hat %r) -- Schema-Zwang "
            "competition_recorded, hier explizit VOR dem Ereignisbau geprueft"
            % (len(kandidaten) if isinstance(kandidaten, list) else kandidaten,)
        )

    gewinner_id, _ranked = _select_winner(kandidaten)
    kandidaten_final = []
    for c in kandidaten:
        c = dict(c)
        if c.get("candidate_status") == "success" and _identity_belegt(c):
            c["candidate_status"] = "winner" if c["kandidat_id"] == gewinner_id else "not_selected"
        kandidaten_final.append(c)

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "event_id": schema.derive_event_id(
            "competition_recorded", welle_id, extra="review-round-%d" % round_index
        ),
        "datum": datum,
        "set": resolved_set_id,
        "art": "review",
        "prompt_version": prompt_version,
        "gate_version": gate_version,
        "quelle": quelle,
        "modelle": kandidaten_final,
        "gewinner": gewinner_id if gewinner_id is not None else "none",
        "ausnahmegrund": ausnahmegrund,
        "score_urteil": {
            "code_snapshot_ref": code_snapshot_ref,
            "round_index": round_index,
            "teilnehmer_rangfolge": _ranked,
        },
        "kosten": {
            "brutto": None, "nacharbeit": None, "netto": None,
            "waehrung": None, "ermittlung": "unknown",
        },
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        # Matrix-/Board-Anschluss ist bewusst NICHT Teil dieser Welle (Panel-
        # Plan "Bewusst NICHT" -- keine Board-Karte auf /bench). comparison_
        # eligible bleibt False, bis diese Infrastruktur existiert (Folge-
        # Welle) -- kein stiller Anspruch auf eine Vergleichbarkeit, die noch
        # nicht gerendert wird.
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "review_live_gate",
        "fairness_class": "review_verified_fund_precision",
        "input_fingerprint": _input_fingerprint_mem(
            {"welle_id": welle_id, "round_index": round_index, "kandidaten": kandidaten}
        ),
        "winner_scope": "operational",
        "recall_status": "pending",
        "round_index": round_index,
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    return record.append_event(event, live_dir=live_dir)


def close_review_ground_truth(
    welle_id,
    round_index,
    ground_truth_ort_refs,
    verifiziert_durch,
    zeitpunkt,
    set_id,
    quelle,
    gate_version,
    live_dir=None,
):
    """Schliesst die Ground-Truth EINER bereits erfassten Review-Runde
    (direkt nach dem finalen Auditor-Gruen vor Merge, WFB-AUDIT-02).

    `ground_truth_ort_refs`: die zu DIESEM Zeitpunkt bekannte Vereinigung
    aller vom Auditor-Final-Gate bestaetigten echten Funde, als
    `ort_ref`-Pointer (dieselbe datei:zeile-Form wie `funde[].ort_ref`,
    Graft 1) -- NICHT leer (ohne mindestens einen bestaetigten Fund gibt es
    keinen sinnvollen Ground-Truth-Abschluss, Ehrlichkeits-Tuersteher).

    `verifiziert_durch`: exakte Gate-Lauf-Referenz des Abschluss-Urteils
    (Graft 2, gleiches Format wie `funde[].verifikation.verifiziert_durch`,
    z.B. "auditor:<prot-anker>") -- wird in `score_urteil` abgelegt (kein
    Schema-Pflichtfeld auf Envelope-Ebene, aber dieselbe
    Datensparsamkeits-/Exaktheits-Disziplin wie bei den Fund-Verifikationen).

    Berechnet je Kandidat `recall = |true_positives ∩ ground_truth| /
    |ground_truth|` (true_positives = `funde[].ort_ref`, wo
    `verifikation.status == "verified_true"`) und flippt `winner_scope` auf
    "final"/`recall_status` auf "closed" -- vor diesem Aufruf zeigt JEDE
    Auswertung `recall_status="pending"`, nie eine Recall-Zahl
    (Fertig-Kriterium des Panel-Plans).

    Returns bench_live_record.AppendResult. Fail-closed: existiert das
    urspruengliche `competition_recorded`(art="review")-Ereignis der Runde
    nicht, ist es kein Review-Wettbewerb, oder ist es bereits final
    geschlossen -> ValueError, nichts geschrieben.
    """
    resolved_set_id = _validate_set_id(set_id, "close_review_ground_truth(%r)" % welle_id)
    if not isinstance(round_index, int) or isinstance(round_index, bool) or round_index < 1:
        raise ValueError("round_index muss int >= 1 sein (hat %r)" % (round_index,))
    ground_truth = {
        gt for gt in (ground_truth_ort_refs or []) if isinstance(gt, str) and gt.strip()
    }
    if not ground_truth:
        raise ValueError(
            "ground_truth_ort_refs darf nicht leer sein -- ohne mindestens "
            "einen bestaetigten Fund gibt es keinen Ground-Truth-Abschluss "
            "(Ehrlichkeits-Tuersteher)"
        )

    # Fix P1-1 (W-SBL-5 Gegencheck Runde 1, Direct-CLI GLM-5.2): der
    # Ground-Truth-Bezugsanker durchlaeuft VOR jeder weiteren Verarbeitung
    # denselben Formatvertrag wie funde[].verifikation.verifiziert_durch
    # (Docstring-Versprechen oben) -- er landet in score_urteil, einem
    # schema-seitig freien any-Feld, das der Graft-2-Regex sonst nie sieht.
    # Live bewiesen: ohne diesen Guard wurde 'der Auditor' (generisches
    # Label) klaglos uebernommen. Fail-closed: ValueError, nichts geschrieben.
    schema.validate_verifiziert_durch(
        verifiziert_durch,
        "close_review_ground_truth(ground_truth_verifiziert_durch)",
    )

    original_id = schema.derive_event_id(
        "competition_recorded", welle_id, extra="review-round-%d" % round_index
    )
    original = record.find_event(original_id, live_dir=live_dir)
    if original is None:
        raise ValueError(
            "kein competition_recorded(art=review)-Ereignis %s im Lager -- "
            "record_review_round(welle_id=%r, round_index=%r) ist noch nicht "
            "gelaufen" % (original_id, welle_id, round_index)
        )
    if original.get("art") != "review" or original.get("event_type") != "competition_recorded":
        raise ValueError(
            "Ereignis %s ist kein competition_recorded(art=review) (art=%r, "
            "event_type=%r) -- close_review_ground_truth kann es nicht schliessen"
            % (original_id, original.get("art"), original.get("event_type"))
        )
    if original.get("winner_scope") != "operational" or original.get("recall_status") != "pending":
        # Struktur-Sanity (Defense-in-depth): das ORIGINAL bleibt append-only
        # IMMER "operational"/"pending" (Korrekturen mutieren es nie) -- diese
        # Pruefung greift nur, wenn record_review_round selbst fehlerhafte
        # Daten geschrieben haette. Der eigentliche Doppel-Abschluss-Schutz
        # steht unten (Pruefung gegen die bereits existierende correction).
        raise ValueError(
            "Ereignis %s traegt keinen gueltigen Erst-Write-Zustand "
            "(winner_scope=%r, recall_status=%r) -- Lager-Inkonsistenz, "
            "kein Ground-Truth-Abschluss moeglich"
            % (original_id, original.get("winner_scope"), original.get("recall_status"))
        )

    korrektur_index = 1
    existing_correction_id = schema.derive_correction_id(original_id, korrektur_index)
    existing_correction = record.find_event(existing_correction_id, live_dir=live_dir)
    if existing_correction is not None:
        # Bereits ein Ground-Truth-Abschluss fuer diese Runde vorhanden. Ist die
        # Ground-Truth IDENTISCH, faellt der Aufruf unten regulaer in
        # append_event's Idempotenz ("noop") -- ist sie ANDERS, geben wir hier
        # eine klare, spezifische Fehlermeldung statt append_event's
        # generischem Inhalts-Konflikt (echter Doppel-Abschluss-Schutz, im
        # Unterschied zur obigen toten Struktur-Sanity-Pruefung).
        existing_gt = set(
            (existing_correction.get("score_urteil") or {}).get("ground_truth_ort_refs") or []
        )
        if existing_gt != ground_truth:
            raise ValueError(
                "Review-Runde %s ist bereits final geschlossen mit ANDERER "
                "Ground-Truth (%s, neu waere %s) -- kein zweiter Ground-Truth-"
                "Abschluss mit abweichenden Funden fuer denselben korrektur_index"
                % (original_id, sorted(existing_gt), sorted(ground_truth))
            )

    kandidaten_final = []
    for cand in original["modelle"]:
        cand = dict(cand)
        funde = cand.get("funde") or []
        true_positives = {
            f["ort_ref"] for f in funde
            if isinstance(f, dict) and (f.get("verifikation") or {}).get("status") == "verified_true"
        }
        hits = true_positives & ground_truth
        cand["recall"] = round(len(hits) / len(ground_truth), 6)
        kandidaten_final.append(cand)

    score_urteil = dict(original.get("score_urteil") or {})
    score_urteil["ground_truth_ort_refs"] = sorted(ground_truth)
    score_urteil["ground_truth_verifiziert_durch"] = verifiziert_durch

    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "correction",
        "welle_id": welle_id,
        "competition_id": schema.derive_competition_id(welle_id),
        "supersedes_event_id": original_id,
        "korrektur_index": korrektur_index,
        "correction_target_type": "review_competition_recorded",
        "event_id": schema.derive_correction_id(original_id, korrektur_index),
        "datum": zeitpunkt,
        "set": resolved_set_id,
        "art": "review",
        "prompt_version": original.get("prompt_version") or "unknown",
        "gate_version": gate_version,
        "quelle": quelle,
        "modelle": kandidaten_final,
        "gewinner": original.get("gewinner"),
        "ausnahmegrund": original.get("ausnahmegrund"),
        "score_urteil": score_urteil,
        "kosten": original.get("kosten") or {
            "brutto": None, "nacharbeit": None, "netto": None,
            "waehrung": None, "ermittlung": "unknown",
        },
        "latency_ms": original.get("latency_ms"),
        "budget": original.get("budget"),
        "datenschutzklasse": original.get("datenschutzklasse", "T1"),
        "comparison_eligible": original.get("comparison_eligible", False),
        "eval_version": original.get("eval_version"),
        "competition_basis": original.get("competition_basis", "review_live_gate"),
        "fairness_class": original.get("fairness_class", "review_verified_fund_precision"),
        "input_fingerprint": original.get("input_fingerprint"),
        "winner_scope": "final",
        "recall_status": "closed",
        "round_index": original.get("round_index"),
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    return record.append_event(event, live_dir=live_dir)
