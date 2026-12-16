//! Canonical forms of the functions of Rust source at three levels.
//!
//! The unit is a `fn` with a body: a free function, a method of an `impl`,
//! a default method of a trait. Macros are not expanded, so a function that
//! a macro invocation would produce is not seen.
//!
//! * **K0**: the tokens of the function from its signature through its body
//!   (`const`/`async`/`unsafe`/`extern`, `fn`, the name, generics, parameters,
//!   result, `where` clause, block). Whitespace and comments are gone; doc
//!   comments (`#[doc = ..]`) are dropped as comments wherever they stand;
//!   the function's own attributes and its visibility are not part of it.
//! * **K1**: the same tokens after the syntax tree was renamed: the
//!   function's own name is erased and every local name is replaced by a
//!   number (see [`canon`] for what a local name is and how scopes are read).
//! * **K1'**: K1 with every literal replaced by its kind.
//!
//! Equality at K0 implies equality at K1, and K1 implies K1'.
//!
//! [`canon`]: Canon

mod sha256;

use proc_macro2::{Delimiter, Ident, Span, TokenStream, TokenTree};
use quote::ToTokens;
use std::collections::{BTreeSet, HashMap};
use syn::punctuated::Punctuated;
use syn::visit::{self, Visit};
use syn::visit_mut::{self, VisitMut};
use syn::{
    Attribute, Block, BoundLifetimes, Expr, FnArg, GenericParam, Item, Lifetime, Meta, Pat,
    Signature, Stmt, Token,
};

pub use sha256::hex_digest;

/// Renamed identifiers carry this prefix inside the tree and are written as
/// `$n` in the canonical text (`$fn` for the function's own name): `$` cannot
/// start a name in Rust source, so a renamed local never reads like a name
/// that was kept.
const PLACE: &str = "__rs_canon_";
const OWN: usize = usize::MAX;

fn place(n: usize) -> Ident {
    if n == OWN {
        Ident::new(&format!("{PLACE}fn"), Span::call_site())
    } else {
        Ident::new(&format!("{PLACE}{n}"), Span::call_site())
    }
}

// ---------------------------------------------------------------- text ----

fn is_punct(t: Option<&TokenTree>, c: char) -> bool {
    matches!(t, Some(TokenTree::Punct(p)) if p.as_char() == c)
}

/// `#[doc = ..]` or `#![doc = ..]` starting at `i`: the index after it.
fn doc_attribute(tts: &[TokenTree], i: usize) -> Option<usize> {
    if !is_punct(tts.get(i), '#') {
        return None;
    }
    let j = if is_punct(tts.get(i + 1), '!') {
        i + 2
    } else {
        i + 1
    };
    if let Some(TokenTree::Group(g)) = tts.get(j) {
        if g.delimiter() == Delimiter::Bracket {
            let inner: Vec<TokenTree> = g.stream().into_iter().take(2).collect();
            if matches!(inner.first(), Some(TokenTree::Ident(id)) if id == "doc")
                && is_punct(inner.get(1), '=')
            {
                return Some(j + 1);
            }
        }
    }
    None
}

/// Rust's operators of more than one character.
const OPERATORS: [&str; 25] = [
    "<<=", ">>=", "...", "..=", "::", "->", "=>", "==", "!=", "<=", ">=", "&&", "||", "+=", "-=",
    "*=", "/=", "%=", "^=", "&=", "|=", "<<", ">>", "..", "<-",
];

/// How many of the tokens at the head of `tts` are the characters of one
/// operator: characters written without space between them that spell one
/// (the longest that fits), else 1. Whether two characters that spell no
/// operator touch (`=-`, `&'a`) is layout and does not show.
fn operator(tts: &[TokenTree]) -> usize {
    let mut run = String::new();
    for t in tts.iter().take(3) {
        let TokenTree::Punct(p) = t else { break };
        run.push(p.as_char());
        if p.spacing() == proc_macro2::Spacing::Alone {
            break;
        }
    }
    (2..=run.len())
        .rev()
        .find(|n| OPERATORS.contains(&&run[..*n]))
        .unwrap_or(1)
}

fn literal_kind(l: &proc_macro2::Literal) -> &'static str {
    match syn::Lit::new(l.clone()) {
        syn::Lit::Str(_) => "$str",
        syn::Lit::ByteStr(_) => "$bytestr",
        syn::Lit::CStr(_) => "$cstr",
        syn::Lit::Byte(_) => "$byte",
        syn::Lit::Char(_) => "$char",
        syn::Lit::Int(_) => "$int",
        syn::Lit::Float(_) => "$float",
        syn::Lit::Bool(_) => "$bool",
        _ => "$lit",
    }
}

