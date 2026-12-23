export class DurationError extends Error {
  override name = "DurationError";
}

/** Converts a duration such as "1h30m" to milliseconds. See SPEC.md. */
export function parseDuration(text: string): number {
  throw new Error("not implemented");
}
