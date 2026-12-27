# Decode a gzip member

Add a function next to `decompress_to_vec_zlib_with_limit`:

`decompress_to_vec_gzip_with_limit(inp: &[u8], max: usize)`, with the same result type, decodes the one gzip member (RFC 1952) at the start of `inp`. The bytes after it, if any, are not looked at.

The parts are read in the order of the format, and the first thing that is wrong gives the error:

1. The first ten bytes. If `inp` has fewer: `Short`. They must begin with 31, 139 and 8, and the three highest bits of the flags (the fourth byte) must be zero: else `Data`. The time, the extra flags and the system (the next six bytes) have no effect.
2. If the flag FEXTRA (4) is set: a length of two bytes, lowest first, and as many bytes. If the flag FNAME (8) is set: bytes up to and with a zero byte. If the flag FCOMMENT (16) is set: the same again. If `inp` ends in one of them: `Short`. The flag FTEXT (1) has no effect.
3. If the flag FHCRC (2) is set: two bytes, lowest first (`Short` if they are not there), which must be the lowest 16 bits of the CRC-32 of all bytes of the member before them: else `Checksum`.
4. The deflate stream, exactly as `decompress_to_vec_with_limit` decodes it, with its errors and its limit `max`.
5. From the first byte the stream has not begun: the CRC-32 of the output and then its length modulo 2^32, four bytes each, lowest first. If fewer than eight bytes are left: `Short`. If either is wrong: `Checksum`.

An error in 1 to 3 comes with an empty output, one in 4 with the output before it, and one in 5 with the whole output. All functions that are there now keep their results. No new dependency on a package or a crate; the standard library may be used.
