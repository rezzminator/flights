import type { EngineInterface, Register } from 'claude-code';
import { logRow, said } from './plugin-log.ts';

// The `wait-4-min` tool: one call waits for commands an agent started in the background. Claude Code moves a sub-agent's Bash
// call to the background after 180 s, a plugin's tool it lets run; skills/wait-4-min/wait-4-min.py does the waiting and the printing.

const NAME = 'wait-4-min';
const TOOL = `mcp__flights__${NAME}`;
const STEPS = 'wait-4-min/wait-4-min.py';
const WAITERS = ['flights:lander', 'flights:foreman', 'flights:foreman-sonnet']; // the agents that are offered it; every other loop never sees it
const SECONDS = 240; // the 4 minutes of the name: one call ends inside the agent's 5-minute prompt cache

const DESCRIPTION = 'Waits for commands you started in the background as rm -f {log}.rc; ({command}) > {log} 2>&1; echo $? > {log}.rc, each {log} a name no earlier run used. Give their logs: it returns once all have ended, at the latest after 4 minutes, with each exit code and last lines. Call it again, alone in its message, while one is RUNNING.';
const INPUT = {
  type: 'object', additionalProperties: false, required: ['logs'],
  properties: {
    logs: { type: 'array', minItems: 1, items: { type: 'string' }, description: 'Absolute paths of the logs the commands write.' },
  },
};

// Spawned, not run: an interrupted call kills the child of `$.process.spawn`, and only that one.
async function wait4Min($: EngineInterface, logs: unknown, signal: AbortSignal): Promise<string> {
  if (!Array.isArray(logs) || logs.length === 0 || !logs.every((log): log is string => typeof log === 'string')) throw new Error('it needs `logs`, a list of at least one path');
  const child = $.process.spawn({ argv: ['python3', '-I', '-B', `${$.plugin.root}/skills/${STEPS}`, String(SECONDS), ...logs], cwd: '/' });
  let out = '', errors = '';
  for await (const { stream, text } of child) if (stream === 'stdout') out += text; else errors += text;
  const { code } = await child.result;
  if (signal.aborted) throw new Error('the call was interrupted');
  if (code !== 0) throw new Error(errors.trim() || `${STEPS} exited ${code}`);
  return out;
}

/** Offers the tool as the session starts; refused, the agents wait with Bash. */
export async function offerWait4Min($: EngineInterface): Promise<void> {
  try {
    await $.tool.register({ name: NAME, description: DESCRIPTION, inputSchema: INPUT, isDeferred: false, isConcurrencySafe: true, title: 'Wait for background commands' });
  } catch (error) {
    void logRow($, 'warning', 'wait-4-min-tool-refused', `Claude Code refused the ${NAME} tool: ${said(error)}; the agents wait with Bash`);
  }
}

export function registerWait4Min(on: Parameters<Register>[0]): void {
  on('tool.offer', { tool: TOOL }, async ($, e, next) => {
    const agent = e.agentId === undefined ? (await $.session.info()).agentType : e.subagentType;
    return agent !== undefined && WAITERS.includes(agent) ? next(e) : { ...(await next(e)), isOffered: false };
  });

  on('tool.run', { tool: TOOL }, async ($, e, next) => {
    try {
      return { result: await wait4Min($, (e as { logs?: unknown }).logs, next.signal) };
    } catch (error) {
      if (!next.signal.aborted) void logRow($, 'error', 'wait-4-min-failed', `the ${NAME} tool failed: ${said(error)}`);
      return { result: `WAIT FAILED: ${said(error)}. Wait with Bash instead.`, isError: true };
    }
  });
}
