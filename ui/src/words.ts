export function describe(action: string): string {
  const [kind, what] = action.split(":");
  const words: Record<string, string> = {
    refund: "Refunded one charge", plan: `Plan set to ${what}`, cancel: "Membership cancelled", sign_out: "Signed out one device",
    sign_out_all: "Signed out every device", handoff: `Passed to ${what}`,
  };
  return words[kind] ?? action;
}
export const MOVES: Record<string, string> = {
  answer: "Explain it", clarify: "Ask one question", confirm: "Offer a fix and wait for a yes", act: "Make the change", verify: "Check who this is", escalate: "Bring in a person",
};
export const STEPS = { read: "The AI is reading the message", check: "The AI is checking the account", write: "The AI is writing", send: "Sending" };
export const day = (d: string) => new Date(`${d}T00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" });

/** A date the way that language writes it: "13 de enero", "1月13日". */
export const whenIn = (lang: string, d: string) => lang === "kn" ? `${new Intl.DateTimeFormat("kn", { month: "long" }).format(new Date(`${d}T00:00`))} ${+d.slice(8)}` : new Intl.DateTimeFormat(lang, { month: lang === "en" ? "short" : "long", day: "numeric" }).format(new Date(`${d}T00:00`));

const name = (code: string, inLang: string) => { try { return new Intl.DisplayNames([inLang], { type: "language" }).of(code) ?? code; } catch { return code; } };
export const language = (code: string) => name(code, "en");
/** "हिन्दी (Hindi)", so a person can spot their own language in the list. */
export const ownName = (code: string) => { const own = name(code, code), en = language(code); return own === en ? en : `${en}, ${own}`; };
