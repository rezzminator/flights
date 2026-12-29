import type { EngineInterface, ModelUsage } from 'claude-code';
import { logRow, said } from './plugin-log.ts';

// What the plugin's reading tools share: a Python step that prints questions, and the small model that answers them, one
// tool-less completion each. The agent that called the tool never meets a pack or a raw answer.

export const MODEL = 'haiku';
const PARALLEL = 32;
const TRIES = 5;
const TRY_MS = 240_000; // one answer
const ROUND_MS = 480_000; // one round: Claude Code ends a plugin's tool after 20 minutes and keeps nothing of it
const MAX_TOKENS = 24_000;
const SCRIPT_TIMEOUT_MS = 600_000; // Claude Code's longest
const MOST_KEPT = 100; // entries one of the session's maps holds

export type Effort = 'low' | 'medium' | 'high';
export type Ask = { id: string; prefix: string; ask: string; about?: string };
export type Round = { effort: Effort; system: string; asks: Ask[]; say: string; usable: string };
export type Spent = { model?: string; answers: number; input: number; written: number; read: number; output: number };

export const nothingSpent = (): Spent => ({ answers: 0, input: 0, written: 0, read: 0, output: 0 });
export const spentLine = (spent: Spent, ms: number): string => `SPENT ${spent.model ?? MODEL} ${spent.answers} answers, tokens: ${spent.input} input, ${spent.written} cache write, ${spent.read} cache read, ${spent.output} output, ${Math.round(ms / 1000)} s`;

/** The error of a failed call, carrying what its readers had spent: a failed call is billed too. */
export function withSpent(error: unknown, spent: Spent, ms: number): Error {
  const failure = error instanceof Error ? error : new Error(String(error));
  return spent.input + spent.output > 0 ? Object.assign(failure, { spent: spentLine(spent, ms) }) : failure;
}

/** The SPENT line a failed call's answer ends with; "" when nothing was spent. */
export const spentOf = (error: unknown): string => {
  const line = (error as { spent?: unknown } | null)?.spent;
  return typeof line === 'string' ? `\n${line}` : '';
};

const busy = new WeakSet<object>();

/** Files the entry as the newest and drops the oldest past MOST_KEPT, never one whose `until` has not settled. */
export function keep<V>(map: Map<string, V>, key: string, value: V, until?: Promise<unknown>): void {
  if (until) {
    const free = (): void => { busy.delete(value as object); };
    busy.add(value as object);
    void until.then(free, free);
  }
  map.delete(key);
  map.set(key, value);
  for (const [old, held] of map) {
    if (map.size <= MOST_KEPT) break;
    if (!busy.has(held as object)) map.delete(old);
  }
}

/** At most `most` jobs at once. */
function slots(most: number) {
  let free = most;
  const waiting: (() => void)[] = [];
  return async <T>(job: () => Promise<T>): Promise<T> => {
    if (free > 0) free -= 1; else await new Promise<void>((go) => waiting.push(go));
    try { return await job(); } finally { const next = waiting.shift(); if (next) next(); else free += 1; }
  };
}

export async function script($: EngineInterface, file: string, args: string[]): Promise<string> {
  const ran = await $.process.run(['python3', '-I', '-B', `${$.plugin.root}/skills/${file}`, ...args], { cwd: '/', timeoutMs: SCRIPT_TIMEOUT_MS });
  if (ran.exitCode !== 0) throw new Error(ran.stderr.trim() || `${file} ${args[0]} exited ${ran.exitCode}`);
  if (ran.isStdoutTruncated) throw new Error(`${file} ${args[0]} printed more than Claude Code hands a plugin`);
  return ran.stdout;
}

/** Starts the removal of a tool's runs over a day old (skills/runs.py, the rule). Nothing waits for it, and no failure of it reaches the call. */
export function prune($: EngineInterface, root: string): void {
  void (async () => { await script($, 'runs.py', [root, await $.session.id()]); })()
    .catch((error: unknown) => logRow($, 'warning', 'run-prune-failed', `old runs under ${root} were not removed: ${said(error)}`));
}

/** What `work` gives, or undefined once `ms` are over or the caller is gone: then `work` is told to stop. */
async function within<T>($: EngineInterface, ms: number, signal: AbortSignal, work: (stop: AbortSignal) => Promise<T>): Promise<T | undefined> {
  if (signal.aborted) return undefined; // an abort listener added now would never fire
  const stop = new AbortController(), over = new AbortController(), leave = (): void => stop.abort();
  signal.addEventListener('abort', leave, { once: true });
  try {
    return await Promise.race([work(stop.signal), $.clock.sleep(ms, { signal: over.signal }).then(() => undefined, () => undefined)]);
  } finally {
    signal.removeEventListener('abort', leave);
    stop.abort();
    over.abort();
  }
}

