---
name: feedback-review-funde-triagieren-belegter-effekt
description: "Zeiger auf `WFB-AUDIT-00` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`): Die Triage von Prüfer-Einwänden und Hinweisen steht dort und gilt; diese Datei zeigt nur darauf (Ursprungsfassung: Codex-/Review-Sicherheitsfunde nur mit belegtem realem Effekt in den Bau)"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 767b03f0-160e-4e8d-bc1e-1b7e0e8b6885
lagen:
  - Bei Auditor-Lauf-Prüfung
bindung: P2
maschinell geprüft: ""
---

**Geltend:** Triage von Prüfer-Einwänden und Hinweisen: maßgeblich ist `WFB-AUDIT-00` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR und Zeile `WFB-AUDIT-00`); der Text unten ist die Ursprungsfassung und nur Herkunft. Grund der Triage: Prüfer liefern gern 20–30 Härtungen gegen theoretische Szenarien; ungefiltert übernommen sprengt das jeden kleinen Bau (Herkunft, „Warum“).

**Herkunft (Entscheidung mit Begründung, 2026-07-12):**
**Erweitert 2026-08-04 (Hans, woertlich): „Du musst strenger Triage betreiben und nicht wie ein Hund alles befolgen."**
Belegter Fall: sechs Konzept- und drei Bauplan-Runden zu SYS-RENOPLAN-ORDNUNG-01 — jede Runde lieferte neue Punkte, und ich habe sie **abgearbeitet statt eingeordnet**.
Alter Wortlaut (Bezug auf den Absatz davor): „Gilt genauso fuer **Plan-Gegenchecks**, nicht nur fuer Sicherheitsfunde.“
Ursprungsfassung des Regeltexts (nicht mehr maßgeblich; maßgeblich ist `WFB-AUDIT-00`; aus dem Regelteil hierher verschoben):
Review-/Codex-Sicherheitsfunde **nicht durchreichen** — der Router ist zur **Triage verpflichtet**, um Bau-Orgien in Schach zu halten und im Fokus zu bleiben. Jeder Fund muss gegen das **echte Bedrohungsmodell** geprüft werden; nur mit **belegtem realem Effekt** kommt er in den Bau. „Nur weil eine Lücke existiert, muss sie nicht sofort gestopft werden."

**Warum:** Codex/Reviewer liefern gern 20–30 Härtungen gegen *theoretisch mögliche* (oft angreifer-orientierte) Szenarien. Ungefiltert übernommen sprengt das jeden kleinen Bau. Codex-Output ist **Befundmaterial, der Router entscheidet** ([[feedback_codex_gegencheck_default_2026-09-11_claude-ext]]) — Zustimmung ist kein Ersatz für Triage.

**How to apply:** Vor Übernahme jeden Fund einordnen (A Blocker / B Folgepunkt / C Beobachtung / D Verwerfen, feedback_scope_disziplin_kein_overengineering). Frage: tritt der Schaden im **normalen** Betrieb ein (kooperierendes Modell, ein Lauf, beobachtet, KS-eigener Code) — oder nur gegen einen Angreifer / bei seltenem Crash, den Git ohnehin heilt? Exoten fängt man billig per **fail-closed** ab (z.B. „Pfad muss sauber unter Root auflösen" wirft UNC/ADS/Hardlink mit raus, ohne Spezial-Code) statt jedes Szenario einzeln zu bauen. Bereits akzeptierte Bestands-Expositionen (z.B. Fremd-CLI liest Repo) sind **kein neuer** v1-Blocker. Klein halten ist Default.

Die Triage gilt genauso für **Plan-Gegenchecks**, nicht nur für Sicherheitsfunde. Ein Pruefer findet **immer** noch etwas; das ist seine Aufgabe, nicht ein Signal, dass der Plan nicht reif ist.

**How to apply (Plan-Gegenchecks):** Jeden Einwand vor der Uebernahme einordnen. **A** = belegte Regelverletzung oder Konstruktionsfehler, der im normalen Betrieb zuschlaegt (Beispiel: der Ausloeser haette den Block nie auf main gebracht — belegt an der Manifest-Reihenfolge). **B** = richtig, aber nicht blockierend fuer die naechste Etappe → als Vorgabe in den betroffenen Bauschritt, keine neue Runde. **D** = konstruierter Effekt ohne erlebten Schaden (Beispiel: „der Haerte-Marker koennte geloescht werden" — greift erst nach einem bewussten Umschalt-Schritt, und die Loeschung stuende sichtbar im Commit). **Der Ausstieg ist die Triage, nicht die naechste Fassung.**
