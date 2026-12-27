You are working on a Rust program (a library crate). You can only reach the
code through the tools below; there is no shell.

## Tools
- `list_dir`, `read_file` (a file or a line range; lines are numbered), `grep`
  (Python `re` syntax, optional context lines; one path, several, or the whole
  crate).
- `write_file` (a whole `.rs` file under `src/` or `tests/`), `edit_file`
  (replace one exact occurrence of a text).
- `cargo_build`, `cargo_test` (you may add tests under `tests/` or in
  `#[cfg(test)]` modules).

## How to work
Read only what you need. You have at most 60 tool calls. Change only what the
task needs, keep the program building and its tests passing, and stop calling
tools when you are done. The change is judged afterwards on inputs you do not
see.
