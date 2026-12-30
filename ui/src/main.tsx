import "@fontsource-variable/anek-latin";
import "@fontsource-variable/anek-devanagari";
import "@fontsource-variable/anek-kannada";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { DEMO, demoInfo, demoReply, demoStart, type Choice } from "./demo";
import { Inspector } from "./Inspector";
import { ISSUES, POSTERS } from "./posters";
import { describe } from "./words";
import type { Account, Entry, Info, Lang, Trace } from "./types";
import "./style.css";

const VERSIONS: Record<string, string> = { A: "A: scripted menu", B: "B: basic LLM", C: "C: designed agent" };

async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? "The server did not answer.");
  return r.json();
}

function App() {
  const [info, setInfo] = useState<Info>();
  const [situation, setSituation] = useState<string>();
  const [lang, setLang] = useState<Lang>("en");
  const [version, setVersion] = useState("C");
  const [chat, setChat] = useState<string>();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [account, setAccount] = useState<Account>();
  const [picked, setPicked] = useState<number>();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [path, setPath] = useState<string[]>([]);
  const [choices, setChoices] = useState<Choice[]>([]);
  const run = useRef(0);
  const log = useRef<HTMLDivElement>(null);

  const start = useCallback(async () => {
    const mine = ++run.current;
    if (!situation) return;
    setPath([]); setChoices([]);
    setEntries([]); setPicked(undefined); setError(""); setChat(undefined); setBusy(false);
    try {
      const r = DEMO ? { id: "demo", account: await demoStart(situation, "en") }
        : await api<{ id: string; account: Account }>("/api/chats", { situation, version });
      if (mine === run.current) { setChat(r.id); setAccount(r.account); }
    } catch (e) { if (mine === run.current) setError((e as Error).message); }
  }, [situation, version]);

  useEffect(() => { (DEMO ? demoInfo() : api<Info>("/api/info")).then(setInfo).catch((e) => setError(e.message)); }, []);
  useEffect(() => { void start(); }, [start]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [entries, busy]);

  useEffect(() => { if (DEMO && !situation) window.scrollTo(0, 0); }, [situation]);

  const now = info?.situations.find((s) => s.key === situation);
  const last = entries.at(-1);
  const over = last?.from === "agent" && last.ended;

  useEffect(() => { if (now && entries.length === 0) setText(now.openers[lang]); }, [now, lang, entries.length]);

  function send(e: FormEvent) {
    e.preventDefault();
    void say(text.trim(), path);
  }

  async function say(said: string, steps: string[]) {
    if (!said || !chat || busy || over) return;
    const mine = run.current;
    setEntries((x) => [...x, { from: "member", text: said }]); setText(""); setBusy(true); setError("");
    try {
      const r: { text: string; trace: Trace; ended: boolean; account: Account; choices?: Choice[] } = DEMO ? await demoReply(situation!, lang, steps) : await api<{ text: string; trace: Trace; ended: boolean; account: Account }>(`/api/chats/${chat}/messages`, { text: said });
      if (mine !== run.current) return;
      const changed = r.account.ledger.slice(account?.ledger.length ?? 0);
      setEntries((x) => [...x, { from: "agent", text: r.text, trace: r.trace, changed, ended: r.ended }]);
      setAccount(r.account); setPicked(undefined);
      if (r.choices) { setPath(steps); setChoices(r.choices); }
    } catch (e) {
      if (mine === run.current) { setError((e as Error).message); setEntries((x) => x.slice(0, -1)); setText(said); }
    } finally { if (mine === run.current) setBusy(false); }
  }

  const index = picked ?? entries.findLastIndex((x) => x.from === "agent");
  const shown = entries[index];

  return (
    <div className="app">
      <header>
        <h1><button type="button" onClick={() => setSituation(undefined)}>StreamCo</button></h1>
        <nav aria-label="Settings">
          {!DEMO && <label>Agent
            <select value={version} onChange={(e) => setVersion(e.target.value)}>
              {info?.versions.map((v) => <option key={v} value={v}>{VERSIONS[v]}</option>)}
            </select>
          </label>}
          <fieldset>
            <legend>Start in</legend>
            {(["en", "hi", "kn"] as Lang[]).map((l) => (
              <button key={l} type="button" aria-pressed={lang === l} disabled={!!situation && entries.length > 0} onClick={() => setLang(l)}>
                {{ en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ" }[l]}
              </button>
            ))}
          </fieldset>
        </nav>
      </header>
      {DEMO ? <p className="mode">Browser demo. Pick the member's replies and the recorded agent answers, using its real rules, tools and database. No live AI model is running.</p> : info?.offline && <p className="mode">Offline demo mode. Hand-written rules stand in for the model. Add a model in <code>.env</code> to talk freely.</p>}
      {!situation ? <Browse info={info} lang={lang} error={error} onPick={setSituation} /> : <main>
        <section className="chat" aria-label="Chat">
          <div className="bar">
            <button type="button" onClick={() => setSituation(undefined)}>All situations</button>
            <button type="button" className="restart" onClick={() => void start()}>Start over</button>
          </div>
          <div className="log" ref={log} aria-live="polite">
            {entries.length === 0 && now && (
              <div className="empty"><h2>{now.title}</h2><p>{now.truth}</p><p>The agent doesn't know this yet. {DEMO ? "Tap" : "Send"} the first message and see if it works it out.</p></div>
            )}
            {entries.map((m, i) => m.from === "member" ? <p key={i} className="member">{m.text}</p> : (
              <button key={i} type="button" className="agent" aria-pressed={i === index} onClick={() => setPicked(i)}>
                <span className="said">{m.text}</span>
                <span className={m.changed.length ? "stub changed" : "stub"}>
                  {m.changed.length ? `Changed on the account: ${m.changed.map(describe).join(", ")}` : "Changed on the account: nothing"}
                </span>
              </button>
            ))}
            {busy && <p className="wait">Checking the account</p>}
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          {DEMO ? <div className="choices">
            {entries.length === 0 && now && <button type="button" disabled={!chat} lang={lang} onClick={() => void say(now.openers[lang], [])}>{now.openers[lang]}</button>}
            {!busy && choices.map((c) => <button key={c.key} type="button" lang={lang} onClick={() => void say(c.text, [...path, c.key])}>{c.text}</button>)}
            {entries.length > 0 && !busy && choices.length === 0 && <p>This chat has ended. Start over, or try another situation.</p>}
          </div> : <form onSubmit={send}>
            <input value={text} onChange={(e) => setText(e.target.value)} disabled={over || !chat} maxLength={1000}
              aria-label="Message" placeholder={over ? "This chat has ended. Start over to try again." : "Write as the member"} />
            <button disabled={busy || over || !chat || !text.trim()}>Send</button>
          </form>}
        </section>
        <Inspector entry={shown?.from === "agent" ? shown : undefined} account={account} />
      </main>}
    </div>
  );
}

function Browse({ info, lang, error, onPick }: { info?: Info; lang: Lang; error: string; onPick: (key: string) => void }) {
  const lead = info?.situations.find((s) => s.key === "live_event_down");
  return (
    <main className="browse">
      {error && <p className="error" role="alert">{error}</p>}
      {lead && <section className="lead">
        <h2 lang={lang}>{lead.openers[lang]}</h2>
        <p>One member, one problem, a few minutes left. See how the agent handles it.</p>
        <button type="button" onClick={() => onPick(lead.key)}>Start this chat</button>
      </section>}
      {info && Object.entries(ISSUES).map(([issue, name]) => (
        <section key={issue} className="row">
          <h3>{name}</h3>
          <ul>{info.situations.filter((s) => s.issue === issue).map((s) => (
            <li key={s.key}><button type="button" className="tile" onClick={() => onPick(s.key)}>
              <span className={`poster ${issue} ${s.key}`} aria-hidden="true">{POSTERS[s.key].split(/ (?=\$)/).map((w, i) => <span key={i}>{w}</span>)}</span>
              <span className="quote" lang={lang}>{s.openers[lang]}</span>
            </button></li>
          ))}</ul>
        </section>
      ))}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
