//! Twelve pairs K1 must tell apart correctly: six that are the same form, six
//! that are not. None is invented: every text is a function of the crates
//! `hex` 0.4.3 or `semver` 1.0.28 as published on crates.io, or such a
//! function with the one edit its pair names.
//!
//! The quoted functions are from
//!
//! * `hex` 0.4.3 (<https://github.com/KokaKiwi/rust-hex>, commit
//!   `b2b4370b5bf021b98ee7adc92233e8de3f2de792`), Copyright (c) 2013-2014 The
//!   Rust Project Developers, Copyright (c) 2015-2020 The rust-hex
//!   Developers, licensed MIT OR Apache-2.0, used here under MIT;
//! * `semver` 1.0.28 (<https://github.com/dtolnay/semver>, commit
//!   `7625c7aa3f0e8ba21e099d1765bcebcb72aa8816`), by David Tolnay, licensed
//!   MIT OR Apache-2.0, used here under MIT.
//!
//! A method is quoted inside the `impl` header it has in its crate, so that
//! it parses as what it is.

use rs_canon::file_rows;

/// (K0, K1, K1') of the one function in `src`.
fn forms(src: &str) -> (String, String, String) {
    let (rows, _) = file_rows(src, &[], true).expect("the quoted function parses");
    assert_eq!(rows.len(), 1, "one function per text: {src}");
    let r = rows.into_iter().next().unwrap();
    (r.k0, r.k1, r.k1p)
}

fn same(what: &str, a: &str, b: &str) {
    let (a, b) = (forms(a), forms(b));
    assert_eq!(a.1, b.1, "{what}: K1 must be equal");
    assert_eq!(a.2, b.2, "{what}: K1' follows K1");
}

fn different(what: &str, a: &str, b: &str) -> ((String, String, String), (String, String, String)) {
    let (a, b) = (forms(a), forms(b));
    assert_ne!(a.1, b.1, "{what}: K1 must differ");
    assert_ne!(a.0, b.0, "{what}: K0 follows K1");
    (a, b)
}

// hex 0.4.3, src/lib.rs
const HEX_BYTE2HEX: &str = r#"
fn byte2hex(byte: u8, table: &[u8; 16]) -> (u8, u8) {
    let high = table[((byte & 0xf0) >> 4) as usize];
    let low = table[(byte & 0x0f) as usize];

    (high, low)
}
"#;

// hex 0.4.3, src/lib.rs
const HEX_ENCODE: &str = r#"
pub fn encode<T: AsRef<[u8]>>(data: T) -> String {
    data.encode_hex()
}
"#;

// hex 0.4.3, src/lib.rs
const HEX_ENCODE_UPPER: &str = r#"
pub fn encode_upper<T: AsRef<[u8]>>(data: T) -> String {
    data.encode_hex_upper()
}
"#;

// hex 0.4.3, src/lib.rs
const HEX_DECODE_TO_SLICE: &str = r#"
pub fn decode_to_slice<T: AsRef<[u8]>>(data: T, out: &mut [u8]) -> Result<(), FromHexError> {
    let data = data.as_ref();

    if data.len() % 2 != 0 {
        return Err(FromHexError::OddLength);
    }
    if data.len() / 2 != out.len() {
        return Err(FromHexError::InvalidStringLength);
    }

    for (i, byte) in out.iter_mut().enumerate() {
        *byte = val(data[2 * i], 2 * i)? << 4 | val(data[2 * i + 1], 2 * i + 1)?;
    }

    Ok(())
}
"#;

// hex 0.4.3, src/lib.rs
const HEX_NEW: &str = r#"
impl<'a> BytesToHexChars<'a> {
    fn new(inner: &'a [u8], table: &'static [u8; 16]) -> BytesToHexChars<'a> {
        BytesToHexChars {
            inner: inner.iter(),
            table,
            next: None,
        }
    }
}
"#;

// hex 0.4.3, src/lib.rs
const HEX_VAL: &str = r#"
fn val(c: u8, idx: usize) -> Result<u8, FromHexError> {
    match c {
        b'A'..=b'F' => Ok(c - b'A' + 10),
        b'a'..=b'f' => Ok(c - b'a' + 10),
        b'0'..=b'9' => Ok(c - b'0'),
        _ => Err(FromHexError::InvalidHexCharacter {
            c: c as char,
            index: idx,
        }),
    }
}
"#;

// semver 1.0.28, src/impls.rs
const SEMVER_PARTIAL_CMP_PRE: &str = r#"
impl PartialOrd for Prerelease {
    fn partial_cmp(&self, rhs: &Self) -> Option<Ordering> {
        Some(self.cmp(rhs))
    }
}
"#;

