#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""cast_audit.py: counts the narrowing `as` casts of antt's crates outside its kernels, as the compiler sees them, and holds each crate to its row of a table.

usage: cast_audit.py --check [--from FILE]     compare the counts with counts.txt (the gate's call)
       cast_audit.py --write [--from FILE]     write the counts into counts.txt; classes and reasons stay
       cast_audit.py --list [CRATE] [--from FILE]   one line a cast: file:line:column, the lint, from->to, the source line
       cast_audit.py --kinds [--from FILE]     the counts of each crate by kind (from->to), as a table for docs/narrowing-casts.md
       cast_audit.py --cases                   run this tool's own cases (below), which build nothing

Exit status: 0 the table holds (or the cases pass); 1 it does not (or a case fails); 2 the tool was called incorrectly, or
clippy could not be run or did not compile a crate.

WHAT IT COUNTS. `x as u32` of a length of 2^32 or more is the low 32 bits of the length, and nothing says so: an overflowing
`a + b` panics in antt's builds (overflow-checks, Cargo.toml), a cast does not. A count that was cut names another entry, so
a text can be read as another statement (docs/soundness-record.md: K2, J4, J5, R134). Three lints of clippy find every such
cast: cast_possible_truncation, cast_possible_wrap and cast_sign_loss. They are off in the workspace, where most crates still
have casts that are counted and not yet mended. This tool turns them on for one run of

  cargo clippy --workspace --lib --message-format=json -- -W clippy::cast_possible_truncation -W clippy::cast_possible_wrap
      -W clippy::cast_sign_loss

and counts the warnings of each library that lies outside kernels/. The kernels have their own checks, and their own readers.
Only library targets are read: a test's casts decide no verdict. It also counts, in the same sources, the attributes that
excuse such a cast (`expect(clippy::cast_...)`): an excused cast is not a warning, and a new excuse is to be read like a new cast.

THE TABLE. counts.txt beside this file has a row for each library: its name, its class, how it is held, the casts that
clippy reports, and the excuses. docs/narrowing-casts.md says what the classes mean and why each count is harmless.
  clean     no cast is reported. The crate denies the three lints at its root, so `cargo clippy -D warnings` holds it too.
  counted   so many are reported. The count may fall, and never rise: mend the new cast, or excuse it with its reason.
The check fails where a count or a number of excuses has risen, where a clean crate has a cast, and where a library has no
row or a row has no library. Where a count has fallen it passes, and says that the table is to be lowered with --write.

WHO RUNS IT. devloop.sh: --cases among the tools that build nothing, and --check behind clippy, in clippy's build directory.
Clippy's own run there (-D warnings) holds the clean crates by their `deny`; this run holds the counts of the others.
"""

import collections
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = "tools/cast-audit/cast_audit.py"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "counts.txt")
LINTS = ["cast_possible_truncation", "cast_possible_wrap", "cast_sign_loss"]
CODES = {f"clippy::{lint}" for lint in LINTS}
CLIPPY = ["cargo", "clippy", "--workspace", "--lib", "--message-format=json", "--"]
CLIPPY += [word for lint in LINTS for word in ("-W", f"clippy::{lint}")]
CAST = re.compile(r"casting `([^`]+)` to `([^`]+)`")
EXCUSE = re.compile(r"\b(?:expect|allow)\s*\(\s*(?:[a-z_:]+\s*,\s*)*clippy::cast_")
HELD = ("clean", "counted")
HEAD = """\
# The narrowing casts of each library of antt outside its kernels: tools/cast-audit/cast_audit.py holds each to its row.
# crate, class (docs/narrowing-casts.md), how it is held, the casts that clippy reports, the excuses (`expect(clippy::cast_...)`).
# Written by `cast_audit.py --write`; the class and `clean` or `counted` are set by hand.
"""


class CannotTell(Exception):
    """Clippy did not run, or its output is not what this tool reads: status 2."""


def package_of(manifest):
    """The package's folder under antt's root, from its manifest: crates/antt-bytes. None for a crate that is not antt's."""
    folder = os.path.dirname(manifest)
    for part in ("crates", "kernels", "tools"):
        at = folder.rfind(f"{os.sep}{part}{os.sep}")
        if at >= 0:
            return folder[at + 1 :]
    return None


def read(lines):
    """From clippy's JSON lines: the libraries outside kernels/ that were compiled, by name with their folders, and their casts.

    A cast is (file, line, column, lint, from->to, source line). A warning that two targets repeat counts once.
    """
    libraries, casts, seen, built = {}, collections.defaultdict(list), set(), None
    for line in lines:
        if not line.startswith("{"):
            continue
        try:
            message = json.loads(line)
        except ValueError as e:
            raise CannotTell(f"a line of clippy's output is no JSON: {e}") from e
        reason = message.get("reason")
        if reason == "build-finished":
            built = message.get("success")
        if reason not in ("compiler-artifact", "compiler-message"):
            continue
        target = message.get("target") or {}
        folder = package_of(message.get("manifest_path", ""))
        if folder is None or folder.startswith("kernels") or "lib" not in target.get("kind", []):
            continue
        name = os.path.basename(folder)
        libraries[name] = folder
        if reason != "compiler-message":
            continue
        said = message["message"]
        if (said.get("code") or {}).get("code") not in CODES:
            continue
        primary = [span for span in said.get("spans", []) if span.get("is_primary")]
        if not primary:
            continue
        span = primary[0]
        lint = said["code"]["code"].split("::")[1]
        key = (span["file_name"], span["byte_start"], span["byte_end"], lint)
        if key in seen:
            continue
        seen.add(key)
        kind = CAST.search(said["message"])
        kind = f"{kind.group(1)}->{kind.group(2)}" if kind else "other"
        text = span["text"][0]["text"].strip() if span.get("text") else ""
        casts[name].append((span["file_name"], span["line_start"], span["column_start"], lint, kind, text))
    if built is False:
        raise CannotTell("clippy did not compile every crate: mend the errors that it printed and run again")
    if built is None:
        raise CannotTell("clippy's output has no line that says that the build ended: was it cut short?")
    return libraries, {name: sorted(casts[name]) for name in libraries}


def excuses(root, libraries):
    """How many attributes excuse a cast in each library's sources."""
    found = {}
    for name, folder in libraries.items():
        count = 0
        for at, _, files in os.walk(os.path.join(root, folder, "src")):
            for file in files:
                if file.endswith(".rs"):
                    with open(os.path.join(at, file), encoding="utf8", errors="replace") as f:
                        count += len(EXCUSE.findall(f.read()))
        found[name] = count
    return found


def clippy_lines(source):
    if source is not None:
        try:
            with open(source, encoding="utf8") as f:
                return f.read().split("\n")
        except OSError as e:
            raise CannotTell(f"{source} cannot be read: {e}") from e
    try:
        run = subprocess.run(CLIPPY, cwd=ROOT, stdout=subprocess.PIPE, text=True, check=False)
    except OSError as e:
        raise CannotTell(f"cargo could not be run: {e}") from e
    # (cargo's status is not read: where a crate does not compile, the line that ends the build says so)
    return run.stdout.split("\n")


def table(text):
    """The rows of counts.txt: crate -> (class, held, casts, excuses)."""
    rows = {}
    for number, line in enumerate(text.split("\n"), 1):
        words = line.split("#")[0].split()
        if not words:
            continue
        if len(words) != 5 or words[2] not in HELD or not (words[3] + words[4]).isdigit():
            raise CannotTell(f"counts.txt, line {number}: a row is `crate class clean|counted casts excuses`, and this is not one: {line}")
        if words[0] in rows:
            raise CannotTell(f"counts.txt, line {number}: {words[0]} has a row already")
        if words[2] == "clean" and words[3] != "0":
            raise CannotTell(f"counts.txt, line {number}: {words[0]} is clean, so its count is 0")
        rows[words[0]] = (words[1], words[2], int(words[3]), int(words[4]))
    return rows


def written(rows):
    width = max((len(name) for name in rows), default=0)
    lines = [f"{name:<{width}}  {c}  {held:<7}  {casts:>4}  {excused:>3}" for name, (c, held, casts, excused) in sorted(rows.items())]
    return HEAD + "\n".join(lines) + "\n"


def compare(rows, casts, excused):
    """(what fails, what is only to be said) of the counts against the table's rows."""
    wrong, notes = [], []
    for name in sorted(set(rows) | set(casts)):
        if name not in rows:
            wrong.append(
                f"{name} has no row in counts.txt. It has {len(casts[name])} narrowing casts. Give it a class "
                "(docs/narrowing-casts.md says which), and `clean` if it has none and denies the lints at its root."
            )
            continue
        if name not in casts:
            wrong.append(f"counts.txt has a row for {name}, and clippy compiled no such library outside kernels/. Take the row out.")
            continue
        _, held, most, most_excused = rows[name]
        now, now_excused = len(casts[name]), excused.get(name, 0)
        see = f"`{HERE} --list {name}` prints them"
        if held == "clean" and now:
            wrong.append(
                f"{name} is clean in counts.txt and has {now} narrowing casts: {see}. Use a checked conversion that ends in a "
                "refusal or a limit, or excuse a cast that cannot lose anything with `#[expect(clippy::cast_..., reason = ...)]`."
            )
        elif now > most:
            wrong.append(
                f"{name} has {now} narrowing casts, and counts.txt allows {most}: {see}. A count may fall and never rise: "
                "mend the new ones as docs/narrowing-casts.md says."
            )
        elif now < most:
            notes.append(f"{name} has {now} narrowing casts, fewer than the {most} of counts.txt: lower the table with `{HERE} --write`.")
        if now_excused > most_excused:
            wrong.append(
                f"{name} excuses {now_excused} casts with `expect(clippy::cast_...)`, and counts.txt allows {most_excused}. An excuse is to "
                f"be read like a cast: if its reason holds, raise the number with `{HERE} --write`, and say so in docs/narrowing-casts.md."
            )
        elif now_excused < most_excused:
            notes.append(f"{name} excuses {now_excused} casts, fewer than the {most_excused} of counts.txt: lower the table with `{HERE} --write`.")
    return wrong, notes


def by_kind(casts):
    lines = ["| crate | casts | by kind |", "|---|---|---|"]
    for name in sorted(casts, key=lambda name: (-len(casts[name]), name)):
        kinds = collections.Counter(cast[4] for cast in casts[name])
        told = ", ".join(f"{kind} {n}" for kind, n in sorted(kinds.items(), key=lambda it: (-it[1], it[0])))
        lines.append(f"| `{name}` | {len(casts[name])} | {told} |")
    lines.append(f"| all | {sum(len(it) for it in casts.values())} | |")
    return "\n".join(lines)


def run(args, root=ROOT, table_path=TABLE):
    """(exit status, what to print)"""
    source = None
    if "--from" in args:
        at = args.index("--from")
        if at + 1 >= len(args):
            return 2, __doc__
        source = args[at + 1]
        args = args[:at] + args[at + 2 :]
    if not args or args[0] not in ("--check", "--write", "--list", "--kinds") or len(args) > 1 + (args[0] == "--list"):
        return 2, __doc__
    try:
        libraries, casts = read(clippy_lines(source))
        if not libraries:
            raise CannotTell("clippy compiled no library of antt outside kernels/: was it run in antt's root?")
        if args[0] == "--list":
            names = args[1:] or sorted(casts)
            if any(name not in casts for name in names):
                return 2, f"{args[1]} is no library that clippy compiled outside kernels/: one of {', '.join(sorted(casts))}"
            return 0, "\n".join(f"{file}:{line}:{column}\t{lint}\t{kind}\t{text}" for name in names for file, line, column, lint, kind, text in casts[name])
        if args[0] == "--kinds":
            return 0, by_kind(casts)
        excused = excuses(root, libraries)
        try:
            with open(table_path, encoding="utf8") as f:
                rows = table(f.read())
        except OSError as e:
            raise CannotTell(f"{table_path} cannot be read: {e}") from e
        if args[0] == "--write":
            unknown = sorted(set(casts) - set(rows))
            if unknown:
                return 2, f"counts.txt has no row for {', '.join(unknown)}: add one by hand, with its class and `clean` or `counted`, and run again."
            dirty = [name for name in casts if rows[name][1] == "clean" and casts[name]]
            if dirty:
                return 1, f"{', '.join(sorted(dirty))}: clean in counts.txt, with casts. Mend them, or set the row to `counted` by hand with the reason in the document."
            new = {name: (rows[name][0], rows[name][1], len(casts[name]), excused.get(name, 0)) for name in casts}
            with open(table_path, "w", encoding="utf8") as f:
                f.write(written(new))
            return 0, f"counts.txt has the counts of {len(new)} libraries."
        wrong, notes = compare(rows, casts, excused)
    except CannotTell as e:
        return 2, f"{HERE}: {e}"
    total = sum(len(it) for it in casts.values())
    clean = sum(1 for name in casts if name in rows and rows[name][1] == "clean")
    said = wrong + notes
    if not wrong:
        said.append(f"   ok: {total} narrowing casts in {len(casts)} libraries outside the kernels, none more than counts.txt allows; {clean} libraries are clean.")
    return (1 if wrong else 0), "\n".join(said)


def cases():
    """Stand-ins for clippy's output: lines as cargo writes them, for a tree that the case makes."""
    wrong = []

    def artifact(folder, kind="lib"):
        return json.dumps({"reason": "compiler-artifact", "manifest_path": f"/w/{folder}/Cargo.toml", "target": {"kind": [kind], "name": "x"}})

    def cast(folder, line, kind=("usize", "u32"), lint="cast_possible_truncation", target="lib", start=None):
        start = line * 100 if start is None else start
        span = {"file_name": f"{folder}/src/lib.rs", "byte_start": start, "byte_end": start + 9, "line_start": line, "column_start": 5, "is_primary": True, "text": [{"text": "  n as u32"}]}
        message = {"code": {"code": f"clippy::{lint}"}, "message": f"casting `{kind[0]}` to `{kind[1]}` may truncate the value", "spans": [span]}
        return json.dumps({"reason": "compiler-message", "manifest_path": f"/w/{folder}/Cargo.toml", "target": {"kind": [target], "name": "x"}, "message": message})

    def other(folder):
        message = {"code": {"code": "clippy::needless_return"}, "message": "unneeded `return`", "spans": []}
        return json.dumps({"reason": "compiler-message", "manifest_path": f"/w/{folder}/Cargo.toml", "target": {"kind": ["lib"], "name": "x"}, "message": message})

    ended = json.dumps({"reason": "build-finished", "success": True})
    a, b, k = "crates/antt-a", "crates/antt-b", "kernels/judge"
    usual = [artifact(a), artifact(b), artifact(k), cast(b, 3), cast(b, 7, ("u64", "u32")), cast(k, 1), other(b), "   Checking x", ended]

    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, a, "src"))
        os.makedirs(os.path.join(d, b, "src"))
        with open(os.path.join(d, a, "src", "lib.rs"), "w", encoding="utf8") as f:
            f.write('#[expect(\n    clippy::cast_possible_truncation,\n    reason = "below 64"\n)]\nfn f() {}\n// expect nothing\n')
        with open(os.path.join(d, b, "src", "lib.rs"), "w", encoding="utf8") as f:
            f.write("fn g(n: usize) -> u32 { n as u32 }\n")
        lines, counts = os.path.join(d, "clippy.json"), os.path.join(d, "counts.txt")

        def ran(args, output, rows=None):
            with open(lines, "w", encoding="utf8") as f:
                f.write("\n".join(output) + "\n")
            if rows is not None:
                with open(counts, "w", encoding="utf8") as f:
                    f.write(rows)
            return run(args + ["--from", lines], root=d, table_path=counts)

        held = "antt-a A clean 0 1\nantt-b B counted 2 0\n"
        for name, output, rows, args, want, words, never in [
            ("holds", usual, held, ["--check"], 0, ["ok: 2 narrowing casts in 2 libraries", "1 libraries are clean"], "antt-"),
            # (a kernel's casts are not counted, nor a warning of another lint, and a crate with no cast is seen by its artifact)
            ("a-count-rises", usual + [cast(b, 9)], held, ["--check"], 1, ["antt-b has 3 narrowing casts, and counts.txt allows 2", "--list antt-b"], "ok:"),
            ("a-clean-crate-has-one", [cast(a, 2)] + usual, held, ["--check"], 1, ["antt-a is clean in counts.txt and has 1 narrowing casts"], "ok:"),
            ("a-count-falls", usual, "antt-a A clean 0 1\nantt-b B counted 5 0\n", ["--check"], 0, ["fewer than the 5 of counts.txt", "--write", "ok:"], "and counts.txt allows"),
            ("an-excuse-is-new", usual, "antt-a A clean 0 0\nantt-b B counted 2 0\n", ["--check"], 1, ["antt-a excuses 1 casts", "counts.txt allows 0"], "ok:"),
            ("a-library-has-no-row", usual, "antt-b B counted 2 0\n", ["--check"], 1, ["antt-a has no row in counts.txt"], "ok:"),
            ("a-row-has-no-library", usual, held + "antt-gone C counted 4 0\n", ["--check"], 1, ["a row for antt-gone"], "ok:"),
            ("the-same-cast-of-two-targets-counts-once", usual + [cast(b, 3)], held, ["--check"], 0, ["ok: 2 narrowing casts"], "and counts.txt allows"),
            ("a-cast-of-a-test-target-is-not-counted", usual + [cast(b, 11, target="test")], held, ["--check"], 0, ["ok: 2 narrowing casts"], "and counts.txt allows"),
            ("sign-loss-and-wrap-count", usual + [cast(b, 12, ("i64", "u32"), "cast_sign_loss"), cast(b, 13, ("u32", "i32"), "cast_possible_wrap")], held, ["--check"], 1, ["antt-b has 4 narrowing casts"], "ok:"),
            ("a-crate-does-not-compile", usual[:-1] + [json.dumps({"reason": "build-finished", "success": False})], held, ["--check"], 2, ["did not compile every crate"], "ok:"),
            ("the-output-is-cut-short", usual[:-1], held, ["--check"], 2, ["no line that says that the build ended"], "ok:"),
            ("nothing-of-antt", [ended], held, ["--check"], 2, ["no library of antt"], "ok:"),
            ("a-row-is-malformed", usual, "antt-a A spotless 0 1\n", ["--check"], 2, ["line 1", "is not one"], "ok:"),
            ("a-clean-row-with-a-count", usual, "antt-a A clean 3 1\nantt-b B counted 2 0\n", ["--check"], 2, ["antt-a is clean, so its count is 0"], "ok:"),
            ("lists", usual, held, ["--list", "antt-b"], 0, ["crates/antt-b/src/lib.rs:3:5\tcast_possible_truncation\tusize->u32\tn as u32", "u64->u32"], "kernels"),
            ("lists-no-such-crate", usual, held, ["--list", "antt-judge"], 2, ["antt-judge is no library"], "lib.rs"),
            ("kinds", usual, held, ["--kinds"], 0, ["| `antt-b` | 2 | u64->u32 1, usize->u32 1 |", "| `antt-a` | 0 |  |", "| all | 2 | |"], "judge"),
            ("no-mode", usual, held, [], 2, ["usage:"], "ok:"),
        ]:
            got, said = ran(args, output, rows)
            if got != want or any(word not in said for word in words) or never in said:
                wrong.append(f"{name}: exit status {got}, wanted {want}, with {words} and without {never!r}, in: {said}")

        # --write keeps the classes, and writes what --check then takes; it does not make a crate with casts clean
        got, said = ran(["--write"], usual + [cast(b, 9)], "# a comment\nantt-a A clean 0 0\nantt-b B counted 9 4\n")
        with open(counts, encoding="utf8") as f:
            now = f.read()
        if got != 0 or not now.startswith(HEAD) or table(now) != {"antt-a": ("A", "clean", 0, 1), "antt-b": ("B", "counted", 3, 0)}:
            wrong.append(f"--write: exit status {got}, {said}, and the table is: {now}")
        got, said = run(["--check", "--from", lines], root=d, table_path=counts)
        if got != 0:
            wrong.append(f"--check after --write: exit status {got}: {said}")
        got, said = ran(["--write"], [cast(a, 2)] + usual, held)
        with open(counts, encoding="utf8") as f:
            if got != 1 or "antt-a: clean in counts.txt, with casts" not in said or f.read() != held:
                wrong.append(f"--write over a clean crate with a cast: exit status {got}: {said}")
        got, said = ran(["--write"], usual, "antt-b B counted 2 0\n")
        if got != 2 or "no row for antt-a" not in said:
            wrong.append(f"--write with a library that has no row: exit status {got}: {said}")

    # the folder of a package, wherever the checkout lies
    for manifest, want in [
        ("/x/crates/y/antt/crates/antt-bytes/Cargo.toml", "crates/antt-bytes"),
        ("/x/antt/kernels/proved/kernel/Cargo.toml", "kernels/proved/kernel"),
        ("/x/antt/tools/agda2antt/Cargo.toml", "tools/agda2antt"),
        ("/home/u/.cargo/registry/src/i/libc-0.2/Cargo.toml", None),
    ]:
        if package_of(manifest) != want:
            wrong.append(f"package_of({manifest}) is {package_of(manifest)}, wanted {want}")

    # the excuses that the sources' scan sees, and what is none
    for text, want in [
        ('#[expect(clippy::cast_possible_truncation, reason = "r")]', 1),
        ("#[expect(\n    clippy::cast_possible_truncation,\n    clippy::cast_sign_loss,\n)]", 1),
        ("#![allow(clippy::cast_possible_wrap)]", 1),
        ("#[expect(clippy::type_complexity, clippy::cast_sign_loss)]", 1),
        ("#![cfg_attr(not(test), deny(clippy::cast_possible_truncation))]", 0),
        ("// expect(nothing) of clippy::cast_possible_truncation", 0),
    ]:
        if len(EXCUSE.findall(text)) != want:
            wrong.append(f"the excuses in {text!r}: {len(EXCUSE.findall(text))}, wanted {want}")

    # the table that is checked in is one, and names each crate once
    try:
        with open(TABLE, encoding="utf8") as f:
            rows = table(f.read())
        if not rows:
            wrong.append("counts.txt has no row")
    except (OSError, CannotTell) as e:
        wrong.append(f"counts.txt: {e}")

    for line in wrong:
        print(f"cast_audit.py --cases: {line}", file=sys.stderr)
    if not wrong:
        print("cast_audit.py --cases: ok")
    return 1 if wrong else 0


def main(args):
    if args == ["--cases"]:
        return cases()
    status, said = run(args)
    print(said, file=sys.stderr if status == 2 else sys.stdout)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
