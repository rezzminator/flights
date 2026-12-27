import type { EngineInterface, Register } from 'claude-code';
import { logRow, said, unbound } from './plugin-log.ts';

// The `wait-4-min` tool: one call waits for commands an agent started in the background. Claude Code moves a sub-agent's Bash
// call to the background after 180 s, a plugin's tool it lets run; skills/wait-4-min/wait-4-min.py does the waiting and the printing.
// The wait is counted from when the calling loop's request went out (`turn.step`), so calls before it in the same message
// take their time out of it: the request's start is where the prompt cache counts from.

const NAME = 'wait-4-min';
const TOOL = `mcp__flights__${NAME}`;
const STEPS = 'wait-4-min/wait-4-min.py';
const WAITERS = ['flights:lander', 'flights:foreman', 'flights:foreman-sonnet']; // the agents that are offered it; every other loop never sees it
const SECONDS = 240; // the 4 minutes of the name: the wait ends inside the agent's 5-minute prompt cache

const DESCRIPTION = 'Waits for commands you started in the background as rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc, each {log} a name no earlier run used. Give their logs: it returns when all end, within 4 minutes of your message, with each exit code and last lines. A run started in another form ends the wait too, but its exit code may be unknown. Call it again, alone in its message, while one is RUNNING or UNKNOWN; at the second UNKNOWN of one run never call it passed from its log: a run passed only when its {log}.rc holds 0; with no such file, wait again, and once no process of the run lives report it ended with no exit code.';
const INPUT = {
  type: 'object', additionalProperties: false, required: ['logs'],
  properties: {
    logs: { type: 'array', minItems: 1, items: { type: 'string' }, description: 'Absolute paths of the logs the commands write.' },
  },
};

const sent = new Map<string, number>(); // by loop, when its newest request went out, in `$.clock.now()`'s milliseconds

/** The message's age in seconds, or `unknown`, which the script waits 170 s on and says. */
async function age($: EngineInterface, agentId: string | undefined): Promise<string> {
  try {
    const at = sent.get(agentId ?? (await $.session.id()));
    if (at !== undefined) return String(Math.max(0, (await $.clock.now()) - at) / 1000);
  } catch (error) {
    void logRow($, 'warning', 'wait-4-min-age-unknown', `the ${NAME} tool could not tell the message's age: ${said(error)}`);
  }
  return 'unknown';
}

// Spawned, not run: an interrupted call kills the child of `$.process.spawn`, and only that one.
async function wait4Min($: EngineInterface, logs: unknown, agentId: string | undefined, signal: AbortSignal): Promise<string> {
  if (!Array.isArray(logs) || logs.length === 0 || !logs.every((log): log is string => typeof log === 'string')) throw new Error('it needs `logs`, a list of at least one path');
  const child = $.process.spawn({ argv: ['python3', '-I', '-B', `${$.plugin.root}/skills/${STEPS}`, String(SECONDS), await age($, agentId), ...logs], cwd: '/' });
  let out = '', errors = '';
  for await (const { stream, text } of child) if (stream === 'stdout') out += text; else errors += text;
  const { code } = await child.result;
  if (signal.aborted) throw new Error('the call was interrupted');
  if (code !== 0) throw new Error(errors.trim() || `${STEPS} exited ${code}`);
  return out;
}

/** Offers the tool as the session starts; refused, the agents wait with Bash. False where no session is bound. */
export async function offerWait4Min($: EngineInterface): Promise<boolean> {
  try {
    await $.tool.register({ name: NAME, description: DESCRIPTION, inputSchema: INPUT, isDeferred: false, isConcurrencySafe: true, title: 'Wait for background commands' });
  } catch (error) {
    if (unbound(error)) return false;
    void logRow($, 'warning', 'wait-4-min-tool-refused', `Claude Code refused the ${NAME} tool: ${said(error)}; the agents wait with Bash`);
  }
  return true;
}

export function registerWait4Min(on: Parameters<Register>[0]): void {
  on('tool.offer', { tool: TOOL }, async ($, e, next) => {
    const agent = e.agentId === undefined ? (await $.session.info()).agentType : e.subagentType;
    return agent !== undefined && WAITERS.includes(agent) ? next(e) : { ...(await next(e)), isOffered: false };
  });

  on('turn.step', async function* ($, e, next) {
    try {
      const loop = e.agentId ?? (await $.session.id()); // one process serves several sessions
      sent.delete(loop); // an older request's moment must not stand for this one
      sent.set(loop, await $.clock.now());
    } catch (error) {
      sent.clear(); // the loop may be unknown here: every loop falls to `unknown` sooner than keep an older moment
      void logRow($, 'warning', 'wait-4-min-age-unknown', `the ${NAME} tool could not note a request's moment: ${said(error)}`);
    }
    return yield* next(e);
  });

  on('tool.run', { tool: TOOL }, async ($, e, next) => {
    try {
      return { result: await wait4Min($, (e as { logs?: unknown }).logs, e.agentId, next.signal) };
    } catch (error) {
      if (!next.signal.aborted) void logRow($, 'error', 'wait-4-min-failed', `the ${NAME} tool failed: ${said(error)}`);
      return { result: `WAIT FAILED: ${said(error)}. Wait with Bash instead.`, isError: true };
    }
  });
}
