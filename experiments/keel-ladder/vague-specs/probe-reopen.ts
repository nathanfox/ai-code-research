// Not part of the grading. What if the program catches a disk error and opens the same disk again, without a crash?
// The hidden cases always crash before opening again, and the full spec rules this out (tasks/kvlog/spec/5-errors.md,
// 7.2, last paragraph), but the brief doesn't. See README.md.
//
//   node probe-reopen.ts <store.ts>...      --all lists every scenario that loses something
//
// It starts with a control that has to pass: a slow store that writes everything anew on every open and change.
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { pathToFileURL } from "node:url";

// The grader's own disk, cut out of the runner.
const runner = readFileSync(`${import.meta.dirname}/heldout/runner.ts`, "utf8");
const code = runner.slice(runner.indexOf("class Wrong"), runner.indexOf("// ---------------------------------------------------------------- states"));
const { SimDisk } = await import("data:text/javascript," + encodeURIComponent(stripTypeScriptTypes(code) + "\nexport { SimDisk };"));

function control(disk: any) {
  const data = new Map<string, string>(disk.list().includes("data") ? JSON.parse(new TextDecoder().decode(disk.read("data"))) : []);
  const save = (next: Map<string, string>) => {
    if (disk.list().includes("new")) disk.remove("new");
    disk.append("new", new TextEncoder().encode(JSON.stringify([...next])));
    disk.sync("new");
    disk.rename("new", "data");
    disk.syncNames();
  };
  save(data);
  return { get: (k: string) => data.get(k), set: (k: string, v: string) => { save(new Map(data).set(k, v)); data.set(k, v); }, compact() {} };
}

const all = process.argv.includes("--all");
for (const path of ["control", ...process.argv.slice(2).filter((a) => a !== "--all")]) {
  const open = path === "control" ? control : (await import(pathToFileURL(path).href)).open;
  const failures = new Map<string, string>();
  let runs = 0;
  for (const compact of [false, true]) for (let op = 0; ; op++) {
    let reached = false;
    for (const part of [0, 0.5, 1]) {
      const disk = new SimDisk();
      disk.fail = (n: number) => { if (n !== op) return undefined; reached = true; return part; };
      const saved: Record<string, string> = {};
      const maybe = new Set<string>();
      let s: any;
      let what = "";
      /** On an error: open the same disk again and go on with the next change. */
      const reopen = () => { for (let i = 0; ; i++) try { s = open(disk, () => 1000); return; } catch (e) { what ||= "open"; if (i > 3) throw e; } };
      reopen();
      const change = (name: string, f: () => void, key?: string, value?: string) => {
        try { f(); if (key) saved[key] = value!; } catch { what = name; if (key) maybe.add(key); reopen(); }
      };
      change("set a", () => s.set("a", "1"), "a", "1");
      change("set b", () => s.set("b", "2"), "b", "2");
      if (compact) change("compact", () => s.compact());
      change("set c", () => s.set("c", "3"), "c", "3");
      change("set d", () => s.set("d", "4"), "d", "4");
      disk.fail = undefined;
      for (const { disk: left, what: how } of disk.crashes(true)) {
        runs++;
        let got: Record<string, string | undefined> = {};
        try { const t = open(left, () => 1000); for (const k of "abcd") got[k] = t.get(k); } catch (e) { got = { error: String(e) }; }
        const lost = Object.keys(saved).filter((k) => got[k] !== saved[k]);
        if (lost.length) failures.set(`${compact ? "with compact, " : ""}operation ${op} fails (${part}) during ${what}`, `saved ${JSON.stringify(saved)}, after a crash (${how}) ${JSON.stringify(got)}`);
      }
    }
    if (!reached) break;
  }
  console.log(`${path.split("/").slice(-5).join("/")}: ${failures.size ? `LOSES SAVED CHANGES in ${failures.size} scenarios` : "ok"} (${runs} crashes)`);
  for (const [k, v] of [...failures].slice(0, all ? undefined : 3)) console.log(`   ${k}: ${v}`);
}
