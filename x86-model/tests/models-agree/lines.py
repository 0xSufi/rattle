#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Turns the normal forms that `antt nf` printed into one line for each sample.

    ./lines.py PLAN FOLDER

PLAN is what mkantt.py printed.  FOLDER has, for each module M of the plan, the files M.decodings
and M.runnings: a list `a ∷ b ∷ []` with one value for each sample, in the plan's order.  Prints
`D NAME VALUE` and `E NAME VALUE`, as the Lean driver does.
"""
import os
import sys


def elements(text):
    """The elements of `a ∷ b ∷ []`, split where no bracket is open."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        c = text[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "∷" and depth == 0:
            parts.append(text[start:i].strip())
            start = i + 1
        i += 1
    if text[start:].strip() != "[]":
        sys.exit("lines.py: not a list: …%s" % text[-80:])
    return parts


def main():
    plan, folder = sys.argv[1], sys.argv[2]
    for line in open(plan):
        module, *names = line.split()
        for kind, part, chosen in (("D", "decodings", [n.rstrip("!") for n in names]),
                                   ("E", "runnings", [n[:-1] for n in names if n.endswith("!")])):
            path = os.path.join(folder, "%s.%s" % (module, part))
            values = elements(" ".join(open(path, encoding="utf-8").read().split()))
            if len(values) != len(chosen):
                sys.exit("lines.py: %s has %d values for %d samples." % (path, len(values), len(chosen)))
            for name, value in zip(chosen, values):
                print(kind, name, value)


if __name__ == "__main__":
    main()
