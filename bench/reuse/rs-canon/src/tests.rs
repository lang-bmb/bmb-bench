//! The canonicaliser on small made inputs: what is numbered, what is kept,
//! how scopes are read, what is left out and what is counted.

use super::*;

fn rows(src: &str) -> Vec<FnRow> {
    file_rows(src, &[], true).expect("parses").0
}

fn one(src: &str) -> FnRow {
    let r = rows(src);
    assert_eq!(r.len(), 1, "{src}");
    r.into_iter().next().unwrap()
}

fn k1(src: &str) -> String {
    one(src).k1
}

#[test]
fn the_three_texts() {
    let r = one("/// doc\n#[inline]\npub fn add_one(x: u32) -> u32 { /* c */ x + 1 // d\n }");
    assert_eq!(r.k0, "fn add_one ( x : u32 ) -> u32 { x + 1 }");
    assert_eq!(r.k1, "fn $fn ( $0 : u32 ) -> u32 { $0 + 1 }");
    assert_eq!(r.k1p, "fn $fn ( $0 : u32 ) -> u32 { $0 + $int }");
    // Qualifiers are part of the signature; visibility and attributes are not.
    assert_eq!(
        one("pub(crate) const unsafe fn f() {}").k0,
        "const unsafe fn f ( ) { }"
    );
    assert_eq!(one("fn f() {}").k0, one("#[cold] pub fn f() {}").k0);
    // Doc comments inside the body are comments; other attributes there stay.
    assert_eq!(
        one("fn f() { /// d\n let a = 1; #[cfg(x)] g(); }").k0,
        "fn f ( ) { let a = 1 ; # [ cfg ( x ) ] g ( ) ; }"
    );
}

