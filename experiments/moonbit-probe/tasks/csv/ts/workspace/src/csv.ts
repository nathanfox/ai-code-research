export class CsvError extends Error {
  override name = "CsvError";
}

/** Parses CSV text into records of fields. See SPEC.md. */
export function parseCsv(text: string): string[][] {
  throw new Error("not implemented");
}
