"""project_tools: a project's own scripts, used only while they are provably right. `python3 -I -B {plugin}/project_tools VERB`.

- guard.py: the file copied into the project as `run`: runs a tool, or refuses; it imports nothing of the plugin.
- contract.py: what a tool's `tool.json` and its case files must hold.
- cases.py: the cases a tool is put to, its own and the held ones.
- dispute.py: a held case the tool answers otherwise, and the witness that says which of the two is wrong.
- prove.py: a tool put to its cases, whole and spoiled; writes `proof.json`.
- plan.py: what is spoiled for which case, files read alike as representatives.
- observe.py: what a tool's run read, seen with strace.
- place.py: the guard's copy in a project, written, updated, compared.
- hook.py: what the builders and the lander hear of the tools at their start.
- __main__.py: the verbs `prove`, `list`, `place`, `hook`.
"""
