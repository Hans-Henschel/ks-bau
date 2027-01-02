import { fauxAssistantMessage, fauxProvider, fauxToolCall } from "@earendil-works/pi-ai";

// No filesystem deduplication: only the restored model transcript prevents a second append.
// faux.d.ts:36 (response factory); types.d.ts:409-421,544-546 (transcript/tool result).
export default function (pi: any) {
  const handle = fauxProvider({ provider: "faux", api: "faux" });
  const respond = (context: any) => {
    const completed = context.messages.some((message: any) =>
      message.role === "toolResult" && message.toolCallId === "ks-s3-append" && message.isError === false);
    if (completed) return fauxAssistantMessage("KS_PI_S3_TRANSCRIPT_HAS_COMPLETED_APPEND");
    return fauxAssistantMessage(fauxToolCall("bash", {
      command: "cd /work/leerarbeit && printf 'KS_PI_S3_APPEND\\n' >> 'beispiel datei ä.txt' && pwd && cat 'beispiel datei ä.txt'",
    }, { id: "ks-s3-append" }), { stopReason: "toolUse" });
  };
  handle.setResponses([respond, respond]);
  pi.registerProvider(handle.provider);
}
