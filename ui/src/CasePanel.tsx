import type { Account, Line } from "./types";
import { day, describe, MOVES } from "./words";

/** What the team needs beside the chat: why the AI said that, the account, and what changed. */
export function CasePanel({ name, account: a, line, sorted, open }: { name: string; account?: Account; line?: Line; sorted?: "yes" | "no" | null; open: boolean }) {
  const t = line?.trace, note = a?.handoffs.at(-1);
  const looked = [...new Set((t?.tools ?? []).filter((x) => x.ok && LOOKED[x.tool]).map((x) => LOOKED[x.tool]))];
  const failed = (t?.tools ?? []).filter((x) => !x.ok);
  return (
    <aside className="case" aria-label="Case">
      {note && open && <section className="handoff">
        <h2>For {note.queue}{note.priority === "urgent" && ", urgent"}</h2>
        <dl><dt>What happened</dt><dd dir="auto">{note.packet.summary}</dd><dt>Done so far</dt><dd>{note.packet.tried}</dd><dt>What you need to do</dt><dd>{note.packet.open_question}</dd></dl>
      </section>}
      {sorted && <section className={`outcome ${sorted}`}><h2>{name} {sorted === "yes" ? "says it's sorted" : "says it isn't fixed yet"}</h2></section>}
      {!line && <section><h2>Nothing to review yet</h2><p className="quiet">Once the AI replies, you'll see what it looked at, what it decided and what changed.</p></section>}
      {t?.decision && <section>
        <h2>Why the AI said that</h2>
        <ol className="path">
          <li><b>Looked at</b><span>{looked.join(", ") || "The account"}{!!t.sources?.length && `, and help on "${t.sources[0].title}"`}</span></li>
          <li><b>Decided</b><span>{MOVES[t.decision.move] ?? t.decision.move}. {t.decision.reason}</span></li>
          {!!t.rules?.length && <li className="rule"><b>Rule</b><span>{t.rules.map((r) => RULES[r] ?? r.replace(/^P\d /, "")).join(". ")}</span></li>}
          {failed.map((x, i) => <li key={i} className="bad"><b>Failed</b><span>{x.tool}: {String(x.result)}</span></li>)}
          {!!t.checks?.length && <li className="rule"><b>Reworded</b><span>{t.checks.map((c) => c.replace(/^C\d /, "")).map((c) => c[0].toUpperCase() + c.slice(1)).join(". ")}</span></li>}
          <li className={line?.changed?.length ? "done" : ""}><b>Changed</b><span>{line?.changed?.length ? line.changed.map(describe).join(", ") : "Nothing"}</span></li>
        </ol>
      </section>}
      {a && <section>
        <h2>Account</h2>
        <p>{a.plan} plan, {a.status}{a.renews_on && `, renews ${day(a.renews_on)}`}{a.access_until && `, access until ${day(a.access_until)}`}{a.next_plan && `, moves to ${a.next_plan} then`}</p>
        <table><tbody>{a.charges.map((c) => <tr key={c.id} className={c.status}><td>{day(c.date)}</td><td>{c.amount}</td><td>{c.status}</td></tr>)}</tbody></table>
        <ul>{a.devices.map((x) => <li key={x.id}>{x.name}, {x.city}</li>)}</ul>
        {a.note && <p>{a.note}</p>}
      </section>}
      <footer><a href="https://github.com/Gthejesraj/streamco-support-agent">Code and design notes</a></footer>
    </aside>
  );
}

const LOOKED: Record<string, string> = { list_charges: "Charges", list_devices: "Devices", check_service_status: "Service status", find_related_accounts: "Other accounts on the card", verify_code: "The code" };
const RULES: Record<string, string> = {
  "P1 asked for a person": "They asked for a person, so they get one", "P2 confirmed offer": "They said yes, so only that offer runs", "P3 account data unavailable": "Part of the account won't load, so no guessing",
  "P4 email was changed, no code sent": "The email was changed, so no code was sent", "P4 identity not proven, nothing changed": "Not proven who this is, so nothing changes", "P4 verify first": "Check who this is before any change",
  "P5 refund needs a person": "This refund needs a person's OK", "P5 removed an action the system would refuse": "Dropped an offer the system would refuse", "P6 needs a yes first": "Nothing changes without a yes", "P7 question limit": "Two questions is enough", "P8 not fixed twice": "Two fixes didn't help, so a person takes it",
};
