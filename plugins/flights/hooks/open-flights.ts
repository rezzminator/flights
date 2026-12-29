import type { EngineInterface, Register } from 'claude-code';
import { logRow, said, unbound } from './plugin-log.ts';

// The `open-flights` tool: its description carries the persona (agent-rules/persona.md), then the build-and-land rule
// (rules/life-cycle.md), to the main chat and the speccer, and a call lists the repository's open worktrees. The package open_flights composes both; nothing is written.

const NAME = 'open-flights';
const TOOL = `mcp__flights__${NAME}`;
const SUB_AGENTS = ['flights:speccer']; // the sub-agents that are offered it, beside the main chat
const TIMEOUT_MS = 180_000;
const DESCRIBE_TIMEOUT_MS = 30_000; // the session start waits for it
const UNDESCRIBED = 'Lists the open worktrees of a repository.'; // only when the package itself cannot run
const INPUT = {
  type: 'object', additionalProperties: false,
  properties: {
    repo: { type: 'string', description: 'A path in the repository; left out, the working directory.' },
  },
};

async function openFlights($: EngineInterface, args: string[], timeoutMs = TIMEOUT_MS): Promise<string> {
  const ran = await $.process.run(['python3', '-I', '-B', `${$.plugin.root}/open_flights`, ...args], { cwd: '/', timeoutMs });
  if (ran.exitCode !== 0) throw new Error(ran.stderr.trim() || `open_flights ${args[0]} exited ${ran.exitCode}`);
  if (ran.isStdoutTruncated) throw new Error(`open_flights ${args[0]} printed more than Claude Code hands a plugin`);
  return ran.stdout;
}

/** Offers the tool as the session starts, described by the persona and the rule as they stand on disk then; false where no session is bound. */
export async function offerOpenFlights($: EngineInterface): Promise<boolean> {
  let description = UNDESCRIBED, fault: string | null = null, personaFault: string | null = null;
  try {
    ({ description, fault, personaFault } = JSON.parse(await openFlights($, ['describe'], DESCRIBE_TIMEOUT_MS)) as
      { description: string; fault: string | null; personaFault: string | null });
  } catch (error) { fault = personaFault = said(error); } // neither was read
  if (fault !== null) {
    await logRow($, 'error', 'open-flights-rule-unread', `the ${NAME} tool is offered without the build-and-land rule: ${fault}`);
    description = `${description}\n\nThe build-and-land rule could not be loaded (${fault}): tell the user.`; // after the persona
  }
  if (personaFault !== null) {
    await logRow($, 'error', 'open-flights-persona-unread', `the ${NAME} tool is offered without the persona: ${personaFault}`);
    description = `The persona could not be loaded (${personaFault}): tell the user.\n\n${description}`; // nothing to displace
  }
  try {
    await $.tool.register({ name: NAME, description, inputSchema: INPUT, isDeferred: false, isConcurrencySafe: true, title: 'Open flights' });
  } catch (error) {
    if (unbound(error)) return false;
    await logRow($, 'error', 'open-flights-tool-refused', `Claude Code refused the ${NAME} tool: ${said(error)}; the chat has no build-and-land rule`);
  }
  return true;
}

export function registerOpenFlights(on: Parameters<Register>[0]): void {
  on('tool.offer', { tool: TOOL }, async ($, e, next) => {
    const isOffered = e.agentId === undefined || (e.subagentType !== undefined && SUB_AGENTS.includes(e.subagentType));
    return isOffered ? next(e) : { ...(await next(e)), isOffered: false };
  });

  on('tool.run', { tool: TOOL }, async ($, e, next) => {
    try {
      const repo = (e as { repo?: unknown }).repo;
      if (repo !== undefined && typeof repo !== 'string') throw new Error('`repo` must be a path');
      return { result: (await openFlights($, ['list', await $.session.cwd(), ...(repo ? [repo] : [])])).trimEnd() };
    } catch (error) {
      if (!next.signal.aborted) void logRow($, 'error', 'open-flights-failed', `the ${NAME} tool failed: ${said(error)}`);
      return { result: `OPEN FLIGHTS FAILED: ${said(error)}`, isError: true };
    }
  });
}
