# Decode a zlib stream that needs a preset dictionary

Add a function next to `decompress_to_vec_zlib_with_limit`:

`decompress_to_vec_zlib_with_dict(inp: &[u8], dict: &[u8], max: usize)`, with the same result type, decodes a zlib stream (RFC 1950) that may name a preset dictionary. `dict` has at most 65,536 bytes.

- The two header bytes are checked as now, but the flag FDICT (bit 5 of the second byte) may be set.
- If FDICT is not set, the result is that of `decompress_to_vec_zlib_with_limit(inp, max)`: `dict` has no effect.
- If it is set, the four bytes after the header are the Adler-32 checksum of the dictionary, highest byte first. If `inp` ends in them: `Short`. If they are not the checksum of `dict`: `Checksum`. Both with an empty output. After them come the compressed data, in which a match may reach back past the start of the output into `dict`, as if `dict` had been written just before it. A match that reaches back past the start of `dict` is an error (`Data`), as a match past the start of the output is now.
- The output, also the one of an error, does not contain the dictionary. The limit `max` counts the bytes of the output only, and the checksum at the end is that of the output only.

All functions that are there now keep their results: a stream with FDICT set is still an error (`Data`) for them.