/// The canonical text of a token stream: one token after another, separated
/// by one space (the characters of one operator are written together, see
/// [`operator`]). With
/// `kinds`, a literal is written as its kind (`$int`, `$float`, `$str`,
/// `$bytestr`, `$cstr`, `$byte`, `$char`, `$bool`); a suffix is part of the
/// literal and goes with it.
pub fn text(ts: TokenStream, kinds: bool) -> String {
    let mut out = String::new();
    write_tokens(ts, kinds, &mut out);
    out.truncate(out.trim_end().len());
    out
}

fn write_tokens(ts: TokenStream, kinds: bool, out: &mut String) {
    let tts: Vec<TokenTree> = ts.into_iter().collect();
    let mut i = 0;
    while i < tts.len() {
        if let Some(next) = doc_attribute(&tts, i) {
            i = next;
            continue;
        }
        match &tts[i] {
            TokenTree::Group(g) => {
                let (open, close) = match g.delimiter() {
                    Delimiter::Parenthesis => ("( ", ") "),
                    Delimiter::Brace => ("{ ", "} "),
                    Delimiter::Bracket => ("[ ", "] "),
                    Delimiter::None => ("", ""),
                };
                out.push_str(open);
                write_tokens(g.stream(), kinds, out);
                out.push_str(close);
            }
            TokenTree::Ident(id) => {
                let s = id.to_string();
                if let Some(n) = s.strip_prefix(PLACE) {
                    match n.strip_prefix('Q') {
                        Some(written) => out.push_str(written),
                        None => {
                            out.push('$');
                            out.push_str(n);
                        }
                    }
                } else if kinds && (s == "true" || s == "false") {
                    out.push_str("$bool");
                } else {
                    out.push_str(&s);
                }
                out.push(' ');
            }
            TokenTree::Punct(_) => {
                let n = operator(&tts[i..]);
                for t in &tts[i..i + n] {
                    if let TokenTree::Punct(p) = t {
                        out.push(p.as_char());
                    }
                }
                // The quote of a lifetime stays on its name.
                if !(is_punct(tts.get(i), '\'')
                    && matches!(tts.get(i + 1), Some(TokenTree::Ident(_))))
                {
                    out.push(' ');
                }
                i += n;
                continue;
            }
            TokenTree::Literal(l) => {
                if kinds {
                    out.push_str(literal_kind(l));
                } else {
                    out.push_str(&l.to_string());
                }
                out.push(' ');
            }
        }
        i += 1;
    }
}

// --------------------------------------------------------------- canon ----

/// A name in the source that starts with the prefix of the renamed ones is
/// marked first, so that it is written back as it was and never as `$n`.
struct Escape;

fn escaped(id: &Ident) -> Option<Ident> {
    let s = id.to_string();
    s.starts_with(PLACE)
        .then(|| Ident::new(&format!("{PLACE}Q{s}"), id.span()))
}

fn escape_tokens(ts: TokenStream) -> TokenStream {
    ts.into_iter()
        .map(|tt| match tt {
            TokenTree::Group(g) => {
                let mut ng = proc_macro2::Group::new(g.delimiter(), escape_tokens(g.stream()));
                ng.set_span(g.span());
                TokenTree::Group(ng)
            }
            TokenTree::Ident(id) => TokenTree::Ident(escaped(&id).unwrap_or(id)),
            other => other,
        })
        .collect()
}

impl VisitMut for Escape {
    fn visit_ident_mut(&mut self, id: &mut Ident) {
        if let Some(e) = escaped(id) {
            *id = e;
        }
    }

    fn visit_macro_mut(&mut self, m: &mut syn::Macro) {
        m.tokens = escape_tokens(std::mem::take(&mut m.tokens));
        visit_mut::visit_macro_mut(self, m);
    }
}

#[derive(Default)]
struct Frame {
    vals: HashMap<String, usize>,
    types: HashMap<String, usize>,
    lifes: HashMap<String, usize>,
}

