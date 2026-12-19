// OpenCode 2.4.4 async event subscription. No SDK/runtime install required.
// A failed subscription is visible; no content or credentials are logged.
export function subscribe(ctx, handle) {
  const abort = new AbortController();
  const done = (async () => {
    try {
      for await (const event of ctx.event.subscribe({ signal: abort.signal })) {
        if (abort.signal.aborted) break;
        await handle(event);
      }
    } catch (error) {
      if (!abort.signal.aborted) console.error("KS: event subscription failed:", error.message);
    }
  })();
  return () => { abort.abort(); return done; };
}
