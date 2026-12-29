"""A run's bill rebuilt request by request: each pays to read the context before it, to write what is new and for its
output. A stretch a tool takes over becomes one request, its call; what the stretch had put into the context is gone for
all later requests too."""
from __future__ import annotations

from flight_log import price

# What the one call costs: the answer read into the context, the call written by the model, the seconds it takes at most.
CALL_GROWS, CALL_OUT, CALL_SECONDS = 700, 250, 60
# A context this much smaller than the one before is a compaction.
COMPACTED = 0.7


def bill(requests: list, stretches: list[tuple[int, int]]) -> tuple[float, float]:
    """(dollars, seconds) of a run whose `requests` are `runs.json`'s, each stretch (first, last) replaced by one call.
    Request #0, the start context, is never replaced. A request without a price raises TypeError: ask before."""
    owner = {at: span for span in stretches for at in range(span[0], span[1] + 1)}
    total = seconds = context = before = 0.0
    done = set()
    for at, (plain, made, cached, write_5m, write_1h, fast, model, think, tools) in enumerate(requests):
        real, written = plain + cached + write_5m + write_1h, write_5m + write_1h
        dropped = real < before * COMPACTED
        new = real if at == 0 or dropped else max(0, real - before)
        if dropped:
            context = 0
        missed = written - new if at and not dropped else 0
        before = real
        span, took = owner.get(at), think + tools
        if span and at:
            if span in done:
                continue
            done.add(span)
            took = min(CALL_SECONDS, sum(one[7] + one[8] for one in requests[span[0]: span[1] + 1]))
            new, made, missed = CALL_GROWS, CALL_OUT, 0
        wrote = new + max(0, missed) * (context / max(1, real - new))
        read = max(0, context + new - wrote)
        hour = write_1h / written if written else 0
        total += price.call_usd(model, [0, made, read, wrote * (1 - hour), wrote * hour], bool(fast))
        context += new
        seconds += took
    return total, seconds
