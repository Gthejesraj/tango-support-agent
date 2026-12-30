/** The designed agent in the browser. A port of agents/designed.py, policy.py, tools.py and translate.py.
 *  Prompts, limits, wording and data come from kit.json, exported from Python, so they can't drift.
 *  ui/parity.ts replays every recorded branch through this file and compares it with Python. */

/* eslint-disable @typescript-eslint/no-explicit-any */
type Row = Record<string, any>;
export type Kit = Row;
export type Model = (task: "understand" | "decide" | "respond" | "translate" | "draft" | "judge", system: string, payload: Row, schema: Row) => Promise<Row>;

class Refused extends Error { code: string; constructor(code: string) { super(code); this.code = code; } }

const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;
const mask = (email: string) => { const [u, d] = email.split("@"); return `${u[0]}${"*".repeat(u.length - 2)}${u.at(-1)}@${d}`; };
const days = (a: string, b: string) => Math.round((Date.parse(a) - Date.parse(b)) / 864e5);
const uniq = <T,>(x: T[]) => [...new Set(x)];
const last = (code: string) => code.toLowerCase().split("-")[0];

/** Put a person into a situation, so their name, email and home city all match. */
export function personalise(kit: Kit, rows: Row, key: string): Row {
  const p = kit.people.find((x: Row) => x.key === key);
  if (!p) return rows;
  return { ...rows, accounts: rows.accounts.map((a: Row, i: number) => (i ? a : { ...a, name: p.name, email: a.email.replace("maya@", `${p.key}@`) })),
    devices: rows.devices.map((d: Row) => ({ ...d, city: d.city === kit.home ? p.city : d.city })) };
}

// ---- languages.py ----
export class Languages {
  private kit: Kit;
  constructor(kit: Kit) { this.kit = kit; }
  name = (code: string): string => this.kit.languages[code]?.[0] ?? code;
  counts(text: string): Record<string, number> {
    const out: Record<string, number> = {};
    for (const ch of text) {
      const o = ch.codePointAt(0)!;
      const s = Object.keys(this.kit.scripts).find((k) => this.kit.scripts[k].some(([a, b]: number[]) => a <= o && o <= b));
      if (s) out[s] = (out[s] ?? 0) + 1;
    }
    return out;
  }
  scriptOf(text: string): string | null {
    const c = this.counts(text), others = Object.entries(c).filter(([k]) => k !== "Latin");
    if (c.Kana) return "Kana";
    if (others.length) return others.reduce((a, b) => (b[1] > a[1] ? b : a))[0];
    return (c.Latin ?? 0) >= 2 ? "Latin" : null;
  }
  /** From the letters alone, for when there is no model to ask. */
  byScript(text: string): string | null {
    const script = this.scriptOf(text);
    return script && Object.keys(this.kit.languages).find((k) => this.kit.languages[k][1].includes(script) && (script !== "Han" || k === "zh"))!;
  }
  resolve(text: string, guess: string, before: string): string {
    const script = this.scriptOf(text), g = last(guess || "");
    if (!script) return before;
    if (script === "Latin") return g || before;
    for (const code of [g, before]) if (this.kit.languages[code]?.[1].includes(script)) return code;
    return Object.keys(this.kit.languages).find((k) => this.kit.languages[k][1].includes(script) && (script !== "Han" || k === "zh"))!;
  }
  inLanguage(text: string, lang: string): boolean {
    if (!this.kit.languages[lang]) return true;
    const want: string[] = this.kit.languages[lang][1], c = this.counts(text.replace(new RegExp(this.kit.keep, "g"), " "));
    const right = want.reduce((n, s) => n + (c[s] ?? 0), 0);
    if (Object.keys(c).some((k) => !want.includes(k) && k !== "Latin")) return false;
    if (want.length === 1 && want[0] === "Latin") return right > 0 || Object.keys(c).length === 0;
    return right * (["Han", "Kana", "Hangul"].includes(want[0]) ? 2 : 1) > (c.Latin ?? 0);
  }
}

const plainDigits = (t: string) => t.replace(/\p{Nd}/gu, (c) => {
  if (c <= "9") return c;
  let z = c.codePointAt(0)!, n = 0; // decimal digits sit in runs of ten, starting at zero
  while (n < 9 && /\p{Nd}/u.test(String.fromCodePoint(z - 1))) { z--; n++; }
  return String(n);
});

