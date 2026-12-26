#!/usr/bin/env python3
"""Read-only inventory for an installed git-safe pack or the Mercury source checkout."""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import unicodedata

TASK_DIR = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
REPO = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
REFERENCE = re.compile(rf"({REPO})#([1-9][0-9]*)")
ORIGIN = re.compile(rf"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:|"
                    rf"ssh://git@ssh\.github\.com:443/)({REPO})", re.I)
OID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
PROTECTED = {"main", "master", "develop"}
GIT_OVERRIDES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE")
OPERATIONS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START", "rebase-apply", "rebase-merge", "sequencer")
RECENT = timedelta(days=7)
COMMAND_DEADLINE = float("inf")


class Unavailable(Exception):
    """The necessary evidence could not be obtained."""


def command(root, args, timeout=8, allowed=(0,), *, raw=False, input=None):
    timeout = min(timeout, COMMAND_DEADLINE - time.monotonic())
    if timeout <= 0:
        raise Unavailable("inventory deadline reached")
    try:
        result = subprocess.run(
            args, cwd=root, input=input, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding=None if raw else "utf-8", errors=None if raw else "surrogateescape", timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                 "GH_PROMPT_DISABLED": "1", "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Unavailable(f"{args[0]} unavailable or timed out") from exc
    if result.returncode not in allowed:
        raise Unavailable(f"{args[0]} exited {result.returncode}")
    return result


def git(root, *args, raw=False, input=None):
    return command(root, ["git", "--no-optional-locks", *args], raw=raw, input=input).stdout


def is_ancestor(root, old, new):
    if old == new:
        return True
    try:
        return command(
            root, ["git", "--no-optional-locks", "merge-base", "--is-ancestor", old, new],
            allowed=(0, 1),
        ).returncode == 0
    except Unavailable:
        return False


# Windows-only names in the stat module; the values are fixed by the Windows reparse tag definitions.
SYMLINK_TAG = getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C)


def blobs(path, oids):
    """Read the given blobs with one `git cat-file --batch` call; any missing or non-blob object is unavailable."""
    oids = sorted(set(oids))
    if not oids:
        return {}
    data = git(path, "cat-file", "--batch", raw=True, input="".join(f"{oid}\n" for oid in oids).encode("ascii"))
    found, offset = {}, 0
    for oid in oids:
        end = data.find(b"\n", offset)
        header = data[offset:end].split(b" ") if end >= 0 else []
        if len(header) != 3 or header[0] != oid.encode("ascii") or header[1] != b"blob" or not header[2].isdigit():
            raise Unavailable("could not read indexed symlink targets")
        start = end + 1
        offset = start + int(header[2])
        if data[offset:offset + 1] != b"\n":
            raise Unavailable("could not read indexed symlink targets")
        found[oid] = data[start:offset]
        offset += 1
    if offset != len(data):
        raise Unavailable("could not read indexed symlink targets")
    return found


def reparse(info):
    return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def metadata(path):
    """Return lstat without following symlinks, junctions or other reparse points."""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or reparse(info):
        raise Unavailable("linked or reparse path")
    return info


def normal_directory(path):
    return stat.S_ISDIR(metadata(path).st_mode) and path.resolve(strict=True) == path


def same_release_directory(registered, requested):
    """Windows path comparison folds case even in a case-sensitive directory."""
    if registered != requested:
        return False
    try:
        actual = metadata(registered)
        target = metadata(requested)
        return (stat.S_ISDIR(target.st_mode) and requested.resolve(strict=True) == requested
                and bool(actual.st_ino) and os.path.samestat(actual, target))
    except (OSError, RuntimeError, Unavailable):
        return False


def caller_inside_worktree(caller, worktree):
    try:
        current = caller.resolve(strict=True)
        return any(path.samefile(worktree) for path in (current, *current.parents))
    except (OSError, RuntimeError) as exc:
        raise Unavailable("cannot verify the caller's working directory") from exc


def object_file(path):
    try:
        if not stat.S_ISREG(metadata(path).st_mode):
            raise Unavailable("expected a regular JSON file")
        with path.open(encoding="utf-8-sig") as stream:
            value = json.load(stream)
    except (OSError, ValueError) as exc:
        raise Unavailable("unreadable JSON file") from exc
    if not isinstance(value, dict):
        raise Unavailable("expected a JSON object")
    return value


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (AttributeError, TypeError, ValueError):
        return None


