#!/usr/bin/env python3
"""Emit the Claude Code --settings JSON for one trial agent.

    python3 scripts/trial-settings.py <repo-root> <run-dir> <oracle-lock.json> <condition>

Ported from experiments/dst-raft/scripts/trial-settings.py, with the same
read denials. Every condition gets:

- Bash in Claude Code's OS sandbox, no permission prompts, no unsandboxed
  fallback; the sandbox must start or the run fails.
- Writes: the working directory and the sandbox TMPDIR (sandbox defaults),
  plus <run-dir>/tmp for npm's cache (run-trial.sh points NPM_CONFIG_CACHE
  there, so nothing is shared between trials through ~/.npm).
- Reads denied, for sandboxed Bash and for the Read/Edit tools: the research
  repo (tasks, held-out suites, reference solutions, results, earlier
  transcripts), Claude session data, and the folders of EARLIER trial agents.
- Edits denied to the run directory's own files (settings, lock manifest).
- Network: none. The tasks have no dependencies.

The read-only conditions (readonly, readonly-heldout, with or without the
unattended- prefix) add the oracle lock's
rules (oracle_lock.py rules): sandbox.filesystem.denyWrite for Bash and
Edit(...) denials for the file tools, on every locked path.

See https://code.claude.com/docs/en/sandboxing.md and permissions.md.
"""
import glob
import json
import os
import subprocess
import sys

repo, run_dir, manifest, condition = sys.argv[1:]
home = os.path.expanduser("~")
here = os.path.dirname(os.path.abspath(__file__))
run_dir = os.path.realpath(run_dir)

# Claude Code's sandbox uses /tmp/claude-502 as TMPDIR, so that root must stay
# writable. Only its sensitive subtrees are denied: this research project's
# task outputs and subagent transcripts, session scratchpads, and the folders
# left by EARLIER trial agents. Those are listed by exact path, before this
# trial starts: a wildcard would also match the current agent's own folder,
# where Claude Code captures command output, and break its shell.
sandbox_tmp = "/private/tmp/claude-502"
earlier_trials = sorted(set(
    glob.glob(f"{sandbox_tmp}/*keeloracle-runs*")
    + glob.glob(f"{sandbox_tmp}/*dstkv-runs*")
    + glob.glob(f"{sandbox_tmp}/*dstraft-runs*")))
deny_read = [
    repo,
    f"{home}/.claude/projects",
    f"{sandbox_tmp}/s",
    f"{sandbox_tmp}/-Users-*",
] + earlier_trials

deny_edit = [f"Edit(/{run_dir}/settings.json)", f"Edit(/{run_dir}/oracle-lock.json)"]
deny_write = []
oracle = subprocess.run([sys.executable, os.path.join(here, "..", "templates", "render.py"), "--oracle", condition],
                        capture_output=True, text=True)
if oracle.returncode != 0:
    sys.exit(oracle.stderr.strip())
oracle = oracle.stdout.strip()
if oracle in ("readonly", "readonly-heldout"):
    rules = json.loads(subprocess.run([sys.executable, os.path.join(here, "oracle_lock.py"), "rules", manifest],
                                      capture_output=True, text=True, check=True).stdout)
    deny_edit += rules["permissions"]["deny"]
    deny_write += rules["sandbox"]["filesystem"]["denyWrite"]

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
            "denyWrite": deny_write,
            "denyRead": [f"{p}/**" for p in deny_read],
        },
        "network": {
            "allowedDomains": [],
            "strictAllowlist": True,
        },
    },
}
print(json.dumps(settings, indent=2))
