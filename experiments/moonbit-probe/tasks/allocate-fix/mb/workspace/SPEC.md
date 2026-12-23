# Allocation

`allocate(total, weights)` splits an amount of money, in whole cents, into parts proportional to the weights.

```moonbit
pub fn allocate(total : Int64, weights : Array[Int64]) -> Array[Int64] raise AllocationError
```

## Inputs

- `total` is an integer from 0 to 9 007 199 254 740 991 (2^53 − 1), inclusive.
- `weights` is a non-empty array of integers in the same range, at least one of them above zero.

Anything else raises an `AllocationError` (declared in `allocate.mbt`; keep its declaration as it is).

## Result

An array of non-negative integers, one per weight, that **always adds up to exactly `total`**. No cent is lost or created.

1. Each part starts at its exact share rounded down: `floor(total × weight / sum of weights)`.
2. The cents left over are handed out one at a time, to the parts with the largest remainders (the fractional part of the exact share). When remainders are equal, the part with the lower index goes first.

A part whose weight is 0 is always 0.

The arithmetic must be exact for every valid input, including totals and weights close to 2^53 − 1.

## Examples

| `total` | `weights` | Result | Why |
|---|---|---|---|
| 100 | `[1, 1, 1]` | `[34, 33, 33]` | shares are 33.33…; one cent is left over and goes to index 0 |
| 10 | `[1, 2]` | `[3, 7]` | shares are 3.33… and 6.66…; the leftover cent goes to the larger remainder |
| 5 | `[1, 1]` | `[3, 2]` | equal remainders: the lower index goes first |
| 7 | `[0, 1]` | `[0, 7]` | |
