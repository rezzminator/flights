import type { ClientKeyEvent, ClientSurface, RenderElement } from 'claude-code';

// The `/flights` panel's drawing thread: moves the cursor, scrolls, and draws the list or one flight's detail from the
// props flights-panel.ts hands it. Every word and number is flight_log's; this module pads, aligns and colours them.
// Escape never reaches it (it closes the pane), so the detail goes back on Backspace, left or `b`.

type Row = { key: string; status: string; cells: string[] };
type Detail = { key: string; title: string; status: string; facts: [string, string][]; header: string[]; agents: string[][]; lines: [string, string, string][] };
type Props = { opened: number; loading: boolean; error: string; rows: Row[]; detail: Detail | null; note: string; total: string };
// cursor and top: the list's selected row and first drawn row; open: the open flight's key; scroll: the detail's first
// drawn agent row.
type View = { cursor: number; top: number; open: string; scroll: number };

const LIST_HEADER = ['when', 'project', 'flight', 'status', 'agents', 'total'];
// Columns drawn right-aligned: counts and prices.
const LIST_RIGHT = new Set([4, 5]);
const AGENT_RIGHT = new Set([2, 3, 4, 5, 6, 7]);
// The widest a name column grows before it is cut.
const NAME_MAX = 36;
const FIRST_SIZE = { columns: 100, rows: 24 };
// Lines the list's frame takes besides its status lines: title, note, header, rule, and the key line.
const LIST_CHROME = 5;
const STATUS_COLOR: Record<string, string> = { PASS: 'success', FIXED: 'success', REVIEWED: 'suggestion', FAIL: 'error', BLOCKED: 'warning' };
const KEYS_LIST = '↑↓ move · PgUp/PgDn page · Enter open · r rescan · Esc close';
const KEYS_DETAIL = '↑↓ scroll · ← / Backspace / b back to the list · r rescan · Esc close';

function fit(text: string, width: number, right: boolean): string {
  const cut = text.length > width ? `${text.slice(0, Math.max(0, width - 1))}…` : text;
  return right ? cut.padStart(width) : cut.padEnd(width);
}

function widths(header: string[], rows: string[][], max: number): number[] {
  return header.map((title, i) => Math.min(max, Math.max(title.length, ...rows.map((cells) => (cells[i] ?? '').length))));
}

/** The first drawn row that keeps cursor on a page of page rows out of count. */
function topFor(top: number, cursor: number, page: number, count: number): number {
  const kept = Math.min(Math.max(top, cursor - page + 1), cursor);
  return Math.max(0, Math.min(kept, count - page));
}

/** The view after one key: list keys move the cursor, detail keys scroll; `post` tells the hooks module what opened. */
function step(view: View, props: Props, event: ClientKeyEvent, page: number, detailPage: number): View | { post: object; view: View } {
  if (event.key === 'r') return { post: { rescan: true }, view };
  const detail = shownDetail(view, props);
  const by = (key: string, size: number, at: number, last: number): number | null => {
    switch (key) {
      case 'up': case 'k': return at - 1;
      case 'down': case 'j': return at + 1;
      case 'pageup': return at - size;
      case 'pagedown': return at + size;
      case 'home': case 'g': return 0;
      case 'end': case 'G': return last;
      default: return null;
    }
  };
  if (detail) {
    if (event.key === 'backspace' || event.key === 'left' || event.key === 'b') return { post: { open: '' }, view: { ...view, open: '', scroll: 0 } };
    const last = Math.max(0, detail.agents.length - detailPage);
    const to = by(event.key, detailPage, view.scroll, last);
    return to === null ? view : { ...view, scroll: Math.max(0, Math.min(last, to)) };
  }
  if (event.key === 'return' || event.key === 'enter') {
    const row = props.rows[Math.min(view.cursor, props.rows.length - 1)];
    return row ? { post: { open: row.key }, view: { ...view, open: row.key, scroll: 0 } } : view;
  }
  const last = Math.max(0, props.rows.length - 1);
  const to = by(event.key, page, view.cursor, last);
  if (to === null) return view;
  const cursor = Math.max(0, Math.min(last, to));
  return { ...view, cursor, top: topFor(view.top, cursor, page, props.rows.length) };
}

/** The open flight's detail when the props hold it; a key the props lack (not delivered yet, or gone on a rescan)
 * leaves the list drawn and its keys live. */
function shownDetail(view: View, props: Props): Detail | null {
  return view.open && props.detail && props.detail.key === view.open ? props.detail : null;
}

