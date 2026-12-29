import type { EngineInterface, Register } from 'claude-code';
import { offerPanel, registerPanel } from './flights-panel.ts';
import { offerOpenFlights, registerOpenFlights } from './open-flights.ts';
import { offerReview, registerReview } from './review.ts';
import { offerScout, registerScout } from './scout.ts';
import { logRow } from './plugin-log.ts';
import { offerWait4Min, registerWait4Min } from './wait-4-min.ts';

// The one hooks module Claude Code takes from a plugin, with its one `session.start`: the `/flights` panel, the main chat's and speccer's `open-flights` tool, the builders' `scout` tool, the lander's and reviewer's `review` tool, and the `wait-4-min` tool of the builders and the lander.
/** Offers the panel and every tool; false where Claude Code has no session bound, said in one row. */
async function offerAll($: EngineInterface): Promise<boolean> {
  const bound = [await offerPanel($), await offerOpenFlights($), await offerScout($), await offerReview($), await offerWait4Min($)].every(Boolean);
  if (!bound) void logRow($, 'warning', 'registration-waits', 'no session is bound yet (the chat is starting or leaving): /flights and the tools are offered at the next prompt');
  return bound;
}

export const register: Register = (on) => {
  let waits = false;
  on('session.start', async ($, e, next) => {
    waits = !(await offerAll($));
    return next(e);
  });
  // A typed prompt proves a bound session: what the start could not offer is offered before the turn lists its tools.
  on('prompt.submit', async ($, e, next) => {
    if (waits) waits = !(await offerAll($));
    return next(e);
  });
  registerPanel(on);
  registerOpenFlights(on);
  registerScout(on);
  registerReview(on);
  registerWait4Min(on);
};
