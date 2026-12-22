#!/usr/bin/env python3
"""Show subscription quota per account window, from `paseo usage`. Read-only.

Implements packs/paseo/docs/quota.md (Mercury Issue #896). It prints numbers only: the raw Paseo output carries
account addresses, report IDs and icons, which never belong in a transcript. A missing, failed or outdated reading
is shown as unknown or with its age and state, never as free quota. Exit codes: 0 shown, 2 usage error, 3 no usable list or a failed refresh.
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

STOP = 5  # percent remaining below which a seat starts no new work (trial value, user decision 2026-12-23)
CLOSE = 20  # percent remaining from which a seat checks before every stage
TIMEOUT = 60  # seconds for one Paseo call


class Unavailable(Exception):  # exit 3
    pass


def run(argv):
    """Stdout and exit code. On a Windows timeout also end the children: `paseo.cmd` waits for one that holds the pipe."""
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as p:
        try:
            return p.communicate(timeout=TIMEOUT)[0], p.returncode
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            p.kill()
            raise


def paseo(*args):
    """Run `paseo usage ... --json`. MERCURY_PASEO_USAGE replaces `paseo usage` with a JSON argv."""
    try:
        argv = json.loads(os.environ.get("MERCURY_PASEO_USAGE") or '["paseo", "usage"]')
        argv[0] = shutil.which(argv[0]) or argv[0]  # `paseo.cmd` on Windows
        out, code = run([*argv, *args, "--json"])
        data = None if code else json.loads(out.decode("utf-8"))
    except (OSError, ValueError, TypeError, IndexError, subprocess.TimeoutExpired) as e:
        raise Unavailable(f"`paseo usage` could not be read ({type(e).__name__})")
    if not isinstance(data, (list, dict)) or "error" in data:
        raise Unavailable("`paseo usage` reported an error")  # its text can name the account
    return data


def when(text):
    """An ISO time with an offset that this machine can show in local time, or None."""
    try:
        t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return t if t.tzinfo and local(t) else None
    except (AttributeError, ValueError, OverflowError, OSError):
        return None


def local(t):
    return t.astimezone().strftime("%m-%d %H:%M")


def span(seconds):
    minutes = max(0, int(seconds // 60))
    return f"{minutes}m" if minutes < 120 else f"{minutes // 60}h" if minutes < 2880 else f"{minutes / 1440:.1f}d"


def obj(value):
    return value if isinstance(value, dict) else {}


def number(value):
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
    except OverflowError:  # an integer too large for a float
        return False


def word(value, other):
    """A source or status name such as `not_fetched`, else `other`: unexpected content is never printed."""
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z][\w-]{0,39}", value, re.ASCII) else other


def label(w):
    """Paseo's Claude, Codex and Antigravity labels are fixed words or model and limit names, not account names."""
    text = w.get("label")
    return " ".join(text.split()) if isinstance(text, str) and text.strip() and len(text) <= 60 and "@" not in text else "window"


def window_line(w, now, read):
    """`read` is the time of the reading: an old share used is compared with the share elapsed at that time."""
    w = obj(w)
    used, reset, length = w.get("usedPct"), when(w.get("resetsAt")), w.get("durationSeconds")
    name = label(w)
    if not number(used):
        return f"  {name}: unknown"
    if reset and reset <= now:
        return f"  {name}: unknown (this window reset {local(reset)}, after the reading)"
    text = f"  {name}: {round(used, 1):g}% used"
    if reset and read and number(length) and length:
        elapsed = min(100, max(0, 100 * (1 - (reset - read).total_seconds() / length)))
        text += f", {elapsed:.0f}% of window elapsed, gap {used - elapsed:+.0f}"
    if reset:
        text += f", resets {local(reset)} (in {span((reset - now).total_seconds())})"
    left = 100 - used
    return text + (" [STOP]" if left < STOP else " [CLOSE]" if left <= CLOSE else "")


def has_reading(entry):
    """At least one window states a share used. Without any number a refresh told nothing."""
    report = obj(entry.get("report"))
    windows = report.get("windows") if isinstance(report.get("windows"), list) else []
    return report.get("status") == "available" and any(number(obj(w).get("usedPct")) for w in windows)


