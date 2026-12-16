"""Minimal KiCad S-expression reader/writer and a syntax-fingerprint comparison.

Atoms keep their exact source text (quoted strings keep their quotes), so numbers and
strings round-trip unchanged.
"""
import re
import sys

TOKEN = re.compile(r'\s*(?:(\()|(\))|("(?:[^"\\]|\\.)*")|([^\s()"]+))', re.S)


def parse(text):
    stack, cur = [], []
    pos, n = 0, len(text)
    while pos < n:
        m = TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError(f"bad token at {pos}: {text[pos:pos + 40]!r}")
        pos = m.end()
        if m.group(1):
            stack.append(cur)
            cur = []
        elif m.group(2):
            done = cur
            cur = stack.pop()
            cur.append(done)
        else:
            cur.append(m.group(3) or m.group(4))
    if stack:
        raise ValueError("unbalanced parentheses")
    return cur[0] if len(cur) == 1 else cur


def head(x):
    return x[0] if isinstance(x, list) and x and isinstance(x[0], str) else None


def dump(x, indent=0):
    """KiCad-like layout: a list of atoms on one line, nested lists on their own lines."""
    if not isinstance(x, list):
        return x
    if all(not isinstance(c, list) for c in x):
        return "(" + " ".join(x) + ")"
    pad = "\t" * (indent + 1)
    parts, line = [], []
    for c in x:
        if isinstance(c, list):
            if line:
                parts.append(" ".join(line))
                line = []
            parts.append("\n" + pad + dump(c, indent + 1))
        else:
            line.append(c)
    if line:
        parts.append(" ".join(line))
    out = "("
    first = True
    for p in parts:
        if p.startswith("\n"):
            out += p
        else:
            out += ("" if first else " ") + p
        first = False
    return out + "\n" + "\t" * indent + ")"


NUM = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")


def shape(a):
    if a.startswith('"'):
        return "S"
    if NUM.match(a):
        return "N"
    if re.match(r"^0x[0-9a-fA-F_]+$", a):
        return "HEX"
    return a


def walk(x, path, out, root_alias):
    h = head(x)
    if h is None:
        return
    p = path + (h,) if path else (root_alias.get(h, h),)
    atoms = []
    for c in x[1:]:
        if isinstance(c, list):
            walk(c, p, out, root_alias)
        else:
            s = shape(c)
            if not atoms or atoms[-1] != s + "*" and atoms[-1] != s:
                atoms.append(s)
            elif atoms[-1] == s:
                atoms[-1] = s + "*"
    out.setdefault(">".join(p), set()).add(tuple(atoms))


ALIAS = {"footprint": "kicad_pcb>footprint", "kicad_symbol_lib": "kicad_sch>lib_symbols"}


def fingerprints(trees):
    out = {}
    for t in trees:
        walk(t, (), out, ALIAS)
    return out


def compare(target, ref, quiet_atoms=False):
    """Print paths and atom shapes in target that never occur in ref."""
    unknown = 0
    for p in sorted(target):
        if p not in ref:
            print("PATH ", p, sorted(target[p])[:3])
            unknown += 1
        elif not quiet_atoms:
            extra = target[p] - ref[p]
            if extra:
                print("ARGS ", p, sorted(extra)[:4], " ref:", sorted(ref[p])[:4])
                unknown += 1
    return unknown


if __name__ == "__main__":
    t = parse(open(sys.argv[1]).read())
    sys.stdout.write(dump(t) + "\n")
