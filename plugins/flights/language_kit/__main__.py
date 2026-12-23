"""The door's commands: python3 -I -B {plugin}/language_kit VERB …; each prints its answer, what it says beside it goes to stderr.

  definitions [--kit KIT.json] FILE…   JSON {file: [{name, kind, first, last}]}, lines from 1
  paths [--kit KIT.json] ROOT          JSON {path: {language, test, generated, code}} of the tracked files, the kit's alone with one
  missing ROOT                         JSON {missing: [{language, endings, files, kit}], left_out: [{kit, reason}]}
  sample ROOT ENDING…                  JSON: the files to write a kit from and to prove it on, and the key to fill in
  score KIT.json KEY.json ROOT         the kit held against the key, beside it what the general patterns reach alone; writes the
                                       score into a kit that reaches the bar, then lists over all the language's files what to
                                       look at. A key entry {"generated": true} marks a file a tool wrote

Exit 0; 1 with FAILED, KEY WRONG or NOT PROVEN and the reason; 2 for a call that is none of these."""
import json
import os
import sys

if __name__ == "__main__":  # isolated mode puts this folder alone on sys.path; the package is imported from its parent
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import language_kit  # noqa: E402
from language_kit import find, kit, sample, score  # noqa: E402


def lines_of(path, most=-1):
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read(most).split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def reading(given):
    """`root` → its Languages, the given kit before the others; one for each root."""
    kept = {}

    def of(root):
        if root not in kept:
            kept[root] = language_kit.Languages(root, given)
        return kept[root]
    return of, kept


def definitions(given, files):
    of, kept = reading(given)
    out = {}
    for file in files:
        root = find.top(file)
        path = os.path.relpath(os.path.realpath(file), root)
        out[file] = [{"name": one.name, "kind": one.kind, "first": one.first + 1, "last": one.last + 1}
                     for one in of(root).definitions(path, lines_of(file))]
    return out, kept.values()


def paths(given, root):
    of, kept = reading(given)
    languages, out = of(root), {}
    for path in find.tracked(root):
        named = languages.kit(path)
        if given and named is not given or not os.path.isfile(os.path.join(root, path)):
            continue
        language = named.language if named else find.language(path) or find.unknown(find.ending(path))
        if language and (given or languages.is_code(path)):
            head = "\n".join(lines_of(os.path.join(root, path), sample.HEAD))
            out[path] = {"language": language, "test": languages.is_test(path), "generated": languages.is_generated(path, head),
                         "code": languages.is_code(path)}
    return out, kept.values()


def is_kit_used(given, read):
    """A kit that failed on a file was left out, and another answered in its place: no answer of the kit's."""
    for languages in read:
        if given and given not in languages.kits:
            raise kit.KitError(f"the kit cannot be used: {languages.left_out[-1][1]}")


def main(argv):
    verb, args = (argv or [""])[0], argv[1:]
    given = None
    try:
        if args[:1] == ["--kit"] and verb in ("definitions", "paths") and len(args) > 2:
            given, args = kit.load(args[1]), args[2:]
        if any(arg.startswith("-") for arg in args):
            verb = ""
        if verb == "definitions" and args or verb == "paths" and len(args) == 1:
            said, read = definitions(given, args) if verb == "definitions" else paths(given, os.path.realpath(args[0]))
            is_kit_used(given, read)
            print(json.dumps(said, indent=1))
            for note in dict.fromkeys(note for languages in read for note in languages.notes()):
                print(note, file=sys.stderr)
        elif verb == "missing" and len(args) == 1:
            languages = language_kit.Languages(args[0])
            print(json.dumps({"missing": languages.missing(), "left_out": [{"kit": file, "reason": why} for file, why in languages.left_out]}, indent=1))
        elif verb == "sample" and len(args) > 1 and all(kit.ENDING.fullmatch(one) for one in args[1:]):
            print(json.dumps(sample.told(os.path.realpath(args[0]), args[1:]), indent=1, ensure_ascii=False))
        elif verb == "score" and len(args) == 3:
            said, is_proven = score.score(args[0], args[1], os.path.realpath(args[2]), language_kit.Languages)
            print("\n".join(said))
            return 0 if is_proven else 1
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except score.KeyWrong as error:
        print(f"KEY WRONG\n{error}")
        return 1
    except (ValueError, OSError) as error:
        print(f"FAILED {verb}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
