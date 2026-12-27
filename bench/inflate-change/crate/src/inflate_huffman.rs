//! inflate_huffman: canonical prefix codes given by the lengths of the codes (RFC 1951 3.2.2): checking the lengths, building the decoding tables and looking a code up, ported from the Rust crate miniz_oxide 0.9.1

/// The numbers of five bits with the bits in the other order
pub const FIVE: [u8; 32] = [
    0, 16, 8, 24, 4, 20, 12, 28, 2, 18, 10, 26, 6, 22, 14, 30, 1, 17, 9, 25, 5, 21, 13, 29, 3, 19,
    11, 27, 7, 23, 15, 31,
];

/// The numbers a decoder needs for each length: its first code, the number after its last one, and where its symbols begin
pub struct Lanes {
    pub first: [u32; 16],
    pub end: [u32; 16],
    pub off: [u32; 16],
}

/// A code with its decoding tables: for every ten bits the length and the symbol of the code of at most ten bits at their head, and the symbols sorted by their codes for the longer ones
pub struct Table {
    pub fast: Windows,
    pub sorted: Vec<u16>,
    pub lanes: Lanes,
    pub lens: Vec<u8>,
}

/// For every ten bits, the first one lowest, the length (times 512) and the symbol of the code at their head, or 0
pub struct Windows {
    pub at: [u16; 1024],
}

/// The decoding tables of a code given by its lengths, or None when they do not make a code
pub fn build(lens: Vec<u8>, whole: bool) -> Option<Table> {
    let n: [u32; 16] = count(lens.as_slice());
    match lanes(&n, whole) {
        None => None,
        Some(n2) => {
            let s: Vec<u16> = sort(&n2, lens.as_slice());
            let f: Windows = fill(&n2, s.as_slice());
            Some(Table {
                fast: f,
                sorted: s,
                lanes: n2,
                lens,
            })
        }
    }
}

pub fn count(a: &[u8]) -> [u32; 16] {
    let mut v: [u32; 16] = [0; 16];
    for &l in a {
        v[l as usize] += 1;
    }
    v
}

/// The entry of the code with the number v among those of l bits
pub fn entry(t: &Lanes, a: &[u16], l: usize, v: u32) -> u32 {
    let i: u32 = t.off[l] + (v - t.first[l]);
    512 * l as u32 + a[i as usize] as u32
}

/// The table of the first ten bits
pub fn fill(t: &Lanes, s: &[u16]) -> Windows {
    let mut a: Windows = Windows { at: [0; 1024] };
    let mut l: usize = 1;
    let mut x: u64 = 0;
    while x < 1024 {
        let v: u32 = skip(t, x, &mut l);
        if l > 10 {
            none_from(&mut a, x);
            return a;
        }
        let e: u32 = entry(t, s, l, v);
        x = same(&mut a, x, l, v as u64, e);
    }
    a
}

/// The length (times 512) and the symbol of the code at the head of the 15 bits w (the first one lowest), 0 when there is none
pub fn find(t: &Table, w: u64) -> u32 {
    let e: u32 = t.fast.at[(w % 1024) as usize] as u32;
    if e != 0 {
        return e;
    }
    long(&t.lanes, t.sorted.as_slice(), flip15(w))
}

/// The 10 lowest bits of x, the last one first
pub fn flip10(x: u64) -> u64 {
    FIVE[(x % 32) as usize] as u64 * 32 + FIVE[(x / 32) as usize] as u64
}

/// The 15 lowest bits of x, the last one first
pub fn flip15(x: u64) -> u64 {
    let a: u64 = (x & 21845) << 1 | x >> 1 & 21845;
    let b: u64 = (a & 13107) << 2 | a >> 2 & 13107;
    let c: u64 = (b & 3855) << 4 | b >> 4 & 3855;
    let d: u64 = ((c & 255) << 8 | c >> 8) >> 1;
    d
}

/// The lanes of the code c, or None when its lengths do not make one
pub fn lanes(count: &[u32], whole: bool) -> Option<Lanes> {
    let mut t: Lanes = Lanes {
        first: [0; 16],
        end: [0; 16],
        off: [0; 16],
    };
    let mut left: u32 = 1;
    let mut code: u32 = 0;
    let mut at: u32 = 0;
    let mut one: bool = true;
    for (l, &k) in count.iter().enumerate().skip(1) {
        if k > 2 * left {
            return None;
        }
        left = 2 * left - k;
        t.first[l] = code;
        t.end[l] = code + k;
        t.off[l] = at;
        code = 2 * (code + k);
        at += k;
        if l > 1 && k > 0 {
            one = false;
        }
    }
    if left == 0 || !whole && one {
        Some(t)
    } else {
        None
    }
}

/// The entry of a code of more than ten bits at the head of the 15 bits x (the first one highest), 0 when there is none
pub fn long(t: &Lanes, a: &[u16], x: u64) -> u32 {
    for l in 11..16 {
        let v: u32 = (x >> (15 - l)) as u32;
        if v < t.end[l as usize] {
            return entry(t, a, l as usize, v);
        }
    }
    0
}

/// Writes 0 for all windows from x on, at whose head no code of at most ten bits is
pub fn none_from(a: &mut Windows, x: u64) {
    for y in x..1024 {
        zero_at(a, y);
    }
}

/// Writes the symbol i into its lane
pub fn place(a: &mut [u16], next: &mut [u32], c: &[u8], i: usize) {
    let l: usize = c[i] as usize;
    if l == 0 {
        return;
    }
    let k: u32 = next[l];
    a[k as usize] = i as u16;
    next[l] = k + 1;
}

/// Writes the entry e of the code with the number v among those of l bits for all windows from x on that begin with it, and gives the next window
pub fn same(a: &mut Windows, x: u64, l: usize, v: u64, e: u32) -> u64 {
    let mut y: u64 = x;
    let k: u32 = 10 - l as u32;
    while y < 1024 && y >> k == v {
        let i: usize = flip10(y) as usize;
        write(a, i, e);
        if k >= 2 && y & 3 == 0 {
            write(a, i + 512, e);
            write(a, i + 256, e);
            write(a, i + 768, e);
            y += 4;
        } else if k >= 1 && y & 1 == 0 {
            write(a, i + 512, e);
            y += 2;
        } else {
            y += 1;
        }
    }
    y
}

/// Moves l to the length of the code at the head of the ten bits x (11 when there is none) and gives its number
pub fn skip(t: &Lanes, x: u64, l: &mut usize) -> u32 {
    while *l <= 10 {
        let v: u32 = (x >> (10 - *l)) as u32;
        if v < t.end[*l] {
            return v;
        }
        *l += 1;
    }
    0
}

/// The symbols sorted by their codes
pub fn sort(t: &Lanes, c: &[u8]) -> Vec<u16> {
    let mut next: [u32; 16] = t.off;
    let mut a: Vec<u16> = vec![0; 320];
    for i in 0..c.len() {
        place(a.as_mut_slice(), &mut next, c, i);
    }
    a
}

/// Writes the entry v of the code with the number n among those of l bits for the window x, whose place is i
pub fn write(a: &mut Windows, i: usize, v: u32) {
    a.at[i] = v as u16;
}

/// Writes 0 for the window x
pub fn zero_at(a: &mut Windows, x: u64) {
    a.at[flip10(x) as usize] = 0;
}
