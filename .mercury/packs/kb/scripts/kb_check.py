"""Mechanical checks of a project knowledge base laid out by the kb pack conventions (Mercury #736).

Usage: python kb_check.py [KB_ROOT] [--warn-uncited-evidence EVIDENCE RULES DECISIONS]
Exit codes: 0 no problem, 1 problems found, 2 invalid input.

The conventions are in ../docs/kb-conventions.md. This script checks only what can be decided from the files:
every directory has a README index; the KB root holds no document besides that README; each document in a
directory is listed in that index (a table with a status column) as current or draft; there is no archive
directory; numbered names (00-, 01-, ...) do not repeat within a directory; inline Markdown links and wikilinks reach existing files.
Reference-style links are not checked. Whether a rule is right is left to review.
"""
import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

STATUSES = {"current": "current", "现行": "current", "draft": "draft", "草稿": "draft"}
STATUS_HEADERS = {"status", "状态"}
ARCHIVE = re.compile(r"^(\d+[-_]|_)?(archive|archived|history)$", re.I)
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
NUMBERED = re.compile(r"^(?!\d{4}-\d{2}-\d{2}-)(\d+)-")
# Look ahead so a linked image contributes both its target and the outer link.
LINK = re.compile(r"(?=\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*"
                  r"(<[^<>]+>|(?:[^()\s<>]|\([^()\s]*\))+)"
                  r"""(?:\s+(?:"[^"]*"|'[^']*'))?\s*\))""")
QUOTE = re.compile(r"(?: {0,3}> ?)*")
LINE_BLOCK = re.compile(r"\s*(?:#{1,6}\s|\|)")  # check headings and table rows individually
BLOCK_START = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")  # list item
INLINE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)|\\[\\<`]|<!--.*?-->", re.S)
WIKILINK = re.compile(r"!?\[\[([^\]|#^]*)(?:[#^][^\]|]*)?(?:\|[^\]]*)?\]\]")


def prose_lines(text, keep_code=False):
    """Skip comments and fenced code. Keep inline code only for table cells."""
    def replace(m):
        return m[0] if m[0].startswith("\\") or (m[1] and keep_code) else "\n" * m[0].count("\n")

    fence = None  # the opening fence: a block closes only on the same character, at least as long, and nothing after
    # Code spans and comments can cross soft breaks, but not the end of their paragraph.
    comment, paragraph, depth, single = False, [], 0, False
    for line in text.splitlines() + [""]:
        prefix = QUOTE.match(line)[0]
        content, level = line[len(prefix):], prefix.count(">")
        opens = not fence and re.match(r" {0,3}<!--", content)
        if paragraph and (level != depth or not content.strip() or FENCE.match(content) or opens
                          or BLOCK_START.match(content) or single or LINE_BLOCK.match(content)):
            yield from INLINE.sub(replace, "\n".join(paragraph)).split("\n")
            paragraph.clear()
        if level < depth:
            comment = False  # a comment ends with its quote
        if not comment:  # Quote markers inside an open comment are literal text.
            depth, single = level, bool(LINE_BLOCK.match(content))
        if comment or opens:  # a comment that starts a line hides everything up to its end
            _, end, line = line.partition("-->")
            comment = not end
            if comment:
                continue
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line[m.end():].strip():
                fence = None
        elif m:
            fence = m.group(1)
        elif line.strip():
            paragraph.append(line)
        else:
            yield line


def links(text):
    """Local Markdown link targets, without anchors."""
    out = []
    for line in prose_lines(text):
        for target in LINK.findall(line):
            target = target.strip("<>")
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue
            target = unquote(re.split(r"[#?]", target, maxsplit=1)[0])
            if target:
                out.append(target)
    return out


def wikilinks(text):
    """Wikilink targets ([[target#heading|alias]], ![[embed]]), without heading or alias.
    In a table the alias bar is escaped ([[note\\|alias]]), which leaves a trailing backslash on the target."""
    return [t.strip().rstrip("\\").strip() for line in prose_lines(text) for t in WIKILINK.findall(line)
            if t.strip().rstrip("\\").strip()]


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def plain(cell):
    return re.sub(r"[`*_]", "", cell).strip().lower()


def index_rows(text):
    """Rows of the index tables in a README (tables with a status column): (first-cell targets, status)."""
    rows, header = [], None
    for line in prose_lines(text, keep_code=True):
        if not line.lstrip().startswith("|"):
            header = None
            continue
        row = cells(line)
        if header is None:
            header = [plain(c) for c in row]
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in row if c) or not STATUS_HEADERS & set(header):
            continue
        status = next((row[i] for i, h in enumerate(header) if h in STATUS_HEADERS and i < len(row)), "")
        rows.append((links(row[0]), plain(status)))
    return rows


