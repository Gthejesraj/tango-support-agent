import { rulesModel } from "./rules";
import { Agent, Languages, personalise, translate, type Kit, type Model } from "./engine";
import type { Account, Backend, Market, OnStep, Opening, Owner, Reply, Said, Seen, Sent, Situation, Trace } from "./types";

async function json<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? "That didn't load. Refresh the page and try again.");
  return r.json();
}

// ---- 1. The Python server ----
export async function server(): Promise<Backend> {
  const info = await json<{ model: string; offline: boolean; languages: Record<string, string>; situations: Situation[] } & Market>("/api/info");
  let id = "";
  return {
    kind: "server", situations: info.situations, market: info, deskLanguages: Object.keys(info.languages),
    note: info.offline ? "Demo mode, no AI model connected. It knows English, Hindi and Kannada, and doesn't translate." : `Running on ${info.model}.`,
    fork: server,
    async start(situation, person) { const r = await json<{ id: string; account: Account; opening: Opening | null }>("/api/chats", { situation, person }); id = r.id; return r; },
    async opened(issue, text) { await json(`/api/chats/${id}/opened`, { issue, text }); },
    async draft(desk) { return (await json<{ text: string }>(`/api/chats/${id}/draft`, { desk_lang: desk })).text; },
    async member(text, desk) {
      const r = await json<{ language: string; owner: Owner; account: Account; member_seen: Seen | null; reply: { text: string; trace: Trace; seen: Seen | null } | null }>(`/api/chats/${id}/messages`, { text, desk_lang: desk });
      const seen = (s: Seen | null) => (s ? { [desk]: s } : undefined);
      return { ...r, memberSeen: seen(r.member_seen), reply: r.reply && { ...r.reply, seen: seen(r.reply.seen) } };
    },
    async owner(owner) { await json(`/api/chats/${id}/owner`, { owner }); },
    async person(text, desk) { const r = await json<{ text: string; problems: string[]; reads_back: string | null }>(`/api/chats/${id}/desk`, { text, desk_lang: desk }); return { ...r, readsBack: r.reads_back }; },
    async translate(text, to) { return (await json<{ lines: Seen[] }>("/api/translate", { texts: [text], to })).lines[0]; },
  };
}

// ---- 2. A live model, when the site hosting this page provides one ----
type Sample = { json(prompt: string, opts?: object): Promise<Record<string, unknown>> };
const WHY: Record<string, string> = {
  not_granted: "The chat needs your OK to use the AI model. Send the message again and allow it.",
  rate_limited: "You've hit your AI usage limit for now. Try again a bit later.",
};

export async function live(sample: Sample, onStep: OnStep): Promise<Backend> {
  const kit = await json<Kit>("./kit.json"), L = new Languages(kit);
  const model: Model = async (_task, system, payload, schema) => {
    const prompt = `${system}\n\nReply with one JSON object that fits this schema and nothing else:\n${JSON.stringify(schema)}\n\nInput:\n${JSON.stringify(payload)}`;
    for (let i = 0; ; i++) {
      try {
        const out = await sample.json(prompt, { cache: false });
        if (out && typeof out === "object" && !Array.isArray(out)) return out;
        throw { code: "bad_json" };
      } catch (e) {
        const code = (e as { code?: string }).code ?? "";
        if (i || WHY[code]) throw new Error(WHY[code] ?? "The AI didn't answer that one. Send it again.");
      }
    }
  };
  let agent: Agent, owner: Owner = "ai";
  const same = (text: string): Seen => ({ text, problems: [] });
  return {
    kind: "live", situations: kit.situations, market: kit as unknown as Market, deskLanguages: Object.keys(kit.languages),
    note: "Live AI, using your own account's limits. The company and the member are made up.",
    fork: () => live(sample, () => {}),
    judge: async (steps, truth) => (await model("judge", kit.prompts.judge, { transcript: steps.map((s) => ({ role: s.from === "ai" ? "support" : "member", text: s.text })), truth, facts: [], account: {} }, kit.schemas.judge)) as Said,
    async start(situation, person) { owner = "ai"; agent = new Agent(kit, model, personalise(kit, kit.situations.find((s: Situation) => s.key === situation).rows, person), onStep); agent.lang = kit.people.find((p: { key: string }) => p.key === person)?.lang ?? "en"; return { account: agent.tools.view() as Account, opening: agent.opening() as Opening | null }; },
    async opened(issue, text) { agent.setOpened(issue, text); },
    draft: (desk) => agent.draft(desk),
    async member(text) {
      const mine = agent;
      if (owner !== "ai") {
        mine.lang = L.resolve(text, mine.lang, mine.lang); mine.note("member", text);
        return { language: mine.lang, owner, account: mine.tools.view() as Account, reply: null };
      }
      const r = await mine.reply(text);
      if (r.handoff && mine === agent) owner = "waiting";
      const english = (s: string) => (r.language !== "en" && s ? { en: same(s) } : undefined);
      return { language: r.language, owner: r.handoff ? "waiting" : "ai", account: mine.tools.view() as Account, memberSeen: english(r.understood.english), reply: { text: r.text, trace: r.trace as Trace, seen: english(r.english) } };
    },
    async owner(o) { owner = o; },
    async person(text, desk, member): Promise<Sent> {
      const mine = agent;
      if (desk === member) { mine.note("agent", text); return { text, problems: [], readsBack: null }; }
      const t = await translate(kit, model, text, member, "support");
      const back = await translate(kit, model, t.text, desk, "support").catch(() => null);
      mine.note("agent", t.text);
      return { ...t, readsBack: back?.text ?? null };
    },
    translate: (text, to, speaker) => translate(kit, model, text, to, speaker),
  };
}