/// The renaming of K1.
///
/// **What is numbered.** Names the function itself declares: its type
/// parameters, const parameters and lifetime parameters; its parameters; the
/// names bound by `let`, `if let`, `while let`, `match` arms, `for` and
/// closure parameters; lifetimes bound by `for<'a>`; loop and block labels.
/// Each declaration gets the next number, in the order the tree is walked
/// (generics, parameters, then the body; the initialiser of a `let` before
/// its pattern, since the pattern's names are not in scope in it). One
/// counter serves all kinds.
///
/// **What is kept.** `self` and `Self`; names the function does not declare
/// (the type and lifetime parameters of the enclosing `impl` or trait
/// included); paths that are called, method names, field names, types and
/// literals. The function's own name is erased; in a free function, a call
/// of its own name (not shadowed) is written as the erased name too, so
/// recursion does not keep the name. A method's recursion goes through a
/// method name or `Self::name`, which are kept like any other.
///
/// **Scopes.** Lexical, as Rust has them: a block, a `match` arm, a closure,
/// a `for` body, the condition and body of `if`/`while` (a name bound by
/// `if let` is not in scope in `else`). A second `let` of a name is a new
/// number, so shadowing and a fresh name are the same form. The same name in
/// the alternatives of one `|` pattern is one binding.
///
/// **A name in a pattern** that stands alone (`x`, not `x @ ..`, without
/// `ref` or `mut`) can be a binding or a constant, unit struct or variant;
/// syntax alone cannot tell. It is read as a binding unless its first letter
/// is upper case.
///
/// **Field shorthand** is written out first (`S { a }` as `S { a: a }`, in
/// expressions and patterns), so the field name is kept when the local is
/// numbered.
///
/// **Macro invocations** are not parsed. Inside their tokens a name that is
/// a local in scope is numbered where it stands as a value: not after `.` or
/// `::`, not before `!` with a delimiter (a macro's name), and not before a
/// single `:` (a field being set). Before `::` only a type parameter is
/// numbered. Names a macro's arguments bind themselves (a closure or pattern
/// inside the invocation) and names inside string literals (`"{x}"`) stay as
/// written.
///
/// **Nested items** (a `fn`, `impl`, `const`.. inside the body) are kept as
/// written, names included; a nested function with a body is a unit of its
/// own as well.
pub struct Canon {
    next: usize,
    frames: Vec<Frame>,
}

impl Canon {
    fn new() -> Self {
        Canon {
            next: 0,
            frames: vec![Frame::default()],
        }
    }

    fn fresh(&mut self) -> usize {
        self.next += 1;
        self.next - 1
    }

    fn push(&mut self) {
        self.frames.push(Frame::default());
    }

    fn pop(&mut self) {
        self.frames.pop();
    }

    fn top(&mut self) -> &mut Frame {
        self.frames.last_mut().expect("a frame")
    }

    fn val(&self, name: &str) -> Option<usize> {
        self.frames
            .iter()
            .rev()
            .find_map(|f| f.vals.get(name).copied())
    }

    fn ty(&self, name: &str) -> Option<usize> {
        self.frames
            .iter()
            .rev()
            .find_map(|f| f.types.get(name).copied())
    }

    fn life(&self, name: &str) -> Option<usize> {
        self.frames
            .iter()
            .rev()
            .find_map(|f| f.lifes.get(name).copied())
    }

    fn declare_life(&mut self, l: &mut Lifetime) {
        let n = self.fresh();
        self.top().lifes.insert(l.ident.to_string(), n);
        l.ident = place(n);
    }

    fn declare_bound(&mut self, b: &mut Option<BoundLifetimes>) {
        if let Some(b) = b {
            for p in b.lifetimes.iter_mut() {
                if let GenericParam::Lifetime(lp) = p {
                    self.declare_life(&mut lp.lifetime);
                }
            }
        }
    }

    fn declare_label(&mut self, label: &mut Option<syn::Label>) {
        if let Some(l) = label {
            self.declare_life(&mut l.name);
        }
    }

    /// Renames the signature and the body in place.
    fn function(&mut self, sig: &mut Signature, block: &mut Block, free: bool) {
        if free {
            self.top().vals.insert(sig.ident.to_string(), OWN);
        }
        sig.ident = place(OWN);
        self.push();
        for p in sig.generics.params.iter_mut() {
            match p {
                GenericParam::Lifetime(l) => self.declare_life(&mut l.lifetime),
                GenericParam::Type(t) => {
                    let n = self.fresh();
                    self.top().types.insert(t.ident.to_string(), n);
                    t.ident = place(n);
                }
                GenericParam::Const(c) => {
                    let n = self.fresh();
                    self.top().types.insert(c.ident.to_string(), n);
                    self.top().vals.insert(c.ident.to_string(), n);
                    c.ident = place(n);
                }
            }
        }
        self.visit_generics_mut(&mut sig.generics);
        for arg in sig.inputs.iter_mut() {
            match arg {
                FnArg::Receiver(r) => self.visit_receiver_mut(r),
                FnArg::Typed(t) => {
                    self.bind(&mut t.pat);
                    self.visit_type_mut(&mut t.ty);
                }
            }
        }
        self.visit_return_type_mut(&mut sig.output);
        self.visit_block_mut(block);
        self.pop();
    }

    /// Binds the names of one pattern in the current scope.
    fn bind(&mut self, pat: &mut Pat) {
        let mut pending = HashMap::new();
        self.bind_in(pat, &mut pending);
        self.top().vals.extend(pending);
    }

