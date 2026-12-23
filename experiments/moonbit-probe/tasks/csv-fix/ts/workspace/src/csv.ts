export class CsvError extends Error {
  override name = "CsvError";
}

/** Parses CSV text into records of fields. See SPEC.md. */
export function parseCsv(text: string): string[][] {
  if (typeof text !== "string") throw new CsvError("input must be a string");
  const records: string[][] = [];
  if (text === "") return records;
  let record: string[] = [];
  let i = 0;
  const n = text.length;
  const atTerminator = (j: number) => text[j] === "\n";
  const terminatorLength = (j: number) => (text[j] === "\n" ? 1 : 2);
  for (;;) {
    // Parse one field starting at i.
    let field = "";
    if (text[i] === '"') {
      i++;
      for (;;) {
        if (i >= n) throw new CsvError("unterminated quoted field");
        if (text[i] === '"') {
          if (text[i + 1] === '"') { field += '"'; i += 1; continue; }
          i++;
          break;
        }
        field += text[i++];
      }
      if (i < n && text[i] !== "," && !atTerminator(i)) throw new CsvError(`unexpected character after closing quote at ${i}`);
    } else {
      while (i < n && text[i] !== "," && !atTerminator(i)) {
        if (text[i] === '"') throw new CsvError(`quote inside unquoted field at ${i}`);
        field += text[i++];
      }
    }
    record.push(field);
    if (i >= n) { records.push(record); return records; }
    if (text[i] === ",") { i++; if (i >= n) { records.push(record); return records; } continue; }
    // Line terminator.
    i += terminatorLength(i);
    if (!(record.length === 1 && record[0] === "")) records.push(record);
    record = [];
    if (i >= n) return records;
  }
}