// semver 1.0.28, src/impls.rs
const SEMVER_PARTIAL_CMP_BUILD: &str = r#"
impl PartialOrd for BuildMetadata {
    fn partial_cmp(&self, rhs: &Self) -> Option<Ordering> {
        Some(self.cmp(rhs))
    }
}
"#;

// semver 1.0.28, src/display.rs
const SEMVER_DEBUG_PRE: &str = r#"
impl Debug for Prerelease {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "Prerelease(\"{}\")", self)
    }
}
"#;

// semver 1.0.28, src/display.rs
const SEMVER_DEBUG_BUILD: &str = r#"
impl Debug for BuildMetadata {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "BuildMetadata(\"{}\")", self)
    }
}
"#;

// semver 1.0.28, src/parse.rs
const SEMVER_NUMERIC_IDENTIFIER: &str = r#"
fn numeric_identifier(input: &str, pos: Position) -> Result<(u64, &str), Error> {
    let mut len = 0;
    let mut value = 0u64;

    while let Some(&digit) = input.as_bytes().get(len) {
        if digit < b'0' || digit > b'9' {
            break;
        }
        if value == 0 && len > 0 {
            return Err(Error::new(ErrorKind::LeadingZero(pos)));
        }
        match value
            .checked_mul(10)
            .and_then(|value| value.checked_add((digit - b'0') as u64))
        {
            Some(sum) => value = sum,
            None => return Err(Error::new(ErrorKind::Overflow(pos))),
        }
        len += 1;
    }

    if len > 0 {
        Ok((value, &input[len..]))
    } else if let Some(unexpected) = input[len..].chars().next() {
        Err(Error::new(ErrorKind::UnexpectedChar(pos, unexpected)))
    } else {
        Err(Error::new(ErrorKind::UnexpectedEnd(pos)))
    }
}
"#;

// semver 1.0.28, src/parse.rs
const SEMVER_PRERELEASE_IDENTIFIER: &str = r#"
fn prerelease_identifier(input: &str) -> Result<(Prerelease, &str), Error> {
    let (string, rest) = identifier(input, Position::Pre)?;
    let identifier = unsafe { Identifier::new_unchecked(string) };
    Ok((Prerelease { identifier }, rest))
}
"#;

// semver 1.0.28, src/parse.rs
const SEMVER_BUILD_IDENTIFIER: &str = r#"
fn build_identifier(input: &str) -> Result<(BuildMetadata, &str), Error> {
    let (string, rest) = identifier(input, Position::Build)?;
    let identifier = unsafe { Identifier::new_unchecked(string) };
    Ok((BuildMetadata { identifier }, rest))
}
"#;

// ------------------------------------------------------ the same form ----

#[test]
fn same_1_two_functions_of_the_crate() {
    // `partial_cmp` of `Prerelease` and of `BuildMetadata`, as they are.
    same(
        "semver partial_cmp",
        SEMVER_PARTIAL_CMP_PRE,
        SEMVER_PARTIAL_CMP_BUILD,
    );
}

#[test]
fn same_2_parameter_and_local_names() {
    // The edit: `byte`, `table`, `high`, `low` are `b`, `t`, `hi`, `lo`.
    let edited = r#"
fn byte2hex(b: u8, t: &[u8; 16]) -> (u8, u8) {
    let hi = t[((b & 0xf0) >> 4) as usize];
    let lo = t[(b & 0x0f) as usize];

    (hi, lo)
}
"#;
    same("hex byte2hex, names", HEX_BYTE2HEX, edited);
}

#[test]
fn same_3_a_shadowing_let_is_a_new_name() {
    // The edit: the `let data` that shadows the parameter is `let bytes`.
    let edited = r#"
pub fn decode_to_slice<T: AsRef<[u8]>>(data: T, out: &mut [u8]) -> Result<(), FromHexError> {
    let bytes = data.as_ref();

    if bytes.len() % 2 != 0 {
        return Err(FromHexError::OddLength);
    }
    if bytes.len() / 2 != out.len() {
        return Err(FromHexError::InvalidStringLength);
    }

    for (i, byte) in out.iter_mut().enumerate() {
        *byte = val(bytes[2 * i], 2 * i)? << 4 | val(bytes[2 * i + 1], 2 * i + 1)?;
    }

    Ok(())
}
"#;
    same(
        "hex decode_to_slice, shadowing",
        HEX_DECODE_TO_SLICE,
        edited,
    );
}

#[test]
fn same_4_the_functions_name_and_its_type_parameter() {
    // The edit: the function is `to_hex` and its type parameter `B`.
    let edited = r#"
pub fn to_hex<B: AsRef<[u8]>>(data: B) -> String {
    data.encode_hex()
}
"#;
    same(
        "hex encode, own name and type parameter",
        HEX_ENCODE,
        edited,
    );
}

