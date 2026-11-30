---
visible-to:
  include: ["main", "flights:foreman", "flights:foreman-sonnet", "flights:lander", "flights:speccer"]
---

# Tests: the fewest that reach the most

Binds every agent writing tests.

- Extend before you add: a new behavior or failure → a table row or assertion in the existing test driving its path; tests differing only in a literal → one table-driven test; a new test needs a path no test reaches, a new test file a source file with none.
- Test each decision once, at the lowest layer that sees it; no process boot for what a unit call proves.
- Assert the exact value telling correct from broken (whole string or parsed field, never substring, existence, truthiness, bare length, status or exit code), expected as a literal, fixture or golden, never a value the code under test computed.
- Name no entity the product reads from a directory, registry or manifest outside the code under test (skill, command, agent, rule, plugin, template, row): enumerate that input, never the code's output, asserting it non-empty and each member; a name its fixture created stays a literal.
- Watch every test fail once: a regression on the unfixed code, else by breaking one statement it guards.
- A fixture never performs a step the code under test owns; fakes and recordings enter through the one seam production code calls.
- An absence assertion sits beside a presence assertion proving the subject ran.
- Pin a fixed user-visible failure in the existing test of the surface the user saw (the round trip, not the parser); an escaped bug grows the assertions of the test that ran its path blind.
- A test runs code, never reads source as its subject, never asserts something removed stays absent.
- Test a guard both ways, a bound at the boundary and one step either side.
- Poll a named condition, bounded; never a fixed sleep or wait.
- A test owns every resource it touches under a run-unique name, removes it on exit, and filters shared-state reads on an id it created.
- Test changes stay inside the code change's blast radius; delete a replaced suite before writing its replacement.
- A failing assertion prints expected, actual and the path of any artifact it read.
- A missing dependency or credential is an error, never a skip; fix a flaky test, never retry or quarantine it.
- Names are domain words, never a bug id, date or "case N".
