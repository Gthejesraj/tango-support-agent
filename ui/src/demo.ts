/** The browser demo: the same screens, answered from recorded runs of the real agent. */
import type { Account, Info, Lang, ToolCall, Trace } from "./types";

type Stored = { text: string; ended: boolean; account: number; trace: Omit<Trace, "tools"> & { tools: number[] } };
type Data = {
  info: Info; lines: Record<string, Record<Lang, string>>; pool: unknown[];
  chats: Record<string, { start: number; nodes: Record<string, [number, string[]]> }>;
};
export type Choice = { key: string; text: string };
export type Answer = { text: string; ended: boolean; trace: Trace; account: Account; choices: Choice[] };

export const DEMO = import.meta.env.MODE === "demo";
let loading: Promise<Data> | undefined;
const load = (): Promise<Data> => (loading ??= fetch("./demo-data.json").then((r) => {
  if (!r.ok) throw new Error("The recorded chats didn't load. Refresh the page.");
  return r.json();
}));

export const demoInfo = async () => (await load()).info;

export async function demoStart(situation: string, lang: Lang): Promise<Account> {
  const d = await load();
  return d.pool[d.chats[`${situation}.${lang}`].start] as Account;
}

export async function demoReply(situation: string, lang: Lang, path: string[]): Promise<Answer> {
  const d = await load();
  const [id, next] = d.chats[`${situation}.${lang}`].nodes[path.join("/")];
  const a = d.pool[id] as Stored;
  return {
    text: a.text, ended: a.ended, account: d.pool[a.account] as Account,
    trace: { ...a.trace, tools: a.trace.tools.map((i) => d.pool[i] as ToolCall) },
    choices: next.map((key: string) => ({ key, text: d.lines[key][lang] })),
  };
}
