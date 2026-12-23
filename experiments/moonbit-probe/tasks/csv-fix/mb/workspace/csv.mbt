///|
/// Raised for malformed CSV. See SPEC.md.
pub(all) suberror CsvError {
  CsvError(String)
}

///|
/// Parses CSV text into records of fields. See SPEC.md.
pub fn parse_csv(text : String) -> Array[Array[String]] raise CsvError {
  let records : Array[Array[String]] = []
  let n = text.length()
  if n == 0 {
    return records
  }
  let quote : UInt16 = 34
  let comma : UInt16 = 44
  let lf : UInt16 = 10
  let cr : UInt16 = 13
  let at_terminator = fn(j : Int32) {
    j < n && text[j] == lf
  }
  let mut record : Array[String] = []
  let mut i = 0
  while true {
    // Parse one field starting at i.
    let mut field = ""
    if i < n && text[i] == quote {
      i += 1
      let mut start = i
      while true {
        if i >= n {
          raise CsvError("unterminated quoted field")
        }
        if text[i] == quote {
          if i + 1 < n && text[i + 1] == quote {
            field = field + text[start:i + 1].to_owned()
            i += 1
            start = i
            continue
          }
          field = field + text[start:i].to_owned()
          i += 1
          break
        }
        i += 1
      }
      if i < n && text[i] != comma && !at_terminator(i) {
        raise CsvError("unexpected character after closing quote at \{i}")
      }
    } else {
      let start = i
      while i < n && text[i] != comma && !at_terminator(i) {
        if text[i] == quote {
          raise CsvError("quote inside unquoted field at \{i}")
        }
        i += 1
      }
      field = text[start:i].to_owned()
    }
    record.push(field)
    if i >= n {
      records.push(record)
      return records
    }
    if text[i] == comma {
      i += 1
      if i >= n {
        records.push(record)
        return records
      }
      continue
    }
    // Line terminator.
    i += if text[i] == lf { 1 } else { 2 }
    if !(record.length() == 1 && record[0] == "") {
      records.push(record)
    }
    record = []
    if i >= n {
      return records
    }
  }
  records
}
