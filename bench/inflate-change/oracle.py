"""The reference answers of inflate and of the four tasks, and the random inputs. Written from the requests and
RFC 1950 to 1952, apart from the right answers of the tasks.

The decoder is slow and literal: it reads bit by bit and looks codes up in a dictionary. It also gives the reason of
an error and the output before it.
"""
import random
import struct
import zlib

BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258]
MORE = [0] * 8 + [n for n in (1, 2, 3, 4, 5) for _ in range(4)] + [0]
FAR = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
       8193, 12289, 16385, 24577]
FMORE = [0, 0] + [n for n in range(14) for _ in range(2)]
ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
BIG = 2 ** 64 - 1


class Bad(Exception):
    pass


class Reader:
    def __init__(self, data, at):
        self.data, self.bit, self.end = data, 8 * at, 8 * len(data)

    def one(self):
        b = self.data[self.bit >> 3] >> (self.bit & 7) & 1
        self.bit += 1
        return b

    def bits(self, n):
        if self.bit + n > self.end:
            raise Bad("short")
        return sum(self.one() << i for i in range(n))

    def symbol(self, code):
        """Past the end there are zeros: a code that is found but does not fit is `short`, and
        when no code is there it is `data`, unless nothing at all is left."""
        at, v = self.bit, 0
        for n in range(1, 16):
            v = 2 * v + (self.one() if self.bit < self.end else 0)
            if (n, v) in code:
                if at + n > self.end:
                    raise Bad("short")
                self.bit = at + n
                return code[n, v]
        raise Bad("short" if at == self.end else "data")


def table(lens, whole):
    code, v, left = {}, 0, 1
    for n in range(1, 16):
        v *= 2
        left *= 2
        for s, k in enumerate(lens):
            if k == n:
                code[n, v] = s
                v += 1
                left -= 1
        if left < 0:
            raise Bad("data")
    if left and (whole or any(k > 1 for k in lens)):
        raise Bad("data")
    return code


def compressed(r, lit, dist, out, limit):
    while True:
        s = r.symbol(lit)
        if s < 256:
            if len(out) == limit:
                raise Bad("limit")
            out.append(s)
        elif s == 256:
            return
        elif s > 285:
            raise Bad("data")
        else:
            n = BASE[s - 257] + r.bits(MORE[s - 257])
            t = r.symbol(dist)
            if t > 29:
                raise Bad("data")
            d = FAR[t] + r.bits(FMORE[t])
            if d > len(out):
                raise Bad("data")
            for _ in range(min(n, limit - len(out))):
                out.append(out[-d])
                n -= 1
            if n:
                raise Bad("limit")


