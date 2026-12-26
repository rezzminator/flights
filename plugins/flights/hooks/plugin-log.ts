import type { EngineInterface } from 'claude-code';

// The hooks modules' one door to flights' plugin log: the package flight_log writes the row (stdlib Python, run as the plugin's other hooks run).

const LOG_TIMEOUT_MS = 10_000;

export function said(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** Claude Code takes no `$.tool` or `$.command` call before its session is bound, nor once the chat is leaving. */
export function unbound(error: unknown): boolean {
  return said(error).includes('no session is bound');
}

export function flightLog($: EngineInterface): string[] {
  return ['python3', '-I', '-B', `${$.plugin.root}/flight_log`];
}

/** One plugin-log row through flight_log's `log` verb; where even that fails, the line goes to the screen. */
export async function logRow($: EngineInterface, level: 'error' | 'warning', event: string, message: string): Promise<void> {
  try {
    const ran = await $.process.run([...flightLog($), 'log', level, event, message], { cwd: '/', timeoutMs: LOG_TIMEOUT_MS });
    if (ran.exitCode === 0) return;
    $.ui.log(`flights: ${message} (the plugin log refused it: ${ran.stderr.trim() || `exit ${ran.exitCode}`})`);
  } catch (error) {
    $.ui.log(`flights: ${message} (the plugin log could not run: ${said(error)})`);
  }
}
