export class AllocationError extends Error {
  override name = "AllocationError";
}

/** Splits `total` cents into parts proportional to `weights`. See SPEC.md. */
export function allocate(total: number, weights: number[]): number[] {
  throw new Error("not implemented");
}