    fn bind_in(&mut self, pat: &mut Pat, pending: &mut HashMap<String, usize>) {
        match pat {
            Pat::Ident(p) => {
                let name = p.ident.to_string();
                let first = name.trim_start_matches("r#").chars().next().unwrap_or('_');
                if p.by_ref.is_some()
                    || p.mutability.is_some()
                    || p.subpat.is_some()
                    || !first.is_uppercase()
                {
                    let n = match pending.get(&name) {
                        Some(n) => *n,
                        None => {
                            let n = self.fresh();
                            pending.insert(name, n);
                            n
                        }
                    };
                    p.ident = place(n);
                }
                if let Some((_, sub)) = &mut p.subpat {
                    self.bind_in(sub, pending);
                }
            }
            Pat::Or(p) => p.cases.iter_mut().for_each(|c| self.bind_in(c, pending)),
            Pat::Paren(p) => self.bind_in(&mut p.pat, pending),
            Pat::Reference(p) => self.bind_in(&mut p.pat, pending),
            Pat::Slice(p) => p.elems.iter_mut().for_each(|c| self.bind_in(c, pending)),
            Pat::Tuple(p) => p.elems.iter_mut().for_each(|c| self.bind_in(c, pending)),
            Pat::TupleStruct(p) => {
                if let Some(q) = &mut p.qself {
                    self.visit_qself_mut(q);
                }
                self.visit_path_mut(&mut p.path);
                p.elems.iter_mut().for_each(|c| self.bind_in(c, pending));
            }
            Pat::Struct(p) => {
                if let Some(q) = &mut p.qself {
                    self.visit_qself_mut(q);
                }
                self.visit_path_mut(&mut p.path);
                for f in p.fields.iter_mut() {
                    f.colon_token.get_or_insert_with(Default::default);
                    self.bind_in(&mut f.pat, pending);
                }
            }
            Pat::Type(p) => {
                self.bind_in(&mut p.pat, pending);
                self.visit_type_mut(&mut p.ty);
            }
            // No names are bound in these; what they hold is renamed as uses.
            Pat::Const(_) | Pat::Lit(_) | Pat::Macro(_) | Pat::Path(_) | Pat::Range(_) => {
                visit_mut::visit_pat_mut(self, pat)
            }
            _ => {}
        }
    }

    fn macro_tokens(&self, ts: TokenStream) -> TokenStream {
        let tts: Vec<TokenTree> = ts.into_iter().collect();
        let mut out: Vec<TokenTree> = Vec::with_capacity(tts.len());
        for (i, tt) in tts.iter().enumerate() {
            match tt {
                TokenTree::Group(g) => {
                    let mut ng =
                        proc_macro2::Group::new(g.delimiter(), self.macro_tokens(g.stream()));
                    ng.set_span(g.span());
                    out.push(TokenTree::Group(ng));
                }
                TokenTree::Ident(id) => {
                    let name = id.to_string();
                    let prev = if i > 0 { tts.get(i - 1) } else { None };
                    let prev2 = if i > 1 { tts.get(i - 2) } else { None };
                    let next = tts.get(i + 1);
                    let next2 = tts.get(i + 2);
                    if is_punct(prev, '\'') {
                        // A lifetime or a label.
                        out.push(match self.life(&name) {
                            Some(n) => TokenTree::Ident(place(n)),
                            None => tt.clone(),
                        });
                        continue;
                    }
                    let field = is_punct(prev, '.') && !is_punct(prev2, '.');
                    let path_tail = is_punct(prev, ':') && is_punct(prev2, ':');
                    let path_head = is_punct(next, ':') && is_punct(next2, ':');
                    let field_set = is_punct(next, ':') && !path_head;
                    let macro_name =
                        is_punct(next, '!') && matches!(next2, Some(TokenTree::Group(_)));
                    let n = if field || path_tail || field_set || macro_name {
                        None
                    } else if path_head {
                        self.ty(&name)
                    } else {
                        self.val(&name).or_else(|| self.ty(&name))
                    };
                    out.push(match n {
                        Some(n) => TokenTree::Ident(place(n)),
                        None => tt.clone(),
                    });
                }
                _ => out.push(tt.clone()),
            }
        }
        out.into_iter().collect()
    }
}

impl VisitMut for Canon {
    fn visit_attribute_mut(&mut self, _: &mut Attribute) {}

    fn visit_item_mut(&mut self, _: &mut Item) {}

    fn visit_lifetime_mut(&mut self, l: &mut Lifetime) {
        if let Some(n) = self.life(&l.ident.to_string()) {
            l.ident = place(n);
        }
    }

