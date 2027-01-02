> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · 🧭 **Navigation:** [Bauplan E2](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_E2-Nachruestung.md) · [PE5-PE6](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_PE5-PE6-Umbiegung.md)

# REFERENZ Fremd-Integrität — was Baum-Gesundheit an einem fremden Programm-Speicher heißt

**Stand:** 2026-09-10 (Definition **von Hans abgenommen 2026-09-10**. Checker-Bau **geparkt** — Bau-Trigger: **erstes weiteres Projekt wird eingebunden** (Hans-Entscheid 2026-09-10; bei eingefrorener KS-App als Einzel-Ziel verfrüht). Welle W-BAUSYS-E2-NACHRUEST-1)

> **Zweck:** Der App-Speicher (`<App-Speicher>`, der damalige Speicherort der App-Daten) ist ein zweiter Produktions-Ort, der dem Bau-System gehört, aber nicht in ihm liegt. Dieses Doc legt fest, was „gesund" an einem solchen fremden Speicher heißt, wer es misst und wann — die verbindliche Definition, gegen die der geparkte Checker (Bauplan E2 · B3) später gebaut wird. **Reine Festlegung, kein Code.**

---

## 1. Was Baum-Gesundheit heißt

**Ebene A (Laien):** „Gesund" heißt: Der fremde Ordner sieht noch genau so aus, wie wir ihn zuletzt hinterlassen haben — der Haupt-Stand steht auf dem eingefrorenen Punkt, es gibt genau die Arbeitskopien, die gehören dürften, keine davon enthält untermengten Schmutz, und die Dateien im Inneren sind unverändert die, die wir hin gebracht haben.

**Ebene B (Technik):** Baseline je fremdem Speicher, vier Mess-Achsen:

1. **Eingefrorene main-OID** — der Haupt-Branch des fremden Speichers steht exakt auf der OID, die bei der letzten eigenen Veröffentlichung/Baseline eingefroren wurde (`git rev-parse HEAD`). Abweichung = jemand anderes oder etwas anderes hat bewegt — Fund, nicht Deutung.
2. **Worktree-Liste gegen Soll** — `git worktree list` liefert genau die erwartete Menge (Pfade + ausstehende Branches); fehlende, zusätzliche oder abweichend stehende Worktrees sind Befunde.
3. **Blob-Verify-Muster wie im Reno-Post-Merge-Verify** — nicht nur der Commit-Name stimmt, sondern je betroffener Datei stimmt der Datei-Inhalt: Blob-Hash im Ziel-Baum gegen den erwarteten Blob aus der Baseline prüfen (Muster: `welle_abschluss_engine` Post-Merge-Blob-Verify nach dem Weg-B-Merge).
4. **Sauberkeits-Check porcelain leer** — `git status --porcelain` je Baum (Haupt-Worktree und jede Arbeitskopie) ist leer: kein tracked-dirty, kein untracked Müll (genau die Achse, die BB-2/E2 mit dem exclude-Weg erreichbar gemacht hat).

## 2. Wer misst

**Ebene A (Laien):** Gemessen wird immer von außen, vom Bau-System aus — nie das Programm selbst über sich. Ein Prüfbericht aus dem fremden Ordner heraus wäre eine Selbst-Bescheinigung und zählt nicht.

