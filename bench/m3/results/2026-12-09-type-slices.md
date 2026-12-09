# Slices of type declarations (2026-12-09)

`query slice` answers for a struct, an enum, a trait and a constant (lang-bmb ADR-0192): the declaration with the predicate of its invariant in one row, then the definitions that name it as the rows of `edges T in`. Measured with `slices.py` on the compiler's own port, before the change (lang-bmb `79d26c3a`) and after it. Bytes are those of the answer of the MCP server's `query` tool without a window. Rows: `2026-12-09-type-slices-before.jsonl.gz` (before), `2026-12-09-type-slices-after-same-source.jsonl.gz` (the changed compiler on the source of before), `2026-12-09-type-slices.jsonl.gz` (the changed compiler on the changed port).

| Program | Kind | Definitions | With a slice | Median | p90 | Max | Over 32,768 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| port, before | functions | 3,410 | 3,410 | 1,867 | 6,904 | 165,851 | 4 |
| port, before | declarations | 506 | 0 | | | | |
| port, after | functions | 3,411 | 3,411 | 1,868 | 6,904 | 165,851 | 4 |
| port, after | declarations | 506 | 506 | 694 | 6,953 | 70,136 | 5 |

- On the source of before, the changed compiler gives the 3,410 function slices with the same bytes and the same digest of the text (0 differ), and a slice for each of the 506 declarations (447 structs, 47 enums, 7 constants, 5 traits).
- On the changed port one function slice differs, that of `query::answer`, whose source changed, and one function is new (`query::type_slice`).
- The port built by itself gives the same digest for all 3,917 slices.

Read through a window (`slices.py windows`, `bmb query --budget 32768 --offset K slice DEF`):

| Definition | Kind | Whole answer | Rows | Pages | Largest page | Same rows |
| --- | --- | --- | --- | --- | --- | --- |
| `ast::Expr` | struct | 50,488 | 638 | 2 | 32,914 | yes |
| `ast::Ident` | struct | 47,258 | 592 | 2 | 32,963 | yes |
| `ast::TypeKind` | enum | 70,136 | 858 | 3 | 32,926 | yes |
| `source::Span` | struct | 56,022 | 684 | 2 | 32,955 | yes |
| `table::Table` | struct | 59,247 | 736 | 2 | 32,928 | yes |
| `lint::run` | fn | 50,959 | 1 | 1 | 50,989 | yes |
| `main::main` | fn | 58,103 | 1 | 1 | 58,133 | yes |
| `prove::decide` | fn | 34,422 | 1 | 1 | 34,452 | yes |
| `std_units::text` | fn | 165,851 | 1 | 1 | 165,882 | yes |

A page is counted with its header row and its `truncated` row. The window bounds the rows before the `truncated` row (32,731 bytes on the first page of `ast::TypeKind`); that last row adds 150 to 200 bytes, so a page as counted here is over 32,768 by that much. The five declarations are read in two or three pages. A function's slice is one row and is not read in parts.
