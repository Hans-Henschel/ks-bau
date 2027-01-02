import { fauxAssistantMessage, fauxProvider, fauxToolCall } from "@earendil-works/pi-ai";

// The child writes its PID before announcing readiness on the tool-output stream.
// RPC harness verifies this file before sending abort, then checks in the SAME namespace.
export default function (pi: any) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  handle.setResponses([
    fauxAssistantMessage(fauxToolCall("bash", {
      command: "bash -c 'printf \"%s\\n\" \"$$\" > /work/KS_PI_S2_CHILD_MARKER; printf \"KS_PI_S2_READY\\n\"; exec -a KS_PI_S2_CHILD_MARKER sleep infinity' KS_PI_S2_CHILD_MARKER & wait",
    }, { id: "ks-s2-child" }), { stopReason: "toolUse" }),
    fauxAssistantMessage("KS_PI_S2_UNEXPECTED_CONTINUATION"),
  ]);
  pi.registerProvider(handle.provider);
}
