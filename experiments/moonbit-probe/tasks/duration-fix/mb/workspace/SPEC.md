# Durations

`parse_duration(text)` converts a duration such as `1h30m` to a whole number of milliseconds.

```moonbit
pub fn parse_duration(text : String) -> Int64 raise DurationError
```

## Format

A duration is one or more components written together, with nothing between them: `1h30m`, `250ms`, `1.5h`, `2d4h`.

Each component is a number followed by a unit.

- **Number:** one or more digits, optionally followed by a `.` and one or more digits. Examples: `5`, `05`, `0.5`, `12.25`. There is no sign, no exponent, and no leading or trailing `.`.
- **Unit:** one of the following. Units are case-sensitive.

  | Unit | Meaning | Milliseconds |
  |---|---|---|
  | `d` | days | 86 400 000 |
  | `h` | hours | 3 600 000 |
  | `m` | minutes | 60 000 |
  | `s` | seconds | 1 000 |
  | `ms` | milliseconds | 1 |

Rules:

1. Every number must be followed by a unit. A bare number is never valid, not even at the end: `90` and `1h30` are errors (write `90m` and `1h30m`).
2. Components go from the largest unit to the smallest, and each unit appears at most once. `1h30m` is valid; `30m1h` and `1m1m` are errors. Units can be skipped: `1h5s` is valid.
3. No whitespace or other characters are allowed anywhere. The empty string is an error.

## Result

The result is the sum of the components in milliseconds. If the sum has a fractional part, round it to the nearest millisecond, with halves rounded up: `1.5ms` is 2 and `0.4ms` is 0.

## Errors

Any input that doesn't follow the format raises a `DurationError` (declared in `duration.mbt`; keep its declaration as it is).

## Examples

| Input | Result |
|---|---|
| `250ms` | 250 |
| `1h30m` | 5 400 000 |
| `1.5h` | 5 400 000 |
| `2d4h` | 187 200 000 |
| `1m30s` | 90 000 |
| `90` | `DurationError` |
| `1h30` | `DurationError` |
| `1h 30m` | `DurationError` |
