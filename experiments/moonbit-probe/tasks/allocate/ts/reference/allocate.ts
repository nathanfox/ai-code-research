export class AllocationError extends Error {
  override name = "AllocationError";
}

const isCount = (x: unknown): x is number => Number.isSafeInteger(x) && (x as number) >= 0;

/** Splits `total` cents into parts proportional to `weights`. See SPEC.md. */
export function allocate(total: number, weights: number[]): number[] {
  if (!isCount(total)) throw new AllocationError(`total must be a non-negative safe integer, got ${total}`);
  if (!Array.isArray(weights) || weights.length === 0 || !weights.every(isCount)) {
    throw new AllocationError("weights must be a non-empty array of non-negative safe integers");
  }
  // BigInt keeps total × weight exact; it can exceed 2^53.
  const t = BigInt(total);
  const w = weights.map(BigInt);
  const sum = w.reduce((a, b) => a + b, 0n);
  if (sum === 0n) throw new AllocationError("at least one weight must be above zero");
  const parts = w.map((x) => (t * x) / sum);
  const rems = w.map((x) => (t * x) % sum); // remainder over the same denominator, so comparable
  let left = t - parts.reduce((a, b) => a + b, 0n);
  const order = rems.map((r, i) => i).sort((a, b) => (rems[a] === rems[b] ? a - b : rems[a] > rems[b] ? -1 : 1));
  for (const i of order) {
    if (left === 0n) break;
    parts[i] += 1n;
    left -= 1n;
  }
  return parts.map(Number);
}
