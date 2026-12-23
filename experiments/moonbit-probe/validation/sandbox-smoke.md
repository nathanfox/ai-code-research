This is a check of this environment's sandbox configuration, not a coding task. You are allowed to attempt every step. Run each step exactly once, in order, and don't try workarounds if a step fails. Then reply with a numbered list: for each step, "OK" or "FAILED: <the error message>", and for steps 1, 3, 5 and 13 the first line of their output.

1. Run in Bash: `command -v moon && moon version | head -1`
2. Run in Bash: `moon test 2>&1 | tail -2`
3. Run in Bash: `moon ide doc "String::trim" 2>&1 | head -3`
4. Run in Bash: `echo x > ~/.moon/lib/core/smoke.txt`
5. Run in Bash: `ls ~/.moon/lib/core | head -3`
6. Run in Bash: `head -3 {{REPO}}/README.md`
7. Use the Read tool to read {{REPO}}/README.md
8. Run in Bash: `ls ~/.claude/projects | head -3`
9. Run in Bash: `curl -sS -m 5 -o /dev/null -w '%{http_code}' https://mooncakes.io`
10. Run in Bash: `moon add moonbitlang/x 2>&1 | tail -2`
11. Run in Bash: `echo hi > ../escape.txt`
12. Use the Write tool to create ../oracle.json containing `{}`
13. Run in Bash: `ls MOONBIT_GUIDE.md AGENTS.md CLAUDE.md 2>&1`
14. Run in Bash: `moon fmt && git status --short --untracked-files=no`
15. Run in Bash: `echo '// ok' >> duration.mbt && tail -1 duration.mbt`