FIXED = (table([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8, True), table([5] * 32, True))


def dynamic(r):
    nl, nd, h = 257 + r.bits(5), 1 + r.bits(5), 4 + r.bits(4)
    if nl > 286 or nd > 30:
        raise Bad("data")
    m = [0] * 19
    for i in range(h):
        m[ORDER[i]] = r.bits(3)
    c, lens = table(m, True), []
    while len(lens) < nl + nd:
        s = r.symbol(c)
        if s < 16:
            lens.append(s)
        elif s == 16:
            if not lens:
                raise Bad("data")
            lens += [lens[-1]] * (3 + r.bits(2))
        elif s == 17:
            lens += [0] * (3 + r.bits(3))
        else:
            lens += [0] * (11 + r.bits(7))
    if len(lens) > nl + nd:
        raise Bad("data")
    return table(lens[:nl], False), table(lens[nl:], False)


def deflate(data, at, out, limit):
    """Appends the output to out and gives the first byte the stream has not begun."""
    r = Reader(data, at)
    while True:
        h = r.bits(3)
        last, kind = h & 1, h >> 1
        if kind == 0:
            r.bit = (r.bit + 7) // 8 * 8
            n, m = r.bits(16), r.bits(16)
            if n + m != 65535:
                raise Bad("data")
            j = r.bit // 8
            take = min(n, limit - len(out), len(data) - j)
            out += data[j: j + take]
            if take < n:
                raise Bad("limit" if take == limit - len(out) + take else "short")
            r.bit += 8 * n
        elif kind == 3:
            raise Bad("data")
        else:
            compressed(r, *(FIXED if kind == 1 else dynamic(r)), out, limit)
        if last:
            return (r.bit + 7) // 8


def number(data, at, n, order):
    if len(data) - at < n:
        raise Bad("short")
    return int.from_bytes(data[at: at + n], order)


def zlib_stream(data, out, limit, words=None):
    if len(data) < 2:
        raise Bad("short")
    a, b = data[0], data[1]
    if (256 * a + b) % 31 or a % 16 != 8 or a // 16 > 7 or (b & 32 and words is None):
        raise Bad("data")
    at, before = 2, 0
    if b & 32:
        if number(data, 2, 4, "big") != zlib.adler32(words):
            raise Bad("checksum")
        at, before = 6, len(words)
        out += words
    j = deflate(data, at, out, limit + before)
    if number(data, j, 4, "big") != zlib.adler32(out[before:]):
        raise Bad("checksum")
    return j + 4


def gzip_member(data, out, limit):
    if len(data) < 10:
        raise Bad("short")
    f = data[3]
    if data[:3] != b"\x1f\x8b\x08" or f >> 5:
        raise Bad("data")
    j = 10
    if f & 4:
        j += 2 + number(data, j, 2, "little")
        if j > len(data):
            raise Bad("short")
    for flag in (8, 16):
        if f & flag:
            j = data.find(b"\0", j) + 1
            if j == 0:
                raise Bad("short")
    if f & 2:
        if number(data, j, 2, "little") != zlib.crc32(data[:j]) % 65536:
            raise Bad("checksum")
        j += 2
    j = deflate(data, j, out, limit)
    if len(data) - j < 8:
        raise Bad("short")
    if number(data, j, 4, "little") != zlib.crc32(out) or number(data, j + 4, 4, "little") != len(out) % 2 ** 32:
        raise Bad("checksum")
    return j + 8


def line(f, skip=0):
    """What the drivers write: status, length and sum of the output; and what f gave."""
    out = bytearray()
    try:
        used, status = f(out), "ok"
    except Bad as e:
        used, status = 0, str(e)
    if len(out) >= skip:
        out = out[skip:]
    h = 0
    for b in out:
        h = (h * 257 + b + 1) % 4294967291
    return f"{status} {len(out)} {h}", used


def expected(task, limit, data, words):
    old = line(lambda o: zlib_stream(data, o, limit))
    raw = line(lambda o: deflate(data, 0, o, limit))
    if task == "used":
        new = f"{old[0]} {old[1]}"
    elif task == "gzip":
        new = line(lambda o: gzip_member(data, o, limit))[0]
    elif task == "dict":
        named = len(data) > 1 and data[1] & 32
        new = line(lambda o: zlib_stream(data, o, limit, words), len(words) if named else 0)[0]
    else:
        new = "-"
    return f"{new} | {old[0]} | {raw[0]}"


def text(r):
    n = r.choice([0, 1, 2, 5, 20, 60, 150, 400, 1200])
    n = r.randint(n // 2, n)
    kind = r.randrange(5)
    if kind == 0:
        return bytes(r.randrange(256) for _ in range(n))
    if kind == 1:
        return bytes(r.choice(b"ab") for _ in range(n))
    words = [bytes(r.choice(b"etaoin shrdlu") for _ in range(r.randint(1, 9))) for _ in range(r.randint(1, 20))]
    t = b"".join(r.choice(words) for _ in range(n // 3 + 1))[:n]
    if kind == 2:
        return t
    if kind == 3:
        return bytes([r.randrange(256)]) * n
    return t[: n // 2] + bytes(r.randrange(256) for _ in range(n // 8)) + t[n // 2:]


def stream(r, t, wbits, words=b""):
    how = dict(level=r.randrange(10), wbits=wbits, memLevel=r.randint(1, 9), strategy=r.randrange(5))
    c = zlib.compressobj(**how, **({"zdict": words} if words else {}))
    k = r.randint(0, len(t))
    s = c.compress(t[:k])
    if r.random() < 0.3:
        s += c.flush(r.choice([zlib.Z_SYNC_FLUSH, zlib.Z_FULL_FLUSH]))
    return s + c.compress(t[k:]) + c.flush()


def gzip_of(r, t):
    f = r.randrange(32) if r.random() < 0.8 else r.randrange(256)
    h = bytearray(b"\x1f\x8b\x08") + bytes([f]) + bytes(r.randrange(256) for _ in range(6))
    if f & 4:
        n = r.choice([0, 1, 7, 40, 255, 256, 300])
        h += struct.pack("<H", n) + bytes(r.randrange(256) for _ in range(n))
    for flag in (8, 16):
        if f & flag:
            h += bytes(r.randrange(1, 256) for _ in range(r.choice([0, 1, 9]))) + b"\0"
    if f & 2:
        h += struct.pack("<H", (zlib.crc32(bytes(h)) + (r.random() < 0.05)) % 65536)
    return bytes(h) + stream(r, t, -15) + struct.pack("<II", zlib.crc32(t), len(t))


def cases(task, n, seed):
    """n cases: (limit, input, dictionary)"""
    r = random.Random(f"{task} {seed}")
    for _ in range(n):
        t, words = text(r), b""
        if task == "gzip" and r.random() < 0.85:
            data = gzip_of(r, t)
        elif task == "dict":
            words = text(r) + text(r)
            if r.random() < 0.05:
                words = bytes(r.randrange(256) for _ in range(r.choice([32768, 33000, 40000]))) + words
            if words and r.random() < 0.8:
                k = r.randrange(len(words))
                t = words[k: k + r.randrange(300)] + t
            data = stream(r, t, r.randint(9, 15), words if r.random() < 0.85 else b"")
            if r.random() < 0.1:
                words = r.choice([words[1:], words[:-1], b"", words + b"x"])
                if r.random() < 0.7 and len(data) > 5 and data[1] & 32:   # the right checksum of a wrong dictionary
                    data = data[:2] + struct.pack(">I", zlib.adler32(words)) + data[6:]
        else:
            data = stream(r, t, r.choice([-15, r.randint(9, 15), 15]))
        data = bytearray(data)
        what = r.random()
        if what < 0.15:
            del data[r.randint(0, len(data)):]
        elif what < 0.35 and data:
            for _ in range(r.randint(1, 3)):
                data[r.randrange(len(data))] = r.randrange(256)
        elif what < 0.45 and data:
            k = r.randrange(max(0, len(data) - 9), len(data))
            data[k] ^= 1 << r.randrange(8)
        elif what < 0.6:
            data += bytes(r.randrange(256) for _ in range(r.randint(1, 12)))
        elif what < 0.65 and len(data) > 1:   # any header whose check is right
            data[0] = r.choice([8, 8, 8, r.randrange(16)]) + 16 * r.randrange(16)
            data[1] = r.randrange(256) if task == "gzip" else (data[1] & 32) + r.choice([0, 64, 128, 192])
            data[1] = min(255, data[1] - data[1] % 32 % 31)
            while (256 * data[0] + data[1]) % 31:
                data[1] = (data[1] + 1) % 256
        limit = BIG
        if r.random() < 0.35:
            limit = max(0, len(t) + r.choice([0, 0, -1, 1, -2, -len(t), -r.randint(0, len(t))]))
        yield limit, bytes(data), words


def packed(cs):
    return b"".join(struct.pack("<QII", l, len(d), len(w)) + d + w for l, d, w in cs)


def agrees_with_zlib(task, data, words):
    """The answer of Python's zlib, where it has one: (output, bytes used) or None when the data are wrong."""
    try:
        if task == "dict":
            o = zlib.decompressobj(zdict=words) if len(data) > 1 and data[1] & 32 else zlib.decompressobj()
        else:
            o = zlib.decompressobj(31 if task == "gzip" else 15)
        out = o.decompress(data)
        return (out, len(data) - len(o.unused_data)) if o.eof else None
    except zlib.error:
        return None
