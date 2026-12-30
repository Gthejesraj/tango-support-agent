export type ToolCall = { tool: string; args: Record<string, string>; ok: boolean; result: unknown };
export type Trace = {
  decision?: { move: string; reason: string }; rules?: string[]; tools?: ToolCall[]; checks?: string[];
  sources?: { id: string; title: string; updated: string }[];
};
export type Account = {
  plan: string; next_plan: string | null; status: string; renews_on: string | null; access_until: string | null; note: string | null;
  charges: { id: string; amount: string; date: string; status: string }[]; devices: { id: string; name: string; city: string }[]; ledger: string[];
  handoffs: { queue: string; priority: string; packet: { summary: string; tried: string; open_question: string } }[];
};
export type Situation = { key: string; issue: string; title: string; truth: string; openers: Record<string, string> };
export type Country = { code: string; name: string; local: string };
export type Labels = Record<"hello" | "write" | "send" | "ai" | "person" | "waiting" | "yes" | "no", string>;
export type Market = { countries: Country[]; labels: Record<string, Labels> };
export type Owner = "ai" | "waiting" | "person";
export type Seen = { text: string; problems: string[] };
export type Choice = { key: string; text: string };

export type Reply = {
  language: string; owner: Owner; account: Account;
  memberSeen?: Record<string, Seen>;
  reply: { text: string; trace: Trace; seen?: Record<string, Seen> } | null;
  choices?: Choice[];
};
export type Sent = { text: string; problems: string[]; readsBack: string | null; seen?: Record<string, Seen> };

/** Three ways to run the same page: a server, a live model in the browser, or recorded answers. */
export interface Backend {
  kind: "server" | "live" | "recorded";
  note: string;
  situations: Situation[];
  market: Market;
  /** Languages the support person can read in. */
  deskLanguages: string[];
  start(situation: string): Promise<Account>;
  member(text: string, desk: string, choice?: string): Promise<Reply>;
  owner(owner: "ai" | "person"): Promise<void>;
  person(text: string, desk: string, member: string, choice?: string): Promise<Sent>;
  translate(text: string, to: string, speaker: "member" | "support"): Promise<Seen>;
  personChoices?(desk: string): Choice[];
}
export type OnStep = (step: "read" | "check" | "write") => void;

/** One message. `text` is what the member reads. `seen` is the same message in other languages. */
export type Line = {
  id: number; from: "member" | "ai" | "person"; text: string; lang: string; seen: Record<string, Seen>;
  wrote?: { text: string; lang: string }; readsBack?: string | null; problems?: string[]; trace?: Trace; changed?: string[];
};
