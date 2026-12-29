import type { EngineInterface, Register } from 'claude-code';
import { answer, briefOf, keep, nothingSpent, prune, script, spentLine, spentOf, withSpent, type Round } from './ask.ts';
import { logRow, said, unbound } from './plugin-log.ts';

// The `scout` tool: from a request to the lines of the repository its builder needs, in one call. skills/scout/scout.py does
// everything that is text (ranks the files, cuts the packs, prints the kept lines); small readers choose the files and the lines.
// With `show` no model runs: skills/show/show.py prints what the builder names, except the lines he has been shown.

const NAME = 'scout';
const TOOL = `mcp__flights__${NAME}`;
const STEPS = 'scout/scout.py';
const RUNS = '/tmp/flights-scout';
const SHOWN = 46_000; // characters one `show` prints: past 50,000 Claude Code hands the builder a file to open instead
const SCOUT_MS = 18 * 60_000; // one scouting: Claude Code ends a plugin's tool after 20 minutes and keeps nothing of it
const BUILDERS = ['flights:foreman', 'flights:foreman-sonnet']; // the agents that are offered it

const DESCRIPTION = `Reads the repository for your request: small readers open every file it touches and keep the lines you need: the places to edit, the contracts and patterns behind them, the tests to extend, the sentences that become untrue. One call, one to two minutes. Returns those lines with their numbers, as they stand on disk, then the places that did not fit. A long answer has a second page and a third: ask for \`page: 2\` in the same message as the first.
With \`show\` it prints at once what you name yourself, all of it in one call: for a name every definition whole, its uses and its tests; for a path the file, a long one as an outline; for \`path:A-B\` those lines.`;
const INPUT = {
  type: 'object', additionalProperties: false, required: ['worktree'],
  properties: {
    worktree: { type: 'string', description: 'Absolute path of the checkout to build in.' },
    about: { type: 'string', description: 'One part of the request, in its own words, when the whole is built part by part; left out, your brief is read whole.' },
    page: { type: 'integer', minimum: 1, description: 'The page of the same answer; left out, the first.' },
    show: { type: 'array', items: { type: 'string' }, description: 'Names, paths and `path:A-B`, as many as you still need. Lines you have been shown are named, not printed.' },
    again: { type: 'boolean', description: 'True prints lines you have been shown once more, as after a compaction.' },
  },
};

type Call = { agentId?: string; worktree?: unknown; about?: unknown; page?: unknown; show?: unknown; again?: unknown };
const answers = new Map<string, { pages: Promise<string[]>; isRead: boolean }>(); // each scouting of this session: its second page never reads the repository again
const showing = new Map<string, Promise<unknown>>(); // the last `show` of each seen file: they run one after another, or one loses the other's record

async function scouting($: EngineInterface, worktree: string, request: string, seen: string, signal: AbortSignal): Promise<string[]> {
  const began = await $.clock.now(), out = `${RUNS}/${worktree.split('/').filter(Boolean).pop()}-${began}-${Math.random().toString(36).slice(2, 8)}`, brief = `${out}/brief.txt`;
  await $.fs.write(brief, request);
  const spent = nothingSpent(), lost: string[] = [], done: string[] = [];
  try {
    for (const args of [['seek', worktree, out, brief], ['read', out], ['more', out], ['check', out]]) {
      const round = { effort: 'low', ...(JSON.parse(await script($, STEPS, args)) as Partial<Round>) } as Round;
      done.push(round.say);
      if (round.asks.length > 0) lost.push(...(await answer($, out, round, spent, signal, began + SCOUT_MS - (await $.clock.now()))));
    }
  } catch (error) { throw withSpent(error, spent, (await $.clock.now()) - began); }
  const before = (showing.get(seen) ?? Promise.resolve()).catch(() => undefined);
  const lines = before.then(() => script($, STEPS, ['lines', out, seen])); // in line with each `show`: both write the record
  keep(showing, seen, lines, lines);
  await untilSettled(before, $, signal);
  const pages = (await lines).split('\f');
  if (lost.length > 0) void logRow($, 'warning', 'scout-questions-lost', `${lost.length} questions of a scouting got no answer: ${lost.slice(0, 3).join('; ')}`);
  const end = `READ ${done.join('; ')}.${lost.length > 0 ? ` LOST ${lost.length} questions without an answer.` : ''}\n${spentLine(spent, (await $.clock.now()) - began)}`;
  return pages.map((page, i) => `${page}\nPage ${i + 1} of ${pages.length}.${i === 0 ? ` ${end}` : ''}`);
}