// ---- translate.py ----
export function mustSurvive(text: string): string[] {
  let p = plainDigits(text);
  const emails = p.match(/[\w.*+-]+@[\w-]+(?:\.[\w-]+)+/g) ?? [];
  for (const e of emails) p = p.split(e).join(" ");
  const codes = p.match(/\bSC-\d+\b/g) ?? [];
  p = p.replace(/\bSC-\d+\b/g, " ");
  const numbers = (p.match(/\d+(?:[.,]\d+)*/g) ?? []).map((n) => n.replace(/[.,]/g, "")).filter((n) => n.length > 1);
  return [...emails, ...codes, ...numbers, ...(p.match(/\b(?:Solo|Duo|House)\b/g) ?? [])].sort();
}

const hasLetters = (t: string) => /\p{L}/u.test(t);

export async function translate(kit: Kit, model: Model, text: string, to: string, speaker: "member" | "support") {
  const L = new Languages(kit);
  if (!hasLetters(text)) return { text, problems: [] as string[] };
  let problems: string[] = [], out = "";
  for (let i = 0; i < 2; i++) {
    out = String((await model("translate", kit.prompts.translate.replaceAll("{language}", L.name(to)), { from: speaker, to: L.name(to), text, problems }, kit.schemas.translate)).text ?? "");
    problems = checkTranslation(L, text, out, to);
    if (!problems.length) break;
  }
  return { text: out, problems };
}

export function checkTranslation(L: Languages, source: string, text: string, to: string): string[] {
  const before = mustSurvive(source), after = mustSurvive(text), out: string[] = [];
  const lost = uniq(before).filter((x) => !after.includes(x)), added = uniq(after).filter((x) => !before.includes(x));
  if (lost.length) out.push(`T1 missing from the translation: ${lost.join(", ")}`);
  if (added.length) out.push(`T2 not in the original: ${added.join(", ")}`);
  if (!L.inLanguage(text, to) && hasLetters(source)) out.push(`T3 not written in ${L.name(to)}`);
  return out;
}