def exists_exactly(path):
    """Exists with the same letter case in its file name, as Linux and GitHub see it (Windows ignores case).
    Only the last component's case is compared; on Linux exists() already compares every component."""
    # Compare the link as written: Path.resolve() on Windows already returns the case found on disk.
    path = Path(os.path.normpath(path))
    if path.name in ("", ".", ".."):
        return path.exists()
    return path.exists() and path.name in {c.name for c in path.parent.iterdir()}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # file names may be Chinese; a GBK console must not fail
    parser = argparse.ArgumentParser(description="Check a Mercury knowledge base.")
    parser.add_argument("root", nargs="?", default="docs", type=Path)
    parser.add_argument("--warn-uncited-evidence", nargs=3, metavar=("EVIDENCE", "RULES", "DECISIONS"),
                        help="warn about uncited evidence in these KB-relative directories")
    args = parser.parse_args(argv[1:])
    root = args.root
    if not root.is_dir():
        print(f"kb-check: {root} is not a directory", file=sys.stderr)
        return 2
    root = root.resolve()
    problems, targets_by_doc = [], {}
    rel = lambda p: p.relative_to(root).as_posix() or "."
    hidden = lambda p: any(part.startswith(".") for part in p.relative_to(root).parts)

    def read(path):
        try:
            text = path.read_text(encoding="utf-8")
            targets_by_doc[path] = links(text), wikilinks(text)
            return text
        except (OSError, UnicodeDecodeError) as error:
            problems.append(f"{rel(path)}: cannot be read as UTF-8 text ({type(error).__name__})")
            return None

    entries = [p for p in root.rglob("*") if not hidden(p)]
    dirs = [root] + sorted(p for p in entries if p.is_dir())
    by_name = {}
    for f in filter(Path.is_file, entries):
        by_name.setdefault(f.name.lower(), []).append(f)
        if f.suffix.lower() == ".md":
            by_name.setdefault(f.stem.lower(), []).append(f)
    current = set()
    documents = 0
    for d in dirs:
        if ARCHIVE.match(d.name):
            problems.append(f"{rel(d)}: archive directory; delete outdated material instead (Git history keeps it)")
        children = [c for c in d.iterdir() if not c.name.startswith(".")]
        seen = {}
        for c in children:
            m = NUMBERED.match(c.name)
            if m:
                seen.setdefault(int(m.group(1)), []).append(c.name)
        for number, names in sorted(seen.items()):
            if len(names) > 1:
                problems.append(f"{rel(d)}: numbered names repeat {number:02d}: {', '.join(sorted(names))}")
        readme = d / "README.md"
        if not readme.is_file():
            problems.append(f"{rel(d)}: no README.md index")
            continue
        text = read(readme)
        if text is None:
            continue
        listed, linked = set(), {(d / t).resolve() for t in targets_by_doc[readme][0]}
        for targets, status in index_rows(text):
            for t in targets[:1]:
                path = (d / t).resolve()
                if not exists_exactly(d / t) or path.parent != d or path.suffix.lower() != ".md" or path == readme:
                    continue
                listed.add(path)
                if STATUSES.get(status) == "current":
                    current.add(path)
                if status not in STATUSES:
                    problems.append(f"{rel(readme)}: {path.name} has status {status or 'none'}; "
                                    "use current or draft, and delete what is outdated")
        for c in children:
            if c.is_file() and c.suffix.lower() == ".md" and c.name != "README.md":
                documents += 1
                if d == root:
                    problems.append(f"{c.name}: the KB root holds only the entry README; move it into a directory")
                elif c.resolve() not in listed:
                    problems.append(f"{rel(readme)}: {c.name} is not listed in the index")
                read(c)
            elif c.is_dir() and not ({c.resolve(), (c / "README.md").resolve()} & linked):
                problems.append(f"{rel(readme)}: subdirectory {c.name}/ is not linked")
    evidence, sources, cited = set(), set(), set()
    if args.warn_uncited_evidence:
        trees = [(root / name).resolve() for name in args.warn_uncited_evidence]
        if any(path not in dirs or path == root or set(trees) & set(path.parents) for path in trees) or len(set(trees)) < 3:
            print("kb-check: warning: citation check skipped. Specify three separate directories under the KB root.")
        else:
            evidence_dir, rules, decisions = trees
            evidence = {doc for doc in targets_by_doc if doc.name != "README.md" and evidence_dir in doc.parents}
            sources = {doc for doc in current if rules in doc.parents or decisions in doc.parents}
    for doc, (markdown, wiki) in targets_by_doc.items():
        for t in markdown:
            if t.startswith("/"):
                problems.append(f"{rel(doc)}: link {t} starts with /; write it relative to the document")
            elif not exists_exactly(doc.parent / t):
                problems.append(f"{rel(doc)}: link to missing {t}")
            elif doc in sources:
                cited.add((doc.parent / t).resolve())
        for t in wiki:
            # Obsidian: a path from the vault root, else from the note's folder; a bare name matches a file of that
            # name anywhere (letter case ignored; with several, Obsidian picks one, so any match passes).
            names = (t, t + ".md") if Path(t).suffix else (t + ".md",)
            target = next((base / n for n in names for base in (root, doc.parent) if exists_exactly(base / n)), None)
            matches = by_name.get(t.lower(), []) if "/" not in t else []
            if target is None and not matches:
                problems.append(f"{rel(doc)}: wikilink to missing [[{t}]]")
            elif doc in sources and (target is not None or len(matches) == 1):
                cited.add((target or matches[0]).resolve())
    for doc in sorted(evidence - cited):
        print(f"kb-check: warning: {rel(doc)}: link it from a current rule or decision, "
              "or remove it and cite a fixed commit.")
    for p in problems:
        print(p)
    if problems:
        print(f"kb-check: {len(problems)} problem(s)")
        return 1
    print(f"kb-check: OK ({documents} document(s) in {len(dirs)} director(ies))")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
