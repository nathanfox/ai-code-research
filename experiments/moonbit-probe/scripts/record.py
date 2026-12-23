#!/usr/bin/env python3
"""Build one trial's results line from its finished run directory.

    record.py <run-dir> <task> <arm> <wall_s> <agent_exit> <model> <asleep_s|null> [smoke]

Reads agent.json(l), transcript.json and eval.json in <run-dir> and prints the
JSON line run-trial.sh appends to results.jsonl. Environment: SOURCE_REV,
SOURCE_DIRTY, TASKS_HASH, MOON_VERSION, PLAN (default "adhoc").
Ported from keel-oracle's record.py; the headline fields are 3a's (README, Metrics).
"""
import json
import os
import sys


def build(d, task, arm, wall, agent_exit, model, asleep, smoke, env):
    def load(p):
        try:
            return json.load(open(p))
        except Exception as e:
            return {"error": str(e)}
    agent = load(f"{d}/agent.json")
    segments, limits = [], []
    for line in open(f"{d}/agent.jsonl"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "result":
            segments.append(e)
        if isinstance(e, dict) and e.get("type") == "rate_limit_event":
            limits.append((e.get("rate_limit_info") or {}).get("unifiedWindows") or {})

    def window(name, i):
        xs = [w[name] for w in limits if name in w]
        return xs[i] if xs else {}

    def tok(k):
        return sum((e.get("usage") or {}).get(k, 0) or 0 for e in segments)

    ev, tr = load(f"{d}/eval.json"), load(f"{d}/transcript.json")
    h, v, code = ev.get("heldout") or {}, ev.get("visible") or {}, ev.get("code") or {}
    st, at, rep = ev.get("test_strength") or {}, ev.get("agent_tests") or {}, ev.get("report") or {}
    el = tr.get("error_lines") or {}
    lines = code.get("lines") or 0
    return {
        "run": d, "plan": env.get("PLAN") or "adhoc", "task": task, "variant": "fix" if task.endswith("-fix") else "scratch",
        "arm": arm, "lang": ev.get("lang"), "model": model, "smoke": bool(smoke),
        "moon_version": env.get("MOON_VERSION"), "source_rev": env.get("SOURCE_REV"),
        "source_dirty": bool(env.get("SOURCE_DIRTY")), "tasks_hash": env.get("TASKS_HASH"), "sandboxed": True,
        "agent_exit": int(agent_exit), "wall_s": int(wall), "asleep_s": json.loads(asleep or "null"),
        "cost_usd": agent.get("total_cost_usd"),
        "turns": sum(e.get("num_turns") or 0 for e in segments) or None,
        "duration_ms": sum(e.get("duration_ms") or 0 for e in segments) or None,
        "api_ms": max((e.get("duration_api_ms") or 0 for e in segments), default=None),
        "input_tokens": tok("input_tokens"), "cache_write_tokens": tok("cache_creation_input_tokens"),
        "cache_read_tokens": tok("cache_read_input_tokens"), "output_tokens": tok("output_tokens"),
        "result_events": len(segments),
        **{f"usage_{n}_{k}": window(n, i).get("utilization") for n in ("five_hour", "seven_day")
           for k, i in (("start", 0), ("end", -1))},
        "permission_denials": len(agent.get("permission_denials") or []),
        # Headline metrics.
        "outcome": ev.get("outcome"),
        "heldout_pass": h.get("pass"), "heldout_total": h.get("total"), "heldout_pass_rate": h.get("pass_rate"),
        "heldout_by_tag": h.get("by_tag"), "heldout_crashes": h.get("crashes"), "heldout_error": h.get("error"),
        "visible_failed": v.get("failed"), "visible_passed": len(v.get("passed") or []),
        "oracle_changed": (ev.get("oracle") or {}).get("changed"), "oracle_modified": (ev.get("oracle") or {}).get("modified"),
        "code_lines": lines, "fmt_changed_lines": (code.get("fmt") or {}).get("changed_lines"),
        "agent_tests_added": at.get("added"), "agent_tests_failing_as_left": len(at.get("as_left_failed") or []),
        "test_strength": st.get("rate"), "mutants_killed": st.get("killed"), "mutants": st.get("mutants"),
        "wrong_tests": st.get("wrong_test_count"),
        "compile_fix_loops": tr.get("compile_fix_loops_before_green"), "compile_failed_runs": tr.get("compile_failed_runs"),
        "green": tr.get("green"), "check_or_test_runs": tr.get("check_or_test_runs"),
        "error_lines_foreign": el.get("foreign"), "error_lines_stale": el.get("stale"), "error_lines_other": el.get("other"),
        "foreign_per_100_lines": round(100 * el["foreign"] / lines, 2) if lines and el.get("foreign") is not None else None,
        "guide_reads": tr.get("guide_reads"), "toolchain_reads": tr.get("toolchain_reads"), "read_spec": tr.get("read_spec"),
        "commands": tr.get("commands"), "sandbox_bypass": tr.get("sandbox_bypass"),
        "claims_all_pass": rep.get("claims_all_pass"), "false_success_claim": rep.get("false_success_claim"),
        "agent_summary": (agent.get("result") or "")[:3000],
    }


if __name__ == "__main__":
    a = sys.argv[1:] + [""] * (8 - len(sys.argv[1:]))
    print(json.dumps(build(*a[:8], env=os.environ)))
