import type { Register } from 'claude-code';
import { offerPanel, registerPanel } from './flights-panel.ts';
import { offerOpenFlights, registerOpenFlights } from './open-flights.ts';
import { offerReview, registerReview } from './review.ts';
import { offerScout, registerScout } from './scout.ts';
import { offerWait4Min, registerWait4Min } from './wait-4-min.ts';

// The one hooks module Claude Code takes from a plugin, with its one `session.start`: the `/flights` panel, the main chat's and speccer's `open-flights` tool, the builders' `scout` tool, the lander's and reviewer's `review` tool, and the `wait-4-min` tool of the builders and the lander.
export const register: Register = (on) => {
  on('session.start', async ($, e, next) => {
    await offerPanel($);
    await offerOpenFlights($);
    await offerScout($);
    await offerReview($);
    await offerWait4Min($);
    return next(e);
  });
  registerPanel(on);
  registerOpenFlights(on);
  registerScout(on);
  registerReview(on);
  registerWait4Min(on);
};
