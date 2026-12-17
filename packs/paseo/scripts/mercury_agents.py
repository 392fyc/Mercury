#!/usr/bin/env python3
"""Read and write Mercury team addresses and validate direct messages.

Implements the contract in packs/paseo/docs/mercury-dispatch.md, section "Team addresses and messages"
(Mercury Issue #833): one ignored address file per long-lived agent under `<main>/.mercury/agents/<team>/`, and
CLI messages under `<main>/.tmp/msg/` for native CLI file sends and reading pre-migration pointers. The tool reads and writes
only the fixed YAML subset the guide shows. It can delete another agent's address only when seating a successor
or pruning an eligible address whose agent is absent from two successful Paseo lists.
Exit codes: 0 ok, 2 usage or validation error, 3 refused (ownership, ignore rule, conflict).
"""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HARNESSES = ("claude", "codex", "agy")
ROLES = ("design", "implementation", "verification", "review", "integration")
TYPES = ("request", "report", "handover")
ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,128}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
ENV_SESSION = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}
LOCK_WAIT = 10  # seconds to wait for another command on the same team


class Invalid(Exception):  # exit 2
    pass


class Refused(Exception):  # exit 3
    pass


# ---------------------------------------------------------------- YAML subset
def q(s):
    """Double-quoted scalar; JSON string syntax is valid YAML, so no value can add a key or a line."""
    return json.dumps(str(s), ensure_ascii=False)


class Quoted(str):
    """A string written in double quotes (so `true` and `1` stay distinguishable from text)."""


def _skip_ws(t, i):
    while i < len(t) and t[i] in " \t":
        i += 1
    return i


def _scalar(t, i, stops):
    i = _skip_ws(t, i)
    if i < len(t) and t[i] == '"':
        try:
            val, j = json.JSONDecoder().raw_decode(t, i)
        except ValueError as e:
            raise Invalid(f"bad quoted string: {e}")
        if not isinstance(val, str):
            raise Invalid("bad quoted string")
        return Quoted(val), j
    j = i
    while j < len(t) and t[j] not in stops:
        j += 1
    return re.split(r"\s#", t[i:j].strip(), maxsplit=1)[0].strip(), j


def _flow(t, i):
    """Parse a flow value (`[a, b]`, `{k: v}` or a scalar) starting at i; return (value, next index)."""
    i = _skip_ws(t, i)
    if i < len(t) and t[i] == "[":
        out, i = [], i + 1
        while True:
            i = _skip_ws(t, i)
            if i < len(t) and t[i] == "]":
                return out, i + 1
            v, i = _scalar(t, i, ",]")
            out.append(v)
            i = _skip_ws(t, i)
            if i < len(t) and t[i] == ",":
                i += 1
            elif not (i < len(t) and t[i] == "]"):
                raise Invalid("unterminated list")
    if i < len(t) and t[i] == "{":
        out, i = {}, i + 1
        while True:
            i = _skip_ws(t, i)
            if i < len(t) and t[i] == "}":
                return out, i + 1
            k, i = _scalar(t, i, ":,}")
            if not (i < len(t) and t[i] == ":") or not k or k in out:
                raise Invalid(f"bad or duplicate mapping key {k!r}")
            out[str(k)], i = _flow(t, i + 1)
            i = _skip_ws(t, i)
            if i < len(t) and t[i] == ",":
                i += 1
            elif not (i < len(t) and t[i] == "}"):
                raise Invalid("unterminated mapping")
    return _scalar(t, i, ",]}")


def _value(text):
    text = text.strip()
    v, i = _flow(text, 0)
    rest = text[i:].strip()
    if rest and not rest.startswith("#"):
        raise Invalid(f"unexpected text after value: {rest[:30]!r}")
    return v


def parse_yaml(text):
    """Parse top-level `key: value` lines, one nested mapping level, flow values and `|` literal blocks."""
    text = text.replace("\r\n", "\n").lstrip("﻿")
    if text.lstrip().startswith("{"):
        v = _value(text)
        if not isinstance(v, dict):
            raise Invalid("expected a mapping")
        return v
    lines, doc, i = text.split("\n"), {}, 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"([A-Za-z][A-Za-z0-9-]*):(?:[ \t]+(.*))?$", raw)
        if not m:
            raise Invalid(f"line {i}: cannot parse {raw[:40]!r}")
        key, rest = m.group(1), (m.group(2) or "").strip()
        if key in doc:
            raise Invalid(f"duplicate key '{key}'")
        block = []
        while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
            block.append(lines[i])
            i += 1
        has_block = any(b.strip() for b in block)
        if rest.startswith("|"):
            mod = re.sub(r"^2", "", rest[1:]).strip()  # `|2` states the two-space indentation the writer uses
            if mod and not mod.startswith("#"):
                raise Invalid(f"key '{key}': only a plain `|` or `|2` block is supported")
            body = []
            for b in block:
                if b.strip() and not b.startswith("  "):
                    raise Invalid(f"key '{key}': block line is not indented by two spaces")
                body.append(b[2:])
            doc[key] = "\n".join(body).rstrip("\n") + "\n" if has_block else ""
        elif rest == "" or rest.startswith("#"):
            doc[key] = parse_yaml("\n".join(b.lstrip() for b in block)) if has_block else ""
        else:
            if has_block:
                raise Invalid(f"key '{key}': unexpected indented lines")
            doc[key] = _value(rest)
    return doc