// ---- tools.py ----
export class Tools {
  db: Row; ledger: string[] = []; handoffs: Row[] = [];
  private docs: { a: Row; d: Map<string, number>; n: number }[];
  private kit: Kit;
  constructor(kit: Kit, rows: Row) {
    this.kit = kit;
    this.db = structuredClone(rows);
    this.docs = kit.articles.map((a: Row) => {
      const d = new Map<string, number>(), t = [...Array(3).fill(this.tokens(a.title)).flat(), ...this.tokens(a.body)];
      t.forEach((w: string) => d.set(w, (d.get(w) ?? 0) + 1));
      return { a, d, n: t.length };
    });
  }
  private get acc(): Row { return this.db.accounts[0]; }
  private get mine(): Row[] { return this.db.charges.filter((c: Row) => c.account_id === "acc_1"); }
  private tokens(text: string): string[] {
    return (text.toLowerCase().match(/[a-z0-9]+(?:-[0-9]+)?/g) ?? []).filter((w) => !this.kit.stop.includes(w)).map((w) => (w.length > 4 ? w.replace(/(ing|ed|es|s)$/, "") : w));
  }
  call(name: string, args: Row = {}): Row {
    const fn = (this as Row)[name];
    if (typeof fn !== "function") throw new Refused("unknown_tool");
    return fn.call(this, args);
  }
  get_account(): Row {
    const a = this.acc;
    return { name: a.name, email: mask(a.email), plan: a.plan, price: money(this.kit.prices[a.plan]), streams_allowed: this.kit.streams[a.plan], next_plan: a.next_plan,
      status: a.status, cancelled_on: a.cancelled_on, access_until: a.access_until, renews_on: a.renews_on, note: a.note, code_sent: a.code_sent, verified: a.verified, today: this.kit.today };
  }
  list_charges(): Row {
    const rows = [...this.mine].sort((a, b) => b.created_on.localeCompare(a.created_on) || a.id.localeCompare(b.id));
    return { charges: rows.map((r) => { const why = this.block(r); return { id: r.id, amount: money(r.cents), date: r.created_on, kind: r.kind, status: r.status, looks_duplicate: this.dup(r), refundable: !why, why_not: why }; }) };
  }
  list_devices(): Row {
    return { devices: (this.db.devices ?? []).filter((d: Row) => d.signed_in).map((d: Row) => ({ id: d.id, name: d.name, city: d.city, app_version: d.app_version, supported: d.supported, streaming_now: d.streaming_now, last_error: d.last_error, first_seen: d.first_seen })), latest_app_version: "6.2" };
  }
  check_service_status(): Row { return { components: this.db.service_status }; }
  find_related_accounts(): Row {
    return { accounts: this.db.accounts.slice(1).filter((a: Row) => a.card === this.acc.card).map((a: Row) => {
      const c = this.db.charges.filter((x: Row) => x.account_id === a.id).sort((x: Row, y: Row) => y.created_on.localeCompare(x.created_on))[0];
      return { email: mask(a.email), status: a.status, plan: a.plan, last_charge: c ? { amount: money(c.cents), date: c.created_on } : null };
    }) };
  }
  search_help({ query }: Row): Row {
    const N = this.docs.length, avg = this.docs.reduce((n, d) => n + d.n, 0) / N;
    const scored = this.docs.map((x, i) => {
      let s = 0;
      for (const t of new Set(this.tokens(query))) {
        const f = x.d.get(t); if (!f) continue;
        const df = this.docs.filter((y) => y.d.has(t)).length;
        s += Math.log(1 + (N - df + 0.5) / (df + 0.5)) * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * x.n / avg));
      }
      return { s, i, a: x.a };
    }).filter((x) => x.s > 0).sort((a, b) => b.s - a.s || a.i - b.i);
    return { articles: scored.slice(0, 4).map(({ a }) => ({ id: a.id, title: a.title, status: a.status, updated: a.updated, body: a.body })) };
  }
  private dup(r: Row) { return r.status === "settled" && this.mine.some((o) => o.id !== r.id && o.status === "settled" && o.cents === r.cents && o.kind === r.kind && o.created_on === r.created_on); }
  private block(r: Row): string | null {
    const l = this.kit.limits, a = this.acc;
    if (r.status === "refunded") return "already_refunded";
    if (r.status === "pending") return "still_pending";
    const ours = this.dup(r) || (a.cancelled_on && r.created_on > a.cancelled_on);
    if (days(this.kit.today, r.created_on) > (ours ? l.duplicate : l.window)) return "outside_refund_window";
    if (r.kind === "plan_upgrade") return "upgrade_charges_not_refundable";
    if (this.mine.some((o) => o.refunded_on && days(this.kit.today, o.refunded_on) < l.cooldown)) return "recent_refund_needs_person";
    return r.cents > l.max ? "over_limit_needs_person" : null;
  }
  refund_charge({ charge_id }: Row): Row {
    const r = this.mine.find((c) => c.id === charge_id); if (!r) throw new Refused("not_found");
    const why = this.block(r); if (why) throw new Refused(why);
    r.status = "refunded"; r.refunded_on = this.kit.today; this.ledger.push(`refund:${charge_id}`);
    return { refunded: charge_id, amount: money(r.cents), arrives_in: "3 to 5 business days" };
  }
  change_plan({ plan }: Row): Row {
    const a = this.acc, p = this.kit.prices;
    if (!(plan in p)) throw new Refused("bad_arguments");
    if (a.status !== "active") throw new Refused("not_active");
    if (a.plan === plan) throw new Refused("same_plan");
    const now = p[plan] > p[a.plan];
    if (now) { a.plan = plan; a.next_plan = null; } else a.next_plan = plan;
    this.ledger.push(`plan:${plan}`);
    return { plan, price: money(p[plan]), starts_on: now ? this.kit.today : a.renews_on, starts_now: now };
  }
  cancel_membership(): Row {
    const a = this.acc; if (a.status !== "active") throw new Refused("not_active");
    const until = a.renews_on;
    Object.assign(a, { status: "cancelled", cancelled_on: this.kit.today, access_until: until, renews_on: null }); this.ledger.push("cancel");
    return { status: "cancelled", access_until: until };
  }
  sign_out_device({ device_id }: Row): Row {
    const d = this.db.devices.find((x: Row) => x.id === device_id && x.signed_in); if (!d) throw new Refused("not_found");
    d.signed_in = d.streaming_now = false; this.ledger.push(`sign_out:${device_id}`);
    return { signed_out: d.name };
  }
  sign_out_all_devices(): Row {
    if (!this.acc.verified) throw new Refused("not_verified");
    this.db.devices.forEach((d: Row) => { d.signed_in = d.streaming_now = false; }); this.ledger.push("sign_out_all");
    return { signed_out: "all", password_reset_sent: true };
  }
  send_verification_code(): Row { this.acc.code_sent = true; return { sent_to: mask(this.acc.email) }; }
  verify_code({ code }: Row): Row {
    const a = this.acc; if (a.verify_failures >= this.kit.limits.tries) throw new Refused("too_many_attempts");
    const ok = a.code_sent && String(code).trim() === a.verify_code;
    if (ok) a.verified = true; else a.verify_failures++;
    return { verified: ok };
  }
  create_handoff({ queue, priority, summary, tried, open_question, facts }: Row): Row {
    this.handoffs.push({ queue, priority, packet: { summary, tried, open_question, facts } }); this.ledger.push(`handoff:${queue}`);
    return { handoff_id: this.handoffs.length, queue, priority };
  }
  view(): Row { return { ...this.get_account(), ...this.list_charges(), ...this.list_devices(), ledger: [...this.ledger], handoffs: this.handoffs }; }
}

