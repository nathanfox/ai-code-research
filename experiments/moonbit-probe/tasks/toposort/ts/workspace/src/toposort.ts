export class CycleError extends Error {
  override name = "CycleError";
  readonly remaining: string[];

  constructor(remaining: string[]) {
    super(`dependency cycle among: ${remaining.join(", ")}`);
    this.remaining = remaining;
  }
}

/** Orders tasks so each comes after its dependencies. See SPEC.md. */
export function topoSort(deps: Record<string, string[]>): string[] {
  throw new Error("not implemented");
}
