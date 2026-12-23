// node:test reporter used by the grader (never in a trial workspace):
// one JSON line per finished test, so per-test results can be matched by name.
export default async function* reporter(source) {
  for await (const ev of source) {
    if ((ev.type === "test:pass" || ev.type === "test:fail") && ev.data.details?.type !== "suite") {
      yield JSON.stringify({ pass: ev.type === "test:pass", name: ev.data.name, file: ev.data.file ?? null,
                             skip: !!ev.data.skip, todo: !!ev.data.todo }) + "\n";
    }
  }
}
