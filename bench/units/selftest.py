#!/usr/bin/env python3
"""Whether the checking functions of run.py tell a wrong output apart: counts how many of the right outputs (of the reference implementation in this file) with one byte changed, cut or added
the postcondition accepts (it must be 0). The reference implementation was written apart from the checking functions."""
import importlib.util, os
spec = importlib.util.spec_from_file_location("r", os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.py"))
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)


def esc(s, sp):
    o = bytearray()
    for b in s:
        if b == 92: o += b"\\\\"
        elif b == 10: o += b"\\n"
        elif sp and b == 32: o += b"\\s"
        else: o.append(b)
    return bytes(o)


def dec(t):
    v = bytearray(); i = 0
    while i < len(t):
        if t[i] == 37 and i + 2 < len(t) and r.val_of(t[i + 1]) < 16 and r.val_of(t[i + 2]) < 16:
            v.append(r.val_of(t[i + 1]) * 16 + r.val_of(t[i + 2])); i += 3
        else:
            v.append(t[i]); i += 1
    return bytes(v)


def enc(x, bits):
    o = bytearray()
    for b in x:
        if b >= 128 or bits[b]: o += b"%%%02X" % b
        else: o.append(b)
    return bytes(o)


def wrongs(e):
    return [m for m in [e + b"a", e[:-1]] + [e[:i] + bytes([e[i] ^ 1]) + e[i + 1:] for i in range(len(e))] if m != e]


ws = r.words(r.PORT_ALPHA, 4)
bad = tot = 0
for s in ws:
    for sp in (False, True):
        e = esc(s, sp); assert r.escapes(e, s, sp)
        for m in wrongs(e):
            tot += 1; bad += r.escapes(m, s, sp)
        assert r.esc_undone(e, s)
        assert not r.esc_undone(e, None)
        for m in wrongs(s):
            tot += 1; bad += r.esc_undone(e, m)
print("escapes, esc_undone: accepted wrong", bad, "of", tot)
print("malformed inputs", sum(1 for s in ws if r.esc_malformed(s)), "of", len(ws))
bad = tot = 0
for t in r.words(r.PE_ALPHA, 4):
    v = dec(t); assert r.decoded(t, v)
    for m in wrongs(v):
        tot += 1; bad += r.decoded(t, m)
    for bits in r.SETS.values():
        e = enc(t, bits); assert r.encoded(bits, t, e)
        for m in wrongs(e):
            tot += 1; bad += r.encoded(bits, t, m)
print("decoded, encoded: accepted wrong", bad, "of", tot)
