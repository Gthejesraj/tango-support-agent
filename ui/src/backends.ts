import { Agent, Languages, personalise, translate, type Kit, type Model } from "./engine";
import type { Account, Backend, Choice, Market, OnStep, Opening, Owner, Reply, Said, Seen, Sent, Situation, Trace } from "./types";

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

// ---- 3. Recorded answers, for a plain web page with no model ----
type Stored = { text: string; ended: boolean; account: number; trace: Trace & { tools: unknown } };
type Data = {
  info: { situations: Situation[] } & Market; lines: Record<string, Record<string, string>>; pool: unknown[];
  chats: Record<string, { start: number; opening: Opening | null; nodes: Record<string, [number, string[]]> }>;
};
export async function recorded(): Promise<Backend> {
  const d = await json<Data>("./demo-data.json"), langs = ["en", "hi", "kn"];
  let situation = "", lang = "en", path: string[] = [], owner: Owner = "ai", account: Account;
  const each = (f: (l: string) => string) => Object.fromEntries(langs.map((l) => [l, { text: f(l), problems: [] }]));
  const at = (l: string) => d.chats[`${situation}.${l}`].nodes[path.join("/")];
  const stored = (l: string) => d.pool[at(l)[0]] as Stored;
  const choice = (key: string): Choice => ({ key, text: d.lines[key][lang] });
  return {
    kind: "recorded", situations: d.info.situations,
    market: { ...d.info, people: langs.map((l) => d.info.people.find((p) => p.lang === l)!) },
    fork: recorded, deskLanguages: langs,
    note: "Recorded demo in English, Hindi and Kannada. Tap a reply to see what the agent answered.",
    async start(s, who) { situation = s; lang = d.info.people.find((p) => p.key === who)?.lang ?? "en"; path = []; owner = "ai"; const c = d.chats[`${s}.${lang}`]; account = d.pool[c.start] as Account; return { account, opening: c.opening }; },
    async opened() {},
    async draft() { return ""; },
    async member(text, _desk, key): Promise<Reply> {
      const opener = key?.startsWith("open:");
      if (key?.includes(":")) { lang = key.split(":")[1]; if (!opener) key = key.split(":")[0]; }
      const words = opener ? d.info.situations.find((s) => s.key === situation)!.openers : d.lines[key!];
      if (owner !== "ai") return { language: lang, owner, account, memberSeen: each((l) => words[l]), reply: null, choices: [choice("thanks")] };
      if (!opener) path.push(key!);
      const [, next] = at(lang), a = stored(lang);
      account = d.pool[a.account] as Account;
      if (account.handoffs.length) owner = "waiting";
      const trace = { ...a.trace, tools: (a.trace.tools as unknown as number[]).map((i) => d.pool[i]) } as Trace;
      return { language: lang, owner, account, memberSeen: each((l) => words[l] ?? text), reply: { text: a.text, trace, seen: each((l) => stored(l).text) }, choices: next.map(choice) };
    },
    async owner(o) { owner = o; },
    personChoices: (desk) => ["desk_hello", "desk_wait", "desk_follow"].map((key) => ({ key, text: d.lines[key][desk] })),
    async person(_text, desk, member, key) { return { text: d.lines[key!][member], problems: [], readsBack: member === desk ? null : d.lines[key!][desk], seen: each((l) => d.lines[key!][l]) }; },
    async translate(text) { return { text, problems: ["Not translated in the recorded demo."] }; },
  };
}

/** Pick the best one available here. */
export async function connect(onStep: OnStep): Promise<Backend> {
  if (import.meta.env.MODE !== "demo") return server();
  // A host page can set window.hostModel to a function that returns { json(prompt) }.
  const host = (window as unknown as { hostModel?: () => Promise<Sample | null> }).hostModel;
  const sample = await host?.().catch(() => null);
  return sample ? live(sample, onStep) : recorded();
}
