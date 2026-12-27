//! inflate_bits: reading a byte string bit by bit, the lowest bit of a byte first (RFC 1951 3.1.1), ported from the Rust crate miniz_oxide 0.9.1

/// The unread input: the bits of buf not yet used (count of them, the next one lowest) and the next byte to load
pub struct Bits {
    pub buf: u64,
    pub count: u32,
    pub next: usize,
}

/// Loads bytes until 32 bits are there or the input ends
pub fn fill(b: &mut Bits, inp: &[u8]) {
    if b.count <= 30 && inp.len() - b.next >= 4 {
        load_four(b, inp);
        return;
    }
    while b.count < 32 && b.next < inp.len() {
        load(b, inp);
    }
}

/// Loads the next byte
pub fn load(b: &mut Bits, inp: &[u8]) {
    b.buf += (inp[b.next] as u64) << b.count;
    b.count += 8;
    b.next += 1;
}

/// Loads the next four bytes
pub fn load_four(b: &mut Bits, inp: &[u8]) {
    let w: u64 = inp[b.next] as u64
        + inp[b.next + 1] as u64 * 256
        + inp[b.next + 2] as u64 * 65536
        + inp[b.next + 3] as u64 * 16777216;

    b.buf += w << b.count;
    b.count += 32;
    b.next += 4;
}

/// The next k bits, with zeros past the end of the input
pub fn peek(b: &Bits, k: u32) -> u64 {
    b.buf & ((1 << k) - 1)
}

/// Passes over k bits
pub fn skip(b: &mut Bits, k: u32) {
    b.buf >>= k;
    b.count -= k;
}

/// A reader at the byte i
pub fn start(i: usize) -> Bits {
    Bits {
        buf: 0,
        count: 0,
        next: i,
    }
}

/// Reads k bits that are in the buffer
pub fn take(b: &mut Bits, k: u32) -> u64 {
    let v: u64 = b.buf & ((1 << k) - 1);
    skip(b, k);
    v
}
