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
  const before = new Map<string, Set<string>>(); // task -> tasks it waits for
  const after = new Map<string, Set<string>>(); // task -> tasks waiting for it
  const node = (t: string) => {
    if (!before.has(t)) { before.set(t, new Set()); after.set(t, new Set()); }
  };
  for (const task of Object.keys(deps)) {
    node(task);
    for (const d of deps[task]) {
      node(d);
      before.get(task)!.add(d);
      after.get(d)!.add(task);
    }
  }
  const waiting = new Map<string, number>();
  for (const [t, s] of before) waiting.set(t, s.size);
  const ready = [...waiting].filter(([, n]) => n === 0).map(([t]) => t);
  const out: string[] = [];
  while (ready.length > 0) {
    // Few tasks: a linear scan for the smallest is simpler than a heap.
    let best = 0;
    for (let i = 1; i < ready.length; i++) if (ready[i] < ready[best]) best = i;
    const t = ready.splice(best, 1)[0];
    out.push(t);
    for (const u of after.get(t)!) {
      const n = waiting.get(u)! - 1;
      waiting.set(u, n);
      if (n === 0) ready.push(u);
    }
  }
  if (out.length < before.size) {
    const placed = new Set(out);
    throw new CycleError([...before.keys()].filter((t) => !placed.has(t)).sort());
  }
  return out;
}