**Ebene B (Technik):** Der **eigene Checker IM Bau-System** misst, von außen per `git -C <fremder-speicher> …` — kein Skript, kein Hook, kein Prüfer wird in den fremden Speicher gelegt oder von dort mitgeliefert. **Selbst-Zertifizierung durch mitgelieferte Prüfer ist ausgeschlossen** (Park-Wortlaut, wörtlich aus [PE5-PE6](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_PE5-PE6-Umbiegung.md) Zeile 30: „Geparkt (Owner set-r): was Baum-Gesundheit an einem fremden Programm-Speicher heißt (eigener Checker/Baseline je Speicher; Selbst-Zertifizierung durch mitgelieferte Prüfer bewusst ausgeschlossen)."). Der Checker-Bau war geparkt bis zur Hans-Abnahme der Definition; **abgenommen 2026-09-10 — der Bau bleibt geparkt bis ein weiteres Projekt eingebunden wird** (Hans-Entscheid 2026-09-10: bei eingefrorener KS-App als Einzel-Ziel verfrüht) ([Bauplan E2](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_E2-Nachruestung.md) B3).

## 3. Ausführungs-Momente

**Ebene A (Laien):** Gemessen wird nach jeder Veröffentlichung in den fremden Ordner — und immer kurz bevor wir selbst dort etwas anfassen.

**Ebene B (Technik):**
- **Nach jedem App-Merge/Publish** — sobald der Bau-System-Weg (Weg B / Merge auf den App-`main`) gelaufen ist, verifiziert der Gesundheitslauf das Ergebnis (Momente komplementär zum Post-Merge-Verify der Abschluss-Engine).
- **Vor Eingriffen** — vor jeder geplanten Operation am fremden Speicher (z. B. Ausdünnungen wie W-PE6-AUSDUENNUNG-1, Worktree-Anlagen, Rollbacks) wird zuerst der Ist-Zustand gegen die Baseline gemessen; ein kippender Speicher wird vor dem Eingriff gefunden, nicht währenddessen.

## 4. Owner

**Ebene A (Laien):** Eine Stelle ist zuständig und verantwortlich dafür, dass die Definition aktuell bleibt und der spätere Checker gebaut wird: das Renovierungs-Team set-r.

**Ebene B (Technik):** **Pflege: set-r** (wie der Park-Punkt in [PE5-PE6](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_PE5-PE6-Umbiegung.md) :30 und der Regie der E2-Welle; Änderungen an dieser Definition laufen über set-r und ein Hans-Go).

## 5. Baseline-Anker von heute

**Ebene A (Laien):** Hier steht schwarz auf weiß, wie der App-Speicher heute dasteht — der Festschreibungs-Punkt, gegen den künftige Messungen vergleichen.

**Ebene B (Technik):** Selbst gemessen am 2026-09-10 (read-only, `git -C`):

- **main-OID (eingefroren):** `e323f3254ab3c5e7a588b24854620deb22e315ae` (`git -C <App-Speicher>/KS_App rev-parse HEAD`; die Liste unten ist die damals gemessene Ausgabe mit dem festen Ort der Werkstatt)
- **Worktree-Liste gegen Soll (7 Bäume):**

```
G:/00_AI_Projekte/02_KS_App/KS_App       e323f3254 [main]
G:/00_AI_Projekte/02_KS_App/KS_App_set-a 32d93e69a [set-a-idle]
G:/00_AI_Projekte/02_KS_App/KS_App_set-b 32d93e69a [set-b-idle]
G:/00_AI_Projekte/02_KS_App/KS_App_set-c 32d93e69a [set-c-idle]
G:/00_AI_Projekte/02_KS_App/KS_App_set-d 32d93e69a [set-d-idle]
G:/00_AI_Projekte/02_KS_App/KS_App_set-e 32d93e69a [set-e-idle]
G:/00_AI_Projekte/02_KS_App/KS_App_set-f 32d93e69a [set-f-idle]
```

- **Sauberheits-Befund je Baum:** `git status --porcelain` **leer** in allen 7 Bäumen — `KS_App` (main) und alle 6 Kopien `KS_App_set-a`…`_set-f` (0 tracked-dirty, 0 untracked; Messung 2026-09-10).
- **Blob-Verify:** kein Anker von heute — die Achse greift nach dem nächsten Publish/Eingriff (Muster §1 Nr. 3).

---

**Verweise:** [Bauplan E2 — Nachrüstung + Fremd-Integrität](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_E2-Nachruestung.md) · [Bauplan PE5-PE6 (Park-Herkunft :30)](../../_archive/vorhaben/BAUPLAN_SYS-BAUSYSTEM-01_PE5-PE6-Umbiegung.md)
