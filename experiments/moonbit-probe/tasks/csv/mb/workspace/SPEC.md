# CSV

`parse_csv(text)` parses CSV text into records, each an array of fields.

```moonbit
pub fn parse_csv(text : String) -> Array[Array[String]] raise CsvError
```

## Records

- Records are separated by a line terminator: `\n` or `\r\n`. A lone `\r` is an ordinary character.
- A line terminator at the very end of the input ends the last record; it does not start a new one. So `a,b\n` is one record, exactly like `a,b`.
- An empty line between records is a record with one empty field: `a\n\nb` is `[["a"], [""], ["b"]]`.
- Empty input has no records: `""` is `[]`.

## Fields

- Fields are separated by `,`. A record with n commas has n + 1 fields: `a,,b` is `["a", "", "b"]` and `a,` is `["a", ""]`.
- Fields are not trimmed. Spaces are kept.
- A field may be quoted. It then starts with `"` and ends at the next `"` that isn't doubled. Inside it, `""` stands for one `"`, and `,`, `\n` and `\r\n` are ordinary characters.
- After a quoted field's closing `"`, the next thing must be `,`, a line terminator or the end of the input.

## Errors

Raise a `CsvError` (declared in `csv.mbt`; keep its declaration as it is) for:

- a `"` inside an unquoted field, as in `a"b`
- anything after a closing quote other than `,` or a line terminator, as in `"a"b`
- a quoted field with no closing quote, as in `"abc`

## Examples

| Input (as a MoonBit string literal) | Result |
|---|---|
| `"a,b\nc,d"` | `[["a", "b"], ["c", "d"]]` |
| `"a,b\r\nc,d\r\n"` | `[["a", "b"], ["c", "d"]]` |
| `"\"x,y\",z"` | `[["x,y", "z"]]` |
| `"\"say \"\"hi\"\"\""` | `[["say \"hi\""]]` |
| `"a\n\nb"` | `[["a"], [""], ["b"]]` |
| `""` | `[]` |
