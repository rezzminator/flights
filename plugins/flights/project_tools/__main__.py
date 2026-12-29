"""The verbs, run as python3 -I -B {plugin}/project_tools VERB:

  prove ROOT NAME [--held FILE]   whether the tool may be used: PROVEN, or its faults and NOT PROVEN; writes its proof.json
                                   on stderr: progress; UNOBSERVED and GROUP lines say what was not seen or not spoiled one by one
                                   DISPUTED: a held case and the tool differ; exit 2 until the witness beside it settles it
                                   a tool with a suites.json (suites.md says how) is the project's test tool: its runner and tool.json are
                                   written first, then its suites run whole and on code broken on purpose; TIME and SLOWEST lines
  list ROOT                       the proven tools, each other one with why, the guard when it is not the current one;
                                   STALE: what in the project the test tool no longer fits
  place ROOT                      writes or updates the guard, says which
  hook                            answers a SubagentStart payload on stdin

Exit 0; 1 not proven, or not placed; 2 for a wrong call, or when it could not look."""
import os
import sys

sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import project_home  # noqa: E402


def listed(root):
    from project_tools import place, suites_contract
    from project_tools.guard import Project, Refused, short

    project = Project(project_home.tracked(root))
    names = sorted(os.listdir(project.tools)) if os.path.lexists(project.tools) else []
    for name in names:
        try:
            tool, _ = project.proven(name)
            print(f"- {short(tool.get('use'))}: {short(tool.get('says'))}")
        except Refused as error:
            print(f"LEFT OUT {name}: {error}")
        if os.path.isfile(os.path.join(project.tools, name, suites_contract.FILE)):
            try:
                print("".join(f"STALE {name}: {line}\n" for line in suites_contract.stale(project, name)), end="")
            except Refused as error:
                print(f"STALE {name}: {error}")
    print(f"{len(names)} tools in {project.tools}")
    why = place.behind(root)
    if why:
        print(f"GUARD: {why}: run `project_tools place`")
    return 0


def main(argv):
    verb, args = (argv or [""])[0], argv[1:]
    if verb == "hook" and not args:
        try:
            from project_tools import hook

            return hook.main(sys.stdin.buffer)
        except Exception as error:  # a hook never stops an agent
            print(f"flights: the project's tools are not told: {type(error).__name__}: {error}", file=sys.stderr)
            return 0
    held = args[3] if verb == "prove" and len(args) == 4 and args[2] == "--held" else None
    if (verb, len(args)) not in (("prove", 2), ("list", 1), ("place", 1)) and held is None:
        print(__doc__, file=sys.stderr)
        return 2
    if not os.path.isdir(args[0]):
        print(f"{args[0]} is no folder", file=sys.stderr)
        return 2
    try:
        if verb == "prove":
            from project_tools.prove import prove

            return prove(args[0], args[1], held)
        if verb == "list":
            return listed(args[0])
        from project_tools.place import place

        said, is_placed = place(args[0])
        print(said)
        return 0 if is_placed else 1
    except OSError as error:
        print(f"{verb} could not look: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
