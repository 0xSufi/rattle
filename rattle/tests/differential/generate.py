#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Writes the program of a seed.

Usage:
    generate.py --seed N [--size S] [--features LIST] [--sections LIST] [-o FILE] [--about]
    generate.py --list-features

`--size` is the number of sections; without it the seed chooses from 2 to 6. `--features` switches features
relative to the defaults: `-closures,+debug_fmt`, or `none,+wrapping,+loops` to start from nothing.
`--sections 0,3` keeps only those sections, which come out as they were in the whole program. `--about`
prints what the program is made of, as JSON, on the standard error.
"""

import argparse
import json
import sys

from generator import FEATURES, generate, parse_features


def main():
    parser = argparse.ArgumentParser(description="Writes the program of a seed.")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--size", type=int)
    parser.add_argument("--features", default="")
    parser.add_argument("--sections")
    parser.add_argument("-o", "--output")
    parser.add_argument("--about", action="store_true")
    parser.add_argument("--list-features", action="store_true")
    args = parser.parse_args()
    if args.list_features:
        for name, (default, what) in FEATURES.items():
            print("%-12s %-3s %s" % (name, "on" if default else "off", what))
        return 0
    if args.seed is None:
        parser.error("--seed is required")
    sections = None if args.sections is None else {int(k) for k in args.sections.split(",") if k}
    text, about = generate(args.seed, args.size, parse_features(args.features), sections)
    if args.output:
        with open(args.output, "w") as out:
            out.write(text)
    else:
        sys.stdout.write(text)
    if args.about:
        print(json.dumps(about, sort_keys=True), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
