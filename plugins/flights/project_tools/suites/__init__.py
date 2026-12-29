"""suites: a project's tests, the fast way. `project_tools prove` copies this package whole into `tools/{name}/suites/`, beside the
`suites.json` that says what the project's suites are; there it stands without the plugin, over the project's guard.

- change.py: what changed, whose files these are, and how each suite is run for it.
- ask.py: one command of a suite run, its JUnit report read.
- __main__.py: the question and its answer: `run {name} [--base REV | PATH[::NAME] ... | --all [SUITE ...]]`.
"""
import os

if __package__ == "suites":  # in a project: the guard is the `run` beside `tools`
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader

    _place = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
    _loader = SourceFileLoader("guard", os.path.join(_place, "run"))
    guard = module_from_spec(spec_from_loader("guard", _loader))
    _loader.exec_module(guard)
else:
    from .. import guard  # noqa: F401
