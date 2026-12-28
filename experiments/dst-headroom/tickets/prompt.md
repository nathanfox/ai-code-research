# Task

{{TICKET}}

Find the cause and fix it in this repository. Keep the public API as it is. The existing tests must still pass.

- There is no network. The packages for `net10.0` are already restored, so use `--no-restore` and `-f net10.0`.
- These test projects are ready to use. Others can't be restored here:
{{TESTS}}
- Tests that need a database or a message broker can't run here.
- You may add tests. Only your changes to source files are used, so don't add packages or change project files or build settings.

When you're done, reply with the cause, what you changed, and what you ran to check it.
