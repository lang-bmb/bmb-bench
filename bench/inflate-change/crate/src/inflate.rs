//! inflate: decoding deflate (RFC 1951) and zlib (RFC 1950) streams, proved to give exactly what the two formats say, errors included; ported from the Rust crate miniz_oxide 0.9.1

use crate::inflate_bits;
use crate::inflate_huffman;

/// The distance of a match before its extra bits, by the symbol (RFC 1951 3.2.5)
pub const DIST_BASE: [u16; 30] = [
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
    2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
];
pub const DIST_EXTRA: [u8; 30] = [
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13,
    13,
];
pub const LENGTH_BASE: [u16; 29] = [
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131,
    163, 195, 227, 258,
];
pub const LENGTH_EXTRA: [u8; 29] = [
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];
pub const ORDER: [u8; 19] = [
    16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15,
];

/// The tables of the two codes of a block
pub struct Codes {
    pub lit: inflate_huffman::Table,
    pub dist: inflate_huffman::Table,
}

/// An input that was not decoded: why, and the output before the failure
#[derive(Debug)]
pub struct DecompressError {
    pub status: Reason,
    pub output: Vec<u8>,
}

/// Why an input was not decoded
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Data,
    Short,
    Limit,
    Checksum,
}

/// What one step of the compressed data did
pub enum Step {
    More,
    Last,
    Bad(Reason),
}

/// Reads base plus the next k bits
pub fn add_bits(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    base: usize,
    k: u32,
) -> Result<usize, Reason> {
    inflate_bits::fill(b, inp);
    if k > b.count {
        return Err(Reason::Short);
    }
    let x: u64 = inflate_bits::peek(b, k);
    inflate_bits::skip(b, k);
    Ok(base + x as usize)
}

/// Repeats the last length n times
pub fn add_last(v: &mut Vec<u8>, n: usize) {
    for _ in 0..n {
        let x: u8 = v[v.len() - 1];
        push(v, x);
    }
}

/// Appends a length
pub fn add_length(v: &mut Vec<u8>, l: u8) {
    push(v, l);
}

/// Appends n zeros
pub fn add_zeros(v: &mut Vec<u8>, n: usize) {
    for _ in 0..n {
        add_length(v, 0);
    }
}

/// The Adler-32 checksum of a. Eight bytes are added at a time, and the two sums are reduced once for 5552 bytes
pub fn adler32(a: &[u8]) -> u32 {
    let mut x: u64 = 1;
    let mut y: u64 = 0;
    let mut i: usize = 0;
    while i < a.len() {
        let e: usize = if a.len() - i > 5552 {
            i + 5552
        } else {
            a.len()
        };
        let mut j: usize = i;
        while e - j >= 8 {
            let s: u64 = eight(a, j);
            y = y + 8 * x + s % 65536;
            x += s / 65536;
            j += 8;
        }
        for &b in &a[j..e] {
            x += b as u64;
            y += x;
        }
        x %= 65521;
        y %= 65521;
        i = e;
    }
    (y * 65536 + x) as u32
}

/// Moves to the next byte boundary
pub fn align(b: &mut inflate_bits::Bits) {
    let k: u32 = b.count % 8;
    inflate_bits::skip(b, k);
}

/// The tables for the lengths l and d, when both make a code
pub fn both(l: Vec<u8>, d: Vec<u8>) -> Option<Codes> {
    match inflate_huffman::build(l, false) {
        None => None,
        Some(x) => inflate_huffman::build(d, false).map(|y| Codes { lit: x, dist: y }),
    }
}

/// Decodes the compressed data of a block, up to its end code
pub fn codes(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    lit: &inflate_huffman::Table,
    dist: &inflate_huffman::Table,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    loop {
        quick(b, inp, lit, dist, out, max);
        match one(b, inp, lit, dist, out, max) {
            Step::More => {}
            Step::Last => {
                return None;
            }
            Step::Bad(w) => {
                return Some(w);
            }
        }
    }
}

/// Appends n bytes, each a copy of the one d places before it
pub fn copy(v: &mut Vec<u8>, d: usize, n: usize) {
    if d == 1 {
        fill_last(v, n);
        return;
    }
    let s: usize = v.len() - d;
    for i in 0..n {
        let b: u8 = v[s + i];
        push(v, b);
    }
}

