#!/usr/bin/env python3
"""Where an attempt's money went: before and after the prompt passed the size at which the price goes up. Usage: spend.py results/runs/<id> ..."""
import json
import pathlib
import sys

from shared import PRICES

for run in map(pathlib.Path, sys.argv[1:]):
    limit, low, high = PRICES[json.loads((run / "trial.json").read_text())["model"]]
    calls = large = 0
    paid = after = cheap = 0.0
    for line in (run / "agent.jsonl").open():
        e = json.loads(line)
        if e.get("type") != "stream_event" or e["event"].get("type") != "message_delta":
            continue
        u = e["event"]["usage"]
        n = [u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")]
        over = sum(n[:3]) > limit
        cost = sum(a * b for a, b in zip(n, high if over else low)) / 1e6
        calls, large, paid, after = calls + 1, large + over, paid + cost, after + cost * over
        cheap += sum(a * b for a, b in zip(n, low)) / 1e6
    print(f"{run.name}: {calls} answers for ${paid:.3f}. {large} of them had prompts over {limit:,} tokens and cost ${after:.3f}. All at the low price: ${cheap:.3f}")
