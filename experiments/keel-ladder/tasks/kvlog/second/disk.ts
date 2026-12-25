/** The disk a store lives on. SPEC.md, section 2, says what each operation does and what survives a crash. */
export interface Disk {
  list(): string[];
  read(name: string): Uint8Array;
  append(name: string, data: Uint8Array): void;
  truncate(name: string, length: number): void;
  sync(name: string): void;
  rename(from: string, to: string): void;
  remove(name: string): void;
  syncNames(): void;
}
