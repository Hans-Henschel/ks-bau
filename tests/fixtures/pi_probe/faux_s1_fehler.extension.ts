import { fauxAssistantMessage, fauxProvider } from "@earendil-works/pi-ai";

// Pi 1.2.0 faux.d.ts:24-30; synthetic error, no external provider.
export default function (pi: any) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  handle.setResponses([
    fauxAssistantMessage("", { stopReason: "error", errorMessage: "KS_PI_S1_SYNTHETIC_ERROR" }),
  ]);
  pi.registerProvider(handle.provider);
}
