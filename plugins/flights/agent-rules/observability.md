# Observability: no blind spot

Binds every agent writing code.

- Signals (logs, metrics, outcomes) are part of every task, never an unasked feature: every corner you write or change records each piece of work's start and end (request, job, command, hook, agent run), call out, call in, state change, decision branch, retry, skip, refusal, failure, and what it used (time, LLM tokens, money, units, sizes).
- Measure: joined and aggregated, they answer what happened, to which one, since when, how often, how long, at what cost, and questions nobody planned; a signal joining with nothing is a gap.
- Each kind (log, error, outcome, usage, measure) goes through the project's own door, fields, levels, logging rule; no door: one small module on the standard or already used logging library, one structured record per line to a rotated file the project owns, never a new service or dependency.
- Same names, types, units everywhere: `ts` (UTC), `id`, `parent_id`, `op` (`invoice.send`, never interpolated), `part`, `outcome`, `cause`, `dur_ms`, `version`, `{record}_id`; an existing door keeps its own.
- One `id`: born at the first entry, bound once, carried over every boundary (header, queue, job row, child process), kept by a retry.
- Work ends in one `outcome`, `done|refused|failed|cut`, plus a `cause` code from a closed list; a start without an end reads as lost.
- Keep single rows; totals are computed from them, never the only record.
- Unread or unmeasured is recorded as such, never as zero, empty or healthy.
- Log an error once, where handled, with its stack.
- Recording never delays or fails the work; its drops are counted.
- Record ids, codes, counts, lengths; never content, names, addresses, prompts, credentials, in error texts too.
- No flood: a tight loop or lasting condition gives one row with counts, each piece of work still its end row; high-volume detail at `debug`.
- A program whose stdout is its answer logs elsewhere.
- Seen, not assumed: run the path once, read its signal at its destination.
- Return, under `OPEN`, `OUTSIDE` or a lander's `RESIDUALS`: each corner of the change without a signal and why; each blind spot met outside the task's files, never edited.
