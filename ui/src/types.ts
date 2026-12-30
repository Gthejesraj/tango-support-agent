export type Lang = "en" | "hi" | "kn";
export type ToolCall = { tool: string; args: Record<string, string>; ok: boolean; result: unknown };
export type Charge = { id: string; amount: string; date: string; kind: string; status: string };
export type Device = { id: string; name: string; city: string };
export type Account = {
  plan: string; next_plan: string | null; status: string; renews_on: string | null; access_until: string | null;
  charges: Charge[]; devices: Device[]; ledger: string[];
  handoffs: { queue: string; priority: string; packet: { summary: string; tried: string; open_question: string } }[];
};
export type Trace = {
  issue?: string; decision?: { move: string; reason: string }; rules?: string[]; tools?: ToolCall[];
  sources?: { id: string; title: string; updated: string }[]; checks?: string[];
};
export type Situation = { key: string; issue: string; title: string; truth: string; openers: Record<Lang, string> };
export type Info = { model: string; offline: boolean; versions: string[]; languages: Record<Lang, string>; situations: Situation[] };
export type Entry = { from: "member"; text: string } | { from: "agent"; text: string; trace: Trace; changed: string[]; ended: boolean };
