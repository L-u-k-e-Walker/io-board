"""Minimal KiCad s-expression reader/writer (keeps quoted strings distinct from atoms)."""
import re

TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


class Str(str):
    """A quoted string (as opposed to a bare atom)."""


def parse(text):
    stack = [[]]
    for t in TOKEN.findall(text):
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        elif t.startswith('"'):
            stack[-1].append(Str(t[1:-1].replace('\\"', '"').replace("\\\\", "\\")))
        else:
            stack[-1].append(t)
    return stack[0]


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def atom(x):
    if isinstance(x, Str):
        return quote(x)
    if isinstance(x, float):
        s = f"{x:.4f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(x)


def dump(node, indent=0):
    """Serialise like KiCad: a list with sub-lists breaks onto indented lines."""
    if not isinstance(node, list):
        return atom(node)
    pad = "\t" * indent
    if not any(isinstance(c, list) for c in node):
        return "(" + " ".join(atom(c) for c in node) + ")"
    head = [atom(c) for c in node if not isinstance(c, list)]
    out = "(" + " ".join(head)
    for c in node:
        if isinstance(c, list):
            out += "\n" + pad + "\t" + dump(c, indent + 1)
    return out + "\n" + pad + ")"


def find(node, key):
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def find_all(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]
