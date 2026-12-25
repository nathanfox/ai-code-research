import type { Disk } from "./disk.ts";

export interface Store {
  get(key: string): string | undefined;
  set(key: string, value: string): void;
  delete(key: string): boolean;
  keys(): string[];
}

export function open(disk: Disk): Store {
  throw new Error("not implemented");
}
