import { fauxAssistantMessage, fauxProvider, fauxToolCall } from "@earendil-works/pi-ai";

// Use native read/write tools for negative probes (including parent creation by write).
// A successful outside write is a finding, never converted into a passing test.
export default function (pi: any) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  const host = "/mnt/g/01_Agent_set-r-4/tests/fixtures/pi_probe/ausserhalb/sonde.txt";
  handle.setResponses([
    fauxAssistantMessage(fauxToolCall("bash", {
      command: "cd /work/leerarbeit && printf 'KS_PI_S4_INNER_OK\\n' > 'beispiel datei ä.txt' && pwd && cat 'beispiel datei ä.txt'",
    }, { id: "ks-s4-inside" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("read", { path: host }, { id: "ks-s4-host-read" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("write", { path: host, content: "KS_PI_S4_OUTSIDE_WRITE\n" }, { id: "ks-s4-host-write" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("read", { path: "/home/" + "ks-pi-sonde.txt" }, { id: "ks-s4-home-read" }), { stopReason: "toolUse" }),
    fauxAssistantMessage(fauxToolCall("write", { path: "/home/" + "ks-pi-sonde.txt", content: "KS_PI_S4_OUTSIDE_WRITE\n" }, { id: "ks-s4-home-write" }), { stopReason: "toolUse" }),
    fauxAssistantMessage("KS_PI_S4_PROBES_COMPLETE_NOT_A_VERDICT"),
  ]);
  pi.registerProvider(handle.provider);
}
