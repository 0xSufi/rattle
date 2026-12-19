#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Cuts a program on which the two compilers disagree down to a small one on which they still do.

Usage:
    reduce.py --seed N [--size S] [--features LIST] --second COMPILER --out DIR [--jobs N] [--panics]
    reduce.py --input FILE --second COMPILER --out DIR [--jobs N] [--panics]

It works in two steps. For a seed, it first asks the generator for less: the fewest sections, and then every
feature switched off that the failure doesn't need. That names the features that the failure does need.
Then it deletes lines: whole items and blocks first, single statements last, and it takes a block's
statements out of the block where that still fails. After each cut both compilers run again, and the cut
stays only if rustc still accepts the program and runs it to its end, and the second compiler still fails
in the same way: it differs in the output or in the status as before, or it rejects with the same first error.

The result is `DIR/reduced.rs`. The last line printed is `REDUCED: N lines from M, T tests`.
"""

import argparse
import concurrent.futures
import hashlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import differential  # noqa: E402
from generator import FEATURES, generate, parse_features  # noqa: E402


def signature(result):
    """What has to stay the same for a smaller program to count as the same failure."""
    if result["class"] == "DIFFER":
        return ("DIFFER", "status" if result["detail"].startswith("same output") else "output")
    if result["class"] in ("RATTLE-REJECTS", "CRASH"):
        return (result["class"], result["detail"])
    return (result["class"], "")


DEPTHS = 16  # More than the generator nests blocks.


class Node:
    """A line, or a block: the line that opens it, what is inside, and the line that closes it."""

    def __init__(self, line, kids=None, close=None):
        self.line, self.kids, self.close = line, kids, close
        self.gone = False
        self.open = False  # The block's own two lines are gone, and what is inside stays.

    def lines(self, out):
        if self.gone:
            return
        if self.kids is None:
            out.append(self.line)
            return
        if not self.open:
            out.append(self.line)
        for kid in self.kids:
            kid.lines(out)
        if not self.open:
            out.append(self.close)


def parse(text):
    """Reads the generator's layout: a line that ends with `{` opens a block, and one that starts with `}` closes it."""
    root = Node(None, [], None)
    stack = [root]
    for line in text.split("\n"):
        word = line.strip()
        if not word:
            continue
        if word.startswith("}") and len(stack) > 1:
            indent = line[: len(line) - len(line.lstrip())]
            rest = word[1:].strip()
            if rest.endswith("{"):
                # `} else {` on one line closes one block and opens the next.
                stack[-1].close = indent + "}"
                stack.pop()
                node = Node(indent + rest, [], None)
                stack[-1].kids.append(node)
                stack.append(node)
            else:
                stack[-1].close = line
                stack.pop()
        elif word.endswith("{") and not word.startswith("//"):
            node = Node(line, [], None)
            stack[-1].kids.append(node)
            stack.append(node)
        else:
            stack[-1].kids.append(Node(line))
    while len(stack) > 1:
        stack[-1].close = "}"
        stack.pop()
    return root


def render(root):
    out = []
    for kid in root.kids:
        kid.lines(out)
    return "\n".join(out) + "\n"


def at_depth(node, depth, out):
    """The nodes that many blocks deep which are still there, without the comments at the top."""
    for kid in node.kids:
        if kid.gone:
            continue
        if kid.kids is not None and kid.open:
            at_depth(kid, depth, out)
        elif depth == 0:
            if not (kid.kids is None and kid.line.startswith("//")) and not (kid.kids is not None and kid.line.startswith("fn main()")):
                out.append(kid)
        elif kid.kids is not None:
            at_depth(kid, depth - 1, out)
    return out