/** Waits for another call's answer inside an engine call: Claude Code ends a hook after 40 seconds of its own time, a plain await and `$.clock.sleep` included. */
async function untilSettled(answer: Promise<unknown>, $: EngineInterface, signal: AbortSignal): Promise<void> {
  let isSettled = false;
  void answer.then(() => { isSettled = true; }, () => { isSettled = true; });
  while (!isSettled && !signal.aborted) await $.process.run(['sleep', '2'], { cwd: '/' });
}

async function scout($: EngineInterface, e: Call, signal: AbortSignal): Promise<string> {
  if (typeof e.worktree !== 'string') throw new Error('it needs `worktree`');
  const party = e.agentId ?? (await $.session.id()), worktree = e.worktree, seen = `${RUNS}/seen/${party}-${worktree.replace(/[^A-Za-z0-9.-]/g, (c) => `_${c.charCodeAt(0).toString(16)}_`)}.json`; // every other character spelled out: no two paths share a record
  if (Array.isArray(e.show) && e.show.length > 0) {
    const asks = e.show.map(String), before = (showing.get(seen) ?? Promise.resolve()).catch(() => undefined);
    const mine = before.then(async () => {
      if (e.again === true || !(await $.fs.exists(seen))) await $.fs.write(seen, '[]');
      return script($, 'show/show.py', [worktree, ...asks, '--max', String(SHOWN), '--seen', seen]);
    });
    keep(showing, seen, mine, mine);
    await untilSettled(before, $, signal);
    return mine;
  }
  const about = typeof e.about === 'string' ? e.about.trim() : '', page = typeof e.page === 'number' ? e.page : 1, key = `${party} ${worktree} ${about}`;
  const last = answers.get(key), held = last !== undefined && !(page === 1 && last.isRead) ? last : undefined; // its first page asked for once more: the tree has moved on
  // Nothing is awaited between the look-up and the set: `page: 2` sent with page 1 finds the scouting under way.
  const mine = held ?? { pages: (async () => scouting($, worktree, about || (await briefOf($, e.agentId)), seen, signal))(), isRead: false };
  keep(answers, key, mine, mine.pages);
  if (page === 1) mine.isRead = true;
  try {
    if (held) await untilSettled(mine.pages, $, signal);
    const pages = await mine.pages;
    return pages[page - 1] ?? `Nothing more: the answer has ${pages.length === 1 ? 'one page' : `${pages.length} pages`}.`;
  } catch (error) {
    if (answers.get(key) === mine) answers.delete(key);
    throw error;
  }
}

/** Offers the tool as the session starts; refused, the builder opens the files itself. False where no session is bound. */
export async function offerScout($: EngineInterface): Promise<boolean> {
  try {
    await $.tool.register({ name: NAME, description: DESCRIPTION, inputSchema: INPUT, isDeferred: false, isConcurrencySafe: true, title: 'Scout a request' });
  } catch (error) {
    if (unbound(error)) return false;
    void logRow($, 'warning', 'scout-tool-refused', `Claude Code refused the ${NAME} tool: ${said(error)}; the builder opens the files itself`);
  }
  return true;
}

export function registerScout(on: Parameters<Register>[0]): void {
  on('tool.offer', { tool: TOOL }, async ($, e, next) => {
    const agent = e.agentId === undefined ? (await $.session.info()).agentType : e.subagentType;
    return agent !== undefined && BUILDERS.includes(agent) ? next(e) : { ...(await next(e)), isOffered: false };
  });

  on('tool.run', { tool: TOOL }, async ($, e, next) => {
    prune($, RUNS);
    try {
      return { result: await scout($, e as Parameters<typeof scout>[1], next.signal) };
    } catch (error) {
      if (!next.signal.aborted) void logRow($, 'error', 'scout-failed', `the scout tool failed: ${said(error)}`);
      return { result: `SCOUT FAILED: ${said(error)}. Open the files yourself with show.${spentOf(error)}`, isError: true };
    }
  });
}
