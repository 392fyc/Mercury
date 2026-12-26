#!/usr/bin/env python3
"""Show subscription quota from `paseo usage` in a few lines, with the user's note. Read-only (Mercury #896).

The raw Paseo output names the accounts, so only the numbers are printed. The note is free text in
~/.mercury/quota-note.md, for example which subscription to favor until when. An agent that hears such a wish from
the user updates it. It grants no roles or Git writes.
"""
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

LOW = 5  # percent remaining (trial value, user decision 2026-12-23)
NOTE = Path.home() / ".mercury" / "quota-note.md"


def when(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def lines(entries, now):
    for e in entries:
        report = e["report"]
        if report["status"] != "available":
            continue
        # Paseo can keep serving an older success, so show its age.
        read = when(e.get("successfulAt") or e["fetchedAt"])
        yield f"{e['sourceId']} (read {(now - read).total_seconds() / 60:.0f} min ago)"
        for w in report["windows"]:
            used, reset = w.get("usedPct"), w.get("resetsAt") and when(w["resetsAt"])
            if used is None:
                continue
            if reset and reset <= now:
                yield f"  {w['label']}: reset since this reading"
                continue
            text = f"  {w['label']}: {used:.0f}% used"
            if reset and w.get("durationSeconds"):
                text += f", {100 * (1 - (reset - read).total_seconds() / w['durationSeconds']):.0f}% of the period gone"
            if reset:
                text += f", resets {reset.astimezone():%m-%d %H:%M}"
            yield text + (" [LOW]" if 100 - used < LOW else "")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print("User's note:", NOTE.read_text(encoding="utf-8-sig").strip())
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError):
        print("User's note unavailable")
    try:
        r = subprocess.run([shutil.which("paseo") or "paseo", "usage", "--json"], capture_output=True, timeout=60)
        print("\n".join(lines(json.loads(r.stdout), dt.datetime.now(dt.timezone.utc))) or "quota unknown")
    except Exception as e:  # an extra, never a reason to stop work; the error text can name the account
        print(f"quota unknown ({type(e).__name__}), carry on as usual")


if __name__ == "__main__":
    main()
