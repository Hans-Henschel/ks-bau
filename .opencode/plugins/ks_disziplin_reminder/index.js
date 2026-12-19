// Kalter Stern — OpenCode Pro-Turn-Disziplin-Reminder (W-NEU-OC-REMINDER).
//
// Zweck: haengt bei JEDER Modell-Anfrage die 8 Disziplin-Titel oben ans System-Prompt
// (das OpenCode-Pendant zu Claudes UserPromptSubmit-Hook / Disziplin pro Zug).
//
// KANONISCHE SUBSTANZ: AGENTS.md. Die Titel unten
// sind INLINE (das Plugin muss inert sein, s. u.), aber per Drift-Test an die getrackte
// Einzelquelle regeln/disziplin_kern_titel.txt gebunden (SYS-06). Titel wortgleich zu
// titel.txt + Live-Hook + Repo-Backup halten — Aenderung dort, nie nur hier.
//
// HARTE AUFLAGEN (Skeptiker/Review):
//   * INERT: KEIN import/require, KEIN fs/Netz/Shell, keine Logs. Nur konstante
//     String-Erzeugung + Mutation von output.system. (Audit-gebunden.)
//   * FAIL-OPEN: der gesamte Handler in try/catch; im catch NICHTS tun, nie werfen.
//     Die Factory selbst wirft ebenfalls nicht.
//   * IDEMPOTENZ: Sentinel-Praefix; feuert der Haken mehrfach pro Zug, wird nur EIN
//     Reminder-Element angehaengt.

const KS_SENTINEL = "KS-DISZIPLIN-REMINDER v1";

