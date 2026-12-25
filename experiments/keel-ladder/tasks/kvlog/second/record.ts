// The on-disk record: the unit that is written with one append and is either valid as a whole or ignored.
//
//   u32 payload length | u32 CRC-32 | u32 CRC-32C | payload
//   payload: f64 time, then the operations
//   operation: u8 kind (+ HAS_EXPIRY) | u32 key length | key | [u32 value length | value] | [f64 expiry]
//
// Both checksums cover the length field and the payload. Strings are raw UTF-16LE, so unpaired surrogates survive.

export type Op =
  | { kind: "set"; key: string; value: string; expires: number | undefined }
  | { kind: "touch"; key: string; expires: number | undefined }
  | { kind: "delete"; key: string };

export interface Rec {
  time: number;
  ops: Op[];
}

const DELETE = 0;
const SET = 1;
const TOUCH = 2;
const HAS_EXPIRY = 4;

const HEADER = 12;
const MIN_PAYLOAD = 8;

function crcTable(polynomial: number): Uint32Array {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let bit = 0; bit < 8; bit++) c = c & 1 ? (c >>> 1) ^ polynomial : c >>> 1;
    table[i] = c >>> 0;
  }
  return table;
}

const CRC32 = crcTable(0xedb88320);
const CRC32C = crcTable(0x82f63b78);

function crcUpdate(table: Uint32Array, crc: number, bytes: Uint8Array, from: number, to: number): number {
  for (let i = from; i < to; i++) crc = (table[(crc ^ bytes[i]!) & 0xff]! ^ (crc >>> 8)) >>> 0;
  return crc;
}

function checksum(table: Uint32Array, bytes: Uint8Array, start: number, end: number): number {
  const crc = crcUpdate(table, 0xffffffff, bytes, start, start + 4);
  return (crcUpdate(table, crc, bytes, start + HEADER, end) ^ 0xffffffff) >>> 0;
}

function opSize(op: Op): number {
  let size = 1 + 4 + op.key.length * 2;
  if (op.kind === "set") size += 4 + op.value.length * 2;
  if (op.kind !== "delete" && op.expires !== undefined) size += 8;
  return size;
}

export function encode(rec: Rec): Uint8Array {
  let size = HEADER + 8;
  for (const op of rec.ops) size += opSize(op);

  // A plain array with a buffer of its own: a disk may keep it, or slice it.
  const bytes = new Uint8Array(size);
  const view = new DataView(bytes.buffer);
  const text = Buffer.from(bytes.buffer);
  let at = HEADER;
  const putString = (s: string): void => {
    view.setUint32(at, s.length, true);
    at += 4;
    text.write(s, at, s.length * 2, "utf16le");
    at += s.length * 2;
  };

  view.setFloat64(at, rec.time, true);
  at += 8;
  for (const op of rec.ops) {
    const expires = op.kind === "delete" ? undefined : op.expires;
    const kind = op.kind === "set" ? SET : op.kind === "touch" ? TOUCH : DELETE;
    view.setUint8(at, expires === undefined ? kind : kind | HAS_EXPIRY);
    at += 1;
    putString(op.key);
    if (op.kind === "set") putString(op.value);
    if (expires !== undefined) {
      view.setFloat64(at, expires, true);
      at += 8;
    }
  }

  view.setUint32(0, size - HEADER, true);
  view.setUint32(4, checksum(CRC32, bytes, 0, size), true);
  view.setUint32(8, checksum(CRC32C, bytes, 0, size), true);
  return bytes;
}

/** Decodes the record that starts at `start`. Returns undefined if there is no complete, undamaged record there. */
export function decode(bytes: Uint8Array, start: number): { rec: Rec; end: number } | undefined {
  if (bytes.length - start < HEADER + MIN_PAYLOAD) return undefined;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const length = view.getUint32(start, true);
  const end = start + HEADER + length;
  if (length < MIN_PAYLOAD || end > bytes.length) return undefined;
  if (view.getUint32(start + 4, true) !== checksum(CRC32, bytes, start, end)) return undefined;
  if (view.getUint32(start + 8, true) !== checksum(CRC32C, bytes, start, end)) return undefined;

  const text = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let at = start + HEADER;
  const getString = (): string => {
    const from = at + 4;
    at = from + view.getUint32(at, true) * 2;
    return text.toString("utf16le", from, at);
  };

  const time = view.getFloat64(at, true);
  at += 8;
  const ops: Op[] = [];
  while (at < end) {
    const tag = view.getUint8(at);
    at += 1;
    const kind = tag & 3;
    const key = getString();
    if (kind === DELETE) {
      ops.push({ kind: "delete", key });
      continue;
    }
    const value = kind === SET ? getString() : undefined;
    let expires: number | undefined;
    if (tag & HAS_EXPIRY) {
      expires = view.getFloat64(at, true);
      at += 8;
    }
    ops.push(value === undefined ? { kind: "touch", key, expires } : { kind: "set", key, value, expires });
  }
  return { rec: { time, ops }, end };
}