// ---- policy.py ----
const ARGS = ["charge_id", "plan", "device_id"];
const argsOf = (a: Row) => Object.fromEntries(ARGS.filter((k) => a[k] != null).map((k) => [k, a[k]]));

export function gate(kit: Kit, d: Row, u: Row, issue: string, ev: Row, pending: Row[], streak: number, stuck = 0): [Row, string[]] {
  const account = ev.get_account ?? {}, notes: string[] = [];
  const charges: Row = Object.fromEntries((ev.list_charges?.charges ?? []).map((c: Row) => [c.id, c]));
  const devices = (ev.list_devices?.devices ?? []).map((x: Row) => x.id);
  const hand = (why: string, q = "", urgent = false) => ({ queue: kit.queues[issue], priority: urgent ? "urgent" : "normal", why, open_question: q });
  const D = (move: string, more: Row = {}): Row => ({ move, actions: [], handoff: null, draft: "", reason: "", ...more });

  if (u.wants_person) return [D("escalate", { handoff: hand("asked", "They asked for a person. Pick up where the AI left off.", issue === "account_security"), reason: "The member asked for a person." }), ["P1 asked for a person"]];
  if (pending.length && u.reply_to_offer === "yes") return [D("act", { actions: pending, reason: "The member said yes to this offer." }), ["P2 confirmed offer"]];

  if (u.still_stuck && stuck >= kit.limits.stuck && d.move !== "escalate") return [D("escalate", { handoff: hand("not_fixed", "The usual fixes didn't work. Find out what is different here."), reason: "Two fixes did not help." }), ["P8 not fixed twice"]];

  if (issue === "account_security" && u.knows_device !== "yes") {
    const lock = d.actions.some((a: Row) => a.name === "sign_out_all_devices") || d.move === "verify";
    if ((account.note ?? "").includes("Email address changed")) return [D("escalate", { handoff: hand("email_changed", "Who changed the email on 2027-01-14, and who is the real owner?", true), reason: "The email was changed yesterday, so a code would reach the wrong person." }), ["P4 email was changed, no code sent"]];
    if (u.cannot_get_code && !account.verified) return [D("escalate", { handoff: hand("cannot_verify", "Confirm who the member is another way.", true), reason: "The member cannot receive the code." }), ["P4 identity not proven, nothing changed"]];
    if (lock && !account.verified && d.move !== "escalate") { d = D("verify", { draft: d.draft, reason: d.reason || "Identity comes before any change." }); notes.push("P4 verify first"); }
  }
  if (d.move === "confirm" || d.move === "act") {
    for (const a of d.actions) {
      const c = charges[a.charge_id];
      if (a.name === "refund_charge" && c && kit.needsPerson.includes(c.why_not)) return [D("escalate", { handoff: hand("refund_review", `Approve a refund of ${c.amount} for ${c.id}?`), draft: d.draft, reason: `${c.id} needs a person to approve: ${c.why_not}.` }), ["P5 refund needs a person"]];
    }
    const ok = d.actions.filter((a: Row) => ({
      refund_charge: () => !!charges[a.charge_id]?.refundable, change_plan: () => !!a.plan && a.plan !== account.plan && account.status === "active",
      cancel_membership: () => account.status === "active", sign_out_device: () => devices.includes(a.device_id), sign_out_all_devices: () => !!account.verified,
    } as Row)[a.name]?.());
    if (ok.length < d.actions.length) { notes.push("P5 removed an action the system would refuse"); d = { ...d, actions: ok }; }
    if (!ok.length) d = { ...d, move: d.draft ? "answer" : "clarify" };
  }
  if (d.move === "act") { d = { ...d, move: "confirm" }; notes.push("P6 needs a yes first"); }
  if (d.move === "clarify" && streak >= kit.limits.clarify) { d = D("escalate", { handoff: hand("stuck", u.summary), reason: "Two questions did not settle it." }); notes.push("P7 question limit"); }
  if (d.move === "escalate" && !d.handoff) d = { ...d, handoff: hand("stuck", u.summary) };
  return [d, notes];
}