def _check_id(name, v):
    if not isinstance(v, str) or not ID_RE.fullmatch(v) or ".." in v:
        raise Invalid(f"{name}: must match [A-Za-z0-9_.-]{{1,128}} and not contain '..': {str(v)[:40]!r}")
    return v


def _check_enum(name, v, allowed):
    if v not in allowed:
        raise Invalid(f"{name}: must be one of {'|'.join(allowed)}, got {str(v)[:40]!r}")


def _check_keys(doc, required, optional, what):
    for k in doc:
        if k not in required and k not in optional:
            raise Invalid(f"{what}: unknown key '{k}'")
    for k in required:
        if k not in doc:
            raise Invalid(f"{what}: missing required key '{k}'")


def _check_version(doc, key, versions=("1",)):
    if isinstance(doc[key], Quoted) or doc[key] not in versions:
        raise Invalid(f"{key}: must be {' or '.join(versions)}")


def _check_str(name, v):
    if not isinstance(v, str) or not v.strip() or "\n" in v:
        raise Invalid(f"{name}: must be a non-empty one-line string")


def validate_address(d):
    _check_keys(d, ("mercury-agent", "team", "harness", "session", "model", "paseo-agent", "roles", "started"),
                ("name", "stepped-down"), "address file")
    _check_version(d, "mercury-agent")
    _check_id("team", d["team"])
    _check_enum("harness", d["harness"], HARNESSES)
    _check_id("session", d["session"])
    for k in ("model", "paseo-agent", "name"):
        if k in d:
            _check_str(k, d[k])
    r = d["roles"]
    if isinstance(r, list):
        if not r:
            raise Invalid("roles: list is empty")
        for x in r:
            _check_enum("roles", x, ROLES)
    else:
        _check_str("roles", r)
        if len(r) > 300:
            raise Invalid("roles: description is too long (use one or two sentences)")
    if not isinstance(d["started"], str) or not DATE_RE.fullmatch(d["started"]):
        raise Invalid("started: must be YYYY-MM-DD")
    if "stepped-down" in d and (isinstance(d["stepped-down"], Quoted) or d["stepped-down"] not in ("true", True)):
        raise Invalid("stepped-down: must be true when present")
    return d


def _check_party(name, p):
    if not isinstance(p, dict):
        raise Invalid(f"{name}: must be a mapping with harness and session")
    _check_keys(p, ("harness", "session"), (), name)
    _check_enum(f"{name}.harness", p["harness"], HARNESSES)
    _check_id(f"{name}.session", p["session"])


def validate_message(d, pointer=False):
    """A full message carries `body` and never `file`; a pre-migration pointer carries `file` and never `body`."""
    v2 = d.get("mercury-message") == "2"
    required = ("mercury-message", "from", "to", "type", "file" if pointer else "body")
    _check_keys(d, required, ("task", "request-id") if v2 else ("task",), "pointer" if pointer else "message")
    _check_version(d, "mercury-message", ("1", "2"))
    _check_party("from", d["from"])
    _check_party("to", d["to"])
    _check_enum("type", d["type"], TYPES)
    if d["type"] == "request" and "task" not in d:
        raise Invalid("message: a request must name its task (the receiver answers it with a report on that task)")
    if v2 and "task" in d and d["type"] in ("request", "report") and "request-id" not in d:
        raise Invalid("message: a version 2 request or report with a task must name its request-id")
    if "request-id" in d:
        if d["type"] == "handover" or "task" not in d:
            raise Invalid("message: request-id belongs to a request or report with a task")
        _check_id("request-id", d["request-id"])
    for k in ("task", "file"):
        if k in d:
            _check_str(k, d[k])
    if "body" in d and not isinstance(d["body"], str):
        raise Invalid("body: must be a literal block")
    if not pointer and not d["body"].strip():
        raise Invalid("message: body is empty")
    return d


def read_stdin():
    """Standard input as UTF-8 whatever the console code page is (a Windows pipe defaults to the ANSI code page)."""
    raw = getattr(sys.stdin, "buffer", None)
    if raw is None:  # a text stream with no bytes underneath (tests)
        return sys.stdin.read()
    try:
        return raw.read().decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise Invalid(f"standard input is not UTF-8: {e.reason}")


def dump_address(d):
    roles = d["roles"]
    roles_s = "[" + ", ".join(roles) + "]" if isinstance(roles, list) else q(roles)
    out = ["mercury-agent: 1", f"team: {d['team']}", f"harness: {d['harness']}", f"session: {q(d['session'])}",
           f"model: {q(d['model'])}", f"paseo-agent: {q(d['paseo-agent'])}"]
    if d.get("name"):
        out.append(f"name: {q(d['name'])}")
    out += [f"roles: {roles_s}", f"started: {q(d['started'])}"]
    if d.get("stepped-down"):
        out.append("stepped-down: true")
    return "\n".join(out) + "\n"


def dump_message(m):
    out = [f"mercury-message: {m['mercury-message']}"]
    for key in ("from", "to"):
        party = m[key]
        out.append(f"{key}: {{harness: {party['harness']}, session: {q(party['session'])}}}")
    out.append(f"type: {m['type']}")
    for k in ("task", "request-id"):
        if k in m:
            out.append(f"{k}: {q(m[k])}")
    out.append("body: |2")  # explicit indentation: a body whose first line is indented still parses in standard YAML
    out += [("  " + ln) if ln else "" for ln in m["body"].replace("\r\n", "\n").rstrip("\n").split("\n")]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ locations