/** Puts every ask of a round to the model and files each answer; one that gets no usable answer is named, and the round goes on without it, unless none got one in a round that had its full time. The first ask of a pack goes ahead, so the others read the pack from the prompt cache. */
export async function answer($: EngineInterface, out: string, round: Round, spent: Spent, signal: AbortSignal, ms = ROUND_MS): Promise<string[]> {
  const system = await $.fs.read(round.system), usable = new RegExp(round.usable, 'm'), slot = slots(PARALLEL), failed: string[] = [], ends = (await $.clock.now()) + Math.min(ms, ROUND_MS);
  const packs = new Map<string, Ask[]>();
  for (const ask of round.asks) packs.set(ask.prefix, [...(packs.get(ask.prefix) ?? []), ask]);
  const count = (usage: ModelUsage): void => { spent.input += usage.input_tokens; spent.written += usage.cache_creation_input_tokens; spent.read += usage.cache_read_input_tokens; spent.output += usage.output_tokens; };
  const one = async (pack: string, shared: boolean, ask: Ask): Promise<void> => {
    let why = '', effort = round.effort;
    for (let tried = 0; tried < TRIES && !signal.aborted; tried += 1) {
      const left = ends - (await $.clock.now());
      if (left < 1_000) { why = why || 'its round was over'; break; }
      const reply = await within($, Math.min(TRY_MS, left), signal, (stop) => $.model.complete({ model: MODEL, effort, thinking: true, maxTokens: MAX_TOKENS, system, prompt: [{ text: pack, ...(shared ? { cache: true } : {}) }, { text: `# Your question\n\n${ask.ask}` }] }, { signal: stop }));
      if (reply === undefined) { why = 'no answer in time'; effort = 'low'; continue; }
      count(reply.usage);
      if (reply.isAnswered) {
        spent.model = reply.model ?? spent.model; // the id the alias resolved to prices the call
        spent.answers += 1;
        if (usable.test(reply.text)) return $.fs.write(`${out}/answers/${ask.id}.txt`, reply.text);
        why = 'its answer had no entry in it'; effort = 'low';
        continue;
      }
      why = reply.reason === 'api-error' ? `${reply.error} (${reply.status ?? 'no response'})` : reply.reason;
      if (reply.reason === 'empty-reply') { effort = 'low'; continue; } // it thought until nothing was left for the answer
      if (reply.reason === 'api-error' && ['invalid_request', 'authentication_failed'].includes(String(reply.error))) break;
      await $.clock.sleep(Math.max(0, Math.min(2_000 * 2 ** tried, ends - (await $.clock.now()))));
    }
    failed.push(`${ask.id}: ${why}`);
  };
  const run = (pack: string, shared: boolean, ask: Ask): Promise<void> => slot(() => one(pack, shared, ask)).catch((error: unknown) => { failed.push(`${ask.id}: ${String(error)}`); });
  await Promise.all([...packs].map(async ([file, asks]) => {
    const pack = await $.fs.read(file), [first, ...rest] = asks;
    if (first !== undefined) await run(pack, rest.length > 0, first);
    await Promise.all(rest.map((ask) => run(pack, true, ask)));
  }));
  if (signal.aborted) throw new Error('the call was interrupted');
  if (ms >= ROUND_MS && failed.length === round.asks.length && failed.length > 0) throw new Error(`no reader answered: ${failed[0]}`);
  return failed;
}

const briefs = new Map<string, string>();

/** The caller's own first message: what was asked stands there, so nobody writes it out again. Kept as first read, since a compaction puts another in its place. */
export async function briefOf($: EngineInterface, agentId: string | undefined): Promise<string> {
  const who = agentId ?? (await $.session.id()); // the main chat's is kept a session: one process serves several
  const kept = briefs.get(who);
  if (kept !== undefined) return kept;
  const said = await (agentId === undefined ? $.session.messages() : $.session.messages({ agentId }));
  const first = 'deny' in said ? undefined : said.find((m) => m.role === 'user' && m.text.trim() !== '');
  if (first !== undefined) keep(briefs, who, first.text);
  return first?.text ?? '';
}