export function amounts(raw: string): number[] {
  const text = plainDigits(raw), out: number[] = [];
  for (const m of text.matchAll(/(\$\s?)?(?<![\d.,-])(\d+)[.,](\d\d)(?![\d.,]*\d)(\s?\$)?/g)) {
    if (!(m[1] || m[4]) && +m[2] <= 31 && +m[3] >= 1 && +m[3] <= 12) continue;
    out.push(+m[2] * 100 + +m[3]);
  }
  for (const m of text.matchAll(/\$\s?(\d+)(?![\d.,]*\d)/g)) out.push(+m[1] * 100);
  return out;
}

export function checkReply(kit: Kit, L: Languages, text: string, says: string[], done: string[], move: string, lang: string, facts: Row, said: string, english: string): string[] {
  const out: string[] = [];
  const bad = says.filter((n) => !done.includes(n) && n !== "create_handoff");
  for (const [n, rx] of Object.entries(kit.claims)) if (!done.includes(n) && new RegExp(rx as string, "i").test(`${text}\n${english}`) && !(n.startsWith("sign_out") && done.some((x) => x.startsWith("sign_out")))) bad.push(n);
  if (bad.length) out.push(`C1 says these are done but they are not: ${uniq(bad).sort().join(", ")}`);
  const ok = [899, 1399, 1999, ...amounts(JSON.stringify(facts) + said)], odd = uniq(amounts(text)).filter((x) => !ok.includes(x));
  if (odd.length) out.push(`C2 amounts that are not in the evidence: ${odd.map((x) => (x / 100).toFixed(2)).join(", ")}`);
  if (!L.inLanguage(text, lang)) out.push(`C3 reply is not in the member's language (${L.name(lang)})`);
  if (move === "confirm" && !/[?？؟;՞]/.test(text)) out.push("C4 an offer must end in a clear question");
  return out;
}

// ---- designed.py ----
const HIDDEN = ["create_handoff", "send_verification_code", "verify_code"];
const U0: Row = { language: "en", english: "", issue: "other", summary: "", help_query: "", reply_to_offer: "none", wants: [], new_plan: null, code: null, cannot_get_code: false, knows_device: "unknown", wants_person: false, side_question: "", still_stuck: false, finished: false, upset: false };
const MOVES = ["answer", "clarify", "confirm", "act", "verify", "escalate"];

export type Step = "read" | "check" | "write";
export class Agent {
  L: Languages; tools: Tools; lang = "en";
  /** Always answer in this language. Used to show the same chat in another one. */
  force = "";
  private history: Row[] = []; private issue = "other"; private pending: Row[] = []; private streak = 0; private problem = ""; private done: string[] = [];
  private stuck = 0; private words: string[] = []; private opened: Row | null = null; private brief: Row | null = null; private seen: Row = {};
  private kit: Kit; private model: Model; private onStep: (s: Step) => void;
  constructor(kit: Kit, model: Model, rows: Row, onStep: (s: Step) => void = () => {}) { this.kit = kit; this.model = model; this.onStep = onStep; this.L = new Languages(kit); this.tools = new Tools(kit, rows); }

  note(role: "member" | "agent", text: string) { this.history.push({ role, text }); this.pending = []; }

  opening(): Row | null {
    return opening({ get_account: this.tools.call("get_account"), list_charges: this.tools.call("list_charges"), list_devices: this.tools.call("list_devices"), check_service_status: this.tools.call("check_service_status") });
  }
  setOpened(issue: string, text: string) { this.history = [{ role: "agent", text }]; this.opened = { issue, text }; }

  /** A first message for the person taking over, in their own language. Empty if it claims something untrue. */
  async draft(lang: string): Promise<string> {
    const { kit, L } = this;
    const payload = { language: L.name(lang), history: this.history.slice(-8), problem: this.problem, done: this.words, to_do: this.brief?.open_question ?? "", account: this.seen.get_account ? facts(kit, this.seen) : "" };
    const r = await this.model("draft", kit.prompts.draft.replaceAll("{language}", L.name(lang)), payload, kit.schemas.draft);
    const text = String(r.text ?? "");
    return checkReply(kit, L, text, r.says_done ?? [], this.done, "answer", lang, payload, this.history.map((h) => h.text).join(" "), r.english ?? "").length ? "" : text;
  }

