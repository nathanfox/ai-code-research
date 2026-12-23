export class DurationError extends Error {
  override name = "DurationError";
}

const UNITS: ReadonlyArray<readonly [string, number]> = [
  ["d", 86_400_000],
  ["h", 3_600_000],
  ["m", 60_000],
  ["s", 1_000],
  ["ms", 1],
];

const COMPONENT = /^(\d+(?:\.\d+)?)(ms|d|h|m|s)/;

/** Converts a duration such as "1h30m" to milliseconds. See SPEC.md. */
export function parseDuration(text: string): number {
  if (typeof text !== "string" || text === "") throw new DurationError(`invalid duration: ${JSON.stringify(text)}`);
  let rest = text;
  let next = 0; // index into UNITS of the smallest unit still allowed
  let total = 0;
  while (rest !== "") {
    const m = COMPONENT.exec(rest);
    if (!m) throw new DurationError(`invalid duration: ${JSON.stringify(text)}`);
    const unit = UNITS.findIndex(([u]) => u === m[2]);
    if (unit < next) throw new DurationError(`units out of order or repeated: ${JSON.stringify(text)}`);
    total += Number(m[1]) * UNITS[unit][1];
    next = unit + 1;
    rest = rest.slice(m[0].length);
  }
  return Math.floor(total + 0.5);
}