    fn visit_path_mut(&mut self, path: &mut syn::Path) {
        if path.leading_colon.is_none() {
            if let Some(first) = path.segments.first_mut() {
                if let Some(n) = self.ty(&first.ident.to_string()) {
                    first.ident = place(n);
                }
            }
        }
        visit_mut::visit_path_mut(self, path);
    }

    fn visit_macro_mut(&mut self, m: &mut syn::Macro) {
        m.tokens = self.macro_tokens(std::mem::take(&mut m.tokens));
    }

    fn visit_trait_bound_mut(&mut self, b: &mut syn::TraitBound) {
        self.push();
        self.declare_bound(&mut b.lifetimes);
        visit_mut::visit_trait_bound_mut(self, b);
        self.pop();
    }

    fn visit_type_bare_fn_mut(&mut self, t: &mut syn::TypeBareFn) {
        self.push();
        self.declare_bound(&mut t.lifetimes);
        visit_mut::visit_type_bare_fn_mut(self, t);
        self.pop();
    }

    fn visit_predicate_type_mut(&mut self, p: &mut syn::PredicateType) {
        self.push();
        self.declare_bound(&mut p.lifetimes);
        visit_mut::visit_predicate_type_mut(self, p);
        self.pop();
    }

    fn visit_pat_mut(&mut self, pat: &mut Pat) {
        self.bind(pat);
    }

    fn visit_block_mut(&mut self, block: &mut Block) {
        self.push();
        for s in block.stmts.iter_mut() {
            self.visit_stmt_mut(s);
        }
        self.pop();
    }

    fn visit_stmt_mut(&mut self, s: &mut Stmt) {
        match s {
            Stmt::Local(l) => {
                if let Some(init) = &mut l.init {
                    self.visit_expr_mut(&mut init.expr);
                    if let Some((_, e)) = &mut init.diverge {
                        self.visit_expr_mut(e);
                    }
                }
                self.bind(&mut l.pat);
            }
            Stmt::Item(_) => {}
            Stmt::Expr(e, _) => self.visit_expr_mut(e),
            Stmt::Macro(m) => self.visit_macro_mut(&mut m.mac),
        }
    }

    fn visit_expr_mut(&mut self, e: &mut Expr) {
        match e {
            Expr::Path(p) if p.qself.is_none() => {
                let path = &mut p.path;
                if path.leading_colon.is_none()
                    && path.segments.len() == 1
                    && path.segments[0].arguments.is_none()
                {
                    if let Some(n) = self.val(&path.segments[0].ident.to_string()) {
                        path.segments[0].ident = place(n);
                        return;
                    }
                }
                self.visit_path_mut(path);
            }
            Expr::If(x) => {
                self.push();
                self.visit_expr_mut(&mut x.cond);
                self.visit_block_mut(&mut x.then_branch);
                self.pop();
                if let Some((_, els)) = &mut x.else_branch {
                    self.visit_expr_mut(els);
                }
            }
            Expr::While(x) => {
                self.push();
                self.declare_label(&mut x.label);
                self.visit_expr_mut(&mut x.cond);
                self.visit_block_mut(&mut x.body);
                self.pop();
            }
            Expr::ForLoop(x) => {
                self.visit_expr_mut(&mut x.expr);
                self.push();
                self.declare_label(&mut x.label);
                self.bind(&mut x.pat);
                self.visit_block_mut(&mut x.body);
                self.pop();
            }
            Expr::Loop(x) => {
                self.push();
                self.declare_label(&mut x.label);
                self.visit_block_mut(&mut x.body);
                self.pop();
            }
            Expr::Block(x) => {
                self.push();
                self.declare_label(&mut x.label);
                self.visit_block_mut(&mut x.block);
                self.pop();
            }
            Expr::Let(x) => {
                self.visit_expr_mut(&mut x.expr);
                self.bind(&mut x.pat);
            }
            Expr::Match(x) => {
                self.visit_expr_mut(&mut x.expr);
                for arm in x.arms.iter_mut() {
                    self.push();
                    self.bind(&mut arm.pat);
                    if let Some((_, g)) = &mut arm.guard {
                        self.visit_expr_mut(g);
                    }
                    self.visit_expr_mut(&mut arm.body);
                    self.pop();
                }
            }
            Expr::Closure(x) => {
                self.push();
                self.declare_bound(&mut x.lifetimes);
                for p in x.inputs.iter_mut() {
                    self.bind(p);
                }
                self.visit_return_type_mut(&mut x.output);
                self.visit_expr_mut(&mut x.body);
                self.pop();
            }
            Expr::Struct(x) => {
                for f in x.fields.iter_mut() {
                    f.colon_token.get_or_insert_with(Default::default);
                }
                visit_mut::visit_expr_struct_mut(self, x);
            }
            _ => visit_mut::visit_expr_mut(self, e),
        }
    }
}

