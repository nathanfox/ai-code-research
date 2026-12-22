#!/usr/bin/env python3
"""Seconds a trial spent with the machine asleep, from the macOS power log.

    python3 scripts/asleep.py <run-id> <wall_s>      # one trial
    python3 scripts/asleep.py --backfill <results.jsonl>

A run id starts with its UTC start time (20261222T190400Z-...). Wall time
includes any sleep, which pauses the agent, its commands and real-time chaos
tests alike, so wall times are only comparable once sleep is subtracted.
Cost, tokens, API time and grading (simulated time) are unaffected.

Asleep = from "Entering Sleep" to the next wake (full or dark). Brief dark
wakes count as awake. Prints null when the power log is unavailable (not
macOS) or no longer covers the trial (macOS keeps about a week).
"""

import datetime as dt
import json
import re
import subprocess
import sys

UTC = dt.timezone.utc


def sleep_intervals():
    try:
        out = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None, None
    events = []
    for line in out.splitlines():
        m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ([+-]\d{4}) +(Sleep|Wake|DarkWake)\s", line)
        if not m or not ("Entering Sleep" in line or "Wake from" in line):
            continue
        t = dt.datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S %z").astimezone(UTC)
        events.append((t, m.group(3)))
    if not events:
        return None, None
    events.sort()
    intervals = []
    for i, (t, kind) in enumerate(events):
        if kind == "Sleep":
            woke = next((u for u, k in events[i + 1:] if k != "Sleep"), None)
            intervals.append((t, woke or dt.datetime.now(UTC)))
    return events[0][0], intervals


def run_start(run_id):
    name = run_id.rstrip("/").split("/")[-1]
    return dt.datetime.strptime(name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def asleep_s(log_start, intervals, run_id, wall_s):
    if intervals is None:
        return None
    start = run_start(run_id)
    if start < log_start:
        return None
    end = start + dt.timedelta(seconds=float(wall_s))
    return round(sum(max(0.0, (min(end, b) - max(start, a)).total_seconds()) for a, b in intervals))


def main():
    log_start, intervals = sleep_intervals()
    if sys.argv[1] == "--backfill":
        path = sys.argv[2]
        lines = open(path).read().splitlines()
        out = []
        for line in lines:
            r = json.loads(line)
            if "asleep_s" not in r:
                r["asleep_s"] = asleep_s(log_start, intervals, r["run"], r["wall_s"])
                line = json.dumps(r)
            out.append(line)
        open(path, "w").write("\n".join(out) + "\n")
        return
    print(json.dumps(asleep_s(log_start, intervals, sys.argv[1], sys.argv[2])))


if __name__ == "__main__":
    main()