#[test]
fn literal_kinds() {
    let r = one(r#"fn f() { g(1, 1u8, 0x10, 1.5, "s", b"s", 'c', b'c', true, c"s", -2); }"#);
    assert_eq!(
        r.k1,
        r#"fn $fn ( ) { g ( 1 , 1u8 , 0x10 , 1.5 , "s" , b"s" , 'c' , b'c' , true , c"s" , - 2 ) ; }"#
    );
    assert_eq!(r.k1p, "fn $fn ( ) { g ( $int , $int , $int , $float , $str , $bytestr , $char , $byte , $bool , $cstr , - $int ) ; }");
    // The spelling of a literal is part of K1.
    assert_ne!(k1("fn f() -> u8 { 16 }"), k1("fn f() -> u8 { 0x10 }"));
}

#[test]
fn what_is_kept() {
    // Callee paths, method names, field names, types, `self`, `Self`.
    assert_eq!(
        k1("impl T { fn f(&self, a: Vec<u8>) -> Self { let b = self.field.method(a); m::g(b, Self::K, GLOBAL) } }"),
        "fn $fn ( & self , $0 : Vec < u8 > ) -> Self { let $1 = self . field . method ( $0 ) ; m :: g ( $1 , Self :: K , GLOBAL ) }"
    );
    // A field named like a local is still a field.
    assert_eq!(
        k1("fn f(a: S) -> u8 { a.a }"),
        "fn $fn ( $0 : S ) -> u8 { $0 . a }"
    );
    // The generics of the enclosing impl are not the function's.
    assert_eq!(
        k1("impl<'a, T> S<'a, T> { fn f(&self, x: T) -> &'a T { &self.0 } }"),
        "fn $fn ( & self , $0 : T ) -> & 'a T { & self . 0 }"
    );
}

#[test]
fn generics_of_the_function() {
    assert_eq!(
        k1("fn f<'a, T: Clone + 'a, const N: usize>(x: &'a [T; N]) -> Vec<T> where T: Into<u8> { let _y: [u8; N] = [0; N]; T::make(x) }"),
        "fn $fn < '$0 , $1 : Clone + '$0 , const $2 : usize > ( $3 : & '$0 [ $1 ; $2 ] ) -> Vec < $1 > where $1 : Into < u8 > { let $4 : [ u8 ; $2 ] = [ 0 ; $2 ] ; $1 :: make ( $3 ) }"
    );
    assert_eq!(
        k1("fn f<A>(x: A) -> A { x }"),
        k1("fn g<B>(y: B) -> B { y }")
    );
    assert_eq!(
        k1("fn f<'x>(s: &'x str) -> &'x str { s }"),
        k1("fn f<'y>(s: &'y str) -> &'y str { s }")
    );
    assert_ne!(
        k1("fn f<'a, 'b>(s: &'a str, t: &'b str) -> &'a str { s }"),
        k1("fn f<'a, 'b>(s: &'a str, t: &'b str) -> &'b str { s }")
    );
    // `'static` and `'_` are not names.
    assert_eq!(
        k1("fn f(s: &'static str, t: &'_ str) {}"),
        "fn $fn ( $0 : & 'static str , $1 : & '_ str ) { }"
    );
    // `for<'a>` binds for the bound it stands on.
    assert_eq!(
        k1("fn f<F>(g: F) where F: for<'a> Fn(&'a u8) -> &'a u8 {}"),
        k1("fn f<G>(h: G) where G: for<'b> Fn(&'b u8) -> &'b u8 {}")
    );
}

#[test]
fn scopes() {
    // A second `let` of a name and a fresh name are the same form.
    assert_eq!(
        k1("fn f(a: u8) -> u8 { let a = a + 1; a }"),
        k1("fn f(a: u8) -> u8 { let b = a + 1; b }")
    );
    // The initialiser is read before its pattern binds.
    assert_eq!(
        k1("fn f(a: u8) -> u8 { let a = a; a }"),
        "fn $fn ( $0 : u8 ) -> u8 { let $1 = $0 ; $1 }"
    );
    // A block ends its names.
    assert_eq!(
        k1("fn f(a: u8) -> u8 { { let a = 2; g(a); } a }"),
        "fn $fn ( $0 : u8 ) -> u8 { { let $1 = 2 ; g ( $1 ) ; } $0 }"
    );
    // `if let` binds in the block, not in `else`.
    assert_eq!(
        k1("fn f(o: Option<u8>, x: u8) -> u8 { if let Some(x) = o { x } else { x } }"),
        "fn $fn ( $0 : Option < u8 > , $1 : u8 ) -> u8 { if let Some ( $2 ) = $0 { $2 } else { $1 } }"
    );
    // A let chain: the name is in scope in the rest of the condition.
    assert_eq!(
        k1("fn f(o: Option<u8>) -> bool { if let Some(x) = o && x > 1 { true } else { false } }"),
        "fn $fn ( $0 : Option < u8 > ) -> bool { if let Some ( $1 ) = $0 && $1 > 1 { true } else { false } }"
    );
    // Arms, closures, `for`, `while let`, `let else`.
    assert_eq!(
        k1("fn f(v: V) { match v { A(x) | B(x) if x > 0 => g(x), C { y, z: w } => h(y, w), other => i(other) } }"),
        "fn $fn ( $0 : V ) { match $0 { A ( $1 ) | B ( $1 ) if $1 > 0 => g ( $1 ) , C { y : $2 , z : $3 } => h ( $2 , $3 ) , $4 => i ( $4 ) } }"
    );
    assert_eq!(
        k1("fn f(v: Vec<u8>) -> usize { v.iter().map(|x: &u8| x + 1).filter(|x| *x > 2).count() }"),
        "fn $fn ( $0 : Vec < u8 > ) -> usize { $0 . iter ( ) . map ( | $1 : & u8 | $1 + 1 ) . filter ( | $2 | * $2 > 2 ) . count ( ) }"
    );
    assert_eq!(
        k1("fn f(v: Vec<(u8, u8)>) { for (i, x) in v { g(i, x); } while let Some(t) = h() { g(t, t); } let Some(z) = h() else { return; }; g(z, z); }"),
        "fn $fn ( $0 : Vec < ( u8 , u8 ) > ) { for ( $1 , $2 ) in $0 { g ( $1 , $2 ) ; } while let Some ( $3 ) = h ( ) { g ( $3 , $3 ) ; } let Some ( $4 ) = h ( ) else { return ; } ; g ( $4 , $4 ) ; }"
    );
    // Labels are local names.
    assert_eq!(
        k1("fn f() { 'outer: loop { 'inner: for i in 0..3 { if g(i) { break 'outer; } continue 'inner; } } }"),
        k1("fn f() { 'a: loop { 'b: for k in 0..3 { if g(k) { break 'a; } continue 'b; } } }")
    );
    assert_ne!(
        k1("fn f() { 'a: loop { 'b: loop { break 'a; } } }"),
        k1("fn f() { 'a: loop { 'b: loop { break 'b; } } }")
    );
}

#[test]
fn names_in_patterns() {
    // A lone name with an upper-case first letter is read as a constant or a
    // variant, any other as a binding; `ref`, `mut` and `@` always bind.
    assert_eq!(
        k1("fn f(o: Option<u8>) -> u8 { match o { None => 0, Some(MAX) => 1, Some(n @ 1..=9) => n, Some(ref mut X) => *X, other => g(other) } }"),
        "fn $fn ( $0 : Option < u8 > ) -> u8 { match $0 { None => 0 , Some ( MAX ) => 1 , Some ( $1 @ 1 ..= 9 ) => $1 , Some ( ref mut $2 ) => * $2 , $3 => g ( $3 ) } }"
    );
    // Shorthand is written out, in patterns and in expressions.
    assert_eq!(
        k1("fn f(p: P) -> P { let P { x, y } = p; P { x, y } }"),
        k1("fn f(q: P) -> P { let P { x: a, y: b } = q; P { x: a, y: b } }")
    );
    assert_ne!(
        k1("fn f(p: P) -> P { let P { x, y } = p; P { x, y } }"),
        k1("fn f(p: P) -> P { let P { x, y } = p; P { x: y, y: x } }")
    );
}

#[test]
fn own_name() {
    // A free function's recursion does not keep its name; a local of that name does shadow it.
    assert_eq!(
        k1("fn fact(n: u64) -> u64 { if n == 0 { 1 } else { n * fact(n - 1) } }"),
        k1("fn f(k: u64) -> u64 { if k == 0 { 1 } else { k * f(k - 1) } }")
    );
    assert_ne!(
        k1("fn f(k: u64) -> u64 { f(k) }"),
        k1("fn f(k: u64) -> u64 { g(k) }")
    );
    assert_eq!(
        k1("fn f(g: G) -> u64 { let f = g; f(1) }"),
        "fn $fn ( $0 : G ) -> u64 { let $1 = $0 ; $1 ( 1 ) }"
    );
    // In a method a bare call of the same name is another function.
    assert_eq!(
        k1("impl S { fn len(&self) -> usize { len(self.0) } }"),
        "fn $fn ( & self ) -> usize { len ( self . 0 ) }"
    );
}

#[test]
fn macro_invocations() {
    // Locals standing as values inside the tokens of an invocation are numbered.
    assert_eq!(
        k1(
            r#"fn f(a: u8, v: S) -> String { assert!(a > 0, "no {}", a); format!("{}{}", v.a, T::a(a)) }"#
        ),
        r#"fn $fn ( $0 : u8 , $1 : S ) -> String { assert ! ( $0 > 0 , "no {}" , $0 ) ; format ! ( "{}{}" , $1 . a , T :: a ( $0 ) ) }"#
    );
    assert_eq!(
        k1("fn f(x: u8) -> Vec<u8> { vec![x, x + 1] }"),
        k1("fn f(y: u8) -> Vec<u8> { vec![y, y + 1] }")
    );
    // A field being set, a macro's name and a range's end.
    assert_eq!(
        k1("fn f(a: u8, m: u8) { g!(S { a: 1, b: a }, m!(a), 0..a); }"),
        "fn $fn ( $0 : u8 , $1 : u8 ) { g ! ( S { a : 1 , b : $0 } , m ! ( $0 ) , 0 .. $0 ) ; }"
    );
    // A type parameter before `::`, a lifetime.
    assert_eq!(
        k1("fn f<'a, T>() { m!(T::new(), &'a T, 'static); }"),
        "fn $fn < '$0 , $1 > ( ) { m ! ( $1 :: new ( ) , & '$0 $1 , 'static ) ; }"
    );
    // What the invocation binds itself stays as written (a limit).
    assert_ne!(
        k1("fn f(o: O) -> bool { matches!(o, Some(x) if x > 1) }"),
        k1("fn f(o: O) -> bool { matches!(o, Some(y) if y > 1) }")
    );
    // Layout inside an invocation does not show; an operator of several characters is one token.
    assert_eq!(
        k1("fn f(a: u8) { m!(a=-1, &'static a, a<<=2, a..=3, a&&a); }"),
        k1("fn f(a: u8) { m!(a = - 1, & 'static a, a <<= 2, a ..= 3, a && a); }")
    );
    assert_eq!(
        k1("fn f(a: u8) { m!(a<<=2, a&&a, a->a); }"),
        "fn $fn ( $0 : u8 ) { m ! ( $0 <<= 2 , $0 && $0 , $0 -> $0 ) ; }"
    );
    assert_ne!(
        k1("fn f(a: u8) { m!(a && a); }"),
        k1("fn f(a: u8) { m!(a & &a); }")
    );
    let r = one("fn f(x: u8) { println!(\"{}\", x); }");
    assert!(r.has_macro_call && !r.has_unsafe);
    assert!(!one("fn f(x: u8) -> bool { x != 1 }").has_macro_call);
}

#[test]
fn units_and_what_is_left_out() {
    let src = r#"
        pub fn free() {}
        struct S;
        impl S { fn method(&self) {} #[cfg(test)] fn only_in_tests(&self) {} }
        impl Clone for S { fn clone(&self) -> Self { S } }
        trait T { fn required(&self); fn provided(&self) -> u8 { 1 } }
        extern "C" { fn foreign(x: u8); }
        mod inner { pub fn deep() { fn nested() {} nested() } }
        #[cfg(test)] mod tests { use super::*; #[test] fn t() {} fn helper() {} }
        #[cfg(all(test, feature = "x"))] fn gated() {}
        #[cfg(any(test, feature = "x"))] fn not_only_tests() {}
        #[cfg(not(test))] fn never_in_tests() {}
        #[test] fn bare_test() {}
        #[tokio::test] async fn async_test() {}
        #[bench] fn a_bench(b: &mut Bencher) {}
        #[cfg(test)] mod elsewhere;
        macro_rules! make { () => { fn made() {} } }
        make!();
    "#;
    let (rows, counts) = file_rows(src, &["m".to_string()], true).unwrap();
    let got: Vec<(&str, &str, bool, bool)> = rows
        .iter()
        .map(|r| (r.path.as_str(), r.kind, r.trait_impl, r.nested))
        .collect();
    assert_eq!(
        got,
        vec![
            ("m::free", "free fn", false, false),
            ("m::S::method", "impl method", false, false),
            ("m::<S as Clone>::clone", "impl method", true, false),
            ("m::T::provided", "trait default method", false, false),
            ("m::inner::deep", "free fn", false, false),
            ("m::inner::deep::nested", "free fn", false, true),
            ("m::not_only_tests", "free fn", false, false),
            ("m::never_in_tests", "free fn", false, false),
        ]
    );
    // only_in_tests, t, helper, gated, bare_test, async_test, a_bench.
    assert_eq!(counts.test_fns, 7);
    assert_eq!(counts.bodiless, 2);
    assert_eq!(counts.item_macros, 2);
    assert_eq!(
        counts.test_mods,
        vec![(vec![], "elsewhere".to_string(), None)]
    );
    assert_eq!(rows[0].line, 2);
    // A file that is test code as a whole.
    let (rows, counts) = file_rows("#![cfg(test)]\nfn a() {}\nfn b() {}", &[], true).unwrap();
    assert!(rows.is_empty() && counts.test_fns == 2);
    // A file that does not parse is an error, not an empty file.
    assert!(file_rows("fn f( {", &[], true).is_err());
    let (_, counts) = file_rows(
        "mod a { #[cfg(test)] #[path = \"t.rs\"] mod b; }",
        &[],
        true,
    )
    .unwrap();
    assert_eq!(
        counts.test_mods,
        vec![(
            vec!["a".to_string()],
            "b".to_string(),
            Some("t.rs".to_string())
        )]
    );
}

#[test]
fn nested_items_are_kept_as_written() {
    let r = rows("fn outer(a: u8) -> u8 { fn helper(a: u8) -> u8 { a } helper(a) }");
    assert_eq!(
        r[0].k1,
        "fn $fn ( $0 : u8 ) -> u8 { fn helper ( a : u8 ) -> u8 { a } helper ( $0 ) }"
    );
    assert_eq!(r[1].k1, "fn $fn ( $0 : u8 ) -> u8 { $0 }");
}

#[test]
fn sizes_flags_and_the_trivial_rule() {
    let r = one("fn f(a: u8) -> u8 { let b = a + 1; g(b); b }");
    // Expression nodes: a, 1, a + 1, g, b, g(b), b.
    assert_eq!(
        (r.stmts, r.stmts_all, r.exprs, r.callees, r.trivial),
        (3, 3, 7, 1, false)
    );
    let r = one("fn f(a: u8) -> u8 { if a > 1 { g(a); h(a) } else { 0 } }");
    assert_eq!(
        (r.stmts, r.stmts_all, r.callees, r.trivial),
        (1, 4, 2, false)
    );
    // Trivial: one expression, nothing sequenced anywhere in it, at most one callee.
    assert!(one("fn f() {}").trivial);
    assert!(one("impl S { fn get(&self) -> u8 { self.x } }").trivial);
    assert!(one("fn f(a: u8) -> u8 { g(a) }").trivial);
    assert!(
        one("fn f(a: u8) -> u8 { g(a) + g(a + 1) }").trivial,
        "one callee, called twice"
    );
    assert!(
        one("fn f(a: u8) -> Option<u8> { if a > 1 { Some(a) } else { None } }").trivial,
        "a constructor is not a callee"
    );
    assert!(!one("fn f(a: u8) -> u8 { g(h(a)) }").trivial);
    assert!(!one("fn f(a: u8) -> u8 { a.g().h() }").trivial);
    assert!(!one("fn f(a: u8) { g(a); }").trivial);
    assert!(!one("fn f(a: u8) -> u8 { if a > 1 { let b = a; b } else { 0 } }").trivial);
    assert!(
        !one("fn f(a: u8) -> u8 { g(a, m!(a)) }").trivial,
        "a macro is a callee"
    );
    // `unsafe`: the function or anything in it.
    assert!(one("unsafe fn f() {}").has_unsafe);
    assert!(one("fn f(p: *const u8) -> u8 { unsafe { *p } }").has_unsafe);
    assert!(!one("fn f(p: u8) -> u8 { p }").has_unsafe);
    // A statement macro is one expression node.
    assert_eq!(one("fn f() { m!(); }").exprs, 1);
}

#[test]
fn the_levels_nest() {
    // Equal at K0 implies equal at K1 implies equal at K1'; rows carry hashes of the texts.
    let src = "fn f(a: u8) -> u8 { a + 1 }";
    let (hashed, _) = file_rows(src, &[], false).unwrap();
    let texts = one(src);
    assert_eq!(hashed[0].k0, hex_digest(texts.k0.as_bytes()));
    assert_eq!(hashed[0].k1, hex_digest(texts.k1.as_bytes()));
    assert_eq!(hashed[0].k1p, hex_digest(texts.k1p.as_bytes()));
    assert_eq!(hashed[0].k1.len(), 64);
    let (a, b, c) = (
        one("fn f(a: u8) -> u8 { a + 1 }"),
        one("fn g(b: u8) -> u8 { b + 1 }"),
        one("fn g(b: u8) -> u8 { b + 2 }"),
    );
    assert!(a.k0 != b.k0 && a.k1 == b.k1 && a.k1p == b.k1p);
    assert!(b.k1 != c.k1 && b.k1p == c.k1p);
    // A local can never read like a kept name.
    assert_eq!(
        k1("fn f(a: u8) -> u8 { __rs_canon_0 + m!(__rs_canon_0) }"),
        "fn $fn ( $0 : u8 ) -> u8 { __rs_canon_0 + m ! ( __rs_canon_0 ) }"
    );
}
