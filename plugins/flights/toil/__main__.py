"""The package's commands: python3 -I -B {plugin}/toil VERB …

  survey ROOT [--since 14d] [--runs 40] [--agents flights] [--into FOLDER]
                        find the project's sub-agent runs, pick the dear ones, write their digests and batches;
                        --agents is `flights`, `all` or agent types with commas between them
  rows BATCH [RUN]      the runs of a study's batches/ file and where each stands; with RUN, one of them, check its
                        rows/RUN.jsonl: BAD lines, else OK n
  price STUDY [--page N] [--totals]  every row with its dollars and seconds, into priced.json
  chores STUDY          check chores.json and print what each chore would save
  brief STUDY CHORE ROOT        the builder's brief for one chore
  report ROOT [--since 30d]     the project's tools and what runs cost before and after them

Exit 0; 1 when it could not do it or a check found faults; 2 for a call that is none of these."""
import argparse
import os
import re
import sys

if __name__ == "__main__":  # isolated mode puts this folder alone on sys.path; the package is imported from its parent
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def above_zero(text):
    number = int(text)
    if number < 1:
        raise ValueError(text)
    return number


def span(text):
    """`14d` or `6h` as (seconds, the text)."""
    found = re.fullmatch(r"([1-9]\d*)([dh])", text)
    if not found:
        raise ValueError(text)
    return int(found[1]) * (86400 if found[2] == "d" else 3600), text


def call():
    parser = argparse.ArgumentParser(prog="toil", usage=__doc__, add_help=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb, words in (("survey", ("root",)), ("rows", ("batch",)), ("price", ("study",)), ("chores", ("study",)),
                        ("brief", ("study", "chore", "root")), ("report", ("root",))):
        one = verbs.add_parser(verb, usage=__doc__, add_help=False)
        for word in words:
            one.add_argument(word)
        if verb == "rows":
            one.add_argument("run", nargs="?")
        if verb == "survey":
            one.add_argument("--since", type=span, default=span("14d"))
            one.add_argument("--runs", type=above_zero, default=40)
            one.add_argument("--agents", default="flights")
            one.add_argument("--into")
        if verb == "price":
            one.add_argument("--page", type=above_zero, default=1)
            one.add_argument("--totals", action="store_true")
        if verb == "report":
            one.add_argument("--since", type=span, default=span("30d"))
    return parser


def main(argv):
    asked = call().parse_args(argv)
    from toil.study import Fault

    try:
        # Each verb's file is read when it is asked for: one that fails to load takes no other with it.
        if asked.verb == "survey":
            from toil import survey
            return survey.run(asked.root, asked.since, asked.runs, asked.agents, asked.into)
        if asked.verb == "rows":
            from toil import rows
            return rows.run(asked.batch, asked.run)
        if asked.verb == "price":
            from toil import pricing
            return pricing.run(asked.study, asked.page, asked.totals)
        if asked.verb == "chores":
            from toil import chores
            return chores.run(asked.study)
        if asked.verb == "brief":
            from toil import brief
            return brief.run(asked.study, asked.chore, asked.root)
        from toil import report
        return report.run(asked.root, asked.since)
    except (Fault, OSError, ValueError) as error:
        print(f"FAILED {asked.verb}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