def mtime(path):
    try:
        return datetime.fromtimestamp(path.lstat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return None


def worktrees(root):
    rows = []
    for record in git(root, "worktree", "list", "--porcelain", "-z").split("\0\0"):
        fields = dict(tuple(field.split(" ", 1)) if " " in field else (field, "")
                      for field in record.split("\0") if field)
        if "worktree" in fields:
            rows.append(fields)
    if not rows or "bare" in rows[0]:
        raise Unavailable("no main checkout")
    return rows


def last_changes(root, ref):
    try:
        lines = git(root, "reflog", "show", "--date=iso-strict", "--format=%H%x00%gD%x00%gs", ref).splitlines()
        if not lines:
            return None, None
        first_oid, _, first_subject = lines[-1].split("\0", 2)
        _, latest_selector, _ = lines[0].split("\0", 2)
        latest = latest_selector.rpartition("@{")[2].removesuffix("}")
        origin = first_oid if first_subject.startswith("branch: Created from ") else None
        return latest if timestamp(latest) else None, origin
    except (Unavailable, ValueError):
        return None, None


def submodule_name(name):
    """Decode a submodule path from the index. Windows cannot name a checkout whose path is not UTF-8."""
    decoded = index_name(name)
    if os.name == "nt" and decoded != name.decode("utf-8", "replace"):
        raise Unavailable("could not inspect a submodule path")
    return decoded


def dirty_status(root):
    # Status can miss changes hidden by index flags. -v lowercases assume-unchanged tags; S is skip-worktree.
    submodules = []
    for item in git(root, "ls-files", "-v", "--stage", "-z", raw=True).split(b"\0"):
        if item and item[0] in b"Sabcdefghijklmnopqrstuvwxyz":
            flag = {"S": "skip-worktree", "s": "assume-unchanged and skip-worktree"}.get(chr(item[0]), "assume-unchanged")
            raise Unavailable(f"worktree index has {flag} entries; cleanliness cannot be verified")
        if item[2:].startswith(b"160000 "):
            submodules.append(submodule_name(item.split(b"\t", 1)[1]))
    # Status also misses files in the directory of a submodule that is not checked out. Never look behind a link.
    for name in submodules:
        path = Path(root)
        try:
            for part in name.split("/"):
                path /= part
                metadata(path)
            if not os.path.lexists(path / ".git") and os.listdir(path):
                return "dirty"
        except (FileNotFoundError, NotADirectoryError):
            pass
        except (OSError, ValueError) as exc:
            raise Unavailable("could not inspect a submodule path") from exc
    # Ignore only the regenerable caches named in the worktree lifecycle guide.
    raw = git(root, "status", "--porcelain=v1", "-z", "--ignored=matching", "--untracked-files=all",
              "--ignore-submodules=none", "--no-renames")
    state = "clean"
    for item in raw.split("\0"):
        if not item:
            continue
        if not item.startswith("!! "):
            return "dirty"
        path = item[3:]
        cache_dir = path.endswith("/") and path.rstrip("/").rsplit("/", 1)[-1] in {"__pycache__", ".pytest_cache"}
        if not (cache_dir or path.endswith(".pyc")):
            state = "ignored"
    return state


def link_target(path):
    target = os.readlink(os.fsencode(path))
    if os.name == "nt":
        # Git for Windows reads the NT substitution path and normalizes prefixes and slashes.
        if target.startswith((b"\\\\?\\", b"\\??\\")):
            target = target[4:]
            if target[:4].upper() == b"UNC\\":
                target = b"\\\\" + target[4:]
        target = target.replace(b"\\", b"/")
        # Git for Windows can treat these symlink-tagged container volumes as directories.
        if target.startswith(b"/ContainerMappedDirectories/"):
            raise Unavailable("linked or reparse path")
    return target


def index_name(name):
    """Decode an index path for lookups; bytes that are not UTF-8 stay distinct instead of raising."""
    return name.decode("utf-8", "surrogateescape")


def fold(name):
    """Key for names a file system may treat as one: letter case and Unicode canonical form (NFC/NFD)."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def indexed_link(path, item, info, links, folded, listings=None):
    """Return the index entry for this on-disk link, allowing a case or Unicode-form difference the file system resolves."""
    key = os.fsencode(item.relative_to(path).as_posix())
    if key in links:
        return links[key]
    # A case-insensitive or normalizing file system can show a different case or Unicode form than the index.
    # Accept that only for a single fold-equal index entry that names this same directory entry: at each differing component the index
    # spelling must not be listed as an entry of its own (a hard link would be) and must resolve, without
    # following the final link, to the same object.
    candidates = folded.get(fold(index_name(key)), [])
    if len(candidates) != 1 or not info.st_ino:
        return None
    disk_parts = item.relative_to(path).parts
    index_parts = index_name(candidates[0]).split("/")
    if len(disk_parts) != len(index_parts):
        return None
    listings = {} if listings is None else listings  # One listing per parent directory within a scan.
    parent = path
    try:
        for disk, indexed in zip(disk_parts, index_parts):
            # Key by the exact string: Windows paths compare case-insensitively, but a directory can be case-sensitive.
            if disk != indexed and str(parent) not in listings:
                listings[str(parent)] = frozenset(os.listdir(parent))
            if disk != indexed and (indexed in listings[str(parent)] or not os.path.samestat(
                    (parent / disk).lstat(), (parent / indexed).lstat())):
                return None
            parent = parent / disk
        if not os.path.samestat(info, path.joinpath(*index_parts).lstat()):
            return None
    except (OSError, ValueError):
        return None
    return links[candidates[0]]


def check_worktree_paths(path):
    expires = min(time.monotonic() + 8, COMMAND_DEADLINE)
    # Use bytes: -z preserves path names as-is, including line breaks. Only a resolved
    # index entry of mode 120000 tracks a symlink, not a regular file at the same name.
    index = git(path, "ls-files", "--stage", "-z", raw=True).split(b"\0")
    links = {}
    submodules = []
    for line in index:
        if line.startswith(b"120000 "):
            spec, _, name = line.partition(b"\t")
            _, oid, stage = spec.split()
            if name and stage == b"0" and OID.fullmatch(oid.decode("ascii")):
                links[name] = oid.decode("ascii")
        elif line.startswith(b"160000 "):
            submodules.append(line.split(b"\t", 1)[1])

    def walk_error(exc):
        raise Unavailable("could not inspect worktree paths") from exc

    folded = {}
    for name in links:
        folded.setdefault(fold(index_name(name)), []).append(name)
    checks = []
    listings = {}
    for directory, dirs, files in os.walk(path, onerror=walk_error):
        for name in dirs + files:
            if time.monotonic() >= expires:
                raise Unavailable("worktree path check timed out")
            item = Path(directory) / name
            info = item.lstat()
            if stat.S_ISLNK(info.st_mode) and (
                    not reparse(info) or getattr(info, "st_reparse_tag", None) == SYMLINK_TAG):
                oid = indexed_link(path, item, info, links, folded, listings)
                if not oid:
                    raise Unavailable("untracked or changed symlink")
                checks.append((oid, link_target(item)))
                if name in dirs:
                    dirs.remove(name)
            elif reparse(info):
                raise Unavailable("linked or reparse path")
    # Compare each link itself, not its destination or Git's cached stat data, against its indexed blob.
    targets = blobs(path, (oid for oid, _ in checks))
    if any(targets[oid] != target for oid, target in checks):
        raise Unavailable("untracked or changed symlink")
    for name in submodules:
        try:
            os.lstat(path / submodule_name(name) / ".git")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError) as exc:
            raise Unavailable("could not inspect a submodule path") from exc
        raise Unavailable("checked-out submodule; use the project's verified submodule cleanup")


def eligible_tree(root, path, branch, head):
    """Recheck the selected worktree only. Never enter a linked/junction directory."""
    if not normal_directory(root / ".worktrees") or not normal_directory(path):
        raise Unavailable("noncanonical task worktree or .worktrees directory")
    git(root, "check-ignore", "--quiet", "--", path.relative_to(root).as_posix() + "/")
    metadata(path / ".git")
    if (Path(git(path, "rev-parse", "--show-toplevel").strip()).resolve(strict=True) != path
            or git(path, "symbolic-ref", "--quiet", "HEAD").strip() != f"refs/heads/{branch}"
            or git(path, "rev-parse", "--verify", "HEAD").strip() != head
            or git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
            != git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()):
        raise Unavailable("worktree identity changed or differs from Git's registration")
    gitdir = Path(git(path, "rev-parse", "--absolute-git-dir").strip())
    if any(os.path.lexists(gitdir / name) for name in OPERATIONS):
        raise Unavailable("Git operation in progress")
    if os.path.lexists(gitdir / "modules"):
        raise Unavailable("submodule repository data; use the project's verified submodule cleanup")
    check_worktree_paths(path)


class PullRequests:
    BATCH_SIZE = 25
    PAGE_SIZE = 25

    def __init__(self, root, repo, enabled):
        self.root = root
        self.repo = repo
        self.enabled = enabled and repo is not None
        self.deadline = time.monotonic() + 20
        self.default = None
        if self.enabled:
            try:
                value = self.api(f"repos/{repo}")
                if value["full_name"].casefold() == repo.casefold():
                    default = value["default_branch"]
                    if isinstance(default, str) and default:
                        self.default = default
            except (Unavailable, KeyError, AttributeError, TypeError):
                pass

    def api(self, endpoint, *args):
        remaining = self.deadline - time.monotonic()
        if not self.enabled or remaining <= 0:
            raise Unavailable("PR lookup unavailable")
        graphql = endpoint == "graphql"
        method = "POST" if graphql else "GET"
        response = command(self.root, ["gh", "api", "--hostname", "github.com", "--method", method, endpoint, *args],
                           timeout=min(remaining, 6), allowed=(0, 1) if graphql else (0,))
        try:
            value = json.loads(response.stdout)
        except ValueError as exc:
            raise Unavailable("incomplete PR response") from exc
        if response.returncode and not (graphql and isinstance(value, dict) and value.get("errors")):
            raise Unavailable("PR lookup failed")
        return value

    def details(self, value):
        try:
            number = value["number"]
            head, base = value["head"], value["base"]
            head_repo = (head["repo"] or {}).get("full_name")
            base_repo = (base["repo"] or {}).get("full_name")
            state = value["state"]
            merged = value["merged_at"]
            if (type(number) is not int or number < 1 or state not in {"open", "closed"}
                    or (merged is not None and (state != "closed" or not timestamp(merged)))):
                return None
            if not isinstance(base_repo, str) or base_repo.casefold() != self.repo.casefold():
                return None
            return {
                "number": number, "state": "merged" if merged else state,
                "base": base["ref"], "branch": head["ref"], "head": head["sha"],
                "same_repo": isinstance(head_repo, str) and head_repo.casefold() == self.repo.casefold(),
                "updated": value.get("updated_at"),
            }
        except (AttributeError, KeyError, TypeError):
            return None

    def branch(self, name):
        try:
            owner = self.repo.split("/")[0]
            result = self.api(f"repos/{self.repo}/pulls", "--paginate", "--slurp",
                              "-f", f"head={owner}:{name}", "-f", "state=all", "-f", "per_page=100")
            if not isinstance(result, list) or not result or not all(isinstance(page, list) for page in result):
                return None
            pulls = [self.details(value) for page in result for value in page]
            if any(pr is None or pr["branch"] != name for pr in pulls):
                return None
            return pulls
        except (AttributeError, Unavailable):
            return None

    def branch_page(self, page, branch):
        try:
            nodes = page["nodes"]
            count = page["totalCount"]
            if (page["pageInfo"]["hasNextPage"] is not False or not isinstance(nodes, list)
                    or type(count) is not int or count != len(nodes) or count > self.PAGE_SIZE):
                return None
            pulls = []
            seen = set()
            for node in nodes:
                number, state, base, head, updated = (node[key] for key in
                                                     ("number", "state", "baseRefName", "headRefOid", "updatedAt"))
                base_repo = node["baseRepository"]["nameWithOwner"]
                head_repo = node["headRepository"]["nameWithOwner"]
                if (type(number) is not int or number < 1 or number in seen or state not in ("OPEN", "CLOSED", "MERGED")
                        or not isinstance(base, str) or not base or node["headRefName"] != branch
                        or not isinstance(head, str) or not OID.fullmatch(head) or not timestamp(updated)
                        or base_repo.casefold() != self.repo.casefold() or not re.fullmatch(REPO, head_repo)):
                    return None
                seen.add(number)
                if head_repo.casefold() != base_repo.casefold():
                    continue  # This pull request's branch belongs to another repository.
                pulls.append({"number": number, "state": state.lower(), "base": base, "branch": branch,
                              "head": head, "same_repo": True, "updated": updated})
            return pulls
        except (AttributeError, KeyError, TypeError):
            return None

    def branch_batch(self, names):
        owner, repo = map(json.dumps, self.repo.split("/"))
        aliases = {f"b{i}": name for i, name in enumerate(names)}
        fields = "totalCount pageInfo{hasNextPage} nodes{number state baseRefName headRefName headRefOid updatedAt " \
                 "baseRepository{nameWithOwner} headRepository{nameWithOwner}}"
        queries = " ".join(f"{alias}:pullRequests(headRefName:{json.dumps(name)},states:[OPEN,CLOSED,MERGED],"
                           f"first:{self.PAGE_SIZE}){{{fields}}}" for alias, name in aliases.items())
        query = f"query{{repository(owner:{owner},name:{repo}){{nameWithOwner {queries}}}}}"
        try:
            value = self.api("graphql", "-f", f"query={query}")
            errors = value.get("errors", [])
            if not isinstance(errors, list):
                return {}
            failed = set()
            for error in errors:
                path = error["path"]
                if (not isinstance(path, list) or len(path) < 2 or path[0] != "repository"
                        or not isinstance(path[1], str) or path[1] not in aliases):
                    return {}  # The error cannot be isolated to a single alias.
                failed.add(path[1])
            data = value["data"]["repository"]
            if data["nameWithOwner"].casefold() != self.repo.casefold():
                return {}
            return {branch: self.branch_page(data.get(alias), branch)
                    for alias, branch in aliases.items() if alias not in failed}
        except (Unavailable, AttributeError, KeyError, TypeError):
            return {}

    def branches(self, names):
        if not self.enabled:
            return {}
        result = {}
        names = list(dict.fromkeys(names))
        for i in range(0, len(names), self.BATCH_SIZE):
            if time.monotonic() >= min(self.deadline, COMMAND_DEADLINE):
                break
            result.update(self.branch_batch(names[i:i + self.BATCH_SIZE]))
        return result

    def number(self, number):
        try:
            return self.details(self.api(f"repos/{self.repo}/pulls/{number}"))
        except Unavailable:
            return None


def retained_names(values):
    if not isinstance(values, list) or any(not isinstance(name, str) or not TASK_DIR.fullmatch(name)
                                           or name.endswith(".") for name in values):
        raise Unavailable("params.retained_task_dirs must contain direct .tmp directory names")
    names = {name.casefold() for name in values}
    if len(names) != len(values):
        raise Unavailable("params.retained_task_dirs contains duplicate names")
    return names | {"msg"}


def temp_inventory(root, repo, retained, registered_paths):
    parent = root / ".tmp"
    try:
        if not normal_directory(parent):
            raise Unavailable("not a regular directory")
    except FileNotFoundError:
        return [], {}, []
    rows = []
    owners = defaultdict(set)
    pending_prs = []
    for path in sorted(parent.iterdir()):
        if path.name.casefold() in retained:
            rows.append({"kind": "tmp", "path": str(path), "class": "exclude",
                         "reason": "reserved tool directory", "pr": None})
            continue
        if not (path.is_dir() or path.is_symlink()):
            continue
        row = {"kind": "tmp", "path": str(path), "activity": {"directory_mtime": mtime(path)},
               "class": "keep", "owner": None, "pr": None}
        rows.append(row)
        try:
            if not normal_directory(path):
                raise Unavailable("linked or noncanonical path")
            marker_path = path / "owner.json"
            if not os.path.lexists(marker_path):
                row.update({"class": "confirm", "reason": "unmarked directory; confirm ownership before retiring"})
                continue
            marker = object_file(marker_path)
            issue = REFERENCE.fullmatch(marker.get("issue", "")) if isinstance(marker.get("issue"), str) else None
            if type(marker.get("schema_version")) is not int or marker["schema_version"] != 1 or not issue:
                raise Unavailable("invalid owner marker")
            named_trees = marker.get("worktrees", [])
            if not isinstance(named_trees, list) or any(not isinstance(name, str) or not TASK_DIR.fullmatch(name)
                                                        or name.endswith(".") for name in named_trees):
                raise Unavailable("invalid worktree names in owner marker")
            if "pr" in marker and (type(marker["pr"]) is not int or marker["pr"] < 1):
                raise Unavailable("invalid PR number in owner marker")
            row["owner"] = f"{issue[1].casefold()}#{issue[2]}"
            row["reason"] = "task owner decides when to archive or remove"
            if repo and issue[1].casefold() == repo.casefold():
                if marker.get("pr"):
                    row["pr"] = {"number": marker["pr"], "state": "unknown"}
                for name in named_trees:
                    owners[os.path.normcase(name)].add(row["owner"])
                if row["pr"] and not any(root / ".worktrees" / name in registered_paths for name in named_trees):
                    pending_prs.append(row)
        except (Unavailable, OSError) as exc:
            row["reason"] = str(exc)
    return rows, owners, pending_prs


def lookup_temp_prs(pending, prs):
    for row in pending:
        number = row["pr"]["number"]
        pr = prs.number(number)
        if pr and pr["number"] == number:
            row["pr"] = pr
            if pr["state"] == "merged":
                row.update({"class": "confirm", "reason": "linked PR merged; owner may clean up"})


def protected_branches(*names):
    return PROTECTED | {name.casefold() for name in names if name}


def classify(root, entry, pulls, release, default, integration, creation, now):
    if entry["branch"].casefold() in protected_branches(default, integration):
        return "exclude", "protected branch"
    if entry.get("blocked"):
        return "keep", entry["blocked"]
    if pulls is None:
        return "keep", "PR state unknown"
    if any(pr["state"] == "open" and pr["same_repo"] for pr in pulls):
        return "keep", "open PR"
    tip = entry["head"]
    if release and tip != release[1]:
        return "keep", "release tip does not match the local branch"
    if release and not default:
        return "keep", "default branch could not be verified on GitHub"
    allowed_bases = tuple(name for name in (integration, default) if name)
    if allowed_bases and tip and OID.fullmatch(tip):
        for pr in pulls:
            if (pr["state"] == "merged" and pr["base"] in allowed_bases and pr["same_repo"]
                    and (not release or pr["number"] == release[0])
                    and isinstance(pr["head"], str) and OID.fullmatch(pr["head"])
                    and is_ancestor(root, tip, pr["head"])):
                if release:
                    return "retire", f"released tip is contained in merged PR #{pr['number']}"
                return "retire-candidate", f"merged PR #{pr['number']}; confirm owner release before retirement"
    if release:
        return "keep", "no matching merged PR for the released tip and an allowed base branch"
    activity = [timestamp(value) for value in entry["activity"].values()]
    known_activity = [value for value in activity if value]
    if not known_activity or now - max(known_activity) < RECENT:
        return "keep", "recent or unknown activity"
    if any(pr["state"] == "merged" for pr in pulls):
        return "keep", "merged PR does not cover the local tip or target an allowed base branch"
    ahead = entry.get("ahead")
    if not pulls and integration and ahead == 0 and creation and creation != tip:
        return "confirm", f"tip is contained in origin/{integration}; verify using the project's targeted cleanup procedure"
    without_pr = not pulls and (creation == tip or (ahead is not None and ahead > 0))
    if without_pr or any(pr["state"] == "closed" for pr in pulls):
        return "confirm", "unmerged or never committed; obtain user confirmation before retiring"
    return "keep", "no proven merge or abandonment"


def inventory(cwd, online, released=None, released_path=None, caller_path=None):
    if any(os.environ.get(name) for name in GIT_OVERRIDES):
        raise Unavailable("unset inherited Git repository overrides")
    trees = worktrees(cwd)
    root = Path(trees[0]["worktree"]).resolve(strict=True)
    if released and cwd != root:
        raise Unavailable("retirement must be checked from the main checkout")
    root_trees = root / ".worktrees"
    blocked_root = None
    try:
        if not normal_directory(root_trees):
            raise Unavailable("not a regular directory")
    except FileNotFoundError:
        pass
    except (OSError, Unavailable) as exc:
        blocked_root = f".worktrees not inspectable: {exc}"
        if released:
            raise Unavailable(blocked_root) from exc
    try:
        origin = ORIGIN.fullmatch(git(root, "remote", "get-url", "origin").strip().removesuffix(".git"))
    except Unavailable:
        origin = None
    repo = origin[1] if origin else None
    params_path = root / ".mercury" / "config.json"
    params = object_file(params_path).get("params", {}) if os.path.lexists(params_path) else {}
    if not isinstance(params, dict):
        raise Unavailable("invalid Mercury params")
    retained = retained_names(params.get("retained_task_dirs", []))
    prs = PullRequests(root, repo, online)
    try:
        origin_head = git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    except Unavailable:
        origin_head = ""
    local_default = origin_head.removeprefix("origin/") or None
    integration = params.get("integration_branch", prs.default or local_default)
    if integration is not None and (not isinstance(integration, str)
                                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", integration)
                                    or ".." in integration):
        raise Unavailable("invalid integration branch")
    protected = protected_branches(prs.default, local_default, integration)
    registered_paths = {Path(tree["worktree"]) for tree in trees}
    try:
        tmp, owners, pending_tmp_prs = temp_inventory(root, repo, retained, registered_paths)
    except (OSError, Unavailable) as exc:
        reason = f"not inspectable: {exc}"
        if released:
            raise Unavailable(f".tmp {reason}") from exc
        tmp = [{"kind": "tmp", "path": str(root / ".tmp"), "class": "keep", "reason": reason, "pr": None}]
        owners, pending_tmp_prs = {}, []
    issue_paths = defaultdict(set)
    for tree in trees[1:]:
        path = Path(tree["worktree"])
        if path.parent == root_trees and path.name.casefold() != "lanes":
            for issue in owners.get(os.path.normcase(path.name), ()):
                issue_paths[issue].add(path)
    rows = [] if released else [{"kind": "worktree", "path": str(root), "class": "exclude",
                                "branch": trees[0].get("branch", "").removeprefix("refs/heads/") or None,
                                "head": trees[0].get("HEAD"), "reason": "main checkout"}]
    if blocked_root:
        rows.append({"kind": "worktree", "path": str(root_trees), "class": "keep", "reason": blocked_root})
    branches = {}
    for row in git(root, "for-each-ref", "--format=%(refname)%00%(objectname)", "refs/heads").splitlines():
        name, head = row.split("\0", 1)
        branches[name.removeprefix("refs/heads/")] = head
    now = datetime.now(timezone.utc)
    claimed = {row.get("branch", "").removeprefix("refs/heads/") for row in trees}
    # Use fresh network evidence first, then re-read the Git state as close to removal as possible.
    target_pulls = prs.branch(released[0]) if released else None
    if released:
        if worktrees(root) != trees:
            raise Unavailable("worktree registration or tip changed during the PR lookup")
        if git(root, "rev-parse", "--verify", f"refs/heads/{released[0]}").strip() != released[1]:
            raise Unavailable("local branch changed during the PR lookup")
    for tree in trees[1:]:
        path = Path(tree["worktree"])
        branch = tree.get("branch", "").removeprefix("refs/heads/") or None
        if released and branch != released[0]:
            continue
        entry = {"kind": "worktree", "path": str(path), "branch": branch, "head": tree.get("HEAD"),
                 "activity": {}, "dirty": "unknown", "flags": []}
        rows.append(entry)
        if blocked_root and root_trees in path.parents:
            entry.update({"class": "keep", "reason": blocked_root})
            continue
        entry["activity"]["directory_mtime"] = mtime(path)
        if path.parent != root_trees or path.name.casefold() == "lanes":
            entry.update({"class": "exclude", "reason": "outside task roots or long-lived lane checkout"})
            continue
        try:
            if not normal_directory(path):
                raise Unavailable("noncanonical worktree")
            local_owners = owners.get(os.path.normcase(path.name), set())
            if len(local_owners) == 1:
                entry["owner"] = next(iter(local_owners))
                if len(issue_paths[entry["owner"]]) > 1:
                    entry["flags"].append("multiple worktrees for the same Issue")
            entry["dirty"] = dirty_status(path)
            if not branch and entry["dirty"] == "dirty":
                entry["flags"].append("detached with uncommitted changes")
            if entry["dirty"] != "clean":
                raise Unavailable("worktree contains changes or ignored content")
            if "locked" in tree or "prunable" in tree:
                raise Unavailable("Git worktree is locked or prunable")
            if len(local_owners) > 1:
                raise Unavailable("conflicting owner markers")
            if not branch:
                raise Unavailable("detached HEAD; branch ownership cannot be verified")
            if branches.get(branch) != entry["head"] or sum(r.get("branch") == tree.get("branch") for r in trees) != 1:
                raise Unavailable("branch/checkout association changed or is ambiguous")
            if released and not same_release_directory(path, released_path):
                raise Unavailable("worktree path differs from the recorded release")
            if released and caller_inside_worktree(caller_path or cwd, path):
                raise Unavailable("Leave the released worktree and its subdirectories before retiring it.")
        except (OSError, Unavailable) as exc:
            entry["blocked"] = str(exc)
    for branch, head in branches.items():
        if branch not in claimed and (not released or branch == released[0]):
            entry = {"kind": "branch", "branch": branch, "head": head, "activity": {}, "flags": []}
            if released and released_path is not None:
                entry["blocked"] = "released worktree registration disappeared"
            rows.append(entry)
    if not released:
        branch_pulls = prs.branches(row["branch"] for row in rows if "class" not in row and row["branch"]
                                    and row["branch"].casefold() not in protected)
    for entry in rows:
        if "class" in entry:
            continue
        branch = entry["branch"]
        entry.setdefault("owner", None)
        entry["ahead"] = None
        entry["prs"] = None
        if integration and entry["head"] and OID.fullmatch(entry["head"]):
            try:
                entry["ahead"] = int(git(root, "rev-list", "--count",
                                        f"refs/remotes/origin/{integration}..{entry['head']}"))
            except (Unavailable, ValueError):
                pass
        if branch is not None:
            edited, creation = last_changes(root, f"refs/heads/{branch}")
            entry["activity"]["branch_reflog"] = edited
            if branch.casefold() in protected:
                entry.update({"class": "exclude", "reason": "protected branch"})
                continue
            pulls = target_pulls if released else branch_pulls.get(branch)
            entry["prs"] = pulls
            if pulls:
                entry["activity"]["pull_requests"] = max((pr["updated"] for pr in pulls if pr["updated"]), default=None)
            release = (released[2], released[1]) if released else None
            category, reason = classify(root, entry, pulls, release, prs.default, integration, creation, now)
        else:
            category, reason = "keep", entry.get("blocked", "detached HEAD")
        if category in {"retire", "retire-candidate"} and entry["kind"] == "worktree":
            path = Path(entry["path"])
            try:
                eligible_tree(root, path, branch, entry["head"])
                entry["dirty"] = dirty_status(path)
                if entry["dirty"] != "clean":
                    raise Unavailable("worktree changes appeared during revalidation")
            except (OSError, Unavailable) as exc:
                category, reason = "keep", str(exc)
        entry.update({"class": category, "reason": reason})
    # Ownership is needed above, but optional marker PR queries only use the budget left after branch checks.
    if online and not released:
        lookup_temp_prs(pending_tmp_prs, prs)
    return {"root": str(root), "repo": repo, "integration": integration, "entries": rows if released else rows + tmp}


def guard_error_code(exc):
    """Expose known audit failures without forwarding an exception or any dynamic detail."""
    if not isinstance(exc, Unavailable):
        return "unavailable"
    reason = str(exc)
    if reason.startswith(".worktrees not inspectable:"):
        return "worktree-root"
    if reason.startswith(".tmp not inspectable:"):
        return "ownership"
    if reason.startswith("git exited ") or reason == "git unavailable or timed out":
        return "git"
    return {
        "worktree registration or tip changed during the PR lookup": "registration-changed",
        "local branch changed during the PR lookup": "branch-changed",
        "retirement must be checked from the main checkout": "wrong-checkout",
        "no main checkout": "no-checkout",
        "unset inherited Git repository overrides": "git-overrides",
        "inventory deadline reached": "deadline",
        "invalid Mercury params": "configuration",
        "invalid integration branch": "configuration",
        "expected a regular JSON file": "configuration",
        "unreadable JSON file": "configuration",
        "expected a JSON object": "configuration",
        "linked or reparse path": "linked",
        "params.retained_task_dirs must contain direct .tmp directory names": "configuration",
        "params.retained_task_dirs contains duplicate names": "configuration",
    }.get(reason, "unavailable")


class AuditParser(argparse.ArgumentParser):
    def error(self, message):
        # parse_args can fail before returning a namespace. Never echo guard arguments.
        if "--guard" in sys.argv[1:]:
            print('{"error":"arguments"}')
            self.exit(2)
        super().error(message)


def main():
    global COMMAND_DEADLINE
    COMMAND_DEADLINE = time.monotonic() + 30
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = AuditParser(description=__doc__)
    parser.add_argument("--with-prs", action="store_true", help="look up PRs with the GitHub CLI")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--guard", action="store_true", help="emit a fixed success record for the guarded release check")
    parser.add_argument("--released", nargs=3, metavar=("BRANCH", "HEAD", "PR"),
                        help="check a single exact release, read-only")
    parser.add_argument("--released-path", type=Path, help="registered path, omitted only for a branch without a worktree")
    parser.add_argument("--caller-path", type=Path, help="original shell directory when the guarded action changes cwd")
    args = parser.parse_args()
    if args.guard and not (args.json and args.released):
        parser.error("--guard requires --json and --released")
    released = None
    if args.released:
        branch, head, pr = args.released
        if not OID.fullmatch(head) or not re.fullmatch(r"[1-9][0-9]*", pr):
            parser.error("a release needs a full commit ID and a positive PR number")
        if args.released_path is not None and not args.released_path.is_absolute():
            parser.error("a released path must be absolute")
        released = branch, head, int(pr)
    elif args.released_path is not None:
        parser.error("--released-path requires --released")
    if args.caller_path is not None and (args.released_path is None or not args.caller_path.is_absolute()):
        parser.error("--caller-path needs an absolute path and --released-path")
    try:
        report = inventory(Path.cwd().resolve(), args.with_prs or released is not None,
                           released, args.released_path, args.caller_path)
    except (OSError, Unavailable) as exc:
        if args.guard:
            print(json.dumps({"error": guard_error_code(exc)}, separators=(",", ":")))
            return 2
        parser.exit(2, f"worktree audit: {exc}\n")
    entries = report["entries"]
    eligible = len(entries) == 1 and entries[0]["class"] == "retire"
    if args.guard and eligible:
        # inventory verified the caller's exact path. Never send a replacement target to the guard.
        entry = entries[0]
        if args.released_path is not None and entry["kind"] == "worktree" and Path(entry["path"]) == args.released_path:
            print('{"retire":"worktree"}')
        elif args.released_path is None and entry["kind"] == "branch":
            print('{"retire":"branch"}')
        else:
            print('{"error":"mismatch"}')
            return 2
    elif args.json:
        print(json.dumps(report))
    else:
        for entry in report["entries"]:
            print(f"{entry['class'].upper():16} {entry['kind']:8} {entry.get('path') or entry.get('branch')} "
                  f"- {entry['reason']}")
            evidence = {key: entry.get(key) for key in ("branch", "head", "dirty", "owner", "ahead", "activity", "prs", "flags")
                        if key in entry}
            if entry["kind"] == "tmp":
                evidence["pr"] = entry["pr"]
            print(f"        {json.dumps(evidence)}")
    if released and not eligible:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