export default function FlightsSurface(props: Props, surface: ClientSurface<View>): RenderElement {
  const { Box, Text } = surface.elements;
  const size = { columns: surface.columns || FIRST_SIZE.columns, rows: surface.rows || FIRST_SIZE.rows };
  const view: View = surface.state ?? { cursor: 0, top: 0, open: '', scroll: 0 };
  const status = (props.loading ? 1 : 0) + (props.error ? 1 : 0);
  const page = Math.max(1, size.rows - LIST_CHROME - status);
  const detail = shownDetail(view, props);
  // The detail's frame: title, facts, blank, header, rule, blank, price lines, status lines, key line.
  const detailPage = detail ? Math.max(1, size.rows - (6 + detail.facts.length + detail.lines.length + status)) : 1;
  surface.onKey((event: ClientKeyEvent) => {
    const now = surface.state ?? view;
    const next = step(now, props, event, page, detailPage);
    if ('post' in next) { surface.post(next.post as any); if (next.view !== now) surface.setState(next.view); return; }
    if (next !== now) surface.setState(next);
  });
  const line = (children: any, extra: object = {}) => Text({ wrap: 'truncate-end', ...extra, children });
  const title = (text: string, status = '') => Box({ flexDirection: 'row', children: [
    line(`✈ ${text}`, { bold: true, color: 'claude' }),
    ...(status ? [line(`  ${status}`, { bold: true, color: STATUS_COLOR[status] ?? 'inactive' })] : []),
  ] });
  const busy = props.loading ? line(props.rows.length ? 'rescanning…' : 'scanning the transcripts… a first scan reads every flight once', { color: 'warning' }) : null;
  const failed = props.error ? line(`the scan failed: ${props.error}`, { color: 'error' }) : null;

  if (detail) {
    const d = detail;
    const scroll = Math.max(0, Math.min(view.scroll, d.agents.length - detailPage));
    const w = widths(d.header, d.agents, NAME_MAX);
    const cellsLine = (cells: string[], extra: object) => line(cells.map((cell, i) => fit(cell, w[i] ?? 0, AGENT_RIGHT.has(i))).join('  '), extra);
    const label = Math.max(...d.facts.map(([name]) => name.length), ...d.lines.map(([name]) => name.length));
    return Box({ flexDirection: 'column', children: [
      title(d.title, d.status),
      ...d.facts.map(([name, value]) => line(`${name.padEnd(label)}  ${value}`, { dimColor: name === 'repo' })),
      line(' '),
      cellsLine(d.header, { bold: true }),
      line('─'.repeat(Math.min(size.columns, w.reduce((a, b) => a + b + 2, -2))), { dimColor: true }),
      ...d.agents.slice(scroll, scroll + detailPage).map((cells) => cellsLine(cells, {})),
      line(' '),
      ...d.lines.map(([name, amount, note]) => line(`${name.padEnd(label)}  ${amount.padStart(10)}  ${note}`, name === 'total' ? { bold: true, color: 'warning' } : {})),
      ...(busy ? [busy] : []), ...(failed ? [failed] : []),
      line(d.agents.length > detailPage ? `${KEYS_DETAIL} · agents ${scroll + 1}-${Math.min(d.agents.length, scroll + detailPage)} of ${d.agents.length}` : KEYS_DETAIL, { dimColor: true }),
    ] });
  }

  const rows = props.rows;
  const w = widths(LIST_HEADER, rows.map((row) => row.cells), NAME_MAX);
  const cellsOf = (cells: string[]) => cells.map((cell, i) => fit(cell, w[i] ?? 0, LIST_RIGHT.has(i)));
  const cursor = Math.min(view.cursor, Math.max(0, rows.length - 1));
  const top = topFor(view.top, cursor, page, rows.length);
  const shown = rows.slice(top, top + page);
  return Box({ flexDirection: 'column', children: [
    title('flights'),
    line(props.note ? `${props.note} · all flights ${props.total}` : ' ', { dimColor: true }),
    ...(busy ? [busy] : []), ...(failed ? [failed] : []),
    line(`  ${cellsOf(LIST_HEADER).join('  ')}`, { bold: true }),
    line('─'.repeat(Math.min(size.columns, w.reduce((a, b) => a + b + 2, 0))), { dimColor: true }),
    ...(rows.length === 0 && !props.loading && !props.error ? [line('no flights found in the transcripts', { dimColor: true })] : []),
    ...shown.map((row, i) => {
      const at = top + i === cursor;
      const cells = cellsOf(row.cells);
      return Box({ flexDirection: 'row', children: [
        line(`${at ? '›' : ' '} ${cells.slice(0, 3).join('  ')}  `, { inverse: at, bold: at }),
        line(cells[3], { inverse: at, color: STATUS_COLOR[row.status] ?? 'inactive' }),
        line(`  ${cells[4]}  `, { inverse: at }),
        line(cells[5], { inverse: at, color: 'warning' }),
      ] });
    }),
    line(KEYS_LIST, { dimColor: true }),
  ] });
}
