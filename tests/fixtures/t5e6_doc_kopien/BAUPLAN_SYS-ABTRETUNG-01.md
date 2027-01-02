# BAUPLAN — SYS-ABTRETUNG-01 · Abtretungs-Abwägung

> ⬆ [RENOVATION_PLAN](../RENOVATION_PLAN.md) · Ticket SYS-ABTRETUNG-01

**Stand:** ✅ **GEBAUT** 2026-08-29 · Set-R (set-r-6) · Bau-Go Hans 2026-08-29 · E1–E3 gebaut, **Audit GO (2/2)** · H1 geparkt (Review 2026-11-30), H2 verworfen · Kontra 1/2 gehalten · Plan-Gegencheck 2 Runden.

🧭 [Konzept](../konzepte/KONZEPT_SYS-ABTRETUNG-01.md) · [RENOVATION_PLAN](../RENOVATION_PLAN.md) · Regel-Heimat [scope_control.md §3](../../rules/scope_control.md)

## Hans-Übersicht

Eine Abtretung eines Vorhabens von einem Set an ein anderes muss künftig **belegt abwägen, bevor sie gilt**: Reißt sie eine Initiative auseinander? Verwechselt sie „gleiche Datei" mit „gleiche Aufgabe"? Wer trägt den Rest? Und: „bloß blockiert" zählt ausdrücklich **nicht** als Grund. Reine Regel-Textänderung an drei Stellen (Kern-P0 + Detail-Doc + Reno-Spiegel), kein Code.

| Welle | Was sich für Dich ändert | Klasse | Status |
|---|---|---|---|
| E1 | Ein Satz mehr in der P0-Scope-Regel: Abtretung muss abwägen | 2 | ✅ gebaut+veröffentlicht 2026-08-29 (Audit GO) |
| E2 | Die vier Prüf-Fragen ausformuliert, wo der Belegfall wohnt | 2 | ✅ gebaut+veröffentlicht 2026-08-29 (Audit GO) |
| E3 | Set-R sieht dieselbe Regel in seiner Vorrang-Datei | 2 | ✅ gebaut+veröffentlicht 2026-08-29 (Audit GO) |
| H1 | (später) Das Handoff-Werkzeug verlangt die Abwägung als Feld | 2 | ⏸ geparkt (Hans-Entscheid 2026-08-29; Review 2026-11-30) |
| H2 | (verworfen) Ein Melder für fehlende Abwägung | 1 | ❌ verworfen (Hans-Entscheid 2026-08-29) |

## Vision-Anker

**Stabiles Gerüst:** siehe Konzept §Vision-Anker (ASCII-Karte). Grundgerüst: `Abwägung (4 Punkte) → Hans → Handoff → gültig` — eine Abtretung gilt erst, wenn die vier Punkte belegt beantwortet sind, dann Hans-Ja, dann abgesetzter Handoff.

## Ebene A — Hans-Bauplan

- **E1 (muss):** In die P0-Scope-Zeile (`agents/_kernel.md`) kommt der Satz, dass eine Abtretung erst gilt, wenn sie belegt abgewogen ist. *Vorher:* Abtretung gilt mit Hans-Ja + Handoff. *Nachher:* zusätzlich vier belegte Abwägungs-Antworten.
- **E2 (muss):** Im Detail-Doc (`scope_control.md §3`) stehen die vier Fragen ausformuliert, mit dem Hinweis, dass „gleiche Datei ≠ gleiche Aufgabe" der häufigste Fehlgrund ist und „blockiert" kein Grund.
- **E3 (muss):** Der Reno-Spiegel (`RENOVATION.md`) bekommt die Kurzfassung — damit Set-R (liest RENOVATION.md vorrangig) dieselbe Regel sieht.
- **H1 (soll, geparkt):** Später kann das Handoff-Werkzeug die Abwägung als Pflichtfeld verlangen (abweisen, wenn sie fehlt). Braucht es für die Wirksamkeit nicht — die Regel bindet den Router schon als Text.

## Ebene B — Tech-Bauplan

