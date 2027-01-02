// W-PI-S0-1 — deterministischer FauxProvider für die erste lokale S0-Probe (Pi 1.2.0).
// Zweck: registriert Provider "faux" mit Modell "faux-1" und genau einer festen
// Assistant-Antwort mit Marker KS_PI_S0_MARKER_OK. Keine Netz-, Datei- oder
// Prozesszugriffe. Geladen per `pi --extension /work/pi_probe/faux_provider.extension.ts`.
//
// Import-Auflösung (belegt, lokale 1.2.0-Quellen im Scratch):
//   loader.js:56-66  — "@earendil-works/pi-ai" wird vom Extension-Loader auf pi-ai/compat aliasiert
//   compat.d.ts      — `export * from "./index.ts"`
//   index.d.ts:22    — `export * from "./providers/faux.ts"` → fauxProvider/fauxText/fauxAssistantMessage
// Feldformen (belegt, dieselben Quellen):
//   faux.d.ts:102 / faux.js:482  — fauxProvider(options?): FauxProviderHandle
//   faux.js:5-6                  — DEFAULT_PROVIDER "faux", DEFAULT_MODEL_ID "faux-1"
//   faux.js:314                  — api = options.api ?? randomId("faux") → api hier fix "faux" (Determinismus)
//   faux.js:501                  — setResponses(responses) am Handle
//   faux.d.ts:19 / faux.d.ts:24  — fauxText(text), fauxAssistantMessage(content, options?)
//   types.d.ts:1358              — pi.registerProvider(provider: Provider): void
//   extensions.md:15-22          — Extension = Default-Factory, erhält ExtensionAPI
//
// Fix Lauf 2 (W-PI-S0-1): Lauf 1 scheiterte mit "fauxProvider is not defined", weil diese
// Datei keine Import-Anweisung enthielt (Bezeichner undeklariert). Der Import nutzt den
// vom Loader aliasierten nackten Spezifizierer; compat re-exportiert index → providers/faux
// (pi_s0_api_fakten_20261015.md:31, :70).
import { fauxAssistantMessage, fauxProvider, fauxText } from "@earendil-works/pi-ai";

export default function (pi: any) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  handle.setResponses([
    fauxAssistantMessage(fauxText("KS_PI_S0_MARKER_OK"), { stopReason: "stop" }),
  ]);
  pi.registerProvider(handle.provider);
}
