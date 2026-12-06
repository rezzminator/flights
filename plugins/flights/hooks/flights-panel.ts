import type { EngineInterface, Register } from 'claude-code';

// The `/flights` panel's hooks module: the person's `/flights` opens a full-window pane listing every flight on this
// machine, newest first, with its price; Enter opens one flight's detail. The scan and every number are the package
// flight_log's (stdlib Python, run as the plugin's other hooks run); this module starts it detached, so the chat's input
// never waits, keeps its answer for the pane's drawing thread (flights-panel-surface.ts), and logs a failure through
// that package's plugin-log door.

const PANE = 'flights-panel';
const COMMAND = 'flights';
// A first scan reads every flight's transcripts; later ones read only what changed. Claude Code allows ten minutes.
const SCAN_TIMEOUT_MS = 600_000;
const LOG_TIMEOUT_MS = 10_000;
// shortcut: a Client's props stop at 100,000 characters serialized (or the instance unmounts), so the list hands over
// the newest rows that fit PROPS_CHARS beside the open flight's detail; upgrade to paging the rows through `ui.message`
// once a machine holds more flights than fit.
const PROPS_CHARS = 90_000;

type Row = { key: string; status: string; cells: string[] };
type Detail = { key: string; title: string; status: string; facts: [string, string][]; header: string[]; agents: string[][]; lines: [string, string, string][] };
type Scan = { rows: Row[]; details: Record<string, Detail>; flights: number; total: string; projects: string; seconds: number };
type State = { scan?: Scan; error: string; loading: boolean; open: string; opened: number; scanning?: Promise<void> };

/** The newest rows whose serialized size fits budget characters. */
function rowsWithin(rows: Row[], budget: number): Row[] {
  let used = 0;
  let count = 0;
  for (const row of rows) {
    used += JSON.stringify(row).length + 1;
    if (used > budget) break;
    count += 1;
  }
  return rows.slice(0, count);
}

/** The pane's props: the list, the open flight's detail, and what the scan says. */
function props(state: State) {
  const { scan, error, loading, open, opened } = state;
  const detail = (open && scan?.details[open]) || null;
  const rows = rowsWithin(scan?.rows ?? [], PROPS_CHARS - JSON.stringify(detail).length - error.length);
  return {
    opened, loading, error, rows, detail,
    total: scan?.total ?? '',
    note: scan ? `${scan.flights} flights${scan.flights > rows.length ? `, the newest ${rows.length} shown` : ''} · scanned in ${scan.seconds}s` : '',
  };
}

function said(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function flightLog($: EngineInterface): string[] {
  return ['python3', '-I', '-B', `${$.plugin.root}/flight_log`];
}

/** One plugin-log row through flight_log's `log` verb; where even that fails, the line goes to the screen. */
async function logRow($: EngineInterface, level: 'error' | 'warning', event: string, message: string): Promise<void> {
  try {
    const ran = await $.process.run([...flightLog($), 'log', level, event, message], { cwd: '/', timeoutMs: LOG_TIMEOUT_MS });
    if (ran.exitCode === 0) return;
    $.ui.log(`flights: ${message} (the plugin log refused it: ${ran.stderr.trim() || `exit ${ran.exitCode}`})`);
  } catch (error) {
    $.ui.log(`flights: ${message} (the plugin log could not run: ${said(error)})`);
  }
}

function redraw($: EngineInterface): void {
  try { $.ui.invalidate('ui.render'); } catch (error) {
    void logRow($, 'warning', 'flights-panel-redraw-refused', `the engine refused to redraw the flights panel: ${said(error)}`);
  }
}

/** Runs the scan, one at a time: an ask while one runs waits for it. */
function scan($: EngineInterface, state: State): Promise<void> {
  state.scanning ??= (async () => {
    state.loading = true;
    redraw($);
    try {
      // From `/`: the session's folder may be gone, and the scan reads no working directory.
      const ran = await $.process.run(flightLog($), { cwd: '/', timeoutMs: SCAN_TIMEOUT_MS });
      if (ran.isStdoutTruncated) throw new Error('the scan printed more than 4 MiB, past what Claude Code hands a plugin');
      let answer: any;
      try { answer = JSON.parse(ran.stdout); } catch {
        throw new Error(ran.stderr.trim() || `flight_log exited ${ran.exitCode} without its JSON document`);
      }
      if (ran.exitCode !== 0 || typeof answer?.error === 'string') throw new Error(answer?.error ?? (ran.stderr.trim() || `flight_log exited ${ran.exitCode}`));
      if (!Array.isArray(answer?.rows) || typeof answer.details !== 'object' || answer.details === null) throw new Error('flight_log answered without its rows and details');
      state.scan = answer as Scan;
      state.error = '';
    } catch (error) {
      state.error = said(error);
      void logRow($, 'error', 'flights-panel-scan-failed', `the flights panel's scan failed: ${state.error}`);
    }
  })().finally(() => { state.loading = false; state.scanning = undefined; redraw($); });
  return state.scanning;
}

export const register: Register = (on) => {
  const state: State = { error: '', loading: false, open: '', opened: 0 };

  on('session.start', async ($, e, next) => {
    try {
      await $.command.register({ name: COMMAND, description: 'Every flight on this machine, newest first, with its price', immediate: true, isTerminalOnly: true });
    } catch (error) {
      void logRow($, 'warning', 'flights-panel-command-refused', `Claude Code refused the /${COMMAND} command: ${said(error)}`);
    }
    return next(e);
  });

  on('command.run', { command: COMMAND }, async ($) => {
    const placed = await $.ui.open({ id: PANE, title: 'flights', focus: true, closeOnEscape: true, placement: 'full' });
    if (!placed.isPlaced) return { text: `The flights panel did not open: ${placed.reason}` };
    state.opened += 1;
    state.open = '';
    void scan($, state);
    return {};
  }).catch(($, e, next) => {
    const cause = `${next.error.kind}: ${next.error.message ?? 'the engine gave no cause'}`;
    void logRow($, 'error', 'flights-panel-open-failed', `opening the flights panel failed (${cause})`);
    return { text: `The flights panel did not open: ${cause}` };
  });

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Client } = $.ui.resolve(e) as any;
    if (e.surface !== 'terminal') return Text({ dimColor: true, children: 'the flights panel draws in the terminal' });
    const height = Math.max(1, e.props.placement === 'full' ? (e.viewport?.rows ?? 24) - 1 : e.props.scroll?.bodyRows ?? 12);
    return Box({ flexDirection: 'column', flexGrow: 1, children: [Client({ key: `flights-${state.opened}`, module: './flights-panel-surface.ts', props: props(state), height, autoFocus: true })] });
  });

  // The drawing thread posts `{ open }` (a flight's key, or '' for the list) and `{ rescan: true }`.
  on('ui.message', async ($, e, next) => {
    if (e.requestId !== PANE) return next(e);
    const data = (e.data ?? {}) as { open?: unknown; rescan?: unknown };
    if (typeof data.open === 'string') state.open = data.open;
    if (data.rescan === true) void scan($, state);
    return { props: props(state) };
  });
};