def report_lines(entry, now, failed=False):
    # `fetchedAt` is the latest attempt. While a provider limits requests, Paseo keeps serving the last success.
    report, read = obj(entry.get("report")), entry.get("successfulAt") or entry.get("fetchedAt")
    status, note = word(report.get("status"), "unexpected status"), ", refresh deferred" if entry.get("refreshDeferred") else ""
    if status != "available":
        last = obj(entry.get("lastSuccessful"))
        if obj(last.get("report")).get("status") != "available":
            return [f": unknown ({status}{', refresh failed' if failed else ''})"]
        report, read, note = last["report"], last.get("fetchedAt"), f", latest attempt: {status}"
    note += ", refresh failed" if failed else ""
    read = when(read)
    age = f"read {span((now - read).total_seconds())} ago" if read else "reading time unknown"
    windows = report.get("windows")
    lines = [window_line(w, now, read) for w in windows] if isinstance(windows, list) else []
    return [f" ({age}{note})", *(lines or ["  unknown: no quota window reported"])]


def exception_lines(path, now):
    """Exceptions and reservations stated by the user. Expired ones are dropped, malformed ones named and ignored.

    `said` and `recorded` must be there but are not printed: other projects see this output."""
    try:
        items = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        return ["exceptions unknown: the file is unreadable; reservations you know of still hold"]
    lines = []
    for item in items if isinstance(items, list) else [None]:
        item = item if isinstance(item, dict) else {}
        until, reset_by = when(item.get("until")), when(item.get("reset_by"))
        reserve = "reserve_for" in item  # a reservation may have no end
        texts = [item.get(k) for k in ("source", "said", "recorded", *(["reserve_for"] if reserve else []))]
        dated = until or (reserve and "until" not in item)
        if not dated or ("reset_by" in item and not reset_by) or not all(isinstance(t, str) and t.strip() for t in texts):
            lines.append("malformed exception ignored; reservations you know of still hold")
        elif not until or until > now:
            source, _, _, *purpose = (" ".join(t.split()) for t in texts)
            if reserve:
                lines.append(f"RESERVED: {source} only for {purpose[0]}" + (f" until {local(until)}" if until else ""))
            else:
                lines.append(f"EXCEPTION: favor {source} until {local(until)}")
            if reset_by and reset_by > now:
                lines.append(f"  the user can reset {source} until {local(reset_by)}; remind the user, never do it yourself")
    return lines


def main(argv=None):
    p = argparse.ArgumentParser(description="Show subscription quota windows (see quota.md).")
    p.add_argument("--refresh", metavar="SOURCE",
                   help="fetch one source again, e.g. antigravity; only when quota.md calls for it")
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    path = Path(os.environ.get("MERCURY_QUOTA_EXCEPTIONS") or Path.home() / ".mercury" / "quota-exceptions.json")
    print("\n".join(exception_lines(path, dt.datetime.now(dt.timezone.utc))) or "no user exception in force")
    failed = set()
    try:
        entries = paseo()
        if not isinstance(entries, list) or not entries or not all(isinstance(e, dict) for e in entries):
            raise Unavailable("`paseo usage` returned no usable list")
        if args.refresh:
            if args.refresh not in [e.get("sourceId") for e in entries]:
                print(f"error: no source {args.refresh!r}", file=sys.stderr)
                return 2
            for i, e in enumerate(entries):
                if e.get("sourceId") == args.refresh:
                    key = e.get("id")  # goes through `paseo.cmd`, so let no shell character pass
                    safe = isinstance(key, str) and re.fullmatch(r"\w[\w:.-]{0,199}", key, re.ASCII)
                    try:
                        got = paseo("inspect", key, "--refresh") if safe else None
                    except Unavailable:
                        got = None
                    got = got[0] if isinstance(got, list) and got else got
                    same = isinstance(got, dict) and got.get("id") == key and got.get("sourceId") == args.refresh
                    if same and has_reading(got):
                        entries[i] = got
                        continue
                    failed.add(i)  # mark it, keep a dated reading and still show the other sources
                    if same and not has_reading(e) and not has_reading(obj(e.get("lastSuccessful"))):
                        entries[i] = got  # may carry a last success that the list lacked
    except Unavailable as e:
        print(f"quota unknown: {e}", file=sys.stderr)
        return 3
    now, seen = dt.datetime.now(dt.timezone.utc), {}
    for i, e in enumerate(entries):
        source = word(e.get("sourceId"), None)
        if not source:
            print("unrecognized source: unknown")
            continue
        seen[source] = seen.get(source, 0) + 1
        first, *rest = report_lines(e, now, i in failed)
        print(source + (f" #{seen[source]}" if seen[source] > 1 else "") + first, *rest, sep="\n")
    if failed:
        print(f"quota unknown: refreshing {args.refresh} returned no reading", file=sys.stderr)
    return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
