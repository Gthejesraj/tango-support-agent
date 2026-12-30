import "@fontsource-variable/schibsted-grotesk";
import { FormEvent, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { connect } from "./backends";
import { CasePanel } from "./CasePanel";
import { Quality } from "./Quality";
import { guess as guessIn } from "./quality";
import type { Account, Backend, Choice, Line, Moments, Opening, Owner, TestChat } from "./types";
import { describe, language, ownName, STEPS } from "./words";
import "./style.css";

const ISSUES: Record<string, string> = { double_charge: "Charged twice", cancelled_but_billed: "Cancelled but billed", plan_change: "Plan or refund", playback: "TV won't play", account_security: "Someone in the account" };
let nextId = 1;

/** Start with someone who speaks the visitor's own language, from the browser setting. Nothing is looked up. */
function firstPerson(people: { key: string; lang: string }[]): string {
  const mine = navigator.language.split("-")[0];
  return (people.find((p) => p.lang === mine) ?? people[0]).key;
}

function App() {
  const [backend, setBackend] = useState<Backend>();
  const [who, setWho] = useState("");
  const [example, setExample] = useState("");
  const [page, setPage] = useState<"chat" | "quality">("chat");
  const [situation, setSituation] = useState("true_duplicate");
  const [lines, setLines] = useState<Line[]>([]);
  const [account, setAccount] = useState<Account>();
  const [owner, setOwner] = useState<Owner>("ai");
  const [memberLang, setMemberLang] = useState("en");
  const [desk, setDesk] = useState("en");
  const [choices, setChoices] = useState<Choice[]>([]);
  const [memberText, setMemberText] = useState("");
  const [deskText, setDeskText] = useState("");
  const [step, setStep] = useState<keyof typeof STEPS>();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [opening, setOpening] = useState<Opening | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [picked, setPicked] = useState<number>();
  const [originals, setOriginals] = useState(true);
  const [view, setView] = useState<"member" | "chat" | "case">("member");
  const run = useRef(0), asked = useRef(new Set<string>());
  const memberLog = useRef<HTMLDivElement>(null), deskLog = useRef<HTMLDivElement>(null);

  useEffect(() => {
    connect(setStep).then((b) => { setBackend(b); setWho(firstPerson(b.market.people)); }).catch((e) => setError(e.message));
  }, []);

  const start = useCallback(async () => {
    if (!backend || !who) return;
    const mine = ++run.current;
    asked.current.clear();
    setLines([]); setOwner("ai"); setMemberLang("en"); setChoices([]); setStep(undefined); setSending(false); setError(""); setDeskText(""); setMemberText(""); setPicked(undefined);
    setOpening(null); setDrafting(false);
    try { const r = await backend.start(situation, who); if (mine === run.current) { setAccount(r.account); setOpening(r.opening); } } catch (e) { setError((e as Error).message); }
  }, [backend, situation, who]);
  useEffect(() => { void start(); }, [start, example]);

  useEffect(() => { for (const r of [memberLog, deskLog]) r.current?.scrollTo({ top: r.current.scrollHeight }); }, [lines.length, step, sending, view, owner, deskText.length > 50]);

  // Fill in any message the support person can't read yet.
  useEffect(() => {
    if (!backend) return;
    const mine = run.current;
    for (const l of lines) {
      const key = `${l.id}:${desk}`;
      if (l.lang === desk || l.wrote?.lang === desk || l.seen[desk] || asked.current.has(key)) continue;
      asked.current.add(key);
      backend.translate(l.text, desk, l.from === "member" ? "member" : "support")
        .catch(() => ({ text: l.text, problems: ["Couldn't translate this one. This is the original."] }))
        .then((s) => { if (mine === run.current) setLines((x) => x.map((y) => (y.id === l.id ? { ...y, seen: { ...y.seen, [desk]: s } } : y))); });
    }
  }, [backend, lines, desk]);

  const recorded = backend?.kind === "recorded";
  const now = backend?.situations.find((s) => s.key === situation);
  const person = backend?.market.people.find((p) => p.key === who);
  const name = person?.name ?? "Member", local = person?.lang ?? "en";
  const test = backend?.market.tests?.find((x) => x.id === example);
  const nextLine = test?.lines[lines.filter((l) => l.from === "member").length];
  const hello = (l: string) => (labels[l] ?? labels.en).hello.replace("{name}", l === local ? person?.local_name ?? name : name);
  const labels = backend?.market.labels ?? {};
  const spoken = lines.length ? memberLang : local; // the member's window follows the member
  const t = labels[spoken] ?? labels.en;
  const lastLine = lines.at(-1);
  const offered = lastLine?.from === "ai" && lastLine.trace?.decision?.move === "confirm" && owner === "ai";

  const moments = backend?.market.moments ?? {};
  const guess = (l: string) => guessIn(backend?.market, opening, l);
  const asking: Moments | undefined = lastLine?.from === "ai" && lastLine.trace?.ask_sorted && owner === "ai" && !step ? moments[memberLang] : undefined;

  const picks: Choice[] = step ? [] : test ? (nextLine && owner === "ai" ? [{ key: "next", text: nextLine }] : [])
    : lines.length === 0 && opening
    ? [...[...new Set([local, "en"])].map((l) => ({ key: `that:${l}`, text: moments[l].that })), { key: "other", text: moments[local].other }]
    : lines.length === 0
    ? [...new Set([local, "en"])].flatMap((l) => {
      // Both messages should say the same thing, so English matches whatever the local line says.
      const text = l === "en" && !["en", "hi", "kn"].includes(local) ? now?.openers.en_general : now?.openers[l];
      return text ? [{ key: `open:${l}`, text }] : [];
    })
    : recorded ? choices
    : asking ? [{ key: "sorted", text: asking.sorted }, { key: "stuck", text: asking.stuck }]
    : offered && labels[memberLang] ? [{ key: "yes", text: labels[memberLang].yes }, { key: "no", text: labels[memberLang].no }] : [];

  async function memberSays(text: string, choice?: string) {
    const said = text.trim();
    if (!backend || !said || step) return;
    if (choice === "other") { setOpening(null); return; }
    const mine = run.current, id = nextId++, before = account?.ledger.length ?? 0;
    const lang = choice?.includes(":") ? choice.split(":")[1] : lines.length === 0 ? local : memberLang;
    if (lines.length === 0 && opening) { // our guess is the first message of the chat
      const first = choice?.includes(":") ? lang : local, words = guess(first);
      setLines([{ id: nextId++, from: "ai", text: words, lang: first, seen: Object.fromEntries(Object.keys(moments).map((l) => [l, { text: guess(l), problems: [] }])) }]);
      try { await backend.opened(opening.issue, words); } catch (e) { setError((e as Error).message); return; }
    }
    setLines((x) => [...x, { id, from: "member", text: said, lang, seen: { [desk]: { text: "", problems: [] } } }]);
    if (choice?.includes(":")) setMemberLang(lang); else if (lines.length === 0) setMemberLang(local);
    setMemberText(""); setChoices([]); setError(""); setStep(owner === "ai" ? "read" : "send");
    try {
      const r = await backend.member(said, desk, choice);
      if (mine !== run.current) return;
      setMemberLang(r.language); setOwner(r.owner); setAccount(r.account); setChoices(r.choices ?? []); setPicked(undefined);
      setLines((x) => [
        ...x.map((l) => (l.id === id ? { ...l, lang: r.language, seen: r.memberSeen ?? {} } : l)),
        ...(r.reply ? [{ id: nextId++, from: "ai" as const, text: r.reply.text, lang: r.language, seen: r.reply.seen ?? {}, trace: r.reply.trace, changed: r.account.ledger.slice(before) }] : []),
      ]);
    } catch (e) {
      if (mine !== run.current) return;
      setError((e as Error).message); setLines((x) => x.filter((l) => l.id !== id)); setMemberText(said);
    } finally { if (mine === run.current) setStep(undefined); }
  }

  async function personSays(text: string, choice?: string) {
    const said = text.trim();
    if (!backend || !said || sending) return;
    const mine = run.current;
    setSending(true); setError(""); setDeskText("");
    try {
      const r = await backend.person(said, desk, memberLang, choice);
      if (mine === run.current) setLines((x) => [...x, { id: nextId++, from: "person", text: r.text, lang: memberLang, seen: r.seen ?? {}, wrote: { text: said, lang: desk }, readsBack: r.readsBack, problems: r.problems }]);
    } catch (e) { if (mine === run.current) { setError((e as Error).message); setDeskText(said); } }
    finally { if (mine === run.current) setSending(false); }
  }

  async function give(to: "ai" | "person") {
    await backend?.owner(to); setOwner(to);
    if (to === "person" && !deskText) void draft();
  }
  async function draft() {
    if (!backend || recorded) return;
    const mine = run.current;
    setDrafting(true);
    const text = await backend.draft(desk).catch(() => "");
    if (mine === run.current) { setDrafting(false); if (text) setDeskText((x) => x || text); }
  }

  function open(id: string) {
    const x = backend?.market.tests?.find((y) => y.id === id);
    setExample(id); setView("member");
    if (x) { setWho(x.person); setSituation(x.situation); }
  }

  const shown = lines.find((l) => l.id === picked) ?? lines.findLast((l) => l.from === "ai");
  const queue = account?.handoffs.at(-1)?.queue ?? "support";

  return (
    <div className="app" data-view={view}>
      <header className="setup">
        {!recorded && <div className="pages">{(["chat", "quality"] as const).map((k) => <button key={k} type="button" aria-pressed={page === k} onClick={() => setPage(k)}>{k === "chat" ? "Chat" : "Quality"}</button>)}</div>}
        {page === "chat" && <>
        {!!backend?.market.tests?.length && <label>Example
          <select id="example" value={example} onChange={(e) => open(e.target.value)}><option value="">None, I'll write my own</option>{backend.market.tests.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
        </label>}
        <label>Member
          <select id="person" value={who} onChange={(e) => { setExample(""); setWho(e.target.value); }}>{backend?.market.people.map((p) => <option key={p.key} value={p.key}>{p.name}, {p.city}, {language(p.lang)}</option>)}</select>
        </label>
        <label>Situation
          <select id="situation" value={situation} onChange={(e) => { setExample(""); setSituation(e.target.value); }}>
            {Object.entries(ISSUES).map(([k, n]) => <optgroup key={k} label={n}>{backend?.situations.filter((s) => s.issue === k).map((s) => <option key={s.key} value={s.key}>{s.title}</option>)}</optgroup>)}
          </select>
        </label>
        <button type="button" onClick={() => void start()}>Start over</button>
        {now && <details><summary>What's really going on</summary><p>{now.truth} The AI isn't told this.</p></details>}
        </>}
      </header>
      {page === "quality" && backend ? <Quality backend={backend} open={(x: TestChat) => { open(x.id); setPage("chat"); }} /> : <>
      <nav aria-label="Views">{([["member", "Member"], ["chat", "Support chat"], ["case", "Case"]] as const).map(([k, n]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)}>{n}{k === "chat" && owner === "waiting" && <span className="dot"> needs you</span>}</button>)}</nav>

      <section className="stage" aria-label="Member's chat">
        <div className="phone" lang={spoken} dir={["ar", "he", "fa", "ur"].includes(spoken) ? "rtl" : "ltr"}>
          <div className="phone-top"><b>StreamCo</b><span>{t && (owner === "ai" ? t.ai : owner === "waiting" ? t.waiting : t.person)}</span>{owner === "person" && desk !== memberLang && moments[memberLang] && <span className="translated">{moments[memberLang].translated}</span>}</div>
          <div className="log" ref={memberLog} aria-live="polite">
            {lines.length === 0 && t && <div className="hello"><p dir="auto">{opening ? guess(local) : hello(local)}</p>{local !== "en" && <p lang="en" dir="ltr">{opening ? guess("en") : hello("en")}</p>}</div>}
            {lines.map((l) => <p key={l.id} className={`bubble ${l.from}`} lang={l.lang} dir="auto">{l.text}</p>)}
            {step && step !== "send" && <p className="bubble ai typing" aria-label="Typing"><i /><i /><i /></p>}
          </div>
          {test && nextLine && owner === "ai" && !step && <p className="asking" lang="en" dir="ltr">Next line</p>}
          {!test && asking && <p className="asking">{asking.check}</p>}
          {picks.length > 0 && <div className="picks">{picks.map((c) => <button key={c.key} type="button" lang={c.key.split(":")[1] ?? spoken} dir="auto" onClick={() => void memberSays(c.text, recorded || c.key.includes(":") || c.key === "other" ? c.key : undefined)}>{c.text}</button>)}</div>}
          {recorded ? (lines.length > 0 && !step && !picks.length && <p className="end" lang="en" dir="ltr">{owner === "waiting" ? "Take over on the support side to answer." : "End of this chat. Start over to try another."}</p>)
            : <form onSubmit={(e: FormEvent) => { e.preventDefault(); void memberSays(memberText); }}>
              <input id="member-message" value={memberText} onChange={(e) => setMemberText(e.target.value)} dir="auto" maxLength={1000} aria-label="Message as the member" placeholder={t?.write} autoComplete="off" />
              <button disabled={!backend || !!step || !memberText.trim()}>{t?.send ?? "Send"}</button>
            </form>}
        </div>
        <p className="note">{backend?.note ?? (error || "Connecting")}</p>
      </section>

      <section className="desk" aria-label="Support desk">
        <div className="desk-top">
          <div><h2>{name}</h2><p>{person && `${person.city}, ${person.country}. `}{language(lines.length ? memberLang : local)}</p></div>
          <label>I read <select id="desk-language" value={desk} onChange={(e) => setDesk(e.target.value)}>{(backend?.deskLanguages ?? ["en"]).map((l) => <option key={l} value={l}>{ownName(l)}</option>)}</select></label>
        </div>
        <div className={`owner ${owner}`}>
          <p>{step && step !== "send" ? STEPS[step] : owner === "ai" ? "The AI has this chat" : owner === "waiting" ? `Needs a person from ${queue}` : "You have this chat"}</p>
          <button type="button" disabled={!lines.length || !!step} onClick={() => void give(owner === "person" ? "ai" : "person")}>{owner === "person" ? "Give back to AI" : "Take over"}</button>
        </div>
        <div className="log" ref={deskLog}>
          {lines.length === 0 && <div className="empty"><h3>Same chat, your language</h3><p>{local === desk ? `${name} speaks your language, so nothing needs translating.` : `${name} writes in ${language(local)}, and you read it in ${language(desk)}. If you take over, your reply arrives in ${language(local)}.`}</p></div>}
          {lines.map((l) => <DeskLine name={name} key={l.id} line={l} desk={desk} originals={originals} on={l.id === shown?.id} pick={() => { setPicked(l.id); if (innerWidth < 1080) setView("case"); }} />)}
          {sending && <p className="quiet">Translating and checking the numbers</p>}
        </div>
        {lines.some((l) => l.lang !== desk) && <label className="check"><input id="originals" type="checkbox" checked={originals} onChange={(e) => setOriginals(e.target.checked)} /> Show what was really written</label>}
        {owner === "person" && (recorded ? <div className="picks">{!sending && backend?.personChoices?.(desk).map((c) => <button key={c.key} type="button" lang={desk} onClick={() => void personSays(c.text, c.key)}>{c.text}</button>)}</div>
          : <form onSubmit={(e: FormEvent) => { e.preventDefault(); void personSays(deskText); }}>
            <textarea rows={deskText.length > 50 ? 5 : 1} id="desk-message" value={deskText} onChange={(e) => setDeskText(e.target.value)} dir="auto" maxLength={1000} aria-label="Message as support" placeholder={drafting ? "Drafting a first reply" : `Reply in ${language(desk)}`} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void personSays(deskText); } }} />
            <button disabled={sending || !deskText.trim()}>Send in {language(memberLang)}</button>
          </form>)}
      </section>

      <CasePanel name={name} account={account} line={shown} sorted={lines.findLast((l) => l.from === "ai")?.trace?.sorted} open={owner !== "ai"} />
      </>}
      {error && backend && <p className="error" role="alert">{error} <button type="button" onClick={() => setError("")}>Close</button></p>}
    </div>
  );
}

