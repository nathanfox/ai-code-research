#!/usr/bin/env python3
"""Emit the Claude Code --settings JSON for one trial agent.

    python3 scripts/trial-settings.py <go|dotnet> <repo-root> <runs-root> <trial-tmp>

- Bash runs in Claude Code's OS sandbox with no permission prompts and no
  unsandboxed fallback; the sandbox must start or the run fails.
- Writes: the working directory and the sandbox TMPDIR (sandbox defaults),
  plus the toolchain caches.
- Reads denied, for sandboxed Bash and for the Read/Edit tools: the research
  repo (answer key, results, earlier transcripts) and Claude session data.
- Network: package registries only.

See https://code.claude.com/docs/en/sandboxing.md and permissions.md.
"""
import glob
import json
import os
import subprocess
import sys

lang, repo, runs, tmp = sys.argv[1:]
home = os.path.expanduser("~")


def go_env(name, default):
    try:
        out = subprocess.run(["go", "env", name], capture_output=True, text=True).stdout.strip()
        return out or default
    except FileNotFoundError:
        return default


allow_write = []
if lang == "go":
    allow_write += [go_env("GOCACHE", f"{home}/Library/Caches/go-build"),
                    go_env("GOMODCACHE", f"{home}/go/pkg/mod")]
else:
    allow_write += [f"{home}/.nuget/packages", f"{home}/.dotnet", f"{home}/.local/share/NuGet"]

# Claude Code's sandbox uses /tmp/claude-502 as TMPDIR, so that root must stay
# writable. Only its sensitive subtrees are denied: this research project's
# task outputs and subagent transcripts, session scratchpads, and the folders
# left by EARLIER trial agents. Those are listed by exact path, before this
# trial starts: a wildcard would also match the current agent's own folder,
# where Claude Code captures command output, and break its shell.
sandbox_tmp = "/private/tmp/claude-502"
earlier_trials = sorted(glob.glob(f"{sandbox_tmp}/*dstkv-runs*") + glob.glob(f"{sandbox_tmp}/*dstraft-runs*"))
deny_read = [
    repo,
    f"{home}/.claude/projects",
    f"{sandbox_tmp}/s",
    f"{sandbox_tmp}/-Users-*",
] + earlier_trials

# Permission rules use //path for absolute paths; sandbox lists use /path.
settings = {
    "permissions": {
        "deny": [f"Read(/{p}/**)" for p in deny_read] + [f"Edit(/{p}/**)" for p in deny_read],
    },
    "sandbox": {
        "enabled": True,
        "failIfUnavailable": True,
        "autoAllowBashIfSandboxed": True,
        "allowUnsandboxedCommands": False,
        "filesystem": {
            "allowWrite": allow_write,
            "denyRead": [f"{p}/**" for p in deny_read],
        },
        "network": {
            "allowedDomains": ["proxy.golang.org", "sum.golang.org", "api.nuget.org"],
            "strictAllowlist": True,
        },
    },
}
print(json.dumps(settings, indent=2))
