//! Runs the case files: one case per line, `ARGS|STDIN|STDOUT`, with the
//! escapes `\\`, `\xHH`, `\n`, `\r` and `\t` in the last two.

use inflate::inflate::{self as lib, DecompressError, Reason};
use inflate::inflate_huffman::{build, find, flip10};

fn unescape(s: &str) -> Vec<u8> {
    let b = s.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < b.len() {
        if b[i] != b'\\' {
            out.push(b[i]);
            i += 1;
            continue;
        }
        match b[i + 1] {
            b'x' => {
                out.push(u8::from_str_radix(&s[i + 2..i + 4], 16).unwrap());
                i += 2;
            }
            b'n' => out.push(b'\n'),
            b'r' => out.push(b'\r'),
            b't' => out.push(b'\t'),
            b'\\' => out.push(b'\\'),
            c => panic!("escape {c}"),
        }
        i += 2;
    }
    out
}

fn bytes(name: &str, v: &[u8]) -> String {
    if v.len() <= 64 {
        let hex: String = v.iter().map(|b| format!("{b:02x}")).collect();
        format!("{name} {} {hex}", v.len())
    } else {
        let sum = v
            .iter()
            .fold(0u64, |h, &b| (h * 257 + b as u64 + 1) % 4294967291);
        format!("{name} {} {sum}", v.len())
    }
}

fn show(r: Result<Vec<u8>, DecompressError>) -> String {
    match r {
        Ok(v) => bytes("ok", &v),
        Err(e) => bytes(
            match e.status {
                Reason::Data => "data",
                Reason::Short => "short",
                Reason::Limit => "limit",
                Reason::Checksum => "checksum",
            },
            &e.output,
        ),
    }
}

fn run(args: &str, input: &[u8]) -> String {
    let a: Vec<&str> = args.split_whitespace().collect();
    match a[..] {
        ["raw"] => show(lib::decompress_to_vec(input)),
        ["zlib"] => show(lib::decompress_to_vec_zlib(input)),
        ["raw", n] => show(lib::decompress_to_vec_with_limit(input, n.parse().unwrap())),
        ["zlib", n] => show(lib::decompress_to_vec_zlib_with_limit(
            input,
            n.parse().unwrap(),
        )),
        ["fixed", kind, bits] => {
            let lens = if kind == "lit" {
                lib::fixed_literals()
            } else {
                lib::fixed_distances()
            };
            match build(lens, false) {
                None => "no".to_string(),
                Some(t) => {
                    let e = find(&t, bits.parse().unwrap());
                    format!("{} {}", e % 512, e / 512)
                }
            }
        }
        ["code", lens] => {
            let whole = build(lens.bytes().map(|b| b - b'0').collect(), true);
            if whole.is_some() { "yes" } else { "no" }.to_string()
        }
        ["extra"] => lib::DIST_EXTRA.iter().map(|x| format!("{x} ")).collect(),
        ["flip"] => (0..512).map(|x| format!("{} ", flip10(x))).collect(),
        _ => panic!("arguments {args}"),
    }
}

fn file(name: &str) {
    let path = format!("{}/tests/{name}", env!("CARGO_MANIFEST_DIR"));
    let text = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    let mut n = 0;
    let mut bad = Vec::new();
    for (i, line) in text.lines().enumerate() {
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let p: Vec<&str> = line.splitn(3, '|').collect();
        n += 1;
        let got = run(p[0], &unescape(p[1]));
        if got.as_bytes() != unescape(p[2]) {
            bad.push(format!(
                "{name}:{}: {}: expected {}, got {got}",
                i + 1,
                p[0],
                p[2]
            ));
        }
    }
    assert!(n > 0, "{path}: no case");
    assert!(
        bad.is_empty(),
        "{} of {n} cases fail:\n{}",
        bad.len(),
        bad.join("\n")
    );
}

#[test]
fn cases() {
    file("cases.txt");
}

#[test]
fn reference() {
    file("reference.txt");
}