function DeskLine({ name, line: l, desk, originals, on, pick }: { name: string; line: Line; desk: string; originals: boolean; on: boolean; pick: () => void }) {
  const own = l.wrote?.lang === desk, seen = l.seen[desk];
  const text = own ? l.wrote!.text : l.lang === desk ? l.text : seen?.text;
  const problems = [...(l.lang !== desk && !own ? seen?.problems ?? [] : []), ...(l.problems ?? [])];
  const small = (cls: string, body: ReactNode, lang?: string) => <p className={cls} lang={lang} dir="auto">{body}</p>;
  return (
    <div className={`said ${l.from}`}>
      <div className={on ? "box on" : "box"}>
        <p lang={desk} dir="auto">{text || <span className="quiet">Translating</span>}</p>
        {originals && l.lang !== desk && l.text !== text && small("original", l.text, l.lang)}
        {own && l.readsBack && small("original", `Reads back as: ${l.readsBack}`)}
        {problems.map((p) => <p key={p} className="warn">Check this one. {p.replace(/^T\d (.)/, (_, c: string) => c.toUpperCase())}</p>)}
      </div>
      <p className="by">{{ member: name, ai: "AI", person: "You" }[l.from]}
        {!!l.changed?.length && <b>{l.changed.map(describe).join(", ")}</b>}
        {l.trace?.decision && <button type="button" onClick={pick}>Why this reply</button>}</p>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
