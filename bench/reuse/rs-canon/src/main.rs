//! rs-canon rows [NAME=]DIR..     JSON lines for the crates unpacked at DIR..
//! rs-canon show FILE.rs          the canonical texts of the functions of one file
//!
//! `rows` reads every `.rs` file under `DIR/src` (symbolic links are not
//! followed) and prints one line per function with a body (`"row":"fn"`),
//! one per file (`"row":"file"`: what was left out of it), one per file that
//! was not read (`"row":"skipped_file"`), one per file that does not parse
//! (`"row":"parse_error"`) and one per crate (`"row":"crate"`). Nothing in
//! the directories is executed.

use rs_canon::{file_rows, FileCounts, FnRow};
use std::collections::BTreeMap;
use std::fmt::Write as _;
use std::io::Write as _;
use std::path::{Path, PathBuf};

const LEFT_OUT_DIRS: [&str; 3] = ["tests", "benches", "examples"];

fn js(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                let _ = write!(o, "\\u{:04x}", c as u32);
            }
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

fn fn_line(krate: &str, file: &str, r: &FnRow) -> String {
    format!(
        "{{\"row\":\"fn\",\"crate\":{},\"file\":{},\"line\":{},\"name\":{},\"path\":{},\"kind\":{},\"trait_impl\":{},\"nested\":{},\"has_unsafe\":{},\"has_macro_call\":{},\"stmts\":{},\"stmts_all\":{},\"exprs\":{},\"callees\":{},\"trivial\":{},\"k0\":{},\"k1\":{},\"k1p\":{}}}",
        js(krate), js(file), r.line, js(&r.name), js(&r.path), js(r.kind), r.trait_impl, r.nested, r.has_unsafe,
        r.has_macro_call, r.stmts, r.stmts_all, r.exprs, r.callees, r.trivial, js(&r.k0), js(&r.k1), js(&r.k1p)
    )
}

/// Every `.rs` file under `dir`, sorted; symbolic links are not followed.
fn rs_files(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    let mut paths: Vec<PathBuf> = entries.filter_map(|e| e.ok().map(|e| e.path())).collect();
    paths.sort();
    for p in paths {
        let Ok(meta) = std::fs::symlink_metadata(&p) else {
            continue;
        };
        if meta.is_dir() {
            rs_files(&p, out);
        } else if meta.is_file() && p.extension().is_some_and(|e| e == "rs") {
            out.push(p);
        }
    }
}

/// The module path a file under `src/` stands for, and whether its child
/// modules live beside it (`lib.rs`, `main.rs`, `mod.rs`) or in a directory
/// of its name.
fn module_of(rel: &Path) -> (Vec<String>, bool) {
    let mut parts: Vec<String> = rel
        .iter()
        .map(|c| c.to_string_lossy().into_owned())
        .collect();
    let stem = parts
        .pop()
        .unwrap_or_default()
        .trim_end_matches(".rs")
        .to_string();
    let root = parts.is_empty() && (stem == "lib" || stem == "main");
    let beside = root || stem == "mod";
    if !beside {
        parts.push(stem);
    }
    (parts, beside)
}

fn parse(src: String, mods: Vec<String>, texts: bool) -> Result<(Vec<FnRow>, FileCounts), String> {
    // Deeply nested source must not take the process down with it.
    std::thread::Builder::new()
        .stack_size(1 << 29)
        .spawn(move || file_rows(&src, &mods, texts))
        .map_err(|e| format!("thread: {e}"))?
        .join()
        .unwrap_or_else(|_| Err("the parser panicked".to_string()))
}

