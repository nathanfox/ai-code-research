# Version ranges

`satisfies(version, range)` reports whether a semantic version satisfies a range.

```moonbit
pub fn satisfies(version : String, range : String) -> Bool raise SemverError
```

Invalid input of either kind raises a `SemverError` (declared in `semver.mbt`; keep its declaration as it is).

## Versions

`MAJOR.MINOR.PATCH`, optionally followed by `-` and a prerelease: `1.2.3`, `1.0.0-beta.2`.

- MAJOR, MINOR and PATCH are non-negative integers without leading zeros (`0` is fine, `01` is not).
- A prerelease is one or more identifiers separated by `.`. Identifiers are made of ASCII letters, digits and `-`. They can't be empty, and an identifier made only of digits can't have leading zeros.
- There is no `v` prefix, no build metadata (`+...`), and no surrounding whitespace.

### Precedence

Versions are ordered by MAJOR, then MINOR, then PATCH, numerically.

When those are equal, a version with a prerelease is lower than one without: `1.0.0-rc.1 < 1.0.0`.

Two prereleases are compared identifier by identifier, from left to right:

- two numeric identifiers compare numerically
- two alphanumeric identifiers compare in ASCII order
- a numeric identifier is lower than an alphanumeric one
- if all compared identifiers are equal, the version with more identifiers is higher

So `1.0.0-alpha < 1.0.0-alpha.1 < 1.0.0-alpha.beta < 1.0.0-beta < 1.0.0-beta.2 < 1.0.0-beta.11 < 1.0.0-rc.1 < 1.0.0`.

## Ranges

A range is one or more **comparator sets** separated by `||`. A version satisfies the range if it satisfies any of the sets.

A comparator set is one or more **comparators** separated by spaces. A version satisfies the set if it satisfies every comparator in it, and also the prerelease rule below.

Spaces around `||` are optional, and there may be more than one space between comparators. Leading and trailing spaces are ignored. An empty range, or an empty comparator set (as in `1.2.3 ||`), is an error.

| Comparator | Means |
|---|---|
| `1.2.3` or `=1.2.3` | exactly `1.2.3` |
| `>1.2.3`, `>=1.2.3`, `<1.2.3`, `<=1.2.3` | compared by precedence |
| `~1.2.3` | `>=1.2.3 <1.3.0` |
| `^1.2.3` | `>=1.2.3 <2.0.0` |
| `^0.2.3` | `>=0.2.3 <0.3.0` |
| `^0.0.3` | `>=0.0.3 <0.0.4` |

The operator is written directly before the version, with no space. Nothing else (`*`, `x`, `1.2`, hyphen ranges, `~>`) is supported.

`~` and `^` keep the prerelease of their version in the lower bound: `^1.2.3-beta.2` means `>=1.2.3-beta.2 <2.0.0`.

### The prerelease rule

A version **with** a prerelease satisfies a comparator set only if some comparator in that set was written with a prerelease version that has the same MAJOR.MINOR.PATCH. For `~` and `^`, only the version as written counts, not the implied upper bound.

This keeps unstable versions out of ranges that didn't ask for them. Versions without a prerelease are not affected.

| Version | Range | Result | Why |
|---|---|---|---|
| `1.2.3-beta.3` | `>=1.2.3-beta.2` | true | the comparator names a 1.2.3 prerelease |
| `1.2.4-beta` | `>=1.2.3` | false | no comparator names a 1.2.4 prerelease |
| `2.0.0-alpha` | `<2.0.0` | false | `<2.0.0` has no prerelease |
| `1.2.3-beta.3` | `^1.2.3-beta.2` | true | same as the first row |
| `1.2.4-beta` | `^1.2.3-beta.2` | false | the prerelease is on 1.2.3, not 1.2.4 |
| `1.2.5` | `^1.2.3-beta.2` | true | not a prerelease, so the rule doesn't apply |
