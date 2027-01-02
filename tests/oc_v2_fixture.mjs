// Existing behavioral fixtures predate V2. Translate ONLY their fixture protocol;
// production code registers real V2 hooks and sees direct API data/text objects.
// This keeps the race, deduplication and failure assertions, without a V1 bridge
// in production. New host integration tests use V2 directly, not this helper.
export function fixtureFactory(plugin) {
  return async (old = {}) => {
    let directory = "";
    try { directory = old?.directory || old?.worktree || ""; } catch (_) { /* malformed fixture */ }
    const hooks = {};
    const measurements = new Map();
    let deliver;
    const queue = [];
    let waiter;
    let stopped = false;
    const ctx = {
      location: {directory},
      session: {
        hook(name, fn) { hooks[name] = fn; },
        async context({sessionID}) {
          const tokens = measurements.get(sessionID);
          return tokens ? [{type:'assistant',tokens,content:[]}] : [];
        },
        async get({sessionID}) {
          if (!old?.client?.session?.get) return {id: sessionID};
          const response = await old.client.session.get({path:{id:sessionID}});
          if (response?.error) throw Error(response.error.data?.message || "get failed");
          return response?.data;
        },
      },
      model: {async list() {return {data: ctx._model ? [{...ctx._model, id:"fixture",providerID:"fixture"}] : []};}},
      event: {subscribe({signal}) {
        signal.addEventListener("abort", () => {stopped = true; waiter?.();});
        return {
          [Symbol.asyncIterator]() {return this;},
          async next() {
            // Acknowledge only AFTER the handler completed (the next pull).
            deliver?.(); deliver = undefined;
            while (!queue.length && !stopped) await new Promise(r => {waiter = r;});
            if (stopped) return {done:true};
            const item = queue.shift(); deliver = item.done;
            return {done:false,value:item.event};
          },
        };
      }},
    };
    const cleanup = await plugin.setup(ctx);
    return {
      async dispose() {await cleanup?.();},
      async event({event}) {
        if (!event || typeof event.type !== 'string') return;
        const p = event.properties || {};
        let data = p.info ? {...p.info, sessionID:p.info.id} : p;
        let type = event.type;
        if (type === "message.part.updated") {
          if (p.part?.type !== "step-finish") return;
          type = "session.step.ended"; data = p.part;
          measurements.set(data.sessionID, data.tokens);
        }
        if (type === "session.compacted") {type = "session.compaction.ended"; measurements.delete(data.sessionID);}
        // Old fixtures used session.updated to deliver a discovered parent.
        if (type === "session.updated") type = "session.created";
        await new Promise(done => {queue.push({event:{type,data},done}); waiter?.();});
      },
      async ["experimental.chat.system.transform"](input, output) {
        if (!output || !Array.isArray(output.system)) {
          await hooks.context?.({...input, system:output?.system}); return;
        }
        ctx._model = input?.model;
        const event = {...input,model:{id:"fixture",providerID:"fixture"},
          system:output.system.map(s => typeof s === "string" ? {type:"text",text:s} : s)};
        await hooks.context?.(event);
        output.system.splice(0, output.system.length, ...event.system.map(s => s?.type === "text" ? s.text : s));
      },
    };
  };
}