def _git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")


def main_root(arg):
    if arg:
        return Path(os.path.realpath(arg))
    r = _git(".", "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--show-toplevel")
    out = r.stdout.splitlines() if r.returncode == 0 else []
    if len(out) != 3:
        raise Invalid("not inside a Git work tree; pass --root <main checkout>")
    git_dir, common = (os.path.normcase(os.path.realpath(x)) for x in out[:2])
    if git_dir == common:  # in the main worktree, also when it uses --separate-git-dir
        return Path(os.path.realpath(out[2]))
    parent = os.path.dirname(common)  # in a linked worktree: the usual layout keeps the common dir at <main>/.git
    if os.path.normcase(os.path.realpath(os.path.join(parent, ".git"))) == common:
        return Path(os.path.realpath(parent))
    raise Invalid("cannot locate the main checkout from this linked worktree; pass --root <main checkout>")


def require_ignored(root, path, hint):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    if _git(root, "check-ignore", "-q", rel).returncode != 0:
        raise Refused(f"refusing to write {rel}: Git does not ignore it. Ignore {hint} in the project's .gitignore first.")


def team_dir(root, team):
    return root / ".mercury" / "agents" / _check_id("team", team)


def msg_dir(root):
    return root / ".tmp" / "msg"


def resolve_session(harness, session):
    _check_enum("harness", harness, HARNESSES)
    if session:
        return _check_id("session", session)
    var = ENV_SESSION.get(harness)
    if not var:
        raise Invalid(f"{harness} has no session environment variable; pass --session")
    if not os.environ.get(var):
        raise Invalid(f"--session not given and {var} is not set; the session ID is never guessed")
    return _check_id("session", os.environ[var])


def addr_path(root, team, harness, session):
    return team_dir(root, team) / f"{harness}-{session}.yaml"


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as e:  # for example a file saved as UTF-16 by Windows PowerShell 5.1
        raise Invalid(f"{Path(path).name} is not UTF-8: {e.reason}")


def read_address(path):
    data = parse_yaml(read_text(path))
    # Temporary read compatibility until both downstream registries have migrated.
    if "lane" in data:
        if "team" in data:
            raise Invalid("conflicting old and new team keys")
        print(f"{path.name}: deprecated lane key; use team", file=sys.stderr)
        data["team"] = data.pop("lane")
    return validate_address(data)


def read_team_address(path, team):
    address = read_address(path)
    name = f"{address['harness']}-{address['session']}.yaml"
    if address["team"] != team or os.path.normcase(path.name) != os.path.normcase(name):
        raise Invalid("the address identity does not match its team or filename")
    return address


def write_file(path, text, exclusive=False):
    """Create `path` (exclusive) or replace it atomically (temp file in the same directory, then os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        try:
            with open(path, "x", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except FileExistsError:
            raise Refused(f"{path.name} already exists; run `remove` first if it is yours")
        return
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def team_lock(root, team):
    """Serialize commands that check and change a team's files under `<team dir>/.lock`."""
    folder = team_dir(root, team)
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / ".lock"
    require_ignored(root, lock, "/.mercury/agents/")
    deadline = time.monotonic() + LOCK_WAIT
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:  # never taken over automatically: two takers could both end up holding it
            if time.monotonic() > deadline:
                raise Refused(f"team {team} is busy ({lock}, held by another command); retry. If no team tool command "
                              f"is running, a command that died left it: ask the user to remove it")
            time.sleep(0.1)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def parse_roles(text):
    parts = [p.strip() for p in text.split(",")]
    return parts if all(p in ROLES for p in parts) else text.strip()


def paseo_status():
    """Return the listed IDs and their statuses, or None if the list could not be read."""
    try:
        argv = json.loads(os.environ["MERCURY_PASEO_LS"]) if os.environ.get("MERCURY_PASEO_LS") else \
            ["paseo", "ls", "--global", "--background", "--json"]
        # On Windows the CLI is `paseo.cmd`, which a plain argv does not find; resolve it through PATH first.
        argv[0] = shutil.which(argv[0]) or argv[0]
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=30)
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout)
        if not isinstance(data, list):
            return None
        statuses = {}
        for row in data:
            # Without a valid ID we cannot trust this list to establish anyone's absence.
            pid = row.get("id") if isinstance(row, dict) else None
            if not isinstance(pid, str) or not pid.strip() or "\n" in pid:
                return None
            status = row.get("status")
            if pid in statuses and statuses[pid] != status:
                status = None  # conflicting rows establish presence but not a routable state
            statuses[pid] = status
        return statuses
    except (OSError, ValueError, TypeError, IndexError, subprocess.TimeoutExpired):
        return None


def paseo_availability(statuses, pid):
    if statuses is None or pid is None:
        return "unknown"
    if pid not in statuses:
        return "stale"
    status = statuses[pid]
    if status in ("running", "idle"):
        return "live"
    if status == "closed":
        return "resumable"
    if status in ("error", "initializing"):
        return "unavailable"
    return "unknown"


