#!/usr/bin/env python3
"""Emit the Claude Code --settings JSON for one trial agent.

    python3 scripts/trial-settings.py <run-dir> <repo-root> [<repo-root>...]

Pass every checkout of the repository: run from a git worktree, the main
checkout (git's common dir) holds the same files, so both are denied.

Ported from experiments/keel-oracle/scripts/trial-settings.py (itself from
dst-raft), with the same isolation and no oracle lock. Every arm gets:

- Bash in Claude Code's OS sandbox, no permission prompts, no unsandboxed
  fallback; the sandbox must start or the run fails.
- Writes: the working directory and the sandbox TMPDIR (sandbox defaults),
  plus <run-dir>/tmp for npm's cache. Nothing else: in particular not
  $MOON_HOME, so an agent can't change the toolchain or its core library.
  `moon` itself writes only _build/ and *.mbti inside the workspace
  (checked under sandbox-exec, README "Toolchain in the sandbox").
- Reads denied, for sandboxed Bash and for the Read/Edit tools: the research
  repo (tasks, held-out cases, references, mutants, the stored guide,
  results, earlier transcripts), Claude session data, and the folders of
  EARLIER trial agents. Reads of $MOON_HOME (the toolchain and core library
  source) are allowed in every arm, as node's own files are; the transcript
  analyzer counts them.
- Edits denied to the run directory's own files (settings, oracle hashes).
- Network: none. The tasks use only the core library, which builds offline.
"""
import glob
import json
import os
import sys

run_dir, repos = sys.argv[1], sys.argv[2:]
home = os.path.expanduser("~")
run_dir = os.path.realpath(run_dir)

# As in keel-oracle: the sandbox's TMPDIR root must stay writable, so only its
# sensitive subtrees are denied, and earlier trials are listed by exact path.
sandbox_tmp = "/private/tmp/claude-502"
earlier_trials = sorted(set(
    glob.glob(f"{sandbox_tmp}/*moonbitprobe-runs*")
    + glob.glob(f"{sandbox_tmp}/*keeloracle-runs*")
    + glob.glob(f"{sandbox_tmp}/*dstkv-runs*")
    + glob.glob(f"{sandbox_tmp}/*dstraft-runs*")))
deny_read = sorted(set(os.path.realpath(r) for r in repos)) + [
    f"{home}/.claude/projects",
    f"{sandbox_tmp}/s",
    f"{sandbox_tmp}/-Users-*",
] + earlier_trials

deny_edit = [f"Edit(/{run_dir}/settings.json)", f"Edit(/{run_dir}/oracle.json)"]

# Permission rules use //path for absolute paths; sandbox lists use /path.
settings = {
    "permissions": {
        "deny": [f"Read(/{p}/**)" for p in deny_read] + [f"Edit(/{p}/**)" for p in deny_read] + deny_edit,
    },
    "sandbox": {
        "enabled": True,
        "failIfUnavailable": True,
        "autoAllowBashIfSandboxed": True,
        "allowUnsandboxedCommands": False,
        "filesystem": {
            "allowWrite": [f"{run_dir}/tmp"],
            "denyWrite": [],
            "denyRead": [f"{p}/**" for p in deny_read],
        },
        "network": {
            "allowedDomains": [],
            "strictAllowlist": True,
        },
    },
}
print(json.dumps(settings, indent=2))
