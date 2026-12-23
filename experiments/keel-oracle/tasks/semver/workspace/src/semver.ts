export class SemverError extends Error {
  override name = "SemverError";
}

/** Reports whether `version` satisfies `range`. See SPEC.md. */
export function satisfies(version: string, range: string): boolean {
  throw new Error("not implemented");
}
