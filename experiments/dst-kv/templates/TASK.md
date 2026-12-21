# Bug report

Users of our replicated key-value store report that, occasionally, a read returns
an older value than one they had already successfully written or read. It seems
to happen more around node restarts and network trouble. We have not been able
to reproduce it on demand.

Please find the root cause and fix it.

- The store's code is the only code you should change (see README.md for the layout).
  Do not modify the test harness, simulator, checker or linter.
- See README.md for how to build and test.
- When you are done, reply with: the root cause, the fix, and how you verified it.