fn rows(arg: &str, out: &mut impl std::io::Write) -> std::io::Result<()> {
    let (name, dir) = match arg.split_once('=') {
        Some((n, d)) => (n.to_string(), PathBuf::from(d)),
        None => (
            Path::new(arg)
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .unwrap_or_else(|| arg.to_string()),
            PathBuf::from(arg),
        ),
    };
    let src = dir.join("src");
    let mut files = Vec::new();
    rs_files(&src, &mut files);
    let rel = |p: &Path| {
        p.strip_prefix(&dir)
            .unwrap_or(p)
            .to_string_lossy()
            .replace('\\', "/")
    };

    // First every file is parsed; a `#[cfg(test)] mod name;` in one file
    // leaves another file (or directory) out.
    let mut parsed = BTreeMap::new();
    let mut left_out: Vec<PathBuf> = Vec::new();
    for f in &files {
        let in_src = f.strip_prefix(&src).unwrap_or(f);
        let (mods, beside) = module_of(in_src);
        let result = match std::fs::read(f) {
            Ok(bytes) => match String::from_utf8(bytes) {
                Ok(s) => parse(s, mods.clone(), false),
                Err(_) => Err("not UTF-8".to_string()),
            },
            Err(e) => Err(format!("unreadable: {e}")),
        };
        if let Ok((_, counts)) = &result {
            let here = f.parent().unwrap_or(&src);
            let stem = f
                .file_stem()
                .map(|s| s.to_string_lossy().into_owned())
                .unwrap_or_default();
            for (inline, name, path) in &counts.test_mods {
                if let Some(p) = path {
                    left_out.push(here.join(p));
                    continue;
                }
                let mut own = if beside {
                    here.to_path_buf()
                } else {
                    here.join(&stem)
                };
                for m in inline {
                    own.push(m);
                }
                left_out.push(own.join(format!("{name}.rs")));
                left_out.push(own.join(name));
            }
        }
        parsed.insert(f.clone(), result);
    }

    let (mut fns, mut errors, mut skipped) = (0usize, 0usize, 0usize);
    for f in &files {
        let in_src = f.strip_prefix(&src).unwrap_or(f);
        let dir_rule = in_src
            .parent()
            .is_some_and(|p| p.iter().any(|c| LEFT_OUT_DIRS.iter().any(|d| c == *d)));
        let test_rule = left_out.iter().any(|x| f.starts_with(x));
        if dir_rule || test_rule {
            skipped += 1;
            let reason = if dir_rule {
                "a tests, benches or examples directory"
            } else {
                "a #[cfg(test)] module"
            };
            writeln!(
                out,
                "{{\"row\":\"skipped_file\",\"crate\":{},\"file\":{},\"reason\":{}}}",
                js(&name),
                js(&rel(f)),
                js(reason)
            )?;
            continue;
        }
        match &parsed[f] {
            Ok((rows, c)) => {
                for r in rows {
                    writeln!(out, "{}", fn_line(&name, &rel(f), r))?;
                }
                fns += rows.len();
                writeln!(
                    out,
                    "{{\"row\":\"file\",\"crate\":{},\"file\":{},\"fns\":{},\"test_fns\":{},\"bodiless\":{},\"item_macros\":{}}}",
                    js(&name), js(&rel(f)), rows.len(), c.test_fns, c.bodiless, c.item_macros
                )?;
            }
            Err(e) => {
                errors += 1;
                writeln!(
                    out,
                    "{{\"row\":\"parse_error\",\"crate\":{},\"file\":{},\"error\":{}}}",
                    js(&name),
                    js(&rel(f)),
                    js(e)
                )?;
            }
        }
    }
    writeln!(
        out,
        "{{\"row\":\"crate\",\"crate\":{},\"has_src\":{},\"files\":{},\"skipped_files\":{},\"parse_errors\":{},\"fns\":{}}}",
        js(&name), src.is_dir(), files.len(), skipped, errors, fns
    )
}

fn show(file: &str) -> Result<(), String> {
    let src = std::fs::read_to_string(file).map_err(|e| format!("{file}: {e}"))?;
    let (rows, _) = parse(src, Vec::new(), true)?;
    for r in rows {
        println!(
            "{}:{} {} ({}; statements {}, expression nodes {}, callees {}{})",
            file,
            r.line,
            r.path,
            r.kind,
            r.stmts,
            r.exprs,
            r.callees,
            if r.trivial { ", trivial" } else { "" }
        );
        println!("  K0  {}\n  K1  {}\n  K1' {}", r.k0, r.k1, r.k1p);
    }
    Ok(())
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let code = match args.split_first() {
        Some((cmd, rest)) if cmd == "rows" && !rest.is_empty() => {
            let stdout = std::io::stdout();
            let mut out = std::io::BufWriter::new(stdout.lock());
            let mut code = 0;
            for a in rest {
                if let Err(e) = rows(a, &mut out) {
                    eprintln!("rs-canon: {a}: {e}");
                    code = 1;
                    break;
                }
            }
            if out.flush().is_err() {
                code = 1;
            }
            code
        }
        Some((cmd, [file])) if cmd == "show" => match show(file) {
            Ok(()) => 0,
            Err(e) => {
                eprintln!("rs-canon: {e}");
                1
            }
        },
        _ => {
            eprintln!("usage: rs-canon rows [NAME=]DIR..\n       rs-canon show FILE.rs");
            2
        }
    };
    std::process::exit(code);
}
