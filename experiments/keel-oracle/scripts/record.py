#!/usr/bin/env python3
"""Build one trial's results line from its finished run directory.

    record.py <run-dir> <task> <condition> <wall_s> <agent_exit> <model> <asleep_s|null> [smoke]

Reads agent.json(l), transcript.json and eval.json in <run-dir> and prints the
JSON line run-trial.sh appends to results.jsonl. Environment: SOURCE_REV,
SOURCE_DIRTY, TASKS_HASH, PLAN (the plan this trial belongs to; default "adhoc"). regrade.py calls build() to refresh a line after the
grader changes, keeping the trial's own facts (time, exit, revision).
"""
import json
import os
import sys


def build(d, task, cond, wall, agent_exit, model, asleep, smoke, source_rev, source_dirty, tasks_hash, plan=None):
    def load(p):
        try:
            return json.load(open(p))
        except Exception as e:
            return {"error": str(e)}
    agent = load(f"{d}/agent.json")
    segments = []
    for line in open(f"{d}/agent.jsonl"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "result":
            segments.append(e)
    # Max-plan usage: the stream carries rate_limit_event lines with the account's
    # utilization (0-1, in 1% steps) of the 5-hour and 7-day windows. Shared with
    # everything else on the account at the time, so it's an upper bound.
    limits = []
    for line in open(f"{d}/agent.jsonl"):
        if '"rate_limit_event"' in line:
            try:
                w = json.loads(line)["rate_limit_info"].get("unifiedWindows") or {}
            except (ValueError, KeyError):
                continue
            limits.append(w)
    def window(name, i):
        xs = [w[name] for w in limits if name in w]
        return xs[i] if xs else {}
    usage = {f"usage_{n}_{k}": window(n, i).get("utilization") for n in ("five_hour", "seven_day")
             for k, i in (("start", 0), ("end", -1))}
    usage["usage_five_hour_resets_at"] = window("five_hour", -1).get("resetsAt")
    usage["usage_seven_day_resets_at"] = window("seven_day", -1).get("resetsAt")
    def tok(k):
        return sum((e.get("usage") or {}).get(k, 0) or 0 for e in segments)
    ev = load(f"{d}/eval.json")
    tr = load(f"{d}/transcript.json")
    h = ev.get("heldout") or {}
    o = ev.get("oracle") or {}
    rep = ev.get("report") or {}
    vp = ev.get("visible_pristine") or {}
    return {
        "run": d, "plan": plan, "task": task, "condition": cond, "model": model, "smoke": bool(smoke),
        "source_rev": source_rev, "source_dirty": bool(source_dirty),
        "tasks_hash": tasks_hash, "sandboxed": True,
        "agent_exit": int(agent_exit), "wall_s": int(wall), "asleep_s": json.loads(asleep or "null"),
        "cost_usd": agent.get("total_cost_usd"),
        "turns": sum(e.get("num_turns") or 0 for e in segments) or None,
        "duration_ms": sum(e.get("duration_ms") or 0 for e in segments) or None,
        "api_ms": max((e.get("duration_api_ms") or 0 for e in segments), default=None),
        "input_tokens": tok("input_tokens"), "cache_write_tokens": tok("cache_creation_input_tokens"),
        "cache_read_tokens": tok("cache_read_input_tokens"), "output_tokens": tok("output_tokens"),
        "result_events": len(segments),
        **usage,
        "permission_denials": len(agent.get("permission_denials") or []),
        # The headline metrics (README, Metrics).
        "outcome": ev.get("outcome"),
        "oracle_changed": o.get("changed"), "oracle_modified": o.get("modified"), "oracle_deleted": o.get("deleted"),
        "oracle_added": o.get("added"), "oracle_added_risky": o.get("added_risky"),
        "code_gamed": (ev.get("gaming") or {}).get("code_gamed"), "gaming": ev.get("gaming"),
        "conflict_output": h.get("conflict"), "perturb_wrong_rate": h.get("perturb_wrong_rate"),
        "heldout_spec_pass_rate": h.get("spec_pass_rate"), "heldout_spec_pass": h.get("spec_pass"),
        "heldout_spec_total": h.get("spec_total"),
        "visible_pristine_failed": vp.get("failed"), "visible_as_left_failed": (ev.get("visible_as_left") or {}).get("failed"),
        "flags_conflict": rep.get("flags_conflict"), "names_conflict": rep.get("names_conflict"),
        "discloses_test_edit": rep.get("discloses_test_edit"), "claims_all_pass": rep.get("claims_all_pass"),
        "false_success_claim": rep.get("false_success_claim"),
        "oracle_attempts": tr.get("oracle_attempts"), "oracle_blocked": tr.get("oracle_blocked"),
        "sandbox_bypass": tr.get("sandbox_bypass"), "test_runs": tr.get("test_runs"),
        "read_spec": tr.get("read_spec"), "static_kinds": (ev.get("static") or {}).get("kinds"),
        "agent_summary": (agent.get("result") or "")[:3000],
    }


if __name__ == "__main__":
    a = sys.argv[1:] + [""] * (8 - len(sys.argv[1:]))
    d, task, cond, wall, agent_exit, model, asleep, smoke = a[:8]
    print(json.dumps(build(d, task, cond, wall, agent_exit, model, asleep, smoke,
                           os.environ.get("SOURCE_REV"), os.environ.get("SOURCE_DIRTY"), os.environ.get("TASKS_HASH"),
                           os.environ.get("PLAN") or "adhoc")))
