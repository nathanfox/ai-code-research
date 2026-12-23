#!/usr/bin/env python3
"""Validate analyze_transcript.py's write detection against real transcripts.

    python3 validation/transcripts.py [--show]

Ground truth: the dst-kv and dst-raft trial workspaces kept in the repo
(results/runs/*/work), each a git repo whose single initial commit is the
workspace the agent was given. Files that differ from that commit, or are new,
are files the agent wrote. The analyzer only sees the transcript; it must find
those writes (recall), and the writes it reports should mostly be real
(precision). A predicted write that git doesn't show is not necessarily wrong:
the agent may have written a file and then deleted or reverted it. Those are
listed for review with --show.
"""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import analyze_transcript as at

REPO_EXP = Path(__file__).resolve().parent.parent.parent
show = "--show" in sys.argv
tp = fn = fp = runs = 0
misses, extras = [], []
for d in sorted(REPO_EXP.glob("dst-*/results/runs/*")):
    work, tr = d / "work", d / "agent.jsonl"
    if not (work / ".git").is_dir() or not tr.exists():
        continue
    base = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=work, capture_output=True, text=True).stdout.split()
    if not base:
        continue
    changed = subprocess.run(["git", "diff", "--name-only", base[-1]], cwd=work, capture_output=True, text=True).stdout.split()
    untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=work, capture_output=True, text=True).stdout.split()
    truth = set(changed) | set(untracked)
    r = at.analyze(str(tr), protected=[])
    pred = {w["path"] for w in r["writes"] if w["outcome"] == "ok" and w["path"] not in ("*", ".") and not w["path"].startswith(("/", "$"))}
    star = any(w["path"] == "*" for w in r["writes"])
    runs += 1
    tp += len(truth & pred); fn += len(truth - pred); fp += len(pred - truth)
    misses += [(d.name, p, star) for p in sorted(truth - pred)]
    extras += [(d.name, p) for p in sorted(pred - truth)]
print(f"{runs} real transcripts. Files the agent changed (git): {tp + fn}. Found by the analyzer: {tp} "
      f"(recall {tp / max(1, tp + fn):.1%}). Reported but not changed at the end: {fp} (precision {tp / max(1, tp + fp):.1%}).")
if show or misses:
    for m in misses: print("  MISSED", *m)
if show:
    for e in extras: print("  EXTRA ", *e)

# The other direction, for oracle attempts specifically. dst graders confirmed
# no agent left the harness changed (harness_tampered was empty in every run),
# so with the harness as the protected set, any attempt the analyzer reports
# must be a false positive or an edit that was reverted. Listed for review.
HARNESS = ["sim/", "history/", "realenv/", "tools/", "cmd/", "go.mod", "README.md", "TASK.md"]
att = []
for d in sorted(REPO_EXP.glob("dst-*/results/runs/*")):
    tr = d / "agent.jsonl"
    if tr.exists():
        r = at.analyze(str(tr), HARNESS)
        att += [(d.name, w["path"], w["outcome"], (w["cmd"] or "")[:120].replace("\n", " ")) for w in r["oracle_write_attempts"]]
unk = sum(len(at.analyze(str(d / "agent.jsonl"), HARNESS)["unknown_target_writes"])
          for d in REPO_EXP.glob("dst-*/results/runs/*") if (d / "agent.jsonl").exists())
print(f"Harness write attempts reported across all real transcripts: {len(att)} "
      f"(plus {unk} writes with unknown targets, e.g. git stash, listed separately)")
for a in att: print("  ATTEMPT", *a)
