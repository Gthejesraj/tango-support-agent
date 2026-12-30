export function describe(action: string): string {
  const [kind, what] = action.split(":");
  const words: Record<string, string> = {
    refund: `refunded ${what}`, plan: `plan set to ${what}`, cancel: "membership cancelled", sign_out: `signed out ${what}`,
    sign_out_all: "all devices signed out", handoff: `handed to ${what}`,
  };
  return words[kind] ?? action;
}

export const MOVES: Record<string, string> = {
  answer: "Explain", clarify: "Ask one question", confirm: "Offer a change and wait for a yes", act: "Make the change",
  verify: "Check who this is", escalate: "Hand to a person",
};