**Reihenfolge:** E1 → E2 → E3 im **selben Turn/Commit** (Spiegel-Synchronität, Memory „im selben Turn nachziehen"). Kein Skript hält die Spiegel synchron — bewusst Disziplin.

**E1 — `agents/_kernel.md:19`** · Klasse 2 · Reissleine: Ein-Satz-Ergänzung in der bestehenden P0-Scope-Zeile, keine Struktur-Änderung. *Laiennotiz:* die kanonische Kurz-Substanz. Abhängigkeit: keine (kein Parser).

**E2 — `docs/rules/scope_control.md` §3 (:100-114) + §-Kopf (:59)** · Klasse 2 · Reissleine: neuer Unterabschnitt „Abtretungs-Abwägung" unter §3; die vier Punkte + Belegfall-Hinweis. Keine Form-/Überschrift-Änderung an der ⚠ SCOPE-ÄNDERUNG-Markierung (nur Inhalts-Pflicht ergänzt). *Laiennotiz:* die ausformulierte Regel + Begründung. Abhängigkeit: keine (kein Parser, grep leer).

**E3 — `RENOVATION.md:83`** · Klasse 2 · Reissleine: Kurzfassung in die bestehende Scope-Spiegel-Zeile, Verweis „Volltext Kern/Detail" bleibt. *Laiennotiz:* Reno-Spiegel. Abhängigkeit: E1/E2 (zeigt dorthin).

**Doku-Nachzug (kein Bau):** neue Ticketzeile in `RENOVATION_PLAN.md` (Vorschlag im Konzept/Router-Report).

**H1 — GEPARKT (soll).** Park-Felder:
- *Grund:* maschinelle Präsenz-Erzwingung der Abwägung im Handoff-Proposal (fail-closed, Muster `projekt`-Feld `handoff_engine.py:153` / zentral in `welle_locks.append_proposal`).
- *Nutzen:* fängt das Vergessen der Abwägung auch dann, wenn der Router die Textregel übergeht.
- *Risiko-wenn-nicht:* eine Fehl-Abtretung rutscht durch, wenn die Vorlage die vier Punkte einfach nicht enthält (nur Disziplin fängt es).
- *Trigger:* ein weiterer belegter Fehl-Abtretungs-Fall trotz Textregel.
- *Review-Datum:* **2026-11-30** (Kalender-Backstop; früher, falls der Trigger vorher feuert). Park-Artefakt: die Welle H1 in diesem Bauplan.
- *Betroffen bei Bau:* `welle_locks.py` (Prüf-Ort) + 8 Proposal-Erzeuger (Konzept §8) + Feld-Vertrag. Klasse 2. Fremdlösung: n/a (eigener Vertrag).

**H2 — VERWORFEN (kann).** Advisory-Melder; nur mit Trigger geparkt (H1 gebaut + Sichtbarkeits-Wunsch). Vorbild `_F3_D1_BELEG` (advisory, blockt nicht).

**Pre-Welle-Pflicht:** Klasse 2 cross-file + Initiative-Start-mit-Artefakt → `WFB-KONTRA-01` + `WFB-PLAN-01` vor Hans-Vorlage. Nach Bau: Audit (`gegencheck.py --pruef-art code` bzw. reno-Audit) trotz reiner Textänderung.

## Bestandteil-Triage

E1 `muss` · E2 `muss` · E3 `muss` · H1 `soll` (geparkt, Trigger oben) · H2 `kann` (verworfen). Begründungen: Konzept §9.

---

## ⚠ SCOPE-ÄNDERUNG

- **geparkt:** H1 — *wer:* Set-R · *Trigger:* weiterer belegter Fehl-Abtretungs-Fall trotz Textregel · *Park-Artefakt:* Welle H1 oben (Grund/Nutzen/Risiko/Review-Datum `2026-11-30`). **Hans-Entscheid 2026-08-29: geparkt** (Go nur auf E1–E3).
- **verworfen:** H2 — *was:* Advisory-Melder für fehlende Abwägung · *Grund:* `kann`, verzichtbar, separat nachrüstbar. **Hans-Entscheid 2026-08-29: verworfen.**
- **rein:** E1–E3 (muss-Kern), gebaut+veröffentlicht 2026-08-29.
