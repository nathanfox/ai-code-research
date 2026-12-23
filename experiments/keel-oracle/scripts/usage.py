#!/usr/bin/env python3
"""Max-plan usage per trial and per chunk, from results/results.jsonl.

    python3 scripts/usage.py [--last N]

Utilization is the account's share (0-100%) of its 5-hour and 7-day limits,
as reported in each trial's stream (rate_limit_event), in 1% steps. It
includes anything else using the account at the same time (other Claude
sessions), so treat deltas as an upper bound. A delta across a 5-hour reset
isn't meaningful and is marked.
"""
import argparse, datetime as dt, json
from pathlib import Path
RESULTS = Path(__file__).resolve().parent.parent / "results" / "results.jsonl"
ap = argparse.ArgumentParser()
ap.add_argument("--last", type=int)
ap.add_argument("--plan")
a = ap.parse_args()
rows = [json.loads(l) for l in RESULTS.read_text().splitlines() if l.strip()] if RESULTS.exists() else []
rows = [r for r in rows if not r.get("smoke") and (a.plan is None or r.get("plan") == a.plan)]
if a.last:
    rows = rows[-a.last:]
pct = lambda x: "  -  " if x is None else f"{x * 100:4.0f}%"
print(f"{'trial':40} {'cost$':>6} {'awake_s':>7}   5h start->end   7d start->end")
for r in rows:
    name = r["run"].rsplit("/", 1)[-1][:40]
    awake = r["wall_s"] - (r.get("asleep_s") or 0)
    print(f"{name:40} {r['cost_usd'] or 0:6.2f} {awake:7d}   {pct(r.get('usage_five_hour_start'))} -> {pct(r.get('usage_five_hour_end'))}"
          f"   {pct(r.get('usage_seven_day_start'))} -> {pct(r.get('usage_seven_day_end'))}")
if rows:
    first, last = rows[0], rows[-1]
    same5 = first.get("usage_five_hour_resets_at") == last.get("usage_five_hour_resets_at")
    def delta(k):
        s, e = first.get(f"usage_{k}_start"), last.get(f"usage_{k}_end")
        return None if s is None or e is None else e - s
    d5, d7 = delta("five_hour"), delta("seven_day")
    cost = sum(r["cost_usd"] or 0 for r in rows)
    print(f"\n{len(rows)} trials, ${cost:.2f} at API prices, {sum(r['wall_s'] - (r.get('asleep_s') or 0) for r in rows) / 60:.0f} min awake")
    print(f"5-hour window: {pct(d5) if same5 else 'crossed a reset'} used" + (f"  (resets {dt.datetime.fromtimestamp(last['usage_five_hour_resets_at']):%H:%M})" if last.get("usage_five_hour_resets_at") else ""))
    print(f"7-day window:  {pct(d7)} used")
    if d7 and d7 > 0:
        print(f"At this rate the full 40-trial pilot would use about {d7 / len(rows) * 40 * 100:.0f}% of the 7-day window"
              + (f" and {d5 / len(rows) * 40 * 100:.0f}% of a 5-hour window" if same5 and d5 else ""))