// --------------------------------------------------------------- sizes ----

/// What is counted in a body. Nested items are not entered.
#[derive(Default)]
struct Sizes {
    exprs: usize,
    stmts_all: usize,
    has_macro: bool,
    /// Some block holds a statement that is not a tail expression.
    sequenced: bool,
    callees: BTreeSet<String>,
    anonymous: usize,
}

impl<'ast> Visit<'ast> for Sizes {
    fn visit_item(&mut self, i: &'ast Item) {
        if matches!(i, Item::Macro(_)) {
            self.has_macro = true;
        }
    }

    fn visit_attribute(&mut self, _: &'ast Attribute) {}

    fn visit_stmt(&mut self, s: &'ast Stmt) {
        self.stmts_all += 1;
        if !matches!(s, Stmt::Expr(_, None)) {
            self.sequenced = true;
        }
        if matches!(s, Stmt::Macro(_)) {
            self.exprs += 1;
        }
        visit::visit_stmt(self, s);
    }

    fn visit_macro(&mut self, m: &'ast syn::Macro) {
        self.has_macro = true;
        self.callees
            .insert(format!("macro {}", text(m.path.to_token_stream(), false)));
    }

    fn visit_expr(&mut self, e: &'ast Expr) {
        self.exprs += 1;
        match e {
            Expr::Call(c) => match &*c.func {
                Expr::Path(p) => {
                    let last = p
                        .path
                        .segments
                        .last()
                        .map(|s| s.ident.to_string())
                        .unwrap_or_default();
                    if !last
                        .trim_start_matches("r#")
                        .starts_with(char::is_uppercase)
                    {
                        self.callees
                            .insert(format!("fn {}", text(p.to_token_stream(), false)));
                    }
                }
                _ => {
                    self.anonymous += 1;
                    self.callees.insert(format!("expr {}", self.anonymous));
                }
            },
            Expr::MethodCall(m) => {
                self.callees.insert(format!("method {}", m.method));
            }
            _ => {}
        }
        visit::visit_expr(self, e);
    }
}

// ---------------------------------------------------------------- rows ----

/// The three texts of one function.
pub struct Forms {
    pub k0: String,
    pub k1: String,
    pub k1p: String,
}

/// The canonical texts of a function. `free`: it is a free function (its own
/// name, called in its body, is erased with it).
pub fn forms(sig: &Signature, block: &Block, free: bool) -> Forms {
    let mut k0 = sig.to_token_stream();
    block.to_tokens(&mut k0);
    let (mut s, mut b) = (sig.clone(), block.clone());
    Escape.visit_signature_mut(&mut s);
    Escape.visit_block_mut(&mut b);
    Canon::new().function(&mut s, &mut b, free);
    let mut k1 = s.to_token_stream();
    b.to_tokens(&mut k1);
    Forms {
        k0: text(k0, false),
        k1: text(k1.clone(), false),
        k1p: text(k1, true),
    }
}

#[derive(Debug, Clone, PartialEq)]
pub struct FnRow {
    pub line: usize,
    pub name: String,
    pub path: String,
    /// `free fn`, `impl method`, `trait default method`.
    pub kind: &'static str,
    /// The method is in an `impl Trait for Type`.
    pub trait_impl: bool,
    /// It is inside the body of another function.
    pub nested: bool,
    pub has_unsafe: bool,
    pub has_macro_call: bool,
    /// Statements of the body block itself (a tail expression is one).
    pub stmts: usize,
    /// Statements at any depth.
    pub stmts_all: usize,
    pub exprs: usize,
    pub callees: usize,
    pub trivial: bool,
    pub k0: String,
    pub k1: String,
    pub k1p: String,
}

/// What a file gave besides its function rows.
#[derive(Debug, Default, Clone, PartialEq)]
pub struct FileCounts {
    /// Functions with a body that were left out as test code.
    pub test_fns: usize,
    /// Declarations without a body (trait methods, `extern` functions).
    pub bodiless: usize,
    /// Item-level macro invocations (what they produce is not seen).
    pub item_macros: usize,
    /// `#[cfg(test)] mod name;` declarations: (inline modules around it, name, `#[path]`).
    pub test_mods: Vec<(Vec<String>, String, Option<String>)>,
}

fn has_token(ts: TokenStream, word: &str) -> bool {
    ts.into_iter().any(|t| match t {
        TokenTree::Ident(id) => id == word,
        TokenTree::Group(g) => has_token(g.stream(), word),
        _ => false,
    })
}

fn row(
    sig: &Signature,
    block: &Block,
    kind: &'static str,
    path: String,
    trait_impl: bool,
    nested: bool,
    texts: bool,
) -> FnRow {
    let f = forms(sig, block, kind == "free fn");
    let mut sizes = Sizes::default();
    sizes.visit_block(block);
    let mut all = sig.to_token_stream();
    block.to_tokens(&mut all);
    let hash = |s: &str| {
        if texts {
            s.to_string()
        } else {
            hex_digest(s.as_bytes())
        }
    };
    FnRow {
        line: sig.fn_token.span.start().line,
        name: sig.ident.to_string(),
        path,
        kind,
        trait_impl,
        nested,
        has_unsafe: has_token(all, "unsafe"),
        has_macro_call: sizes.has_macro,
        stmts: block.stmts.len(),
        stmts_all: sizes.stmts_all,
        exprs: sizes.exprs,
        callees: sizes.callees.len(),
        trivial: block.stmts.len() <= 1 && !sizes.sequenced && sizes.callees.len() <= 1,
        k0: hash(&f.k0),
        k1: hash(&f.k1),
        k1p: hash(&f.k1p),
    }
}

/// The condition of a `cfg` holds only in a test build: `test`, `all(..)`
/// with such an operand, `any(..)` whose operands all are.
fn needs_test(m: &Meta) -> bool {
    match m {
        Meta::Path(p) => p.is_ident("test"),
        Meta::List(l) => {
            let Ok(inner) = l.parse_args_with(Punctuated::<Meta, Token![,]>::parse_terminated)
            else {
                return false;
            };
            if l.path.is_ident("all") {
                inner.iter().any(needs_test)
            } else if l.path.is_ident("any") {
                !inner.is_empty() && inner.iter().all(needs_test)
            } else {
                false
            }
        }
        Meta::NameValue(_) => false,
    }
}

/// Test code: `#[cfg(..)]` that holds only in a test build, `#[test]` (any
/// path ending in `test`, as `#[tokio::test]`) or `#[bench]`.
fn is_test(attrs: &[Attribute]) -> bool {
    attrs.iter().any(|a| {
        if a.path().is_ident("cfg") {
            return a
                .parse_args::<Meta>()
                .map(|m| needs_test(&m))
                .unwrap_or(false);
        }
        matches!(&a.meta, Meta::Path(_) | Meta::List(_))
            && a.path()
                .segments
                .last()
                .is_some_and(|s| s.ident == "test" || s.ident == "bench")
    })
}

fn item_attrs(i: &Item) -> &[Attribute] {
    match i {
        Item::Const(x) => &x.attrs,
        Item::Enum(x) => &x.attrs,
        Item::ExternCrate(x) => &x.attrs,
        Item::Fn(x) => &x.attrs,
        Item::ForeignMod(x) => &x.attrs,
        Item::Impl(x) => &x.attrs,
        Item::Macro(x) => &x.attrs,
        Item::Mod(x) => &x.attrs,
        Item::Static(x) => &x.attrs,
        Item::Struct(x) => &x.attrs,
        Item::Trait(x) => &x.attrs,
        Item::TraitAlias(x) => &x.attrs,
        Item::Type(x) => &x.attrs,
        Item::Union(x) => &x.attrs,
        Item::Use(x) => &x.attrs,
        _ => &[],
    }
}

/// Counts the functions with a body under an item that is left out.
#[derive(Default)]
struct Bodies(usize);

impl<'ast> Visit<'ast> for Bodies {
    fn visit_item_fn(&mut self, f: &'ast syn::ItemFn) {
        self.0 += 1;
        visit::visit_item_fn(self, f);
    }
    fn visit_impl_item_fn(&mut self, f: &'ast syn::ImplItemFn) {
        self.0 += 1;
        visit::visit_impl_item_fn(self, f);
    }
    fn visit_trait_item_fn(&mut self, f: &'ast syn::TraitItemFn) {
        if f.default.is_some() {
            self.0 += 1;
        }
        visit::visit_trait_item_fn(self, f);
    }
}

struct Collect {
    texts: bool,
    mods: Vec<String>,
    /// Inline modules around the current item (for `mod name;` inside them).
    inline: Vec<String>,
    owner: Option<String>,
    trait_impl: bool,
    depth: usize,
    rows: Vec<FnRow>,
    counts: FileCounts,
}

impl Collect {
    fn path(&self, name: &Ident) -> String {
        let mut parts = self.mods.clone();
        if let Some(o) = &self.owner {
            parts.push(o.clone());
        }
        parts.push(name.to_string());
        parts.join("::")
    }

