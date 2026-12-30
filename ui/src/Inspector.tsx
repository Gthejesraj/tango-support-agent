import { describe, MOVES } from "./words";
import type { Account, Entry } from "./types";

const day = (d: string | null) => d ? new Date(`${d}T00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "";

export function Inspector({ entry, account }: { entry?: Extract<Entry, { from: "agent" }>; account?: Account }) {
  const t = entry?.trace;
  return (
    <aside aria-label="Behind the reply">
      <section>
        <h2>Behind this reply</h2>
        {!t && <p className="quiet">Send a message to see what the agent checked and why it answered that way.</p>}
        {t?.decision && <>
          <p className="move">{MOVES[t.decision.move] ?? t.decision.move}</p>
          <p>{t.decision.reason}</p>
        </>}
        {!!t?.rules?.length && <><h3>Rules that stepped in</h3><ul className="rules">{t.rules.map((r) => <li key={r}>{r}</li>)}</ul></>}
        {!!t?.checks?.length && <><h3>Wording it had to fix</h3><ul className="rules">{t.checks.map((r, i) => <li key={i}>{r}</li>)}</ul></>}
        {!!t?.tools?.length && <>
          <h3>Tools it used</h3>
          <ul className="tools">{t.tools.map((c, i) => (
            <li key={i}><details><summary className={c.ok ? "" : "bad"}>{c.tool}{c.ok ? "" : `: ${String(c.result)}`}</summary>
              <pre>{JSON.stringify({ sent: c.args, got: c.result }, null, 2)}</pre></details></li>
          ))}</ul></>}
        {!!t?.sources?.length && <><h3>Help articles it read</h3><ul>{t.sources.map((s) => <li key={s.id}>{s.title}, updated {day(s.updated)}</li>)}</ul></>}
      </section>
      {account && <section className="account">
        <h2>The account right now</h2>
        <p>{account.plan}, {account.status}{account.renews_on && `, renews ${day(account.renews_on)}`}{account.access_until && `, access until ${day(account.access_until)}`}{account.next_plan && `, moves to ${account.next_plan} at renewal`}</p>
        <table><tbody>{account.charges.map((c) => (
          <tr key={c.id} className={c.status}><th scope="row">{c.id}</th><td>{day(c.date)}</td><td>{c.amount}</td><td>{c.status}</td></tr>
        ))}</tbody></table>
        <p>Signed in: {account.devices.map((d) => `${d.name} (${d.city})`).join(", ") || "nothing"}</p>
        <h3>Everything that changed</h3>
        {account.ledger.length ? <ol>{account.ledger.map((a, i) => <li key={i}>{describe(a)}</li>)}</ol> : <p className="quiet">Nothing yet.</p>}
        {account.handoffs.map((h, i) => <div key={i} className="packet"><h3>What the {h.queue} team sees ({h.priority})</h3>
          <p>{h.packet.summary}</p><p>Tried: {h.packet.tried}</p>{h.packet.open_question && <p>Needs: {h.packet.open_question}</p>}</div>)}
      </section>}
    </aside>
  );
}