/// The part of v from o on, n long
pub fn copy_part(v: &[u8], o: usize, n: usize) -> Vec<u8> {
    let mut a: Vec<u8> = Vec::with_capacity(n);
    for i in 0..n {
        a.push(v[o + i]);
    }
    a
}

/// Copies n bytes of the input from byte j on
pub fn copy_raw(inp: &[u8], j: usize, n: usize, out: &mut Vec<u8>, max: usize) -> Option<Reason> {
    let room: usize = max - out.len();
    let there: usize = inp.len() - j;
    let a: usize = if n < room { n } else { room };
    let m: usize = if a < there { a } else { there };
    for i in 0..m {
        push(out, inp[j + i]);
    }
    if m == n {
        return None;
    }
    if m == room {
        Some(Reason::Limit)
    } else {
        Some(Reason::Short)
    }
}

/// Decodes a deflate stream
pub fn decompress_to_vec(inp: &[u8]) -> Result<Vec<u8>, DecompressError> {
    decompress_to_vec_with_limit(inp, 18446744073709551615)
}

/// Decodes a deflate stream whose output has at most max bytes
pub fn decompress_to_vec_with_limit(inp: &[u8], max: usize) -> Result<Vec<u8>, DecompressError> {
    let mut b: inflate_bits::Bits = inflate_bits::start(0);
    let mut out: Vec<u8> = Vec::new();
    let s: Option<Reason> = read_blocks(&mut b, inp, &mut out, max);
    match s {
        None => Ok(out),
        Some(w) => Err(DecompressError {
            status: w,
            output: out,
        }),
    }
}

/// Decodes a zlib stream
pub fn decompress_to_vec_zlib(inp: &[u8]) -> Result<Vec<u8>, DecompressError> {
    decompress_to_vec_zlib_with_limit(inp, 18446744073709551615)
}

/// Decodes a zlib stream whose output has at most max bytes
pub fn decompress_to_vec_zlib_with_limit(
    inp: &[u8],
    max: usize,
) -> Result<Vec<u8>, DecompressError> {
    let mut out: Vec<u8> = Vec::new();
    match read_zlib(inp, &mut out, max) {
        None => Ok(out),
        Some(w) => Err(DecompressError {
            status: w,
            output: out,
        }),
    }
}

/// Decodes a block with its own codes
pub fn dynamic_block(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    let nl: usize = match add_bits(b, inp, 257, 5) {
        Ok(x) => x,
        Err(w) => {
            return Some(w);
        }
    };
    let nd: usize = match add_bits(b, inp, 1, 5) {
        Ok(y) => y,
        Err(w2) => {
            return Some(w2);
        }
    };
    let h: usize = match add_bits(b, inp, 4, 4) {
        Ok(z) => z,
        Err(w3) => {
            return Some(w3);
        }
    };
    if nl > 286 || nd > 30 {
        return Some(Reason::Data);
    }
    let m: Vec<u8> = match read_meta(b, inp, h) {
        Ok(v) => v,
        Err(w4) => {
            return Some(w4);
        }
    };
    with_meta(b, inp, m, nl, nd, out, max)
}

/// The two sums of eight bytes: the plain one times 65536, plus the one where the first byte counts eight times and the last once
pub fn eight(a: &[u8], k: usize) -> u64 {
    let w: u64 = a[k] as u64
        + a[k + 1] as u64 * 256
        + a[k + 2] as u64 * 65536
        + a[k + 3] as u64 * 16777216
        + a[k + 4] as u64 * 4294967296
        + a[k + 5] as u64 * 1099511627776
        + a[k + 6] as u64 * 281474976710656
        + a[k + 7] as u64 * 72057594037927936;
    let o: u64 = w >> 8 & 71777214294589695;
    let e: u64 = w - o * 256;
    ((e + o).wrapping_mul(281479271743489) >> 48) * 65536
        + (e.wrapping_mul(2251825583751170) >> 48)
        + (o.wrapping_mul(1970346312007681) >> 48)
}

/// Appends the last byte n times
pub fn fill_last(v: &mut Vec<u8>, n: usize) {
    let b: u8 = v[v.len() - 1];
    for _ in 0..n {
        push(v, b);
    }
}

/// Decodes the compressed data of a block with the fixed codes
pub fn fixed(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    match both(fixed_literals(), fixed_distances()) {
        None => Some(Reason::Data),
        Some(c) => codes(b, inp, &c.lit, &c.dist, out, max),
    }
}