# ------------------------------------------------------------------- commands
def new_address(a, session, roles):
    d = {"mercury-agent": "1", "team": a.team, "harness": a.harness, "session": session, "model": a.model,
         "paseo-agent": a.paseo_agent, "roles": roles, "started": datetime.date.today().isoformat()}
    if a.name:
        d["name"] = a.name
    d = validate_address(d)
    statuses = paseo_status()
    availability = paseo_availability(statuses, a.paseo_agent)
    if statuses is None:
        print("note: the Paseo agent list could not be read; --paseo-agent was not checked", file=sys.stderr)
    elif availability != "live":
        raise Refused(f"paseo-agent {a.paseo_agent} is {availability} in `paseo ls`; "
                      "give your full Paseo agent ID and verify it shows running or idle")
    return d


def require_cutover(root, a, owner):
    """Under the team lock, protect old readers before publishing any new-format entry."""
    if a.migrate_team:
        if not a.runtime_id:
            raise Refused("migration requires a host Paseo ID or fresh status via --runtime-stdin")
        if a.runtime_id != owner:
            raise Refused("runtime ID does not match the migrating seat")
        return
    own = addr_path(root, a.team, a.harness, resolve_session(a.harness, a.session))
    predecessor = own.with_name(a.predecessor + ".yaml") if a.fn == cmd_seat else None
    for path in own.parent.glob("*.yaml"):
        try:
            if "lane" not in parse_yaml(read_text(path)):
                continue
            seat = read_team_address(path, a.team)
        except Invalid:
            continue  # Malformed or misplaced files are not readers.
        # A retained handoff affects only operations on that exact seat.
        if seat.get("stepped-down") and path not in (own, predecessor):
            continue
        raise Refused("upgrade all team readers first, then confirm with --migrate-team")


def cmd_register(a):
    root = main_root(a.root)
    session = resolve_session(a.harness, a.session)
    d = new_address(a, session, parse_roles(a.roles))
    path = addr_path(root, a.team, a.harness, session)
    require_ignored(root, path, "/.mercury/agents/")
    with team_lock(root, a.team):
        require_cutover(root, a, a.paseo_agent)
        if not os.path.lexists(path):
            require_unique_paseo_address(root, a.team, d["paseo-agent"])
        write_file(path, dump_address(d), exclusive=True)
    print(f"registered {path}")


def address_rows(paths, team, *, routing=False):
    rows = []
    for path in paths:
        row = {"file": path.name, "valid": True, "errors": []}
        try:
            row["data"] = read_team_address(path, team)
        except (Invalid, OSError) as e:
            if routing and isinstance(e, OSError):
                raise Refused("cannot verify unique addresses: unreadable registration") from e
            row.update(valid=False, errors=[str(e)])
        rows.append(row)
    return rows


def paseo_address_counts(rows):
    return Counter(r["data"]["paseo-agent"] for r in rows if r["valid"])


def require_unique_paseo_address(root, team, pid, *, allowed=()):
    for path in sorted(team_dir(root, team).glob("*.yaml")):
        if path in allowed:
            continue
        try:
            address = read_team_address(path, team)
        except Invalid:
            continue
        except OSError as e:
            raise Refused(f"could not verify the unique Paseo address in {team}: {e}") from e
        if address["paseo-agent"] == pid:
            raise Refused(f"paseo-agent {pid} already has an address in {team} ({path.name}); "
                          "use move-session to change sessions or complete an interrupted move")


def team_directory_stamp(folder):
    try:
        stat = folder.stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_ctime_ns


def cmd_list(a):
    root = main_root(a.root)
    folder = team_dir(root, a.team)
    statuses = paseo_status() if a.check_paseo else None
    lock = folder / ".lock"
    if a.check_paseo and lock.exists():
        raise Refused(f"team {a.team} is busy; retry the address check")
    stamp = team_directory_stamp(folder) if a.check_paseo else None
    paths = sorted(folder.glob("*.yaml"))
    rows = address_rows(paths, a.team)
    if a.check_paseo:
        message = f"team {a.team} changed during the address check; retry"
        if lock.exists() or paths != sorted(folder.glob("*.yaml")):
            raise Refused(message)
        confirmed = address_rows(paths, a.team)
        if (lock.exists() or paths != sorted(folder.glob("*.yaml"))
                or stamp != team_directory_stamp(folder) or rows != confirmed):
            raise Refused(message)
        counts = paseo_address_counts(rows)
        for row in rows:
            pid = row.get("data", {}).get("paseo-agent")
            row["paseo"] = "ambiguous" if counts[pid] > 1 else paseo_availability(statuses, pid)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for r in rows:
        if not r["valid"]:
            print(f"{r['file']}: INVALID: {r['errors'][0]}")
            continue
        d = r["data"]
        roles = ",".join(d["roles"]) if isinstance(d["roles"], list) else d["roles"]
        extra = (" stepped-down" if d.get("stepped-down") else "") + (f" [{r['paseo']}]" if "paseo" in r else "")
        print(f"{r['file']}: model={d['model']} paseo-agent={d['paseo-agent']} roles={roles} started={d['started']}{extra}")
    if not rows:
        print("(no address files)")


def _own(a):
    """Your own address file, after checking that Git ignores it: a tracked file is never changed or deleted."""
    root = main_root(a.root)
    session = resolve_session(a.harness, a.session)
    path = addr_path(root, a.team, a.harness, session)
    require_ignored(root, path, "/.mercury/agents/")
    return root, session, path


def read_own(path, a, session):
    """Read your own file and check the identity recorded in it: file names ignore case on Windows, session IDs do not."""
    if not path.is_file():
        raise Refused(f"{path.name} does not exist; only your own file can be changed")
    d = read_address(path)
    if (d["team"], d["harness"], d["session"]) != (a.team, a.harness, session):
        raise Refused(f"{path.name} records team {d['team']}, {d['harness']} session {d['session']}, not you; "
                      "only your own file can be changed")
    return d


