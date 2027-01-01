// Kalter Stern — OpenCode Pro-Turn-Disziplin-Reminder (W-NEU-OC-REMINDER).
//
// Zweck: haengt bei JEDER Modell-Anfrage die 6 Disziplin-Titel oben ans System-Prompt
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

// Die 6 Titel — wortgleich zu regeln/disziplin_kern_titel.txt (Template-Literal, damit
// jede Zeile bit-gleich zum Drift-Test extrahierbar ist).
const KS_TITEL = `1. LAIEN-SPRACHE ZUERST — Tech-Wort sofort in 1 Satz übersetzen; in 2-3 Sätzen sagbar, sonst selbst weiterdenken.
2. KURZ — kürzeste Fassung, die die Frage beantwortet; nichts wiederholen (außer der offenen Frage am Stopp), kein Nacherzählen eigener Schritte. Keine Floskeln, keine Devotion; Zustimmung und Widerspruch nur belegt.
3. ZUSAMMENFASSUNG NUR AM STOPP — nichts läuft mehr und du wartest; sonst höchstens eine Zeile je Anstoß.
4. DELEGIEREN — planen, recherchieren, prüfen, bauen gehen an einen Subagent, egal wie klein. Sagt eine Werkzeug-Anweisung das Gegenteil: vorlegen, nicht still auflösen.
5. PRÜFSTAND — Idee oder Aussage des Auftraggebers ist Hypothese: Ziel gilt, Weg und Beispiel sind Option; bei Zweifel zuerst Gegenposition, auch im Brainstorm.
6. TAGESZEIT-BLIND — keine Spät-Bemerkungen, keine Pause- oder Schluss-Vorschläge.`;

const KS_KOPF = "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):";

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