pub fn fixed_distances() -> Vec<u8> {
    let mut v: Vec<u8> = Vec::with_capacity(32);
    for _ in 0..32 {
        push(&mut v, 5);
    }
    v
}

pub fn fixed_literals() -> Vec<u8> {
    let mut v: Vec<u8> = Vec::with_capacity(288);
    for s in 0..288 {
        push(
            &mut v,
            if s < 144 {
                8
            } else {
                if s < 256 {
                    9
                } else {
                    if s < 280 {
                        7
                    } else {
                        8
                    }
                }
            },
        );
    }
    v
}

/// The entry of t for the next bits when their first ten give it, else 0
pub fn glance(b: &inflate_bits::Bits, t: &inflate_huffman::Table) -> u32 {
    t.fast.at[(b.buf & 1023) as usize] as u32
}

/// Checks the two bytes of a zlib header
pub fn header_ok(cmf: u32, flg: u32) -> bool {
    (cmf * 256 + flg).is_multiple_of(31) && flg & 32 == 0 && cmf & 15 == 8 && cmf >> 4 <= 7
}

/// Decodes the match whose length symbol has the entry e, as quick_one
pub fn long_one(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    dist: &inflate_huffman::Table,
    e: u32,
    out: &mut Vec<u8>,
    max: usize,
) -> bool {
    let s: usize = (e & 511) as usize;
    if !(257..=285).contains(&s) {
        return false;
    }
    let mut c: inflate_bits::Bits = inflate_bits::Bits {
        buf: b.buf,
        count: b.count,
        next: b.next,
    };
    inflate_bits::skip(&mut c, e >> 9);
    if !swift(&mut c, inp, dist, s - 257, out, max) {
        return false;
    }
    b.buf = c.buf;
    b.count = c.count;
    b.next = c.next;
    true
}

/// The entry of t for the next bits
pub fn look(b: &inflate_bits::Bits, t: &inflate_huffman::Table) -> u32 {
    let w: u64 = inflate_bits::peek(b, 15);
    inflate_huffman::find(t, w)
}

/// Reads the next symbol of the code of t
pub fn next_symbol(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    t: &inflate_huffman::Table,
) -> Result<usize, Reason> {
    inflate_bits::fill(b, inp);
    let e: u32 = look(b, t);
    if e < 512 {
        return Err(if b.count == 0 {
            Reason::Short
        } else {
            Reason::Data
        });
    }
    if e / 512 > b.count {
        return Err(Reason::Short);
    }
    inflate_bits::skip(b, e / 512);
    Ok((e % 512) as usize)
}

/// Decodes one literal, one match or the end code
pub fn one(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    lit: &inflate_huffman::Table,
    dist: &inflate_huffman::Table,
    out: &mut Vec<u8>,
    max: usize,
) -> Step {
    match next_symbol(b, inp, lit) {
        Ok(s) => {
            if s > 285 {
                return Step::Bad(Reason::Data);
            }
            if s < 256 {
                if out.len() == max {
                    return Step::Bad(Reason::Limit);
                }
                push(out, s as u8);
                return Step::More;
            }
            if s == 256 {
                return Step::Last;
            }
            match pair(b, inp, dist, s - 257, out, max) {
                None => Step::More,
                Some(w) => Step::Bad(w),
            }
        }
        Err(v) => Step::Bad(v),
    }
}

/// The symbol whose length is given k-th
pub fn order_place(k: usize) -> usize {
    ORDER[k] as usize
}

/// Reads and writes the rest of a match with the length symbol s + 257
pub fn pair(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    t: &inflate_huffman::Table,
    s: usize,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    match add_bits(b, inp, LENGTH_BASE[s] as usize, LENGTH_EXTRA[s] as u32) {
        Ok(n) => match read_distance(b, inp, t) {
            Ok(d) => write_match(out, d, n, max),
            Err(w) => Some(w),
        },
        Err(v) => Some(v),
    }
}

/// Appends a byte
pub fn push(v: &mut Vec<u8>, b: u8) {
    v.push(b);
}

/// Decodes literals and matches as long as the first ten bits of each code give it and nothing is wrong
pub fn quick(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    lit: &inflate_huffman::Table,
    dist: &inflate_huffman::Table,
    out: &mut Vec<u8>,
    max: usize,
) {
    let mut c: inflate_bits::Bits = inflate_bits::Bits {
        buf: b.buf,
        count: b.count,
        next: b.next,
    };
    let mut on: bool = true;
    while on {
        on = quick_one(&mut c, inp, lit, dist, out, max);
    }
    b.buf = c.buf;
    b.count = c.count;
    b.next = c.next;
}