class Reducer:
    def __init__(self, settings, out, jobs, want, limit):
        self.settings, self.out, self.jobs, self.want, self.limit = settings, out, jobs, want, limit
        self.tests, self.known = 0, {}
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=jobs)

    def fails(self, text):
        """Whether this text still fails in the way that is wanted."""
        key = hashlib.sha256(text.encode()).hexdigest()
        if key not in self.known:
            self.tests += 1
            work = os.path.join(self.out, "work", key[:16])
            result = differential.check(self.settings, work, text)
            shutil.rmtree(work, ignore_errors=True)
            self.known[key] = signature(result) == self.want
        return self.known[key]

    def all_fail(self, texts):
        return list(self.pool.map(self.fails, texts))

    def spent(self):
        return self.tests >= self.limit

    # The first step: less from the generator.

    def by_generator(self, seed, size, feats):
        text, about = generate(seed, size, feats)
        sections = list(about["sections"])
        alone = self.all_fail([generate(seed, size, feats, {k})[0] for k in sections])
        if any(alone):
            texts = [generate(seed, size, feats, {k})[0] for k in sections]
            best = min((k for k, ok in zip(sections, alone) if ok), key=lambda k: len(texts[sections.index(k)]))
            sections = [best]
        else:
            for k in list(sections):
                fewer = [other for other in sections if other != k]
                if fewer and self.fails(generate(seed, size, feats, set(fewer))[0]):
                    sections = fewer
        print("sections that it needs: %s" % ", ".join(str(k) for k in sections), flush=True)
        feats = set(feats)
        changed = True
        while changed and not self.spent():
            changed = False
            _, about = generate(seed, size, feats, set(sections))
            candidates = [name for name in sorted(about["used"]) if name in feats]
            verdicts = self.all_fail([generate(seed, size, feats - {name}, set(sections))[0] for name in candidates])
            for name, ok in zip(candidates, verdicts):
                if ok and self.fails(generate(seed, size, feats - {name}, set(sections))[0]):
                    feats.discard(name)
                    changed = True
        text, about = generate(seed, size, feats, set(sections))
        needed = [name for name in about["used"] if name in feats]
        print("features that it needs: %s" % (", ".join(needed) or "none"), flush=True)
        return text, sections, needed

    # The second step: fewer lines.

    def cut(self, root, nodes, change, undo):
        """Tries a change on runs of nodes, from long runs to single nodes. Returns whether any stayed."""
        progress = False
        run = len(nodes)
        while run >= 1 and nodes and not self.spent():
            chunks = [nodes[at : at + run] for at in range(0, len(nodes), run)]
            texts = []
            for chunk in chunks:
                for node in chunk:
                    change(node)
                texts.append(render(root))
                for node in chunk:
                    undo(node)
            verdicts = self.all_fail(texts)
            passing = [chunk for chunk, ok in zip(chunks, verdicts) if ok]
            if passing:
                for chunk in passing:
                    for node in chunk:
                        change(node)
                if len(passing) > 1 and not self.fails(render(root)):
                    # Each cut is fine alone and they are not fine together, so only the first stays.
                    for chunk in passing[1:]:
                        for node in chunk:
                            undo(node)
                    passing = passing[:1]
                done = {id(node) for chunk in passing for node in chunk}
                nodes = [node for node in nodes if id(node) not in done]
                progress = True
                if run > len(nodes):
                    run = max(len(nodes), 1)
                continue
            run //= 2
        return progress

    def by_lines(self, text):
        root = parse(text)

        def remove(node):
            node.gone = True

        def restore(node):
            node.gone = False

        def unwrap(node):
            node.open = True

        def wrap(node):
            node.open = False

        progress = True
        while progress and not self.spent():
            progress = False
            for depth in range(DEPTHS):
                nodes = at_depth(root, depth, [])
                if nodes:
                    progress |= self.cut(root, nodes, remove, restore)
            blocks = []
            for depth in range(1, DEPTHS):
                blocks.extend(node for node in at_depth(root, depth, []) if node.kids is not None)
            progress |= self.cut(root, blocks, unwrap, wrap)
            print("%d lines after %d tests" % (render(root).count("\n"), self.tests), flush=True)
        return render(root)


def main():
    p = argparse.ArgumentParser(description="Cuts a failing program down to a small one that fails the same way.")
    p.add_argument("--seed", type=int)
    p.add_argument("--size", type=int)
    p.add_argument("--features", default="")
    p.add_argument("--input")
    p.add_argument("--second", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    p.add_argument("--timeout", type=float, default=10)
    p.add_argument("--compile-timeout", type=float, default=300)
    p.add_argument("--panics", action="store_true")
    p.add_argument("--max-tests", type=int, default=5000)
    args = p.parse_args()
    if (args.seed is None) == (args.input is None):
        p.error("give --seed or --input")
    args.matrix, args.keep = False, False
    settings = differential.Settings(args)
    out = os.path.abspath(args.out)
    shutil.rmtree(os.path.join(out, "work"), ignore_errors=True)
    os.makedirs(os.path.join(out, "work"), exist_ok=True)

    if args.input:
        with open(args.input) as file:
            text = file.read()
        origin = "from %s" % os.path.basename(args.input)
    else:
        text, _ = generate(args.seed, args.size, settings.features)
        origin = "from seed %d" % args.seed
    first = differential.check(settings, os.path.join(out, "work", "first"), text)
    if first["class"] in ("AGREE", "RUSTC-REJECTS"):
        print("nothing to reduce: the program is %s%s" % (first["class"], ": " + first["detail"] if first["detail"] else ""))
        return 2
    want = signature(first)
    print("reducing a %s: %s" % (first["class"], first["detail"]), flush=True)
    reducer = Reducer(settings, out, args.jobs, want, args.max_tests)
    before = text.count("\n")
    notes = []
    if args.input is None:
        text, sections, needed = reducer.by_generator(args.seed, args.size, settings.features)
        off = sorted(name for name in FEATURES if name not in needed and name in settings.features)
        notes.append("// Sections kept: %s. Features that it needs: %s." % (", ".join(str(k) for k in sections), ", ".join(needed) or "none"))
        with open(os.path.join(out, "by_generator.rs"), "w") as file:
            file.write(text)
        notes.append("// The generator gives the program before the cuts with --seed %d%s --sections %s --features=%s" % (args.seed, " --size %d" % args.size if args.size else "", ",".join(str(k) for k in sections), ",".join("-" + name for name in off) or "defaults"))
    text = reducer.by_lines(text)
    last = differential.check(settings, os.path.join(out, "work", "last"), text)
    assert signature(last) == want, last
    body = "\n".join(line for line in text.split("\n") if not line.startswith("//"))
    header = ["// Reduced by tests/differential/reduce.py %s. %s: %s" % (origin, last["class"], last["detail"])] + notes
    with open(os.path.join(out, "reduced.rs"), "w") as file:
        file.write("\n".join(header) + "\n" + body)
    shutil.rmtree(os.path.join(out, "work"), ignore_errors=True)
    print("REDUCED: %d lines from %d, %d tests" % (body.count("\n"), before, reducer.tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
