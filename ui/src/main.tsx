import "@fontsource-variable/anek-latin";
import "@fontsource-variable/anek-devanagari";
import "@fontsource-variable/anek-kannada";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Inspector } from "./Inspector";
import { describe } from "./words";
import type { Account, Entry, Info, Lang, Trace } from "./types";
import "./style.css";

const ISSUES: Record<string, string> = {
  double_charge: "Charged twice", cancelled_but_billed: "Cancelled but billed", plan_change: "Plan or refund",
  playback: "TV error", account_security: "Stranger in the account",
};
const VERSIONS: Record<string, string> = { A: "A: scripted menu", B: "B: basic LLM", C: "C: designed agent" };

async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? "The server did not answer.");
  return r.json();
}

function App() {
  const [info, setInfo] = useState<Info>();
  const [situation, setSituation] = useState("true_duplicate");
  const [lang, setLang] = useState<Lang>("en");
  const [version, setVersion] = useState("C");
  const [chat, setChat] = useState<string>();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [account, setAccount] = useState<Account>();
  const [picked, setPicked] = useState<number>();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useRef(0);
  const log = useRef<HTMLDivElement>(null);

  const start = useCallback(async () => {
    const mine = ++run.current;
    setEntries([]); setPicked(undefined); setError(""); setChat(undefined); setBusy(false);
    try {
      const r = await api<{ id: string; account: Account }>("/api/chats", { situation, version });
      if (mine === run.current) { setChat(r.id); setAccount(r.account); }
    } catch (e) { if (mine === run.current) setError((e as Error).message); }
  }, [situation, version]);

  useEffect(() => { api<Info>("/api/info").then(setInfo).catch((e) => setError(e.message)); }, []);
  useEffect(() => { void start(); }, [start]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [entries, busy]);

  const now = info?.situations.find((s) => s.key === situation);
  const last = entries.at(-1);
  const over = last?.from === "agent" && last.ended;

  useEffect(() => { if (now && entries.length === 0) setText(now.openers[lang]); }, [now, lang, entries.length]);

  async function send(e: FormEvent) {
    e.preventDefault();
    const said = text.trim();
    if (!said || !chat || busy || over) return;
    const mine = run.current;
    setEntries((x) => [...x, { from: "member", text: said }]); setText(""); setBusy(true); setError("");
    try {
      const r = await api<{ text: string; trace: Trace; ended: boolean; account: Account }>(`/api/chats/${chat}/messages`, { text: said });
      if (mine !== run.current) return;
      const changed = r.account.ledger.slice(account?.ledger.length ?? 0);
      setEntries((x) => [...x, { from: "agent", text: r.text, trace: r.trace, changed, ended: r.ended }]);
      setAccount(r.account); setPicked(undefined);
    } catch (e) {
      if (mine === run.current) { setError((e as Error).message); setEntries((x) => x.slice(0, -1)); setText(said); }
    } finally { if (mine === run.current) setBusy(false); }
  }

  const index = picked ?? entries.findLastIndex((x) => x.from === "agent");
  const shown = entries[index];

  return (
    <div className="app">
      <header>
        <h1>StreamCo support</h1>
        <label>Situation
          <select value={situation} onChange={(e) => setSituation(e.target.value)}>
            {Object.entries(ISSUES).map(([k, name]) => (
              <optgroup key={k} label={name}>
                {info?.situations.filter((s) => s.issue === k).map((s) => <option key={s.key} value={s.key}>{s.title}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        <label>Agent
          <select value={version} onChange={(e) => setVersion(e.target.value)}>
            {info?.versions.map((v) => <option key={v} value={v}>{VERSIONS[v]}</option>)}
          </select>
        </label>
        <fieldset>
          <legend>Start in</legend>
          {(["en", "hi", "kn"] as Lang[]).map((l) => (
            <button key={l} type="button" aria-pressed={lang === l} disabled={entries.length > 0} onClick={() => setLang(l)}>
              {{ en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ" }[l]}
            </button>
          ))}
        </fieldset>
        <button type="button" className="restart" onClick={() => void start()}>Start over</button>
      </header>
      {info?.offline && <p className="mode">Offline demo mode. Hand-written rules stand in for the model. Add a model in <code>.env</code> to talk freely.</p>}
      <main>
        <section className="chat" aria-label="Chat">
          <div className="log" ref={log} aria-live="polite">
            {entries.length === 0 && now && (
              <div className="empty"><h2>{now.title}</h2><p>{now.truth}</p><p>The agent doesn't know this yet. Send the first message and see if it works it out.</p></div>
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
          <form onSubmit={send}>
            <input value={text} onChange={(e) => setText(e.target.value)} disabled={over || !chat} maxLength={1000}
              aria-label="Message" placeholder={over ? "This chat has ended. Start over to try again." : "Write as the member"} />
            <button disabled={busy || over || !chat || !text.trim()}>Send</button>
          </form>
        </section>
        <Inspector entry={shown?.from === "agent" ? shown : undefined} account={account} />
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
