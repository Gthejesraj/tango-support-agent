/** The free demo's brain: a port of offline.py. Hand-written rules, no AI model. The word lists come from Python through kit.json. */
import type { Kit, Model } from "./engine.ts";
import { Languages } from "./engine.ts";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Row = Record<string, any>;
const days = (a: string, b: string) => Math.round((Date.parse(a) - Date.parse(b)) / 864e5);
const fill = (text: string, v: Row) => text.replace(/\{(\w+)\}/g, (_, k) => String(v[k]));

/** `spoken` is the language the member really used. Copies that answer in another language need it to make the same choice. */
export function rulesModel(kit: Kit, spoken?: () => string): Model {
  const L = new Languages(kit);
  // In JavaScript \W also matches Indian letters, so skip only what is not a letter or a number.
  const rx = (source: string) => new RegExp(source.replace("^\\W*", "^[^\\p{L}\\p{N}]*"), "iu");
  const words = Object.entries(kit.rules.words as Record<string, string>).map(([k, s]) => [k, rx(s)] as const);
  const R: Record<string, RegExp> = Object.fromEntries(Object.entries(kit.rules.rx as Record<string, string>).map(([k, s]) => [k, rx(s)]));
  const detect = (t: string, before: string) => L.byScript(t) ?? before;
  const say = (key: string, lang: string, v: Row = {}) => {
    const l = kit.months[lang] ? lang : "en";
    return fill(kit.copy[key][l], v).replace(/(\d{4})-(\d\d)-(\d\d)/g, (_: string, __: string, m: string, d: string) => (l === "hi" ? `${+d} ${kit.months[l][+m - 1]}` : `${kit.months[l][+m - 1]} ${+d}`));
  };

  function understand(p: Row): Row {
    const t: string = p.message.replaceAll("\u2019", "'"), hit = (k: string) => R[k].test(t);
    const code = t.match(/(?<!\d)\d{6}(?!\d)/)?.[0] ?? null, offer = p.offer_waiting, yes = hit("yes"), no = hit("no");
    const stuck = hit("stuck"), mine = hit("mine"), person = hit("person"), side = hit("side"), finished = hit("finished") && !offer && !stuck;
    let found = words.find(([, r]) => r.test(t))?.[0] ?? "other";
    const before: string = p.issue_so_far, opened = p.opened_with, billing: string[] = kit.rules.billing;
    if (found === "plan_change" && !hit("plan_named")) { const known = opened ? opened.issue : before; if (billing.includes(known)) found = known; }
    let issue = before;
    if (before === "other") issue = opened && (yes || (found === "other" && hit("charge") && billing.includes(opened.issue))) ? opened.issue : found;
    else if (found !== "other" && !(offer || side || stuck || mine || person || finished || code || yes || no)) issue = found;
    else if (found === "other" && hit("how") && !(offer || side || stuck || person || code)) issue = "other";
    const plan = [...t.matchAll(/\b(Solo|Duo|House)\b/gi)].at(-1)?.[1];
    return { still_stuck: stuck, language: detect(p.message, p.language_so_far), english: "", issue, summary: `Member says: ${p.message}`, help_query: kit.rules.queries[issue] ?? t,
      reply_to_offer: offer ? (yes ? "yes" : no ? "no" : "unclear") : "none", wants: ["refund", "cancel"].filter(hit), new_plan: plan && issue === "plan_change" ? plan[0].toUpperCase() + plan.slice(1).toLowerCase() : null,
      code, cannot_get_code: hit("no_code"), knows_device: mine ? "yes" : no ? "no" : "unknown", wants_person: person, side_question: side ? "How do downloads work on each plan?" : "", finished, upset: hit("upset") };
  }

  function decide(p: Row): Row {
    const u = p.member, ev = p.evidence, lang = p.language, a = ev.get_account, rows: Row[] = ev.list_charges?.charges ?? [];
    const D = (move: string, reason: string, draft = "", more: Row = {}) => ({ move, actions: [], handoff: null, check_in: true, reason, draft, ...more });
    const refund = (c: Row) => ({ name: "refund_charge", charge_id: c.id, plan: null, device_id: null }), act = (name: string, more: Row = {}) => ({ name, charge_id: null, plan: null, device_id: null, ...more });
    const quiet = { check_in: false };
    if (u.finished) return D("answer", "They are done.", "", quiet);
    if (u.reply_to_offer === "no") return D("answer", "They said no to the offer.", say("declined", lang), quiet);
    if (u.still_stuck) return D("clarify", "The last answer didn't help.", say("still_stuck", lang));
    if (p.issue === "other" || u.issue === "other") {
      const four = (s: string) => new Set(s.toLowerCase().match(/[a-z]{4,}/g) ?? []), asked = four(p.history.at(-1).text);
      const best = ev.help.find((x: Row) => [...four(x.title)].some((w) => asked.has(w)));
      return best && (spoken?.() ?? lang) === "en" ? D("answer", `The help article "${best.title}" covers this.`, best.body) : D("clarify", "The topic is not clear yet.", say("clarify_issue", lang));
    }
    if (p.issue === "double_charge") {
      const dup = rows.filter((c) => c.looks_duplicate), c = dup.at(-1);
      if (c) return D("confirm", `${dup[0].id} and ${c.id} are settled, same day, same amount.`, say("found_duplicate", lang, c), { actions: [refund(c)] });
      const paid = rows.find((x) => x.kind === "renewal" && ["settled", "refunded"].includes(x.status)), up = rows.find((x) => x.kind === "plan_upgrade");
      if (paid && rows.some((x) => x.status === "pending")) return D("answer", "The second charge is pending, so no money moved.", say("explain_hold", lang, paid));
      if (up && paid) return D("answer", "The second charge is a plan upgrade.", say("explain_upgrade", lang, { ...paid, amount2: up.amount, date2: up.date, plan: a.plan }));
      return D("clarify", "Only one charge on file.", say("clarify_other", lang));
    }
    if (p.issue === "cancelled_but_billed") {
      if (a.status === "active" && !(a.note ?? "").includes("Restarted on")) return D("confirm", "The membership is active and was never cancelled.", say("found_active", lang, { date: a.renews_on }), { actions: [act("cancel_membership")] });
      const c = rows[0];
      if (!c) return D("clarify", "No charges on file.", say("clarify_other", lang));
      if (a.status === "active") return D("confirm", "The membership was cancelled, then restarted from the TV.", say("found_restarted", lang, c), { actions: [act("cancel_membership"), ...(c.refundable ? [refund(c)] : [])] });
      if (c.date > a.cancelled_on && c.refundable) return D("confirm", "The charge is dated after a finished cancellation.", say("found_our_mistake", lang, { ...c, cancelled: a.cancelled_on }), { actions: [refund(c)] });
      const live = ev.find_related_accounts.accounts.find((x: Row) => x.status === "active" && x.last_charge);
      if (live) return D("answer", "Another active account uses the same card.", say("explain_second_account", lang, { email: live.email, ...live.last_charge }));
      return D("answer", "The renewal came before the cancellation and is past 14 days.", say("explain_cancelled_after", lang, { ...c, cancelled: a.cancelled_on, until: a.access_until }), quiet);
    }
    if (p.issue === "plan_change") {
      const c = rows[0], n = u.new_plan, price = kit.prices;
      if (a.status !== "active" && n) return D("clarify", "This membership is cancelled, so there is no plan to change.", say("clarify_other", lang));
      if (n && n === a.plan) return D("answer", "They are already on that plan.", say("done_plan_now", lang, { new: a.plan }));
      if (n) return D("confirm", "They named the plan they want.", say(price[n] > price[a.plan] ? "found_plan_up" : "found_plan_down", lang, { plan: a.plan, new: n, price: `$${(price[n] / 100).toFixed(2)}`, date: a.renews_on }), { actions: [act("change_plan", { plan: n })] });
      if (u.wants.includes("refund")) {
        if (!c) return D("clarify", "There are no charges on this account.", say("no_charges", lang));
        if (c.refundable) return D("confirm", "Inside the 14 day window.", say("found_refundable", lang, c), { actions: [refund(c)] });
        return D("answer", `Not refundable: ${c.why_not}.`, say("explain_too_late", lang, { ...c, renews: a.renews_on ?? a.access_until }), quiet);
      }
      return D("clarify", "Which plan is theirs to choose.", say("clarify_plan", lang, { plan: a.plan }));
    }
    const devices: Row[] = ev.list_devices.devices;
    if (p.issue === "playback") {
      const tv = devices.find((x) => x.last_error), busy = devices.find((x) => x.streaming_now), v = tv && { error: tv.last_error, device: tv.name, version: tv.app_version };
      if (ev.check_service_status.components.some((x: Row) => x.component === "TV app" && x.status === "outage")) return D("answer", "Live events are failing on TVs right now, and phones still work.", say("explain_live", lang));
      if (tv && !tv.supported) return D("answer", "This TV is no longer supported.", say("explain_old_tv", lang, v));
      if (tv?.last_error === "SC-301" && busy) return D("confirm", `${busy.name} is using the only stream.`, say("found_stream_in_use", lang, { streams: a.streams_allowed, device: busy.name }), { actions: [act("sign_out_device", { device_id: busy.id })] });
      if (tv?.last_error === "SC-417") return D("answer", "The app on the TV is older than 6.0.", say("explain_old_app", lang, v));
      return D("clarify", "No error on file.", say("clarify_other", lang));
    }
    if (!devices.length) return D("escalate", "All devices are already out.", "", { handoff: { queue: "security", priority: "normal", why: "takeover", open_question: "" } });
    const now = devices.reduce((x, y) => (y.first_seen > x.first_seen ? y : x)), home = devices.reduce((x, y) => (y.first_seen < x.first_seen ? y : x)).city;
    if (u.knows_device === "yes") return D("answer", "The new device is theirs.", say("explain_new_tv", lang));
    if (days(a.today, now.first_seen) > 30) return D("clarify", "No new device this month.", say("no_stranger", lang, { devices: devices.map((x) => x.name).join(", ") }));
    if (now.city === home && u.knows_device === "unknown") return D("clarify", "The new device is in their usual city, so it may be theirs.", say("ask_new_device", lang, { device: now.name, city: now.city, date: now.first_seen }));
    if (a.verified) return D("confirm", `Verified, and ${now.name} in ${now.city} is not theirs.`, say("found_verified", lang), { actions: [act("sign_out_all_devices")] });
    return D("verify", `${now.name} in ${now.city} is new and far from ${home}.`);
  }

  return async (task, _system, p) => {
    if (task === "understand") return understand(p);
    if (task === "decide") return decide(p);
    if (task === "respond") return { text: p.template + (p.side_question ? ` ${say("side_downloads", detect(p.template, "en"))}` : ""), english: "", says_done: p.finished.map((r: Row) => r.tool) };
    if (task === "draft") { const l = Object.keys(kit.months).find((k) => L.name(k) === p.language) ?? "en"; return { text: kit.lines.desk_hello[l], english: "", says_done: [] }; }
    return { text: p.text }; // no translation without a model
  };
}