    fn function(&mut self, sig: &Signature, block: &Block, kind: &'static str) {
        let path = self.path(&sig.ident);
        self.rows.push(row(
            sig,
            block,
            kind,
            path,
            self.trait_impl && kind == "impl method",
            self.depth > 0,
            self.texts,
        ));
        // Functions nested in the body are units too; they belong to no impl.
        let owner = self.owner.take();
        let trait_impl = std::mem::replace(&mut self.trait_impl, false);
        self.mods.push(sig.ident.to_string());
        self.depth += 1;
        visit::visit_block(self, block);
        self.depth -= 1;
        self.mods.pop();
        self.owner = owner;
        self.trait_impl = trait_impl;
    }

    fn left_out<F: FnOnce(&mut Bodies)>(&mut self, f: F) {
        let mut b = Bodies::default();
        f(&mut b);
        self.counts.test_fns += b.0;
    }
}

fn compact(ts: TokenStream) -> String {
    text(ts, false).replace(' ', "")
}

impl<'ast> Visit<'ast> for Collect {
    fn visit_item(&mut self, i: &'ast Item) {
        if is_test(item_attrs(i)) {
            if let Item::Mod(m) = i {
                if m.content.is_none() {
                    let path = m
                        .attrs
                        .iter()
                        .find(|a| a.path().is_ident("path"))
                        .and_then(|a| match &a.meta {
                            Meta::NameValue(nv) => match &nv.value {
                                Expr::Lit(syn::ExprLit {
                                    lit: syn::Lit::Str(s),
                                    ..
                                }) => Some(s.value()),
                                _ => None,
                            },
                            _ => None,
                        });
                    self.counts
                        .test_mods
                        .push((self.inline.clone(), m.ident.to_string(), path));
                }
            }
            self.left_out(|b| b.visit_item(i));
            return;
        }
        visit::visit_item(self, i);
    }