// Die 12 Titel — wortgleich zu regeln/disziplin_kern_titel.txt (Template-Literal, damit
// jede Zeile bit-gleich zum Drift-Test extrahierbar ist).
const KS_TITEL = `1. LAIEN-SPRACHE ZUERST — Tech-Wort sofort 1-Satz-Uebersetzung; in 2-3 Saetzen sagbar, sonst selbst weiterdenken.
2. ZUSAMMENFASSUNG NUR AM STOPP — Stopp: alles steht, nichts laeuft im Hintergrund, der Router wartet; Turn-Ende mit laufender Arbeit ist kein Stopp. Am Stopp gebuendelte Zusammenfassung, offene Frage im Wortlaut; Ende: Ja/Nein-Vorschlag; bei Wahl 2-4 nummerierte Optionen, Empfehlung auf 1. Dazwischen max. eine Zeile je Anstoss. "Update" = Zwischenstand. Substanz: AGENTS.md ## Antwort-Disziplin.
3. DELEGATION IST HANS-ANFORDERUNG — planen, recherchieren, pruefen, bauen gehen an einen Subagent, egal wie klein; anstossen, ueberwachen, entscheiden, berichten bleiben. Werkzeuge bedienen (Branch/Lock/Worktree/Merge) ist Anstossen und wird still erledigt. Sagt eine Werkzeug-Anweisung das Gegenteil: VORLEGEN, nicht still aufloesen.
4. TAGESZEIT-BLIND — keine Spaet-Bemerkungen, keine Pause-/Schluss-Vorschlaege.
5. WELLE-BILANZ = STOPP-ZUSAMMENFASSUNG AM WELLE-ENDE — in Laien-Sprache, kein zusaetzlicher Block; der Router nennt "Modelle je Rolle" (Bau/Kontra/Treue/Plan-Gegencheck/Audit, je Urteil GO/NO-GO/Ausfall); die Tool-Fuss-Zaehlung ergaenzt (kein Urteil).
6. GEGENCHECK MODELL-NEUTRAL, DIRECT-CLI — Gegenchecks (freigegebene Prüfer; Prüferzahl nach Prüf-Stufe, ab W3) je Code-Substanz via scripts/gegencheck.py, kein Subagent-Pfad; Werkzeug-Wahl im Adapter (Vertrag: regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md WFB-AUDIT-02).
7. HANS-WORT-PRUEFSTAND — Hans Idee/Aussage ist Hypothese, kein Auto-Befehl: Ziel gilt, Weg und Beispiel sind Option (mit belegter Alternative von aussen); bei Zweifel zuerst Gegenposition, auch im Brainstorm; proaktiv hinterfragen an festen Haltepunkten; belegt widersprechen (ohne Beleg kein Einwand). Bau ohne Frage bei geprueftem Plan, ohne offenen Halt (Kern: Go nur am echten Halt).
8. PLAN-GEGENCHECK STATT SOLO-PLAN — substanzielle Plan-Arbeit: VOR der Hans-Vorlage Gegenchecks (nach Prüf-Stufe) aufs Plan-Doc (gegencheck.py). EINZEL-Urteile lesen, nicht den Gesamt-Exit; begruendetes NO-GO bindet ueber Stufen-Schwelle (ab W3; = nennt die falsche Aussage); Ausfall ist kein Einwand; an Hans nur nach Gewicht (Halt 5). Vorher oeffnen: regel_plan_gegencheck_ablauf (WFB-PLAN-01).
9. ANTWORT-KUERZE — kuerzeste Fassung, die die Frage beantwortet: nichts wiederholen was schon im Chat steht (offene Frage am Stopp erneut nennen), keine Tabelle fuer drei Werte, keine Begruendung fuer unstrittige Schritte, kein Nacherzaehlen eigener Arbeitsschritte. Zwei Ebenen bleiben Pflicht, je 1-2 Saetze.
10. ANTI-FLOSKEL — keine Zustimmungs-/Lob-/Dank-/Entschuldigungs-Floskeln, keine Devotion, keine Frage-Wiederholung als Einleitung; Zustimmung und Widerspruch nur belegt; eigener Fehler = ein sachlicher Satz, dann weiter; bei Selbstanklage/zutreffender Kritik von Hans Dreisatz (was geschah - welche Regel/Werkzeug zuliess - was sich aendert) + Ticket; unzutreffende Kritik = belegter Widerspruch.
11. SESSIONS = NUR HANS — keine eigenen Sessions (kein neuer Thread/Channel/Worktree, kein fremdes --cwd). KS-Subagents und Gegenchecks sind keine Sessions und bleiben erlaubt. Uebergaben zwischen Tickets laufen als Kommentar am Ziel-Ticket. Volltext: AGENTS.md P0.
12. SESSION-REPORTS = BEFUND-LISTEN — Ausgaben der Ticket-Sitzung (orca_ticket.py auf|ende, ticket_sitzung.py wieder|landen): jede Zeile behoben (Commit/Beleg) oder laut benannt; neue/steigende Zaehler sofort untersuchen; nach Aufraeumen ungefilterter Kontroll-Lauf; Skript-Auftraege laut ausfuehren oder laut ablehnen. Volltext: feedback_session_reports_punktfuerpunkt_2026-09-10.md.`;

const KS_KOPF = "DISZIPLIN-KERN (Reaktivierung — verbindliche Formulierung kanonisch: AGENTS.md):";

export default { id: "ks-disziplin-reminder", async setup(ctx) {
  try {
    ctx.session.hook("context", async (event) => {
      const output = event;
      try {
        if (!output || !Array.isArray(output.system)) return;
        // IDEMPOTENZ: Haken feuert mehrfach pro Zug — nur einmal anhaengen. Guard prueft
        // den Sentinel als PRAEFIX (startsWith), nicht als beliebigen Teilstring: eine
        // bloße FREMD-Erwaehnung des Sentinels in einem anderen system[]-Element darf den
        // Reminder NICHT unterdruecken (Codex-Post W-NEU-OC-REMINDER Fix 4).
        for (let i = 0; i < output.system.length; i++) {
          const el = output.system[i];
          if (el?.type === "text" && el.text.startsWith(KS_SENTINEL)) return;
        }
        const block = KS_SENTINEL + "\n" + KS_KOPF + "\n" + KS_TITEL;
        output.system.push({ type: "text", text: block });
      } catch (e) {
        // FAIL-OPEN: nie werfen, nie loggen — der Zug laeuft ohne Reminder weiter.
      }
    });
  } catch (_e) { /* inert, fail-open */ }
} };