def cmd_step_down(a):
    root, session, path = _own(a)
    with team_lock(root, a.team):
        d = read_own(path, a, session)
        require_cutover(root, a, d["paseo-agent"])
        require_unique_paseo_address(root, a.team, d["paseo-agent"], allowed=(path,))
        d["stepped-down"] = True
        write_file(path, dump_address(d))
    print(f"stepped down: {path}")


def cmd_set_model(a):
    """The model is the user's choice for the session: record the current one in your own file."""
    root, session, path = _own(a)
    _check_str("model", a.model)
    with team_lock(root, a.team):
        d = read_own(path, a, session)
        require_unique_paseo_address(root, a.team, d["paseo-agent"], allowed=(path,))
        if d["model"] == a.model and not a.migrate_team:
            print(f"model unchanged: {a.model}")
            return
        require_cutover(root, a, d["paseo-agent"])
        old, d["model"] = d["model"], a.model
        write_file(path, dump_address(validate_address(d)))
    print(f"model updated: {old} -> {a.model} in {path}")


def cmd_move_session(a):
    root = main_root(a.root)
    session = resolve_session(a.harness, a.session)
    previous = _check_id("--from-session", a.from_session)
    _check_str("--paseo-agent", a.paseo_agent)
    old = addr_path(root, a.team, a.harness, previous)
    new = addr_path(root, a.team, a.harness, session)
    if os.path.normcase(str(old)) == os.path.normcase(str(new)):
        raise Invalid("--from-session and --session identify the same address file")
    with team_lock(root, a.team):
        require_cutover(root, a, a.paseo_agent)
        for path in (old, new):
            require_ignored(root, path, "/.mercury/agents/")
        if old.is_symlink():
            raise Refused(f"source address {old.name} is a symbolic link")
        address = read_own(old, a, previous)
        if address.get("stepped-down"):
            raise Refused(f"{old.name} has stepped down; leave that address for its successor")
        if address["paseo-agent"] != a.paseo_agent:
            raise Refused(f"{old.name} records a different Paseo agent ID")
        require_unique_paseo_address(root, a.team, a.paseo_agent, allowed=(old, new))
        statuses = paseo_status()
        if statuses is None:
            raise Refused("could not read the Paseo agent list; the original address is still in place")
        availability = paseo_availability(statuses, a.paseo_agent)
        if availability != "live":
            raise Refused(f"paseo-agent {a.paseo_agent} is {availability}; the original address is still in place")
        address["session"] = session
        created = not os.path.lexists(new)
        if not created:
            # A previous attempt may have published the new file and stopped before removing the source.
            if new.is_symlink() or not new.is_file() or old.samefile(new):
                raise Refused(f"{new.name} already exists and must be a distinct regular address file")
            try:
                target = read_address(new)
            except Invalid as e:
                raise Refused(f"{new.name} already exists with an invalid address ({e})") from e
            if target != address:
                raise Refused(f"{new.name} already exists with different address data")
        else:
            # The team lock protects the existence check and the atomic write from other team tool commands.
            write_file(new, dump_address(address))
        try:
            old.unlink()
        except FileNotFoundError as e:
            raise Refused(f"{old.name} disappeared during the move; check the new address {new.name}") from e
        except OSError as e:
            outcome = "both address files are in place"
            if created:
                try:
                    new.unlink()
                except OSError as rollback_error:
                    outcome = f"could not roll back {new.name} ({rollback_error}); check both address files"
                else:
                    outcome = f"rolled back the new address {new.name}"
            raise Refused(f"could not remove {old.name} ({e}); {outcome}, retry the same move") from e
    print(f"moved {old} to {new}")


def cmd_seat(a):
    root, session, path = _own(a)
    if not re.fullmatch(r"(claude|codex|agy)-[A-Za-z0-9_.-]{1,128}", a.predecessor) or ".." in a.predecessor:
        raise Invalid("--predecessor must look like <harness>-<session>")
    pre = team_dir(root, a.team) / f"{a.predecessor}.yaml"
    require_ignored(root, pre, "/.mercury/agents/")
    with team_lock(root, a.team):
        require_cutover(root, a, a.paseo_agent)
        if not pre.is_file():
            raise Refused(f"predecessor file {pre.name} does not exist")
        if os.path.normcase(str(pre)) == os.path.normcase(str(path)):
            raise Invalid("--predecessor names your own file")
        pd = read_address(pre)
        if (pd["team"], f"{pd['harness']}-{pd['session']}") != (a.team, a.predecessor):
            raise Refused(f"{pre.name} records team {pd['team']}, {pd['harness']}-{pd['session']}, not "
                          f"{a.predecessor}; name the predecessor exactly")
        if not pd.get("stepped-down"):
            raise Refused(f"predecessor {pre.name} has not set stepped-down: true")
        old_text = read_text(path) if path.is_file() else None  # an agent already seated in the team takes over too
        own = read_own(path, a, session) if old_text is not None else None
        roles = parse_roles(a.roles) if a.roles else pd["roles"]
        if own is not None and not a.roles:
            mine = own["roles"]
            if not (isinstance(mine, list) and isinstance(roles, list)):
                raise Invalid("your file or the predecessor's lists roles as a description; pass --roles")
            roles = mine + [r for r in roles if r not in mine]
        d = new_address(a, session, roles)
        replaced = (path, pre)
        require_unique_paseo_address(root, a.team, d["paseo-agent"], allowed=replaced)
        if own is not None:
            if own["paseo-agent"] != d["paseo-agent"]:
                require_unique_paseo_address(root, a.team, own["paseo-agent"], allowed=replaced)
                raise Refused("existing successor belongs to another Paseo agent; reconcile the handoff first")
            d["started"] = own["started"]
            if not a.name and own.get("name"):
                d["name"] = own["name"]
        write_file(path, dump_address(d), exclusive=old_text is None)
        try:
            pre.unlink()
        except OSError as e:  # e.g. the file is open in an editor on Windows: undo the seat so a retry starts clean
            if old_text is None:
                path.unlink()
            else:
                write_file(path, old_text)
            raise Refused(f"could not remove {pre.name} ({e}); your address file is as before, retry later")
    print(f"seated {path}; removed {pre.name}")


