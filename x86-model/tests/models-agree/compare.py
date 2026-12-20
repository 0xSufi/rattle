#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Compares what the two models printed for the samples.

    ./compare.py SAMPLES LEAN ANTT [KNOWN]

LEAN and ANTT hold lines `D NAME VALUE` (a decoding) and `E NAME VALUE` (one instruction cycle),
where VALUE is a value as its own language prints it: Lean's `Repr` there, and here the normal form
that `antt nf` gives.  Both are read into one form (below) and compared field by field.  KNOWN
lists differences that are findings: `NAME KIND FIELD` and then the two values.  A sample listed
there must differ in exactly that way, and any other difference fails.

The common form: a number; a list; a tuple; a record, with its fields by name; or a constructor,
by the last part of its name, with its explicit arguments.  A bit vector is its number.
"""
import re
import sys

TOKEN = re.compile(r"""
    (?P<bits>0x[0-9A-Fa-f]+\#\d+)
  | (?P<hex>0x[0-9A-Fa-f]+)
  | (?P<num>-?\d+)
  | (?P<assign>:=)
  | (?P<punct>[()\[\]{},;=])
  | (?P<quoted>‹[^›]*›)
  | (?P<name>[^\s()\[\]{},;=‹›]+)
""", re.X)


def tokens(text):
    out = []
    for m in TOKEN.finditer(text):
        kind = m.lastgroup
        word = m.group()
        if kind == "bits":
            out.append(("num", int(word.split("#")[0], 16)))
        elif kind == "hex":
            out.append(("num", int(word, 16)))
        elif kind == "num":
            out.append(("num", int(word)))
        elif kind in ("punct", "assign"):
            out.append((word, word))
        else:
            # AnTT writes a private field as `‹private M.T.field›`, and other names by their paths.
            out.append(("name", word.strip("‹›").split(".")[-1]))
    return out


class Reader:
    """A value in either language's print."""

    def __init__(self, text):
        self.toks = tokens(text)
        self.at = 0

    def peek(self):
        return self.toks[self.at] if self.at < len(self.toks) else ("end", None)

    def take(self, kind=None):
        tok = self.peek()
        if kind is not None and tok[0] != kind:
            raise ValueError("expected %s, found %r at token %d" % (kind, tok[1], self.at))
        self.at += 1
        return tok

    def value(self):
        """An application: a head and the atoms after it. `x ∷ rest` is a list."""
        head = self.atom()
        args = []
        while self.peek()[0] in ("num", "name", "(", "[", "{") and self.peek()[1] != "∷":
            arg = self.atom()
            # AnTT also prints an implicit argument, `{sz = b8}`, which Lean leaves out.
            if arg is not None:
                args.append(arg)
        if args:
            if head[0] != "con" or head[2]:
                raise ValueError("%r is applied" % (head,))
            head = ("con", head[1], args)
        if self.peek() == ("name", "∷"):
            self.take()
            rest = self.value()
            if rest[0] != "list":
                raise ValueError("∷ before %r" % (rest,))
            return ("list", [head] + rest[1])
        return head

    def fields(self, sep, bind):
        fields = {}
        while self.peek()[0] != "}":
            name = self.take("name")[1]
            self.take(bind)
            fields[name] = self.value()
            if self.peek()[0] == sep:
                self.take()
        self.take("}")
        return ("rec", fields)

    def atom(self):
        kind, word = self.take()
        if kind == "num":
            return ("num", word)
        if kind == "name":
            if word == "record":
                self.take("{")
                return bits(self.fields(";", "="))
            return ("con", word, [])
        if kind == "{":
            if self.toks[self.at + 1][0] == "=":
                self.fields(";", "=")
                return None
            return self.fields(",", ":=")
        if kind == "[":
            items = []
            while self.peek()[0] != "]":
                items.append(self.value())
                if self.peek()[0] == ",":
                    self.take()
            self.take("]")
            return ("list", items)
        if kind == "(":
            items = [self.value()]
            while self.peek()[0] == ",":
                self.take()
                items.append(self.value())
            self.take(")")
            return items[0] if len(items) == 1 else ("tuple", items)
        raise ValueError("unexpected %r at token %d" % (word, self.at))


def bits(rec):
    """AnTT's bit vector is a record of its number and a bound, and Lean prints the number."""
    if set(rec[1]) == {"val", "isLt"} and rec[1]["val"][0] == "num":
        return rec[1]["val"]
    return rec


def read(text):
    r = Reader(text)
    v = r.value()
    if r.peek()[0] != "end":
        raise ValueError("text after the value, at token %d: %r" % (r.at, r.peek()[1]))
    return v


def show(v):
    if v[0] == "num":
        return "%#x" % v[1] if v[1] > 9 else "%d" % v[1]
    if v[0] == "list":
        return "[" + ", ".join(show(x) for x in v[1]) + "]"
    if v[0] == "tuple":
        return "(" + ", ".join(show(x) for x in v[1]) + ")"
    if v[0] == "rec":
        return "{" + ", ".join("%s = %s" % (k, show(x)) for k, x in sorted(v[1].items())) + "}"
    return v[1] if not v[2] else "(" + " ".join([v[1]] + [show(x) for x in v[2]]) + ")"


def differ(a, b, path=""):
    """The first place where two values differ: its path and the two parts, or None."""
    if a[0] != b[0]:
        return path, a, b
    if a[0] == "num":
        return None if a[1] == b[1] else (path, a, b)
    if a[0] == "rec":
        if set(a[1]) != set(b[1]):
            return path, a, b
        for k in a[1]:
            d = differ(a[1][k], b[1][k], path + "." + k)
            if d:
                return d
        return None
    xs, ys = (a[1], b[1]) if a[0] in ("list", "tuple") else (a[2], b[2])
    if a[0] == "con" and a[1] != b[1]:
        return path, a, b
    if len(xs) != len(ys):
        if a[0] == "list":
            for i, (x, y) in enumerate(zip(xs, ys)):
                d = differ(x, y, "%s[%d]" % (path, i))
                if d:
                    return d
            n = min(len(xs), len(ys))
            return ("%s[%d]" % (path, n), xs[n] if n < len(xs) else ("con", "(nothing)", []),
                    ys[n] if n < len(ys) else ("con", "(nothing)", []))
        return path, a, b
    for i, (x, y) in enumerate(zip(xs, ys)):
        step = "[%d]" % i if a[0] != "con" else ".%s:%d" % (a[1], i)
        d = differ(x, y, path + step)
        if d:
            return d
    return None


def load(path):
    """The lines of an output by kind and name."""
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line:
            continue
        kind, name, text = line.split(" ", 2)
        if (kind, name) in out:
            sys.exit("%s has %s %s twice." % (path, kind, name))
        out[kind, name] = text
    return out


def known(path):
    """NAME KIND FIELD, then the Lean and the AnTT value on the next two lines."""
    out = {}
    if path:
        lines = [l.rstrip("\n") for l in open(path, encoding="utf-8") if l.strip() and l[0] != "#"]
        for i in range(0, len(lines), 3):
            name, kind, field = lines[i].split()
            out[kind, name] = (field, lines[i + 1].split(None, 1)[1], lines[i + 2].split(None, 1)[1])
    return out


def main():
    samples, lean_path, antt_path = sys.argv[1:4]
    listed = known(sys.argv[4] if len(sys.argv) > 4 else None)
    lean, antt = load(lean_path), load(antt_path)
    count = {"D": 0, "E": 0}
    names = 0
    seen = set()
    for line in open(samples):
        words = line.split("#")[0].split()
        if not words:
            continue
        names += 1
        name, what = words[0], words[1]
        for kind in ("D", "E") if what == "run" else ("D",):
            label = {"D": "decoding", "E": "execution"}[kind]
            for side, out in (("Lean", lean), ("AnTT", antt)):
                if (kind, name) not in out:
                    sys.exit("MODELS DIFFER: sample %s has no %s from %s.\n%s" % (
                        name, label, side, line.rstrip()))
            try:
                a, b = read(lean[kind, name]), read(antt[kind, name])
            except ValueError as e:
                sys.exit("Cannot read the %s of sample %s: %s\nLean: %s\nAnTT: %s" % (
                    label, name, e, lean[kind, name], antt[kind, name]))
            d = differ(a, b)
            if (kind, name) in listed:
                seen.add((kind, name))
                field, x, y = listed[kind, name]
                if d is None or (d[0] or ".", show(d[1]), show(d[2])) != (field, x, y):
                    sys.exit(
                        "MODELS DIFFER: sample %s is listed as a known difference in %s, but the "
                        "%s %s.\n%s\nlisted:  Lean %s, AnTT %s\n" % (
                            name, field, label,
                            "is the same in both" if d is None else
                            "differs in %s: Lean %s, AnTT %s" % (d[0] or ".", show(d[1]), show(d[2])),
                            line.rstrip(), x, y))
            elif d is not None:
                sys.exit(
                    "MODELS DIFFER: sample %s, %s, field %s\n%s\nLean: %s\nAnTT: %s\n"
                    "whole Lean result: %s\nwhole AnTT result: %s" % (
                        name, label, d[0] or ".", line.rstrip(), show(d[1]), show(d[2]),
                        show(a), show(b)))
            count[kind] += 1
    extra = sorted(set(lean) ^ set(antt)) + sorted(set(listed) - seen)
    if extra:
        sys.exit("MODELS DIFFER: results or known differences for no sample: %s" % (extra[:5],))
    if listed:
        print("%d known differences were seen as listed." % len(listed))
    print("MODELS AGREE: %d samples (%d decodings, %d executions)" % (names, count["D"], count["E"]))


if __name__ == "__main__":
    main()