#[test]
fn same_5_field_shorthand_written_out() {
    // The edit: the parameter `table` is `tbl`, so the field is `table: tbl`.
    let edited = r#"
impl<'a> BytesToHexChars<'a> {
    fn new(inner: &'a [u8], tbl: &'static [u8; 16]) -> BytesToHexChars<'a> {
        BytesToHexChars {
            inner: inner.iter(),
            table: tbl,
            next: None,
        }
    }
}
"#;
    same("hex BytesToHexChars::new, shorthand", HEX_NEW, edited);
}

#[test]
fn same_6_every_binding_form_renamed_and_the_layout_changed() {
    // The edit: every local has another name (the `while let` and `if let`
    // bindings, the closure parameter that shadowed `value`, the `match`
    // arm's binding), the layout differs and a comment is added.
    let edited = r#"
fn numeric_identifier(text: &str, at: Position) -> Result<(u64, &str), Error> {
    let mut n = 0; let mut acc = 0u64;
    // digits
    while let Some(&d) = text.as_bytes().get(n) {
        if d < b'0' || d > b'9' { break; }
        if acc == 0 && n > 0 { return Err(Error::new(ErrorKind::LeadingZero(at))); }
        match acc.checked_mul(10).and_then(|x| x.checked_add((d - b'0') as u64)) {
            Some(next) => acc = next,
            None => return Err(Error::new(ErrorKind::Overflow(at))),
        }
        n += 1;
    }
    if n > 0 {
        Ok((acc, &text[n..]))
    } else if let Some(c) = text[n..].chars().next() {
        Err(Error::new(ErrorKind::UnexpectedChar(at, c)))
    } else {
        Err(Error::new(ErrorKind::UnexpectedEnd(at)))
    }
}
"#;
    same(
        "semver numeric_identifier, all bindings",
        SEMVER_NUMERIC_IDENTIFIER,
        edited,
    );
}

// --------------------------------------------------- not the same form ----

#[test]
fn different_1_a_literal_inside_a_macro_invocation() {
    // `Debug` of `Prerelease` and of `BuildMetadata`, as they are: the
    // format strings differ. They meet at K1'.
    let (a, b) = different("semver Debug::fmt", SEMVER_DEBUG_PRE, SEMVER_DEBUG_BUILD);
    assert_eq!(a.2, b.2, "K1' reduces the literal to its kind");
}

#[test]
fn different_2_the_method_called() {
    // `encode` and `encode_upper`, as they are: `encode_hex` against `encode_hex_upper`.
    let (a, b) = different("hex encode / encode_upper", HEX_ENCODE, HEX_ENCODE_UPPER);
    assert_ne!(a.2, b.2);
}

#[test]
fn different_3_the_order_of_two_statements() {
    // The edit: the two `let` statements change places.
    let edited = r#"
fn byte2hex(byte: u8, table: &[u8; 16]) -> (u8, u8) {
    let low = table[(byte & 0x0f) as usize];
    let high = table[((byte & 0xf0) >> 4) as usize];

    (high, low)
}
"#;
    let (a, b) = different("hex byte2hex, statement order", HEX_BYTE2HEX, edited);
    assert_ne!(a.2, b.2);
}

#[test]
fn different_4_which_local_is_used_where() {
    // The edit: the result is `(low, high)`.
    let edited = r#"
fn byte2hex(byte: u8, table: &[u8; 16]) -> (u8, u8) {
    let high = table[((byte & 0xf0) >> 4) as usize];
    let low = table[(byte & 0x0f) as usize];

    (low, high)
}
"#;
    let (a, b) = different("hex byte2hex, results swapped", HEX_BYTE2HEX, edited);
    assert_ne!(a.2, b.2);
}

#[test]
fn different_5_a_type_and_a_path() {
    // `prerelease_identifier` and `build_identifier`, as they are:
    // `Prerelease` against `BuildMetadata`, `Position::Pre` against `Position::Build`.
    let (a, b) = different(
        "semver prerelease_identifier / build_identifier",
        SEMVER_PRERELEASE_IDENTIFIER,
        SEMVER_BUILD_IDENTIFIER,
    );
    assert_ne!(a.2, b.2);
}

#[test]
fn different_6_a_literal() {
    // The edit: `+ 10` of the first arm is `+ 11`. They meet at K1'.
    let edited = HEX_VAL.replacen("b'A' + 10", "b'A' + 11", 1);
    assert_ne!(edited, HEX_VAL);
    let (a, b) = different("hex val, literal", HEX_VAL, &edited);
    assert_eq!(a.2, b.2, "K1' reduces the literal to its kind");
}
