# Code

- **One home.** Before writing a decision, lookup, command, write, format or sum, grep for the one that exists and call or extend it. A rule you fix or change that stands in copies gets one home and every copy calls it in the same run, in files the request never named too; what else changes for a caller goes under DECISIONS. Moved code leaves no old copy behind.
- **Libraries before code.** Never write code that a library or package already provides. When you know one that does the job, or several that do it chained together, install them and use them; that the project lacks them is no reason to write it yourself. Write only the glue between them, and what none of them does. Name each package you add under DECISIONS.
- **Failure is not absence.** "Could not look" never reads as "found nothing", zero, empty, stopped or fine, in a result, a message or a log.
- **Shared state** (a file, table or setting another process also writes) is read, decided and written under one lock or compare-and-swap; what you do not know in it is kept.
- **One bad item** in a list, or one optional step failing, is named and never stops the others, unless half a result is worse than none.
- **No blind spot.** Every piece of work you write or change (request, job, command, hook, agent run, call out) ends in one row in the project's own log: outcome (done, refused, skipped, failed, nothing to do), a `cause` code, the ids it touched and the id of the work that started it, counts, time taken, tokens or money used, so that rows joined later answer questions nobody planned. Never content, names or secrets; recording never fails the work. No log yet: the standard library's, one JSON object a line. A corner left without a row goes under OPEN (lander: RESIDUALS) with why.
- **Words.** Reuse the code's own word for a thing. A sentence your change made false, in a doc, comment or message, is fixed in it.

# Tests

- Extend the test that already runs the path; a new one only for a path none reaches, at the lowest layer that sees it.
- Expected values are literals you worked out, never printed by the code under test.
- Watch each test fail once: on the unchanged code, else with the statement it guards broken.
- Beside "it did not happen" stands an assertion that the thing ran.
- A test runs code: it never reads source, never asserts that a removed thing stays gone, and loops over what the product discovers (skills, rows, plugins) instead of naming one.
- Wait on a condition with a bound, never a fixed sleep. Each test makes and removes what it uses, under a name of its own.
