/** Does the browser agent do exactly what the Python agent does? Replays recorded model answers through both.
 *  python scripts/parity_cases.py > /tmp/parity.json && node ui/parity.ts /tmp/parity.json */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Agent, personalise } from "./src/engine.ts";

const kit = JSON.parse(readFileSync(new URL("./demo/kit.json", import.meta.url), "utf8"));
const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
let turns = 0, bad = 0;
for (const c of cases) {
  let queue: any[] = [];
  const agent = new Agent(kit, async (task) => {
    const [t, out] = queue.shift() ?? ["nothing"];
    assert.equal(task, t);
    return structuredClone(out);
  }, personalise(kit, kit.situations.find((s: any) => s.key === c.world).rows, c.person));
  assert.deepEqual(JSON.parse(JSON.stringify(agent.opening())), c.opening);
  if (c.opened) agent.setOpened(c.opening.issue, "Is that it?");
  for (const t of c.turns) {
    queue = [...t.model];
    turns++;
    try {
      const r = await agent.reply(t.text);
      const got = { reply: r.text, language: r.language, move: r.trace.decision.move, rules: r.trace.rules, ask: r.trace.ask_sorted, sorted: r.trace.sorted, checks: r.trace.checks, ledger: agent.tools.ledger,
        sources: r.trace.sources.map((s: any) => s.id), tools: r.trace.tools.map((x: any) => [x.tool, x.args, x.result]) };
      assert.deepEqual(JSON.parse(JSON.stringify(got)), t.want);
      assert.equal(queue.length, 0);
    } catch (e) {
      if (++bad <= 3) console.log(c.id, "|", t.text, "\n", (e as Error).message.slice(0, 900));
      break;
    }
  }
}
console.log(`${cases.length} chats, ${turns} replies compared, ${bad} different`);
process.exit(bad ? 1 : 0);
