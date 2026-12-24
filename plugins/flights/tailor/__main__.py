"""The package's commands: python3 -I -B {plugin}/tailor VERB ROOT …

  mine ROOT [--days 60] [--json]   which jobs the project's agents repeat, and what they cost
  jobs ROOT LANE                   cut the lane's past runs into jobs that can be done again
  replay ROOT LANE ARM [--practice|--held] [--sets 3] [--jobs ID,…] [--at-once 3] [--dry-run]
                                   do the jobs again by one arm, practice jobs when neither group is named; a run with a
                                   result that still stands is not run again; --dry-run prepares the first run alone, prints its command,
                                   names the other jobs, and pays nothing
  verdict ROOT LANE ARM            rule on the arm by its held jobs, and write the ruling into lane.json
  status ROOT                      a line per lane

Exit 0; 1 with FAILED and the reason, or when a run ended in an error; 2 for a call that is none of these."""
import argparse
import os
import sys

if __name__ == "__main__":  # isolated mode puts this folder alone on sys.path; the package is imported from its parent
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def above_zero(text):
    number = int(text)
    if number < 1:
        raise ValueError(text)
    return number


def call():
    parser = argparse.ArgumentParser(prog="tailor", usage=__doc__, add_help=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb, words in (("mine", ()), ("jobs", ("lane",)), ("replay", ("lane", "arm")), ("verdict", ("lane", "arm")), ("status", ())):
        one = verbs.add_parser(verb, usage=__doc__, add_help=False)
        for word in ("root", *words):
            one.add_argument(word)
        if verb == "mine":
            one.add_argument("--days", type=above_zero, default=60)
            one.add_argument("--json", action="store_true")
        if verb == "replay":
            group = one.add_mutually_exclusive_group()
            group.add_argument("--practice", dest="group", action="store_const", const="practice", default="practice")
            group.add_argument("--held", dest="group", action="store_const", const="held")
            one.add_argument("--sets", type=above_zero, default=3)
            one.add_argument("--jobs", type=lambda text: [one for one in text.split(",") if one])
            one.add_argument("--at-once", type=above_zero, default=3)
            one.add_argument("--dry-run", action="store_true")
    return parser


def main(argv):
    asked = call().parse_args(argv)
    try:
        # Each verb's file is read when it is asked for: one that fails to load takes no other with it.
        if asked.verb == "mine":
            from tailor import mine
            return mine.run(asked.root, asked.days, asked.json)
        if asked.verb == "jobs":
            from tailor import jobs
            return jobs.run(asked.root, asked.lane)
        if asked.verb == "replay":
            from tailor import replay
            return replay.run(asked.root, asked.lane, asked.arm, asked.group, asked.sets, asked.jobs, asked.at_once, asked.dry_run)
        from tailor import verdict
        return verdict.status(asked.root) if asked.verb == "status" else verdict.run(asked.root, asked.lane, asked.arm)
    except (ValueError, OSError) as error:
        print(f"FAILED {asked.verb}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
