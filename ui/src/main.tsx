import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { connect } from "./backends";
import type { Account, Backend, Choice, Owner, Seen, Trace } from "./types";
import { describe, language, MOVES } from "./words";
import "./style.css";

/** One message. `text` is what the member reads. `seen` is the same message in other languages. */
type Line = {
  id: number; from: "member" | "ai" | "person"; text: string; lang: string; seen: Record<string, Seen>;
  wrote?: { text: string; lang: string }; readsBack?: string | null; problems?: string[]; trace?: Trace; changed?: string[];
};
const STEPS = { read: "Reading the message", check: "Checking the account", write: "Writing the reply" };
const ISSUES: Record<string, string> = { double_charge: "Charged twice", cancelled_but_billed: "Cancelled but billed", plan_change: "Plan or refund", playback: "TV won't play", account_security: "Someone in the account" };
let nextId = 1;

function App() {
  const [backend, setBackend] = useState<Backend>();
  const [situation, setSituation] = useState("true_duplicate");
  const [lines, setLines] = useState<Line[]>([]);
  const [account, setAccount] = useState<Account>();
  const [owner, setOwner] = useState<Owner>("ai");
  const [memberLang, setMemberLang] = useState("en");
  const [desk, setDesk] = useState("en");
  const [choices, setChoices] = useState<Choice[]>([]);
  const [memberText, setMemberText] = useState("");
  const [deskText, setDeskText] = useState("");
  const [step, setStep] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const run = useRef(0), asked = useRef(new Set<string>());
  const memberLog = useRef<HTMLDivElement>(null), deskLog = useRef<HTMLDivElement>(null);

  useEffect(() => { connect((s) => setStep(STEPS[s])).then(setBackend).catch((e) => setError(e.message)); }, []);

  const start = useCallback(async () => {
    if (!backend) return;
    const mine = ++run.current;
    asked.current.clear();
    setLines([]); setOwner("ai"); setMemberLang("en"); setChoices([]); setStep(""); setSending(false); setError(""); setDeskText(""); setMemberText("");
    try { const a = await backend.start(situation); if (mine === run.current) setAccount(a); } catch (e) { setError((e as Error).message); }
  }, [backend, situation]);
  useEffect(() => { void start(); }, [start]);

  useEffect(() => { for (const r of [memberLog, deskLog]) r.current?.scrollTo({ top: r.current.scrollHeight }); }, [lines.length, step, sending]);

  // Fill in any message the support person can't read yet, one at a time.
  useEffect(() => {
    if (!backend) return;
    const mine = run.current;
    for (const l of lines) {
      const written = l.wrote?.lang === desk, key = `${l.id}:${desk}`;
      if (l.lang === desk || written || l.seen[desk] || asked.current.has(key)) continue;
      asked.current.add(key);
      backend.translate(l.text, desk, l.from === "member" ? "member" : "support")
        .catch(() => ({ text: l.text, problems: ["Couldn't translate this one. This is the original."] }))
        .then((s) => { if (mine === run.current) setLines((x) => x.map((y) => (y.id === l.id ? { ...y, seen: { ...y.seen, [desk]: s } } : y))); });
    }
  }, [backend, lines, desk]);

  const now = backend?.situations.find((s) => s.key === situation);

  async function memberSays(text: string, choice?: string) {
    const said = text.trim();
    if (!backend || !said || step) return;
    const mine = run.current, id = nextId++, before = account?.ledger.length ?? 0;
    setLines((x) => [...x, { id, from: "member", text: said, lang: choice?.startsWith("open:") ? choice.slice(5) : memberLang, seen: { [desk]: { text: "", problems: [] } } }]);
    setMemberText(""); setChoices([]); setError(""); setStep(owner === "ai" ? STEPS.read : "Sending");
    try {
      const r = await backend.member(said, desk, choice);
      if (mine !== run.current) return;
      setMemberLang(r.language); setOwner(r.owner); setAccount(r.account); setChoices(r.choices ?? []);
      setLines((x) => [
        ...x.map((l) => (l.id === id ? { ...l, lang: r.language, seen: r.memberSeen ?? {} } : l)),
        ...(r.reply ? [{ id: nextId++, from: "ai" as const, text: r.reply.text, lang: r.language, seen: r.reply.seen ?? {}, trace: r.reply.trace, changed: r.account.ledger.slice(before) }] : []),
      ]);
    } catch (e) {
      if (mine !== run.current) return;
      setError((e as Error).message); setLines((x) => x.filter((l) => l.id !== id)); setMemberText(said);
    } finally { if (mine === run.current) setStep(""); }
  }

  async function personSays(text: string, choice?: string) {
    const said = text.trim();
    if (!backend || !said || sending) return;
    const mine = run.current;
    setSending(true); setError(""); setDeskText("");
    try {
      const r = await backend.person(said, desk, memberLang, choice);
      if (mine !== run.current) return;
      setLines((x) => [...x, { id: nextId++, from: "person", text: r.text, lang: memberLang, seen: r.seen ?? {}, wrote: { text: said, lang: desk }, readsBack: r.readsBack, problems: r.problems }]);
    } catch (e) { if (mine === run.current) { setError((e as Error).message); setDeskText(said); } }
    finally { if (mine === run.current) setSending(false); }
  }

  async function give(to: "ai" | "person") { await backend?.owner(to); setOwner(to); }

  const recorded = backend?.kind === "recorded";
  const openers: Choice[] = now ? Object.entries(now.openers).filter(([l]) => !recorded || backend!.deskLanguages.includes(l)).map(([l, text]) => ({ key: `open:${l}`, text })) : [];
  const packet = account?.handoffs.at(-1);

  return (
    <div className="app">
      <header>
        <h1>StreamCo support</h1>
        <label htmlFor="situation">What's going on with this account</label>
        <select id="situation" value={situation} onChange={(e) => setSituation(e.target.value)}>
          {Object.entries(ISSUES).map(([k, n]) => <optgroup key={k} label={n}>{backend?.situations.filter((s) => s.issue === k).map((s) => <option key={s.key} value={s.key}>{s.title}</option>)}</optgroup>)}
        </select>
        <button type="button" onClick={() => void start()}>Start over</button>
        <p>{backend?.note ?? (error || "Connecting")}</p>
      </header>

      <main>
        <section className="member" aria-label="Member's chat">
          <div className="title"><h2>Member</h2><p>{recorded ? "English, Hindi or Kannada" : "Writes in any language"}</p></div>
          <div className="log" ref={memberLog} aria-live="polite">
            {lines.length === 0 && backend && <div className="first">
              <p>{recorded ? "Pick a first message." : "Pick a first message, or write your own in any language."}</p>
              {openers.map((o) => <button key={o.key} type="button" lang={o.key.slice(5)} dir="auto" onClick={() => void memberSays(o.text, o.key)}>{o.text}</button>)}
            </div>}
            {lines.map((l) => <div key={l.id} className={`line ${l.from}`}>{l.from === "person" && <span className="who">Sam</span>}<p lang={l.lang} dir="auto">{l.text}</p></div>)}
            {step && <p className="wait">{step}</p>}
          </div>
          {recorded ? <div className="picks">{!step && choices.map((c) => <button key={c.key} type="button" lang={memberLang} dir="auto" onClick={() => void memberSays(c.text, c.key)}>{c.text}</button>)}
            {!step && lines.length > 0 && !choices.length && <p>{owner === "waiting" ? "Take over on the support side to answer." : "That's the end of this one. Start over or change the account."}</p>}</div>
            : <form onSubmit={(e: FormEvent) => { e.preventDefault(); void memberSays(memberText); }}>
              <input id="member-message" value={memberText} onChange={(e) => setMemberText(e.target.value)} dir="auto" maxLength={1000} aria-label="Message as the member" placeholder="Write in any language" autoComplete="off" />
              <button disabled={!backend || !!step || !memberText.trim()}>Send</button>
            </form>}
        </section>

        <section className="desk" aria-label="Support desk">
          <div className="title"><h2>Support team</h2>
            <label>Reads in <select id="desk-language" value={desk} onChange={(e) => setDesk(e.target.value)}>
              {(backend?.deskLanguages ?? ["en"]).map((l) => <option key={l} value={l}>{language(l)}</option>)}
            </select></label>
          </div>
          <div className={`state ${owner}`}>
            <p>{owner === "ai" ? "The AI is answering." : owner === "waiting" ? `The AI needs a person from ${packet?.queue ?? "support"}.` : "You have this chat. The AI is quiet."}{lines.length > 0 && ` Member writes in ${language(memberLang)}.`}</p>
            <button type="button" disabled={!lines.length || !!step} onClick={() => void give(owner === "person" ? "ai" : "person")}>{owner === "person" ? "Give back to the AI" : "Take over"}</button>
          </div>
          <div className="log" ref={deskLog}>
            {lines.length === 0 && <div className="first"><p>The other half of the conversation. Whatever language the member uses, your team reads it in theirs, and the member gets the answer in their own.</p>{now && <p><b>What's really going on:</b> {now.truth} The AI has to work that out.</p>}</div>}
            {lines.map((l) => <DeskLine key={l.id} line={l} desk={desk} />)}
            {sending && <p className="wait">Translating and checking</p>}
            {packet && owner !== "ai" && <div className="packet"><h3>Handoff to {packet.queue}{packet.priority === "urgent" && ", urgent"}</h3><p>{packet.packet.summary}</p><p>Tried: {packet.packet.tried}</p>{packet.packet.open_question && <p><b>To do: {packet.packet.open_question}</b></p>}</div>}
          </div>
          {account && <details className="account"><summary>Account: {account.plan}, {account.status}. {account.ledger.length ? `Changed: ${account.ledger.map(describe).join(", ")}` : "Nothing changed"}</summary>
            <ul>{account.charges.map((c) => <li key={c.id}>{c.id}: {c.amount} on {c.date}, {c.status}</li>)}{account.devices.map((x) => <li key={x.id}>{x.name}, {x.city}</li>)}{account.renews_on && <li>Renews {account.renews_on}</li>}{account.note && <li>{account.note}</li>}</ul></details>}
          {owner === "person" && (recorded ? <div className="picks">{!sending && backend?.personChoices?.(desk).map((c) => <button key={c.key} type="button" lang={desk} onClick={() => void personSays(c.text, c.key)}>{c.text}</button>)}</div>
            : <form onSubmit={(e: FormEvent) => { e.preventDefault(); void personSays(deskText); }}>
              <input id="desk-message" value={deskText} onChange={(e) => setDeskText(e.target.value)} dir="auto" maxLength={1000} aria-label="Message as support" placeholder={`Reply in ${language(desk)}`} autoComplete="off" />
              <button disabled={sending || !deskText.trim()}>Send in {language(memberLang)}</button>
            </form>)}
        </section>
      </main>
      {error && backend && <p className="error" role="alert">{error}</p>}
      <footer>
        <p>The AI reads the account before it answers, asks before it changes anything, and checks that a change really happened before it says "done". If a translation changes an amount, a code or a date, your team gets a warning.</p>
        <p><a href="https://github.com/Gthejesraj/streamco-support-agent">Code and design notes</a> by Thejes Raj Gangadhar. StreamCo isn't a real company.</p>
      </footer>
    </div>
  );
}

function DeskLine({ line: l, desk }: { line: Line; desk: string }) {
  const own = l.wrote?.lang === desk, seen = l.seen[desk];
  const text = own ? l.wrote!.text : l.lang === desk ? l.text : seen?.text;
  const problems = [...(l.lang !== desk && !own ? seen?.problems ?? [] : []), ...(l.problems ?? [])];
  const t = l.trace;
  return (
    <div className={`line ${l.from}`}>
      <span className="who">{{ member: "Member", ai: "AI", person: "You" }[l.from]}</span>
      <p lang={desk} dir="auto">{text || <span className="wait">Translating</span>}</p>
      {l.lang !== desk && l.text !== text && <p className="original" lang={l.lang} dir="auto">{l.text}</p>}
      {own && l.readsBack && <p className="back">Reads back as: {l.readsBack}</p>}
      {problems.map((p) => <p key={p} className="warn">Check this translation. {p.replace(/^T\d /, "")}</p>)}
      {!!l.changed?.length && <p className="changed">Changed on the account: {l.changed.map(describe).join(", ")}</p>}
      {t?.decision && <details><summary>Why: {MOVES[t.decision.move] ?? t.decision.move}</summary>
        <p>{t.decision.reason}</p>
        {!!t.rules?.length && <p>Rules that stepped in: {t.rules.join(", ")}</p>}
        {!!t.checks?.length && <p>Wording it had to fix: {t.checks.join(". ")}</p>}
        {!!t.sources?.length && <p>Help articles: {t.sources.map((s) => s.title).join(", ")}</p>}
        <p>Tools: {t.tools?.map((x) => (x.ok ? x.tool : `${x.tool} (${String(x.result)})`)).join(", ")}</p>
      </details>}
    </div>
  );
}

document.title = "StreamCo support";
createRoot(document.getElementById("root")!).render(<App />);