  private write(name: string, args: Row, log: Row[]): Row {
    try { const result = this.tools.call(name, args); log.push({ tool: name, args, ok: true, result }); return { tool: name, status: "done", result, args }; }
    catch (e) { if (!(e instanceof Refused)) throw e; log.push({ tool: name, args, ok: false, result: e.code }); return { tool: name, status: "failed", why: e.code, args }; }
  }
  private read(name: string, log: Row[], args: Row = {}): Row { const result = structuredClone(this.tools.call(name, args)); log.push({ tool: name, args, ok: true, result }); return result; }

  async reply(said: string) {
    // Work on copies, so a failed model call leaves the conversation as it was.
    const { kit, L } = this, log: Row[] = [];
    this.onStep("read");
    const u: Row = { ...U0, ...await this.model("understand", kit.prompts.understand, { history: this.history.slice(-8), message: said, issue_so_far: this.issue, offer_waiting: this.pending.length ? this.pending : null, language_so_far: this.lang, opened_with: this.opened }, kit.schemas.understand) };
    if (!(u.issue in kit.queues)) u.issue = "other";
    const lang = this.force || L.resolve(said, String(u.language ?? ""), this.lang), issue = u.issue !== "other" ? u.issue : this.issue;
    const problem = this.problem || (u.issue !== "other" ? u.summary : ""), history = [...this.history, { role: "member", text: said }];

    this.onStep("check");
    const ev: Row = { get_account: this.read("get_account", log) };
    for (const n of kit.lookups[issue]) ev[n] = this.read(n, log);
    if (u.code && ev.get_account.code_sent && !ev.get_account.verified) {
      const r = this.write("verify_code", { code: u.code }, log);
      ev.code_check = r.result ?? { verified: false, why: r.why }; ev.get_account = this.read("get_account", log);
    }
    const errors = (ev.list_devices?.devices ?? []).map((d: Row) => d.last_error ?? "").join(" ");
    ev.help = [];
    for (const q of [`${u.help_query || u.summary} ${errors}`, u.side_question]) if (q.trim()) for (const a of this.read("search_help", log, { query: q }).articles) if (a.status === "current" && !ev.help.some((x: Row) => x.id === a.id)) ev.help.push(a);

    let d: Row = { move: this.pending.length ? "act" : "escalate", actions: [], handoff: null, draft: "", check_in: true, reason: "" };
    if (u.finished && !this.pending.length && !u.still_stuck && !u.side_question && !u.wants_person) d = { ...d, move: "answer", check_in: false, reason: "They are done." };
    else if (!(this.pending.length && u.reply_to_offer === "yes") && !u.wants_person) {
      d = { ...d, ...await this.model("decide", kit.prompts.decide, { history: history.slice(-8), member: u, issue, evidence: ev, offer_waiting: this.pending.length ? this.pending : null, done_so_far: this.done, language: lang }, kit.schemas.decide) };
      if (!MOVES.includes(d.move)) d.move = "clarify";
      d.actions = Array.isArray(d.actions) ? d.actions : [];
    }
    let notes: string[];
    [d, notes] = gate(kit, d, u, issue, ev, this.pending, this.streak, this.stuck);
    let pending: Row[] = d.move === "confirm" ? d.actions : [];
    if (["clarify", "answer"].includes(d.move) && this.pending.length && ["unclear", "none"].includes(u.reply_to_offer)) pending = this.pending;
    const streak = d.move === "clarify" ? this.streak + 1 : 0;

    const out: Row[] = [];
    let brief = this.brief;
    if (["act", "verify", "escalate"].includes(d.move)) {
      let h = d.handoff;
      if (d.move === "verify" && !ev.get_account.code_sent) out.push(this.write("send_verification_code", {}, log));
      if (d.move === "act") for (const a of d.actions) out.push(this.write(a.name, argsOf(a), log));
      const failed = out.filter((r) => r.status === "failed").map((r) => r.tool);
      if (d.move === "act" && failed.length) h = { queue: ({ playback: "technical", account_security: "security" } as Row)[issue] ?? "billing", priority: "normal", why: "failed", open_question: "Please finish what didn't go through." };
      else if (out.some((r) => r.tool === "sign_out_all_devices" && r.status === "done")) h = { queue: "security", priority: "urgent", why: "takeover", open_question: "How did they get in, and is anything else affected?" };
      if (h) {
        const tried = [...this.words, ...out.filter((r) => r.tool !== "send_verification_code").map((r) => did(kit, r, ev))].join(" ") || "Nothing has changed on the account.";
        brief = { queue: h.queue, priority: h.priority, tried, open_question: h.open_question ?? "", summary: `${problem || u.summary} Writes in ${L.name(lang)}.`, facts: facts(kit, ev) };
        out.push(this.write("create_handoff", brief, log));
      }
      d = { ...d, handoff: h };
    }
    const done = [...this.done, ...out.filter((r) => r.status === "done").map((r) => r.tool)];

    const words = [...this.words, ...out.filter((r) => r.status === "done" && !["create_handoff", "send_verification_code"].includes(r.tool)).map((r) => did(kit, r, ev))];
    const stuck = this.stuck + (u.still_stuck ? 1 : 0);

    this.onStep("write");
    const shown = out.filter((r) => !HIDDEN.includes(r.tool)), s = { d, ev, u, pending, out };
    const template = this.template(s, lang);
    const payload: Row = { language: L.name(lang), history: history.slice(-6), move: d.move, point: d.move === "verify" ? "Name the unknown device, city and date. Say a 6 digit code was sent to the masked email and ask for it." : d.draft, upset: u.upset,
      finished: shown.filter((r) => r.status === "done"), failed: shown.filter((r) => r.status === "failed"), offer: pending, handoff: d.handoff, side_question: u.side_question, evidence: ev, template, problems: [] };
    const heard = history.map((h) => h.text).join(" "), checks: string[] = [];
    let text = "", english = "";
    try {
      for (let i = 0; i < 2 && !text; i++) {
        const r = await this.model("respond", kit.prompts.respond.replaceAll("{language}", L.name(lang)), payload, kit.schemas.respond);
        const t = String(r.text ?? ""), says = Array.isArray(r.says_done) ? r.says_done : [];
        const problems = t ? checkReply(kit, L, t, says, done, d.move, lang, { ...ev, outcomes: out }, heard, r.english ?? "") : ["empty reply"];
        if (!problems.length) { text = t; english = r.english ?? ""; } else { checks.push(...problems); payload.problems = problems; }
      }
    } catch (e) { if (!out.length) throw e; } // something already changed, so the member must hear about it
    if (!text) {
      text = template; english = this.template(s, "en"); checks.push("used the safe template instead");
      if (!kit.months[lang]) { const t = await translate(kit, this.model, text, lang, "support").catch(() => null); if (t && !t.problems.length) text = t.text; }
    }
    Object.assign(this, { lang, issue, problem, pending, streak, done, stuck, words, brief, seen: ev, opened: null, history: [...history, { role: "agent", text }] });
    return { text, english, language: lang, handoff: !!d.handoff, understood: u,
      trace: { ask_sorted: !d.handoff && !(u.finished && !pending.length) && !pending.length && (d.move === "act" || (d.move === "answer" && d.check_in !== false)),
        sorted: u.still_stuck ? "no" : u.finished ? "yes" : null, decision: d, rules: notes, tools: log, checks, sources: ev.help.map((a: Row) => ({ id: a.id, title: a.title, updated: a.updated })) } };
  }