    fn visit_item_macro(&mut self, _: &'ast syn::ItemMacro) {
        self.counts.item_macros += 1;
    }

    fn visit_item_mod(&mut self, m: &'ast syn::ItemMod) {
        self.mods.push(m.ident.to_string());
        self.inline.push(m.ident.to_string());
        visit::visit_item_mod(self, m);
        self.inline.pop();
        self.mods.pop();
    }

    fn visit_item_fn(&mut self, f: &'ast syn::ItemFn) {
        self.function(&f.sig, &f.block, "free fn");
    }

    fn visit_foreign_item_fn(&mut self, _: &'ast syn::ForeignItemFn) {
        self.counts.bodiless += 1;
    }

    fn visit_item_impl(&mut self, i: &'ast syn::ItemImpl) {
        let owner = self.owner.replace(match &i.trait_ {
            Some((_, t, _)) => format!(
                "<{} as {}>",
                compact(i.self_ty.to_token_stream()),
                compact(t.to_token_stream())
            ),
            None => compact(i.self_ty.to_token_stream()),
        });
        let trait_impl = std::mem::replace(&mut self.trait_impl, i.trait_.is_some());
        visit::visit_item_impl(self, i);
        self.owner = owner;
        self.trait_impl = trait_impl;
    }

    fn visit_impl_item_fn(&mut self, f: &'ast syn::ImplItemFn) {
        if is_test(&f.attrs) {
            self.left_out(|b| b.visit_impl_item_fn(f));
            return;
        }
        self.function(&f.sig, &f.block, "impl method");
    }

    fn visit_item_trait(&mut self, t: &'ast syn::ItemTrait) {
        let owner = self.owner.replace(t.ident.to_string());
        let trait_impl = std::mem::replace(&mut self.trait_impl, false);
        visit::visit_item_trait(self, t);
        self.owner = owner;
        self.trait_impl = trait_impl;
    }

    fn visit_trait_item_fn(&mut self, f: &'ast syn::TraitItemFn) {
        if is_test(&f.attrs) {
            self.left_out(|b| b.visit_trait_item_fn(f));
            return;
        }
        match &f.default {
            Some(block) => self.function(&f.sig, block, "trait default method"),
            None => self.counts.bodiless += 1,
        }
    }
}

/// The function rows of one source file. `mods` is the module path the file
/// stands for. With `texts`, the rows carry the canonical texts in place of
/// their hashes (for reading and for tests).
pub fn file_rows(
    src: &str,
    mods: &[String],
    texts: bool,
) -> Result<(Vec<FnRow>, FileCounts), String> {
    let file = syn::parse_file(src).map_err(|e| {
        let at = e.span().start();
        format!("{}:{}: {}", at.line, at.column + 1, e)
    })?;
    let mut c = Collect {
        texts,
        mods: mods.to_vec(),
        inline: Vec::new(),
        owner: None,
        trait_impl: false,
        depth: 0,
        rows: Vec::new(),
        counts: FileCounts::default(),
    };
    if is_test(&file.attrs) {
        c.left_out(|b| b.visit_file(&file));
    } else {
        c.visit_file(&file);
    }
    Ok((c.rows, c.counts))
}

#[cfg(test)]
mod tests;