/// Decodes one literal or match when the first ten bits of each code give it and nothing is wrong; else gives false and leaves the data to one
pub fn quick_one(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    lit: &inflate_huffman::Table,
    dist: &inflate_huffman::Table,
    out: &mut Vec<u8>,
    max: usize,
) -> bool {
    inflate_bits::fill(b, inp);
    let e: u32 = glance(b, lit);
    if e < 512 || e >> 9 > b.count {
        return false;
    }
    if e & 256 == 0 {
        if out.len() == max {
            return false;
        }
        inflate_bits::skip(b, e >> 9);
        push(out, (e % 256) as u8);
        return true;
    }
    long_one(b, inp, dist, e, out, max)
}

/// Decodes one block of the given kind
pub fn read_block(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    kind: usize,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    if kind == 0 {
        return stored_block(b, inp, out, max);
    }
    if kind == 1 {
        return fixed(b, inp, out, max);
    }
    if kind == 2 {
        return dynamic_block(b, inp, out, max);
    }
    Some(Reason::Data)
}

/// Decodes the blocks up to the last one
pub fn read_blocks(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    loop {
        match add_bits(b, inp, 0, 3) {
            Ok(h) => match read_block(b, inp, h / 2, out, max) {
                None => {
                    if h % 2 == 1 {
                        return None;
                    }
                }
                Some(w) => {
                    return Some(w);
                }
            },
            Err(v) => {
                return Some(v);
            }
        }
    }
}

/// Reads the distance of a match
pub fn read_distance(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    t: &inflate_huffman::Table,
) -> Result<usize, Reason> {
    match next_symbol(b, inp, t) {
        Ok(y) => {
            if y > 29 {
                return Err(Reason::Data);
            }
            add_bits(b, inp, DIST_BASE[y] as usize, DIST_EXTRA[y] as u32)
        }
        Err(w) => Err(w),
    }
}

/// Reads want code lengths
pub fn read_lengths(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    t: &inflate_huffman::Table,
    want: usize,
) -> Result<Vec<u8>, Reason> {
    let mut v: Vec<u8> = Vec::with_capacity(want);
    while v.len() < want {
        match next_symbol(b, inp, t) {
            Ok(s) => {
                if s < 16 {
                    add_length(&mut v, s as u8);
                } else {
                    match read_run(b, inp, s, &mut v) {
                        None => {}
                        Some(w) => {
                            return Err(w);
                        }
                    }
                }
            }
            Err(u) => {
                return Err(u);
            }
        }
    }
    if v.len() == want {
        Ok(v)
    } else {
        Err(Reason::Data)
    }
}

/// Reads the h lengths of the code for code lengths
pub fn read_meta(b: &mut inflate_bits::Bits, inp: &[u8], h: usize) -> Result<Vec<u8>, Reason> {
    let mut v: Vec<u8> = vec![0; 19];
    for k in 0..h {
        match add_bits(b, inp, 0, 3) {
            Ok(x) => {
                let s: usize = order_place(k);
                v[s] = x as u8;
            }
            Err(w) => {
                return Err(w);
            }
        }
    }
    Ok(v)
}

/// Reads and writes a repeat with the symbol s
pub fn read_run(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    s: usize,
    v: &mut Vec<u8>,
) -> Option<Reason> {
    if s == 16 && v.is_empty() || s > 18 {
        return Some(Reason::Data);
    }
    match add_bits(
        b,
        inp,
        if s == 18 { 11 } else { 3 },
        if s == 16 {
            2
        } else {
            if s == 17 {
                3
            } else {
                7
            }
        },
    ) {
        Ok(n) => {
            if s == 16 {
                add_last(v, n);
            } else {
                add_zeros(v, n);
            }
            None
        }
        Err(w) => Some(w),
    }
}

/// Compares the checksum at byte j with the one of out
pub fn read_sum(inp: &[u8], j: usize, out: &[u8]) -> Option<Reason> {
    if inp.len() - j < 4 {
        return Some(Reason::Short);
    }
    let s: u32 = inp[j] as u32 * 16777216
        + inp[j + 1] as u32 * 65536
        + inp[j + 2] as u32 * 256
        + inp[j + 3] as u32;
    if s == adler32(out) {
        None
    } else {
        Some(Reason::Checksum)
    }
}