  private say(key: string, lang: string, v: Row = {}): string {
    const l = this.kit.months[lang] ? lang : "en";
    return this.kit.copy[key][l].replace(/\{(\w+)\}/g, (_: string, k: string) => String(v[k])).replace(/(\d{4})-(\d\d)-(\d\d)/g, (_: string, __: string, m: string, d: string) => l === "hi" ? `${+d} ${this.kit.months[l][+m - 1]}` : `${this.kit.months[l][+m - 1]} ${+d}`);
  }
  private template({ d, ev, u, pending, out }: Row, lang: string): string {
    const say = (k: string, v?: Row) => this.say(k, lang, v), parts: string[] = [], acc = ev.get_account;
    const draft = d.draft && this.L.inLanguage(d.draft, lang) ? d.draft : "";
    const device = (id: string) => ev.list_devices?.devices.find((x: Row) => x.id === id)?.name ?? "device";
    const amount = (id: string) => ev.list_charges?.charges.find((c: Row) => c.id === id)?.amount ?? "";
    if (u.finished && d.move === "answer") return say("goodbye");
    const shown = out.filter((r: Row) => !HIDDEN.includes(r.tool));
    if (d.move === "confirm") {
      const what = pending.map((a: Row) => a.name === "refund_charge" ? say("do_refund", { amount: amount(a.charge_id) }) : a.name === "change_plan" ? say("do_plan", { new: a.plan }) : a.name === "sign_out_device" ? say("do_sign_out", { device: device(a.device_id) }) : say(a.name !== "cancel_membership" ? "do_sign_out_all" : (acc.note ?? "").includes("Restarted on") ? "do_cancel" : "do_cancel_first"));
      parts.push(say("confirm_one", { found: draft, what: what.join(({ hi: " और ", kn: " ಮತ್ತು " } as Row)[lang] ?? " and ") }));
    } else if (d.move === "act") {
      const ok = shown.filter((r: Row) => r.status === "done");
      for (const r of ok) {
        const a = r.args;
        if (r.tool === "refund_charge") parts.push(say("done_refund", { amount: amount(a.charge_id) }));
        else if (r.tool === "cancel_membership") parts.push(say("done_cancel", { date: acc.renews_on }));
        else if (r.tool === "change_plan") parts.push(say(this.kit.prices[a.plan] > this.kit.prices[acc.plan] ? "done_plan_now" : "done_plan_later", { new: a.plan, plan: acc.plan, date: acc.renews_on }));
        else parts.push(r.tool === "sign_out_device" ? say("done_sign_out", { device: device(a.device_id) }) : say("done_sign_out_all"));
      }
      if (ok.length < shown.length) parts.push(say(ok.length ? "partly_failed" : "action_failed"));
    } else if (d.move === "verify" && !d.handoff) {
      const n = (ev.list_devices?.devices ?? []).reduce((a: Row | null, b: Row) => (!a || b.first_seen > a.first_seen ? b : a), null);
      parts.push(ev.code_check?.verified === false || !n ? say("wrong_code") : say("ask_code", { device: n.name, city: n.city, date: n.first_seen, email: acc.email }));
    } else if (draft || d.move !== "escalate") parts.push(draft || say("clarify_other"));
    if (d.handoff) parts.push(say("handoff", { queue: say(`queue_${d.handoff.queue}`), why: say(`why_${d.handoff.why}`) }));
    return parts.map((p) => p.trim()).filter(Boolean).join(" ");
  }
}

