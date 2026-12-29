import type { EngineInterface, Register } from 'claude-code';
import { answer, briefOf, nothingSpent, prune, script, spentLine, spentOf, withSpent, type Effort, type Round } from './ask.ts';
import { logRow, said, unbound } from './plugin-log.ts';

// The `review` tool: one call reads a whole change. skills/review/review.py does everything that is text (cuts the change
// into packs, words the questions, groups the claims, writes the report); this module puts its questions to a small model,
// one tool-less completion each, and hands the lander the report. The lander's context never meets a pack or a raw answer.

const NAME = 'review';
const TOOL = `mcp__flights__${NAME}`;
const STEPS = 'review/review.py';
const RUNS = '/tmp/flights-review';
const READERS = ['flights:lander', 'flights:reviewer']; // the agents that are offered it; every other loop never sees it
const READ_EFFORT = 'high';
const SETTLE_EFFORT = 'low';
const CALL_MS = 250_000; // one call, inside the agent's 5-minute prompt cache; the review goes on and the next call collects it
const KEPT_MS = 600_000; // a finished review nobody collected for this long is of a tree that has moved on

const DESCRIPTION = `Reads a whole change for defects: many small readers go through every part of it with one question each, and what they claim is checked against the code. One to six minutes: a call that answers REVIEW RUNNING is made again with the same arguments, alone in its message. Returns the production change itself when it is small, then each claim that stands with its place, its failure and the line that lets it happen.`;
const INPUT = {
  type: 'object', additionalProperties: false, required: ['worktree', 'base'],
  properties: {
    worktree: { type: 'string', description: 'Absolute path of the checkout holding the change, uncommitted and untracked files included.' },
    base: { type: 'string', description: 'The commit the change is measured against.' },
    report_path: { type: 'string', description: 'Absolute path the findings are written to, each with its status.' },
    intent_files: { type: 'array', items: { type: 'string' }, description: 'Absolute paths of the files holding the request or the builders\' returns; left out when they stand in your own brief, which is read anyway.' },
  },
};

async function review($: EngineInterface, e: { agentId?: string; worktree?: unknown; base?: unknown; intent_files?: unknown; report_path?: unknown }, signal: AbortSignal): Promise<string> {
  if (typeof e.worktree !== 'string' || typeof e.base !== 'string') throw new Error('it needs `worktree` and `base`');
  const files = Array.isArray(e.intent_files) ? e.intent_files.filter((f): f is string => typeof f === 'string') : [];
  const began = await $.clock.now(), out = `${RUNS}/${e.worktree.split('/').filter(Boolean).pop()}-${began}-${Math.random().toString(36).slice(2, 8)}`, brief = `${out}/brief.txt`;
  await $.fs.write(brief, await briefOf($, e.agentId));
  const spent = nothingSpent();
  const round = async (effort: Effort, args: string[]): Promise<Round> => ({ ...(JSON.parse(await script($, STEPS, args)) as Round), effort });
  try {
    const plan = await round(READ_EFFORT, ['plan', e.worktree, e.base, out, brief, ...files]);
    const unread = await answer($, out, plan, spent, signal);
    const settle = await round(SETTLE_EFFORT, ['settle', out]);
    const undecided = await answer($, out, settle, spent, signal);
    const again = await round(SETTLE_EFFORT, ['again', out]);
    const left = await answer($, out, again, spent, signal);
    const report = await script($, STEPS, ['report', out, ...(typeof e.report_path === 'string' ? [e.report_path] : [])]);
    const lost = [...unread, ...undecided, ...left], about = new Map(plan.asks.map((ask) => [ask.id, ask.about]));
    const named = lost.map((line) => { const id = line.split(':')[0] ?? line, what = about.get(id); return what ? `${id} (${what})` : id; });
    if (lost.length > 0) void logRow($, 'warning', 'review-questions-lost', `${lost.length} of ${plan.asks.length + settle.asks.length + again.asks.length} questions of a review got no answer: ${lost.slice(0, 3).join('; ')}`);
    return `${report}\nREAD ${plan.say}. ${settle.say}; ${again.say}.${lost.length > 0 ? ` LOST ${lost.length} questions without an answer: ${named.join('; ')}.` : ''}\n${spentLine(spent, (await $.clock.now()) - began)}`;
  } catch (error) { throw withSpent(error, spent, (await $.clock.now()) - began); }
}

type Input = Parameters<typeof review>[1];
type Job = { over: boolean; ended: number; stop: AbortController; result?: string; error?: unknown };
const jobs = new Map<string, Job>(); // reviews under way: one outlasts the call that began it

function begin($: EngineInterface, key: string, input: Input): Job {
  const job: Job = { over: false, ended: 0, stop: new AbortController() };
  jobs.set(key, job);
  void (async () => {
    try {
      job.result = await review($, input, job.stop.signal);
    } catch (error) { job.error = error; }
    job.ended = await $.clock.now();
    job.over = true;
  })();
  return job;
}

/** Offers the tool as the session starts; refused, the lander reads the change itself. False where no session is bound. */
export async function offerReview($: EngineInterface): Promise<boolean> {
  try {
    await $.tool.register({ name: NAME, description: DESCRIPTION, inputSchema: INPUT, isDeferred: false, isConcurrencySafe: true, title: 'Review a change' });
  } catch (error) {
    if (unbound(error)) return false;
    void logRow($, 'warning', 'review-tool-refused', `Claude Code refused the ${NAME} tool: ${said(error)}; the lander reads the change itself`);
  }
  return true;
}

export function registerReview(on: Parameters<Register>[0]): void {
  on('tool.offer', { tool: TOOL }, async ($, e, next) => {
    const agent = e.agentId === undefined ? (await $.session.info()).agentType : e.subagentType;
    return agent !== undefined && READERS.includes(agent) ? next(e) : { ...(await next(e)), isOffered: false };
  });

  on('tool.run', { tool: TOOL }, async ($, e, next) => {
    const input = e as Input, key = JSON.stringify([input.agentId, input.worktree, input.base, input.report_path, input.intent_files]);
    prune($, RUNS);
    try {
      const now = await $.clock.now();
      for (const [other, done] of jobs) if (done.over && now - done.ended > KEPT_MS) jobs.delete(other);
      const held = jobs.get(key);
      const job = held ?? begin($, key, input), ends = now + CALL_MS;
      while (!job.over) {
        if (next.signal.aborted) throw new Error('the call was interrupted');
        if ((await $.clock.now()) > ends) return { result: 'REVIEW RUNNING: make this call again with the same arguments, alone in its message.' };
        await $.process.run(['sleep', '2']); // an engine call: waiting in this module's own time ends the hook after 40 s
      }
      if (jobs.get(key) === job) jobs.delete(key);
      if (job.error !== undefined) throw job.error;
      return { result: job.result ?? '' };
    } catch (error) {
      // The sleep above throws too when the call is interrupted: either way the readers stop here.
      if (next.signal.aborted) { jobs.get(key)?.stop.abort(); jobs.delete(key); } else void logRow($, 'error', 'review-failed', `the review tool failed: ${said(error)}`);
      return { result: `REVIEW FAILED: ${said(error)}. Read the change yourself: git diff ${String(input.base ?? 'BASE')}, the untracked files, then the code each changed line calls.${spentOf(error)}`, isError: true };
    }
  });
}