def cmd_prune(a):
    """Remove address files whose agent is absent from two successful Paseo lists."""
    root = main_root(a.root)
    statuses = paseo_status()
    if statuses is None:
        raise Refused("could not read the Paseo agent list; nothing removed, ask the user")
    removed, kept, stale = [], [], []
    with team_lock(root, a.team):
        for p in sorted(team_dir(root, a.team).glob("*.yaml")):
            try:
                d = read_team_address(p, a.team)
            except (Invalid, OSError) as e:
                kept.append(f"{p.name}: invalid, left for the user ({e})")
                continue
            if paseo_availability(statuses, d["paseo-agent"]) != "stale":
                continue
            if d.get("stepped-down"):
                kept.append(f"{p.name}: stepped down, left for its successor's seat")
                continue
            try:
                require_ignored(root, p, "/.mercury/agents/")
            except Refused as e:
                kept.append(f"{p.name}: {e}")
                continue
            stale.append((p, d["paseo-agent"]))
        if stale:  # an agent may have started and registered since the first list: list again inside the lock
            statuses = paseo_status()
            if statuses is None:
                raise Refused("could not read the Paseo agent list again; nothing removed, ask the user")
            for p, pid in stale:
                if paseo_availability(statuses, pid) == "stale":
                    p.unlink()
                    removed.append(p.name)
    for n in removed:
        print(f"removed stale {n}")
    for k in kept:
        print(f"kept {k}")
    if not removed and not kept:
        print("(nothing stale)")


def cmd_remove(a):
    root, session, path = _own(a)
    with team_lock(root, a.team):
        read_own(path, a, session)
        path.unlink()
    print(f"removed {path}")


def message_seat(rows, party, role, handover=False):
    matches = [r["data"] for r in rows if r["valid"] and
               all(r["data"][k] == party[k] for k in ("harness", "session"))]
    if not matches:
        raise Refused(f"{role} has no valid address in this team")
    seat = matches[0]
    if len(matches) != 1 or paseo_address_counts(rows)[seat["paseo-agent"]] != 1:
        raise Refused(f"{role} has an ambiguous address in this team")
    if seat.get("stepped-down") and not handover:
        raise Refused(f"{role} has stepped down")
    return seat


def check_route(folder, msg, local, runtime_id):
    rows = address_rows((p for p in folder.iterdir() if p.match("*.yaml")), folder.name, routing=True)
    sender = message_seat(rows, msg["from"], "sender", msg["type"] == "handover")
    recipient = message_seat(rows, msg["to"], "recipient")
    own = sender if local == "from" else recipient
    if runtime_id and runtime_id != own["paseo-agent"]:
        raise Refused("runtime ID does not match this seat")
    return sender


def runtime_identity(harness, session, runtime_stdin):
    """Match host evidence independently of the address on the envelope."""
    known = False
    for current, variable in ENV_SESSION.items():
        value = os.environ.get(variable)
        if value:
            known = True
            if current != harness or (session and value != session):
                raise Refused("message harness or session conflicts with the host environment")
    pid = os.environ.get("PASEO_AGENT_ID")
    if not runtime_stdin:
        if not known:
            raise Refused("hold message: missing host session; supply fresh status via --runtime-stdin")
        return resolve_session(harness, session), pid

    observed, current, actual = read_snapshot(("running",))
    if observed != harness or current != resolve_session(harness, session) or (pid and pid != actual):
        raise Refused("hold message: live snapshot conflicts with host or address")
    return current, actual


def read_snapshot(allowed):
    """Read one projected get_agent_status line. Never save it with the message."""
    if sys.stdin.isatty():
        raise Refused("pipe fresh runtime status on stdin")
    try:
        line = getattr(sys.stdin, "buffer", sys.stdin).readline()
        snapshot = json.loads(line)
        info = snapshot["runtimeInfo"]
        provider, current = info["provider"], info["sessionId"]
        if isinstance(current, str) and current.startswith("plugin:"):
            current = json.loads(current[len("plugin:"):])["data"]["sessionId"]
        actual = snapshot["id"]
        if (snapshot["status"] not in allowed or snapshot["provider"] != provider
                or provider not in ("claude", "codex", "antigravity")
                or not isinstance(actual, str) or not actual or not isinstance(current, str) or not current):
            raise Refused("hold message: invalid runtime status")
        return ("agy" if provider == "antigravity" else provider), current, actual
    except (KeyError, TypeError, ValueError) as e:
        raise Refused("hold message: incomplete runtime status") from e


