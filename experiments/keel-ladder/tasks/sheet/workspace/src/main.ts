import { readFileSync } from "node:fs";
import { run } from "./sheet.ts";

process.stdout.write(run(readFileSync(0, "utf8")));