// ---- 3. No model at all: hand-written rules, running in the page, free for anyone ----
const NO_AI = "Not translated. This demo has no AI model, so this is the original.";

export async function rules(): Promise<Backend> {
  const kit = await json<Kit>("./kit.json"), L = new Languages(kit), langs = Object.keys(kit.months);
  let lang = "en", owner: Owner = "ai", agents: Record<string, Agent> = {};
  // Every fixed phrase in the demo, so a known line can be shown in the other languages.
  const known = new Map<string, Record<string, string>>();
  const learn = (x: Record<string, string>) => { for (const l of langs) if (x[l]) known.set(x[l], x); };
  Object.values(kit.lines as Record<string, Record<string, string>>).forEach(learn);
  for (const block of [kit.labels, kit.moments]) for (const key of Object.keys(block.en)) learn(Object.fromEntries(langs.map((l) => [l, block[l][key]])));
  const seen = (text: string): Record<string, Seen> => Object.fromEntries(langs.map((l) => { const x = known.get(text)?.[l]; return [l, { text: x ?? text, problems: x ? [] : [NO_AI] }]; }));
  const each = <T,>(f: (a: Agent, l: string) => T) => Promise.all(langs.map(async (l) => [l, await f(agents[l], l)] as const)).then(Object.fromEntries);
  const main = () => agents[lang] ?? agents.en;
  return {
    kind: "rules", situations: kit.situations, deskLanguages: langs, fork: rules,
    market: { ...(kit as unknown as Market), people: langs.map((l) => kit.people.find((p: { lang: string }) => p.lang === l)), tests: kit.tests.filter((t: { person: string }) => ["maya", "asha"].includes(t.person)) },
    note: "Free demo. Type in English, Hindi or Kannada. It runs on hand-written rules, not a live AI model, so keep it about the account.",
    async start(situation, person) {
      owner = "ai"; lang = kit.people.find((p: { key: string }) => p.key === person)?.lang ?? "en";
      const rows = kit.situations.find((s: Situation) => s.key === situation);
      learn(rows.openers);
      // The same chat runs once per language, so the support side can read it in any of them.
      agents = Object.fromEntries(langs.map((l) => { const a = new Agent(kit, rulesModel(kit, () => lang), personalise(kit, rows.rows, person)); a.lang = a.force = l; return [l, a]; }));
      return { account: main().tools.view() as Account, opening: main().opening() as Opening | null };
    },
    async opened(issue, text) { await each((a, l) => a.setOpened(issue, known.get(text)?.[l] ?? text)); },
    async draft(desk) { return main().draft(desk); },
    async member(text): Promise<Reply> {
      const typed = L.byScript(text);
      if (typed) lang = langs.includes(typed) ? typed : "en";
      const base = { language: lang, account: main().tools.view() as Account, memberSeen: seen(text) };
      if (owner !== "ai") { await each((a) => a.note("member", text)); return { ...base, owner, reply: null }; }
      await new Promise((r) => setTimeout(r, 500)); // instant answers feel broken in a chat
      const all = await each((a) => a.reply(text)), r = all[lang];
      if (r.handoff) owner = "waiting";
      const article = r.trace.decision.reason.startsWith("The help article");
      return { ...base, account: main().tools.view() as Account, owner, reply: { text: r.text, trace: r.trace as Trace, seen: article ? seen(r.text) : Object.fromEntries(langs.map((l) => [l, { text: all[l].text, problems: [] }])) } };
    },
    async owner(o) { owner = o; },
    personChoices: (desk) => ["desk_hello", "desk_wait", "desk_follow"].map((key) => ({ key, text: kit.lines[key][desk] })),
    async person(text, desk, member) {
      const x = known.get(text), out = desk === member ? text : x?.[member] ?? text;
      await each((a) => a.note("agent", out));
      return { text: out, problems: desk === member || x ? [] : [NO_AI], readsBack: null, seen: seen(text) };
    },
    async translate(text) { return { text, problems: [NO_AI] }; },
  };
}

/** Pick the best one available here. */
export async function connect(onStep: OnStep): Promise<Backend> {
  if (import.meta.env.MODE !== "demo") return server();
  // A host page can set window.hostModel to a function that returns { json(prompt) }.
  const host = (window as unknown as { hostModel?: () => Promise<Sample | null> }).hostModel;
  const sample = await host?.().catch(() => null);
  return sample ? live(sample, onStep) : rules();
}