def cmd_msg_write(a):
    if a.restricted:
        raise Refused("hold restricted or uncertain content; do not send")
    root = main_root(a.root)
    _, runtime_id = runtime_identity(a.from_harness, a.from_session, a.runtime_stdin)
    body = read_stdin() if a.body == "-" else read_text(a.body_file)
    m = {"mercury-message": "1", "from": {"harness": a.from_harness, "session": a.from_session},
         "to": {"harness": a.to_harness, "session": a.to_session}, "type": a.type, "body": body}
    if a.task is not None:
        m["task"] = a.task
    if a.request_id is not None:
        m["mercury-message"] = "2"
        m["request-id"] = a.request_id
    validate_message(m)
    if a.legacy_v1 and a.request_id is not None:
        raise Invalid("--legacy-v1 conflicts with --request-id")
    if a.task and a.type in ("request", "report") and a.request_id is None and not a.legacy_v1:
        raise Invalid("supply --request-id or explicitly select --legacy-v1 for an older exchange")
    folder = team_dir(root, a.team)
    if not folder.is_dir():
        raise Refused(f"unknown team: {a.team}")
    with team_lock(root, a.team):
        check_route(folder, m, "from", runtime_id)
    if not a.print_file:
        print(dump_message(m), end="")
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = msg_dir(root) / f"{stamp}-{a.from_session}-{secrets.token_hex(4)}.yaml"
    require_ignored(root, path, "/.tmp/msg/")
    write_file(path, dump_message(m), exclusive=True)
    print(path)


def cmd_msg_read(a):
    root = main_root(a.root)
    me, runtime_id = runtime_identity(a.harness, a.session, a.runtime_stdin)
    legacy = a.pointer is not None
    if not legacy and a.require_transport_sender:
        raise Refused("direct sender transport cannot be verified from a marker alone")
    recovering = a.recover_sha256 is not None
    if recovering:
        if not legacy or not re.fullmatch(r"[0-9a-fA-F]{64}", a.recover_sha256):
            raise Invalid("--recover-sha256 requires a legacy pointer and an independent SHA-256 digest")
        if a.require_transport_sender or a.sender_paseo_agent is not None:
            raise Refused("recovery is only for historical deliveries with no transport marker")
    if legacy and a.sender_stdin:
        raise Invalid("--sender-stdin is only for direct messages")
    sender_status = read_snapshot(("running", "idle")) if recovering or a.sender_stdin else None
    source = a.pointer if legacy else a.message
    text = read_stdin() if source == "-" else source
    msg = validate_message(parse_yaml(text), pointer=legacy)
    if msg["to"] != {"harness": a.harness, "session": me}:
        raise Refused("message is addressed to someone else; take no action and tell the user")
    folder = team_dir(root, a.team)
    if not folder.is_dir():
        raise Refused(f"sender has no valid address file in team {a.team}; take no action and tell the user")
    statuses = paseo_status()
    with team_lock(root, a.team):
        sd = check_route(folder, msg, "to", runtime_id)
        if sender_status is not None and sender_status != (sd["harness"], sd["session"], sd["paseo-agent"]):
            raise Refused("sender runtime differs from the original seat; reconcile delivery")
        marker_matches = a.sender_paseo_agent == sd["paseo-agent"]
        if a.sender_paseo_agent is not None and not marker_matches:
            raise Refused("the transport's sender ID does not match the sender's paseo-agent; take no action and tell the user")
        if statuses is None:
            if legacy or a.check_paseo or sender_status is None:
                raise Refused("could not read the Paseo agent list")
        else:
            availability = paseo_availability(statuses, sd["paseo-agent"])
            listed_inactive = availability in ("resumable", "unavailable")
            if availability != "live" and not (legacy and listed_inactive and marker_matches):
                raise Refused(f"the sender's paseo-agent is {availability}; hold the message")
        if legacy and not marker_matches and not recovering:
            raise Refused("message has no verified transport sender ID")
        if legacy:
            real, output = read_legacy_payload(root, msg, a.raw, a.recover_sha256)
            if not recovering:
                # Only consuming a file requires serialization through successful output.
                write_payload(output)
                os.unlink(real)
                return
    if recovering:
        print("historical sender marker unavailable; reconcile before acting, original retained", file=sys.stderr)
        write_payload(output)
    else:
        print("sender transport unverified without independent MCP evidence", file=sys.stderr)
        print(text if a.raw else msg["body"], end="")


def read_legacy_payload(root, ptr, raw, digest):
    base = os.path.normcase(os.path.realpath(msg_dir(root)))
    real = os.path.realpath(ptr["file"])
    try:
        inside = os.path.commonpath([base, os.path.normcase(real)]) == base != os.path.normcase(real)
    except ValueError:  # another drive on Windows
        inside = False
    if not inside or not os.path.isfile(real):
        raise Refused(f"file does not resolve to a regular file inside {base}; leaving it in place")
    if _git(root, "check-ignore", "-q", os.path.relpath(real, root).replace(os.sep, "/")).returncode != 0:
        raise Refused("the message directory is not ignored by Git; leaving the file in place")
    if digest is None:
        text = read_text(real)
    else:
        # Hash and decode the same bytes. The sender supplies the digest independently.
        data = Path(real).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest.lower():
            raise Refused("legacy payload differs from the confirmed digest")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise Invalid("legacy message is not UTF-8") from e
    msg = validate_message(parse_yaml(text))
    for k in ("mercury-message", "from", "to", "type", "task", "request-id"):
        if msg.get(k) != ptr.get(k):
            raise Refused(f"message {k} differs from the pointer; leaving the file in place")
    return real, text if raw else msg.get("body", "")


