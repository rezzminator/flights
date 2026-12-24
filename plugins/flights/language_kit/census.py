"""The languages a repository has a real share of and no kit for."""
import collections
import os

from . import find

# A language counts from this many files and this share of the code files on, or from MANY files whatever their share: a
# handful of files in another language is none. An ending nobody knows needs more files to be taken for a language.
FILES, SHARE, MANY, UNKNOWN = 5, .10, 200, 20  # an unknown ending counts by its share alone, never by MANY
NOTICE = ("Flights has no language kit for {language} ({files} code files here): its scout and review tools read that code with "
          "general patterns and miss definitions. Before the first foreman, lander or reviewer of a build here, spawn "
          "flights:kit-writer once with ROOT {root} and LANGUAGE {language} ({endings}); it writes {kit}. No build, no kit.")
LEFT_OUT = ("Flights leaves out its kit for {language} at {kit}: {reason}. Its tools read that language with general patterns; "
            "spawn flights:kit-writer again only when the user asks.")


def missing(languages, timeout=60, env=None):
    """[{language, endings, files, kit: the path its kit goes to}], the largest first, counted from the names git tracks: no
    file is read. ValueError when git cannot list them."""
    counted = collections.Counter(find.ending(path) for path in find.tracked(languages.root, timeout, env) if not find.VENDORED.search(path))
    known = {ending: kit for kit in reversed(languages.kits) for ending in kit.endings}
    listed, code = find.listed()[0], 0
    without = collections.defaultdict(dict)
    unknown = {}
    for ending, files in counted.items():
        if ending in known:
            code += 0 if known[ending].not_code else files
        elif ending in listed:
            code += files
            without[listed[ending]][ending] = files
        elif files >= UNKNOWN and find.unknown(ending):
            unknown[find.unknown(ending)] = {ending: files}
    rows = [(name, endings, code) for name, endings in without.items()]
    rows += [(name, endings, code + sum(endings.values())) for name, endings in unknown.items()]
    out = []
    for name, endings, of_all in rows:
        files = sum(endings.values())
        if files >= FILES and files >= SHARE * of_all or files >= MANY and name in without:
            out.append({"language": name, "endings": sorted(endings, key=lambda one: -endings[one]), "files": files,
                        "kit": find.new_file(languages.root, name)})
    return sorted(out, key=lambda row: (-row["files"], row["language"]))


def left_out(languages, kit):
    """Why the kit that stands at `kit` is left out; None when no file stands there or it was not."""
    return dict(languages.left_out).get(os.path.basename(kit)) if os.path.isfile(kit) else None


def notice(languages, timeout, env=None):
    """The line each missing language gives the main chat."""
    main = find.main_checkout(languages.root)
    out = []
    for row in missing(languages, timeout, env):
        reason = left_out(languages, row["kit"])
        out.append((LEFT_OUT if reason else NOTICE).format(root=main, reason=reason, **{**row, "endings": ", ".join(row["endings"])}))
    return out
