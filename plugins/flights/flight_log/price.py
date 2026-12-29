"""The one price table and the one door that prices a model call: USD per million tokens, keyed by model id.

The numbers are Anthropic's first-party list prices as the claude-api skill bundled with Claude Code 2.1.337 states them
(its Current Models table, cached 2026-11-03, and the per-model cache-read prices it names); Opus 5.6 and Sonnet 5.6 as
Anthropic's pricing page states them (platform.claude.com/docs/en/about-claude/pricing.md, fetched 2026-12-21). Claude
Code gives a plugin only this session's own total (`$.session` cost), never a model's rates, so the table lives here. Cache
writes follow the API's multipliers on the input price: 1.25x for a five-minute write, 2x for an hour's. A model the table does not name
is unpriced, never $0: `call_usd` answers None and the panel says `unpriced`.
"""

from __future__ import annotations

import re

# model id: (input, output, cache read) in USD per million tokens.
PRICES = {
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-mythos-5-2": (8.00, 40.00, 0.20),
    "claude-fable-5-1": (10.00, 50.00, 0.25),
    "claude-mythos-5-1": (10.00, 50.00, 0.25),
    "claude-fable-5": (10.00, 50.00, 1.00),
    "claude-mythos-5": (10.00, 50.00, 1.00),
    "claude-opus-5-6": (4.00, 20.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    "claude-opus-4-7": (5.00, 25.00, 0.50),
    "claude-opus-4-6": (5.00, 25.00, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-sonnet-4-6": (3.00, 15.00, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.00, 5.00, 0.10),
}
# model id: (prompt tokens past which the long rates apply, the long rates). A prompt is a call's input, cache reads
# and cache writes together. The source names Haiku 5.5's long input and output rates only; its long cache read keeps
# the short rate's 0.1x of input.
LONG_PRICES = {
    "claude-haiku-5-5": (100_000, (0.50, 2.50, 0.05)),
}
WRITE_5M = 1.25
WRITE_1H = 2.0
# Fast mode bills twice the standard rates on every model that offers it.
FAST = 2.0
# A context-window tag (`[1m]`) or a snapshot date (`-20251001`) names the same priced model.
_SUFFIX = re.compile(r"(\[[^\]]*\]|-\d{8})$")


def model_key(model: str) -> str:
    """The table key a transcript's model id prices as."""
    key = model
    while True:
        bare = _SUFFIX.sub("", key)
        if bare == key:
            return key
        key = bare


# The model the scout and review tools ask (hooks/ask.ts), for a SPENT line that names the alias alone.
SPENT_MODEL = "claude-haiku-5-5"


def spent_usd(spent: list) -> float | None:
    """A reading tool's [model, input, cache write, cache read, output] totals over all its requests, priced at the short
    rates with five-minute writes: a total says nothing of one request's prompt, and theirs stay far below the long tier.
    None when the table does not price the model."""
    model, plain, written, cached, made = spent
    rates = PRICES.get(SPENT_MODEL if model == "haiku" else model_key(model))
    if rates is None:
        return None
    inp, out, read = rates
    return (plain * inp + written * inp * WRITE_5M + cached * read + made * out) / 1e6


def call_usd(model: str, tokens: list[int], fast: bool) -> float | None:
    """One call's price from its [input, output, cache read, cache write 5m, cache write 1h] tokens; None when the
    table does not price the model."""
    key = model_key(model)
    rates = PRICES.get(key)
    if rates is None:
        return None
    plain, made, cached, write_5m, write_1h = tokens
    long = LONG_PRICES.get(key)
    if long and plain + cached + write_5m + write_1h > long[0]:
        rates = long[1]
    inp, out, read = rates
    usd = (plain * inp + made * out + cached * read + write_5m * inp * WRITE_5M + write_1h * inp * WRITE_1H) / 1e6
    return usd * FAST if fast else usd
