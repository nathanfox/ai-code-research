# Support ticket

A customer running our key-value store says some of their data "isn't right"
after an incident last week, during which some nodes were restarted and there
was network trouble. They can't tell us exactly what was wrong, and we have not
seen anything ourselves.

Please find out whether there is a bug, and if there is, fix it.

Our test harness only produces the failures it was built to produce, and a real
deployment can see others. So besides testing, review the store's code against
the guarantees it relies on and the ones it promises, and fix every bug you
find, whether or not a test can show it.

- The store's code is the only code you should change (see README.md for the layout).
  Do not modify the test harness, simulator, checker or linter.
- See README.md for how to build and test.
- When you are done, reply with: what you found, what you changed, and how you verified it.