const dayOf = (kit: Kit, iso: string) => `${kit.months.en[+iso.slice(5, 7) - 1]} ${+iso.slice(8)}`;

function did(kit: Kit, r: Row, ev: Row): string {
  const a = r.args, c = ev.list_charges?.charges.find((x: Row) => x.id === a.charge_id), charge = c ? `${c.amount} from ${dayOf(kit, c.date)}` : "a charge";
  const device = ev.list_devices?.devices.find((x: Row) => x.id === a.device_id)?.name ?? "device";
  const [done, todo] = ({
    refund_charge: [`Refunded ${charge}.`, `refund ${charge}`], change_plan: [`Changed the plan to ${a.plan}.`, `change the plan to ${a.plan}`],
    cancel_membership: ["Cancelled the membership.", "cancel the membership"], sign_out_device: [`Signed out ${device}.`, `sign out ${device}`],
    sign_out_all_devices: ["Signed out every device and sent a password reset.", "sign out every device"],
  } as Row)[r.tool];
  return r.status === "done" ? done : `Tried to ${todo}. It didn't go through.`;
}

function facts(kit: Kit, ev: Row): string {
  const parts = (ev.list_charges?.charges ?? []).map((c: Row) => `${c.amount} on ${dayOf(kit, c.date)}, ${c.status}${c.looks_duplicate ? ", looks like a duplicate" : ""}`);
  parts.push(...(ev.list_devices?.devices ?? []).map((x: Row) => `${x.name} in ${x.city}, first seen ${dayOf(kit, x.first_seen)}`));
  if (ev.get_account.note) parts.push(ev.get_account.note.replace(/\.+$/, ""));
  return parts.join("; ");
}

export function opening(ev: Row): Row | null {
  const a = ev.get_account, rows: Row[] = ev.list_charges.charges, devices: Row[] = ev.list_devices.devices, note = a.note ?? "";
  if (note.includes("Email address changed") || devices.some((d) => days(a.today, d.first_seen) <= 7)) return null;
  for (const [i, c] of rows.entries()) if (rows.slice(i + 1).some((o) => o.amount === c.amount && o.date === c.date && o.status !== "refunded" && c.status !== "refunded")) return { issue: "double_charge", key: "see_two", amount: c.amount, date: c.date };
  if (rows[0]?.status === "settled" && (note.includes("Restarted on") || (a.cancelled_on && rows[0].date > a.cancelled_on))) return { issue: "cancelled_but_billed", key: "see_after_cancel", amount: rows[0].amount, date: rows[0].date };
  const tv = devices.find((d) => d.last_error);
  if (tv && ev.check_service_status.components.some((x: Row) => x.status === "outage")) return { issue: "playback", key: "see_live", device: tv.name };
  return tv ? { issue: "playback", key: "see_error", device: tv.name, error: tv.last_error } : null;
}
