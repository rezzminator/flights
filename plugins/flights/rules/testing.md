---
visible-to:
  include: ["main", "flights:foreman", "flights:foreman-sonnet", "flights:lander", "flights:speccer"]
---

# Tests: the fewest that reach the most

Binds every agent writing tests.

- Extend before adding: new behavior or failure = table row or assertion in the existing test driving its path; tests differing only in a literal = one table-driven test; new test needs a path no test reaches, new test file a source file with none.
- Test each decision once, at the lowest layer seeing it; no process boot for what a unit call proves.
- Assert the exact value telling correct from broken (whole string or parsed field, never substring, existence, truthiness, bare length, status or exit code), expected as a literal, fixture or golden, never computed by the code under test.
- Name no entity the product reads from a directory, registry or manifest outside the code under test (skill, command, agent, rule, plugin, template, row): enumerate that input, never the code's output, asserting it non-empty and each member; a fixture-created name stays literal.
- Watch every test fail once: a regression on unfixed code, else by breaking one statement it guards.
- A fixture never performs a step the code under test owns; fakes and recordings enter through the one seam production calls.
- An absence assertion sits beside a presence one proving the subject ran.
- Pin a fixed user-visible failure in the existing test of the surface the user saw (round trip, not parser); an escaped bug adds assertions to the test that ran its path blind.
- A test runs code, never reads source as its subject or asserts a removed thing stays absent.
- Test a guard both ways, a bound at the boundary and one step either side.
- Poll a named condition, bounded; never a fixed sleep or wait.
- A test owns every resource it touches under a run-unique name, removes it on exit, filters shared-state reads by its own id.
- Test changes stay inside the code change's blast radius; delete a suite before writing its replacement.
- A failing assertion prints expected, actual, path of any artifact read.
- A missing dependency or credential is an error, never a skip; fix flaky tests, never retry or quarantine.
- Names: domain words, never a bug id, date or "case N".