def write_payload(output):
    try:
        print(output, end="")
        sys.stdout.flush()
    except (OSError, ValueError) as e:
        raise Refused(f"could not write the message out ({e}); leaving the file in place")


def cmd_msg_check(a):
    text = read_stdin() if a.file == "-" else read_text(a.file)
    validate_message(parse_yaml(text))
    print("OK")


def build_parser():
    p = argparse.ArgumentParser(description="Mercury team address and message files (see mercury-dispatch.md).")
    p.add_argument("--root", help="main checkout (default: found through git rev-parse --git-common-dir)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, team=True, harness=True, session=True):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if team:
            s.add_argument("--team", required=True)
        publisher = fn in (cmd_register, cmd_set_model, cmd_move_session, cmd_seat, cmd_step_down)
        if publisher:
            s.add_argument("--migrate-team", action="store_true",
                           help="confirm all readers have upgraded before writing a mixed registry")
        if publisher or fn in (cmd_msg_read, cmd_msg_write):
            s.add_argument("--runtime-stdin", action="store_true", help="read a fresh local status JSON line first")
        if harness:
            s.add_argument("--harness", required=True, choices=HARNESSES)
        if session:
            s.add_argument("--session", help="default: CLAUDE_CODE_SESSION_ID (claude) or CODEX_THREAD_ID (codex)")
        return s

    s = add("register", cmd_register)
    s.add_argument("--model", required=True)
    s.add_argument("--paseo-agent", required=True)
    s.add_argument("--roles", required=True, help="comma list of roles, or a short description")
    s.add_argument("--name")
    s = add("list", cmd_list, harness=False, session=False)
    s.add_argument("--check-paseo", action="store_true")
    s.add_argument("--json", action="store_true")
    add("step-down", cmd_step_down)
    s = add("set-model", cmd_set_model)
    s.add_argument("--model", required=True, help="the model the host reports for this session now")
    s = add("move-session", cmd_move_session)
    s.add_argument("--from-session", required=True, help="the previous host session for this Paseo agent")
    s.add_argument("--paseo-agent", required=True)
    s = add("seat", cmd_seat)
    s.add_argument("--predecessor", required=True, help="<harness>-<session> of the stepped-down agent")
    s.add_argument("--model", required=True)
    s.add_argument("--paseo-agent", required=True)
    s.add_argument("--roles", help="default: the predecessor's roles")
    s.add_argument("--name")
    add("remove", cmd_remove)
    add("prune", cmd_prune, harness=False, session=False)
    s = add("msg-write", cmd_msg_write, harness=False, session=False)
    s.add_argument("--restricted", action="store_true", help="hold the message before reading the body")
    s.add_argument("--from-harness", required=True, choices=HARNESSES)
    s.add_argument("--from-session", required=True)
    s.add_argument("--to-harness", required=True, choices=HARNESSES)
    s.add_argument("--to-session", required=True)
    s.add_argument("--type", required=True, choices=TYPES)
    s.add_argument("--task")
    s.add_argument("--request-id", help="stable ID for a version 2 request or reply")
    s.add_argument("--legacy-v1", action="store_true", help="explicit compatibility for version 1 exchanges")
    s.add_argument("--print-file", action="store_true", help="print the UTF-8 file path for paseo send --prompt-file")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--body-file")
    g.add_argument("--body", choices=["-"], help="'-' reads the body from stdin")
    s = add("msg-read", cmd_msg_read)
    source = s.add_mutually_exclusive_group(required=True)
    source.add_argument("--message", help="full YAML message, or - for UTF-8 stdin")
    source.add_argument("--pointer", help="migration only: unread legacy pointer, or - for UTF-8 stdin")
    s.add_argument("--recover-sha256", help="confirmed digest for an unmarked old pointer; pipe a fresh sender status line first")
    s.add_argument("--sender-paseo-agent", help="the sender ID the transport showed (for example source-agent-id)")
    s.add_argument("--require-transport-sender", action="store_true",
                   help="legacy marker check only; direct transport cannot be verified and is refused")
    s.add_argument("--check-paseo", action="store_true",
                   help="require the default paseo ls check without MCP fallback")
    s.add_argument("--sender-stdin", action="store_true",
                   help="direct reads: pipe live sender status before the envelope if paseo ls is unavailable")
    s.add_argument("--raw", action="store_true")
    s = add("msg-check", cmd_msg_check, team=False, harness=False, session=False)
    s.add_argument("file")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # roles, bodies and paths may be non-ASCII whatever the console code page
        # A direct raw envelope already carries its original LF or CRLF terminators.
        direct_raw = a.fn == cmd_msg_read and a.message is not None and a.raw
        sys.stdout.reconfigure(encoding="utf-8", newline="" if direct_raw else None)
    try:
        if hasattr(a, "migrate_team"):
            if a.migrate_team:
                # Read stdin before taking the lock. Compare the seat owner under the lock.
                a.session, a.runtime_id = runtime_identity(a.harness, a.session, a.runtime_stdin)
            elif a.runtime_stdin:
                raise Invalid("--runtime-stdin on registration commands requires --migrate-team")
        a.fn(a)
    except Invalid as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 3
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
