// Kalter Stern — Übergangs-Brücke für den CommandCode-Session-Header (#4894).
// Ort: <repo>/.pi/extensions/ks_commandcode_session.js
//
// Zweck: Command Code verlangt ab 23.12.2026 00:00 UTC den Header
// `CommandCode-Session-Id` (eine ID je Gespräch, höchstens 256 Zeichen), sonst
// 400 `session_id_required`. Der Provider `npm:pi-commandcode-provider`
// (installiert 0.8.4) sendet ihn nicht.
// Quelle: Upstream-Issue patlux/pi-commandcode-provider#252, PR #253 (ungemergt).
//
// Übergangs-Brücke bis zum Upstream-Release des Providers mit dem Fix: setzt den
// Header aus der Pi-Sitzungs-ID (`ctx.sessionManager.getSessionId()`, Pi 1.4.0
// auch bei `--no-session` vorhanden), ausschliesslich beim Provider `commandcode`
// und nur, wenn kein Header gleichen Namens (ohne Beachtung der Gross-/
// Kleinschreibung) schon gesetzt ist. Danach kann diese Datei samt Einhängung
// in `scripts/cli_adapter.py` (`_pi_argv()`) entfallen.
// Keine Geheimnisse, keine Ausgabe, keine Netz-Aufrufe.
//
// Anschluss (belegt an installiertem Pi 1.4.0): Hook `before_provider_headers`,
// ctx.model und ctx.sessionManager (Spike _wegwerf/sess_header.js).

export default function (pi) {
  pi.on("before_provider_headers", (event, ctx) => {
    if (ctx.model?.provider !== "commandcode") return;
    const id = ctx.sessionManager.getSessionId();
    if (!id) return;
    const gesetzt = Object.keys(event.headers).some(
      (name) => name.toLowerCase() === "commandcode-session-id");
    if (gesetzt) return;
    event.headers["CommandCode-Session-Id"] = id;
  });
}
