# Say how much of the input a zlib stream takes

Add a function next to `decompress_to_vec_zlib_with_limit`:

`decompress_to_vec_zlib_used(inp, max)` gives, for a zlib stream at the start of `inp`, the output together with the number of bytes of `inp` that the stream takes: its two header bytes, its compressed data up to the byte in which the last block ends, and its four checksum bytes. The bytes after it, if any, are not looked at.

- In Rust: `pub fn decompress_to_vec_zlib_used(inp: &[u8], max: usize) -> Result<(Vec<u8>, usize), DecompressError>`.

In every other respect (the output, the limit `max`, the reason of an error and the output before it) the function agrees with `decompress_to_vec_zlib_with_limit`. All functions that are there now keep their results.
