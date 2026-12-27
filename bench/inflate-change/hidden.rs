//! Hidden test driver: per case the result of the new function, and of the two old ones it must leave as they are.

use inflate::inflate::{self as lib, DecompressError, Reason};
use std::io::{Read, Write};

fn word(a: &[u8], i: usize) -> usize {
    u32::from_le_bytes([a[i], a[i + 1], a[i + 2], a[i + 3]]) as usize
}

fn bytes(name: &str, v: &[u8]) -> String {
    let sum = v.iter().fold(0u64, |h, &b| (h * 257 + b as u64 + 1) % 4294967291);
    format!("{name} {} {sum}", v.len())
}

fn failed(e: DecompressError) -> String {
    let name = match e.status {
        Reason::Data => "data",
        Reason::Short => "short",
        Reason::Limit => "limit",
        Reason::Checksum => "checksum",
    };
    bytes(name, &e.output)
}

fn show(r: Result<Vec<u8>, DecompressError>) -> String {
    match r {
        Ok(v) => bytes("ok", &v),
        Err(e) => failed(e),
    }
}

fn new(inp: &[u8], dict: &[u8], max: usize) -> String {
    let _ = (inp, dict, max);
    //NEW
}

fn main() {
    let mut a = Vec::new();
    std::io::stdin().read_to_end(&mut a).unwrap();
    let mut out = std::io::BufWriter::new(std::io::stdout());
    let mut i = 0;
    while i < a.len() {
        let max = word(&a, i) | word(&a, i + 4) << 32;
        let (n, m) = (word(&a, i + 8), word(&a, i + 12));
        let (inp, dict) = (&a[i + 16..i + 16 + n], &a[i + 16 + n..i + 16 + n + m]);
        let zlib = show(lib::decompress_to_vec_zlib_with_limit(inp, max));
        let raw = show(lib::decompress_to_vec_with_limit(inp, max));
        writeln!(out, "{} | {zlib} | {raw}", new(inp, dict, max)).unwrap();
        i += 16 + n + m;
    }
}
