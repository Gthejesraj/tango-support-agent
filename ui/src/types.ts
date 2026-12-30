export type ToolCall = { tool: string; args: Record<string, string>; ok: boolean; result: unknown };
export type Trace = {
  decision?: { move: string; reason: string }; rules?: string[]; tools?: ToolCall[]; checks?: string[];
  sources?: { id: string; title: string; updated: string }[];
  ask_sorted?: boolean; sorted?: "yes" | "no" | null;
};
export type Account = {
  plan: string; next_plan: string | null; status: string; renews_on: string | null; access_until: string | null; note: string | null;
  charges: { id: string; amount: string; date: string; status: string }[]; devices: { id: string; name: string; city: string }[]; ledger: string[];
  handoffs: { queue: string; priority: string; packet: { summary: string; tried: string; open_question: string; facts?: string } }[];
};
export type Situation = { key: string; issue: string; title: string; truth: string; openers: Record<string, string> };
export type Person = { key: string; name: string; local_name: string; city: string; country: string; lang: string };
export type TestChat = { id: string; title: string; person: string; situation: string; lines: string[]; need: string[][]; ask_first?: number; never?: string[]; secret?: string };
export type Said = { claimed_done?: string[]; wrong_statement?: boolean; wrong_statement_quote?: string };
export type Labels = Record<"hello" | "write" | "send" | "ai" | "person" | "waiting" | "yes" | "no", string>;
export type Opening = { issue: string; key: "see_two" | "see_after_cancel" | "see_live" | "see_error"; amount?: string; date?: string; device?: string; error?: string };
export type Moments = Record<Opening["key"] | "that" | "other" | "check" | "sorted" | "stuck" | "translated", string>;
export type Market = { people: Person[]; tests?: TestChat[]; labels: Record<string, Labels>; moments: Record<string, Moments> };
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
  /** A second, separate chat, so tests never touch the one on screen. */
  fork(): Promise<Backend>;
  /** What did the AI say was done? Only where a model is connected. */
  judge?(steps: { from: string; text: string }[], truth: string): Promise<Said>;
  start(situation: string, person: string): Promise<{ account: Account; opening: Opening | null }>;
  /** The chat began with our guess, in these words. */
  opened(issue: string, text: string): Promise<void>;
  /** A first message for the person taking over, to edit. Empty when there isn't a safe one. */
  draft(desk: string): Promise<string>;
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