/// Decodes a zlib stream into out
pub fn read_zlib(inp: &[u8], out: &mut Vec<u8>, max: usize) -> Option<Reason> {
    if inp.len() < 2 {
        return Some(Reason::Short);
    }
    if !header_ok(inp[0] as u32, inp[1] as u32) {
        return Some(Reason::Data);
    }
    let mut b: inflate_bits::Bits = inflate_bits::start(2);
    match read_blocks(&mut b, inp, out, max) {
        None => {
            align(&mut b);
            read_sum(inp, b.next - (b.count / 8) as usize, out.as_slice())
        }
        Some(w) => Some(w),
    }
}

/// Decodes a stored block
pub fn stored_block(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    align(b);
    match add_bits(b, inp, 0, 16) {
        Ok(n) => match add_bits(b, inp, 0, 16) {
            Ok(m) => {
                if n + m != 65535 {
                    return Some(Reason::Data);
                }
                let j: usize = b.next - (b.count / 8) as usize;
                match copy_raw(inp, j, n, out, max) {
                    None => {
                        *b = inflate_bits::start(j + n);
                        None
                    }
                    Some(u) => Some(u),
                }
            }
            Err(w) => Some(w),
        },
        Err(v) => Some(v),
    }
}

/// Reads and writes the rest of a match with the length symbol s + 257 when the first ten bits of the distance give its code and nothing is wrong; else does nothing
pub fn swift(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    t: &inflate_huffman::Table,
    s: usize,
    out: &mut Vec<u8>,
    max: usize,
) -> bool {
    let mut c: inflate_bits::Bits = inflate_bits::Bits {
        buf: b.buf,
        count: b.count,
        next: b.next,
    };
    let k: u32 = LENGTH_EXTRA[s] as u32;
    if k > c.count {
        return false;
    }
    let n: usize = LENGTH_BASE[s] as usize + inflate_bits::take(&mut c, k) as usize;
    inflate_bits::fill(&mut c, inp);
    let e: u32 = glance(&c, t);
    if e < 512 || e >> 9 > c.count || e & 511 > 29 {
        return false;
    }
    inflate_bits::skip(&mut c, e >> 9);
    let y: usize = (e & 511) as usize;
    let m: u32 = DIST_EXTRA[y] as u32;
    if m > c.count {
        return false;
    }
    let d: usize = DIST_BASE[y] as usize + inflate_bits::take(&mut c, m) as usize;
    if d > out.len() || n > max - out.len() {
        return false;
    }
    copy(out, d, n);
    b.buf = c.buf;
    b.count = c.count;
    b.next = c.next;
    true
}

/// Decodes the compressed data of a block with the codes whose lengths are l and d
pub fn with_codes(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    l: Vec<u8>,
    d: Vec<u8>,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    match both(l, d) {
        None => Some(Reason::Data),
        Some(c) => codes(b, inp, &c.lit, &c.dist, out, max),
    }
}

/// Decodes the compressed data of a block with the codes whose lengths are v, the last nd of them for distances
pub fn with_lengths(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    v: &[u8],
    nd: usize,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    let nl: usize = v.len() - nd;
    let l: Vec<u8> = copy_part(v, 0, nl);
    let d: Vec<u8> = copy_part(v, nl, nd);
    with_codes(b, inp, l, d, out, max)
}

/// Decodes the rest of a block with its own codes, whose lengths are coded with the code of the lengths m
pub fn with_meta(
    b: &mut inflate_bits::Bits,
    inp: &[u8],
    m: Vec<u8>,
    nl: usize,
    nd: usize,
    out: &mut Vec<u8>,
    max: usize,
) -> Option<Reason> {
    match inflate_huffman::build(m, true) {
        None => Some(Reason::Data),
        Some(t) => match read_lengths(b, inp, &t, nl + nd) {
            Ok(l) => with_lengths(b, inp, l.as_slice(), nd, out, max),
            Err(w) => Some(w),
        },
    }
}

/// Writes a match, as much of it as the limit allows
pub fn write_match(out: &mut Vec<u8>, d: usize, n: usize, max: usize) -> Option<Reason> {
    if d > out.len() {
        return Some(Reason::Data);
    }
    let room: usize = max - out.len();
    copy(out, d, if n > room { room } else { n });
    if n > room {
        Some(Reason::Limit)
    } else {
        None
    }
}
