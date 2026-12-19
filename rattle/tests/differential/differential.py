#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""Runs generated programs under rustc and under a second compiler, and compares what they do.

Usage:
    differential.py --seeds 1..5000 --second compilers/rattle.sh --out DIR [--jobs N]
    differential.py --seeds 1..5000 --second none --out DIR --stats
    differential.py --seeds 1..200 --matrix --out DIR
    differential.py --inputs cases --second compilers/rattle.sh --out DIR
    differential.py --self-test --out DIR

README.md says what each class means and how to read the output folder. rustc is the program that `RUSTC`
names, or `rustc`. The second compiler is a program that is called as `SECOND main.rs main`, and that either
writes the executable `main` or fails with its errors on the standard error.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from generator import FEATURES, THEMES, generate, parse_features  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ["AGREE", "DIFFER", "RATTLE-REJECTS", "RUSTC-REJECTS", "TIMEOUT", "CRASH"]
PRLIMIT = shutil.which("prlimit")
OUTPUT_LIMIT = 64 << 20  # A program that prints more than this is cut off, and so differs.

# The statuses of a panic: rustc's abort, as a signal and as a shell reports it, and the dialect's.
PANIC_STATUSES = {"signal 6", "exit 134", "signal 4", "exit 132", "exit 101"}


def rustc():
    return os.environ.get("RUSTC", "rustc")


def rustc_flags(opt="0", overflow="on"):
    """The flags that give rustc the dialect's rules. README.md says why each is there."""
    return ["--edition", "2024", "-C", "opt-level=%s" % opt, "-C", "overflow-checks=%s" % overflow, "-C", "debug-assertions=on", "-C", "panic=abort"]


def run(command, timeout, cwd=None, capture=None):
    """Runs a command in a process group of its own, with no core file.

    Returns its status, as `exit N`, `signal N` or `timeout`, with its two outputs. With `capture`, the
    standard output goes to that file first, under a limit on its size.
    """
    limits = [PRLIMIT, "--core=1"] if PRLIMIT else []
    if capture and PRLIMIT:
        limits.append("--fsize=%d" % OUTPUT_LIMIT)
    out = open(capture, "wb") if capture else subprocess.PIPE
    try:
        proc = subprocess.Popen(limits + command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, start_new_session=True)
    except OSError as error:
        if capture:
            out.close()
        return "exit 127", b"", str(error).encode()
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        status = "exit %d" % proc.returncode if proc.returncode >= 0 else "signal %d" % -proc.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        stdout, stderr = proc.communicate()
        status = "timeout"
    finally:
        if capture:
            out.close()
    if capture:
        with open(capture, "rb") as file:
            stdout = file.read(OUTPUT_LIMIT + 1)
    return status, stdout, stderr


def diagnostics(stderr):
    """Splits rustc's JSON diagnostics into a count of each lint and the text of the errors."""
    warnings, errors = {}, []
    for line in stderr.decode("utf-8", "replace").splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            if line.strip():
                errors.append(line)
            continue
        if not isinstance(message, dict):
            continue
        level = message.get("level")
        code = (message.get("code") or {}).get("code")
        if level == "warning" and code:
            warnings[code] = warnings.get(code, 0) + 1
        elif level and level.startswith("error"):
            errors.append(message.get("rendered") or message.get("message") or "")
    return warnings, "\n".join(errors)


def error_key(text):
    """The first error of a compiler's output, without the numbers and names that change from one program to the
    next, so that rejections for one reason fall in one group."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    chosen = next((line for line in lines if re.search(r"\berror\b|panicked|internal", line, re.I)), lines[0] if lines else "(no output)")
    chosen = re.sub(r"\S*/\S+", "PATH", chosen)
    chosen = re.sub(r"[A-Za-z_]+\d+_\d+", "NAME", chosen)
    chosen = re.sub(r"\b[a-z]{1,5}\d+\b", "NAME", chosen)
    chosen = re.sub(r"(?<![E\d])\d+", "N", chosen)
    return chosen[:200]


def rustc_failed(status, errors):
    """The class of a program that rustc didn't compile, with what there is to say about it.

    rustc ends by 1 when it reports errors. When it dies, which is a bug of its own, it ends by 101 or by a signal.
    """
    if status == "exit 101" or status.startswith("signal"):
        return "CRASH", "rustc died, %s: %s" % (status, error_key(errors))
    return "RUSTC-REJECTS", "rustc: " + (error_key(errors) if status != "timeout" else "timeout")


class Settings:
    def __init__(self, args):
        self.out = os.path.abspath(args.out)
        self.second = None if args.second in (None, "none") else os.path.abspath(args.second)
        self.timeout = args.timeout
        self.compile_timeout = args.compile_timeout
        self.panics = args.panics
        self.matrix = args.matrix
        self.keep = args.keep
        self.size = args.size
        self.features = parse_features(args.features)
        if self.panics:
            self.features.add("panics")

    def fingerprint(self):
        """What a result depends on besides its seed. A folder of results is only added to under the same one."""
        # RATTLE_OPTIONS changes what `compilers/rattle.sh` builds.
        options = os.environ.get("RATTLE_OPTIONS", "")
        return {"second": self.second, "options": options, "panics": self.panics, "matrix": self.matrix, "size": self.size, "features": sorted(self.features), "timeout": self.timeout}

    def status(self, status):
        return "panic" if self.panics and status in PANIC_STATUSES else status


def compile_reference(settings, work, opt="0", overflow="on", name="reference"):
    exe = os.path.join(work, name)
    command = [rustc()] + rustc_flags(opt, overflow) + ["--error-format=json", "-o", exe, os.path.join(work, "main.rs")]
    status, _, stderr = run(command, settings.compile_timeout, cwd=work)
    warnings, errors = diagnostics(stderr)
    return exe, status, warnings, errors


def execute(settings, work, exe, name):
    status, stdout, stderr = run([exe], settings.timeout, cwd=work, capture=os.path.join(work, name + ".out"))
    if stderr:
        # What a program says as it dies is not compared, and is kept for the person who looks into it.
        with open(os.path.join(work, name + ".said.err"), "wb") as file:
            file.write(stderr[:4000])
    return settings.status(status), stdout


def check(settings, work, text):
    """Compiles and runs one program both ways. Returns its class and what there is to say about it."""
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "main.rs"), "w") as file:
        file.write(text)
    result = {"class": None, "detail": "", "warnings": {}}

    def done(name, detail=""):
        result["class"], result["detail"] = name, detail
        return result

    exe, status, result["warnings"], errors = compile_reference(settings, work)
    if status != "exit 0":
        with open(os.path.join(work, "reference.err"), "w") as file:
            file.write(errors)
        return done(*rustc_failed(status, errors))
    status, expected = execute(settings, work, exe, "reference")
    with open(os.path.join(work, "reference.status"), "w") as file:
        file.write(status + "\n")
    result["reference_status"] = status
    result["output"] = hashlib.sha256(expected + status.encode()).hexdigest()[:16]
    result["output_lines"] = expected.count(b"\n")
    last = expected.rstrip(b"\n").rsplit(b"\n", 1)[-1].decode("utf-8", "replace")
    result["checksum"] = last[len("checksum ") :] if last.startswith("checksum ") else None
    if status == "timeout":
        return done("TIMEOUT", "the program from rustc ran out of time")
    if status == "panic":
        if result["checksum"] is None:
            return done("RUSTC-REJECTS", "the program from rustc panicked before its end")
    elif not status.startswith("exit ") or status == "exit 101" or result["checksum"] is None:
        # A program that is meant to end well and doesn't is a mistake of the generator's, as a rejection is.
        return done("RUSTC-REJECTS", "the program from rustc ended by " + status)

    if settings.matrix:
        for opt, overflow in (("0", "off"), ("3", "on"), ("3", "off")):
            name = "opt%s_overflow_%s" % (opt, overflow)
            exe, status, _, errors = compile_reference(settings, work, opt, overflow, name)
            if status != "exit 0":
                kind, detail = rustc_failed(status, errors)
                return done(kind, "at %s, %s" % (name, detail))
            status, actual = execute(settings, work, exe, name)
            if status == "timeout":
                return done("TIMEOUT", "the program at %s ran out of time" % name)
            if (status, actual) != (result["reference_status"], expected):
                return done("DIFFER", "%s gives %s and another output than opt0_overflow_on" % (name, status) if actual != expected else "%s ends by %s, not %s" % (name, status, result["reference_status"]))
        return done("AGREE")

    if settings.second is None:
        return done("AGREE")
    exe = os.path.join(work, "second")
    status, _, stderr = run([settings.second, os.path.join(work, "main.rs"), exe], settings.compile_timeout, cwd=work)
    stderr = stderr.decode("utf-8", "replace")
    if status != "exit 0" or not os.path.exists(exe):
        with open(os.path.join(work, "second.err"), "w") as file:
            file.write(stderr)
        if status == "timeout":
            return done("TIMEOUT", "the second compiler ran out of time")
        if status.startswith("signal") or re.search(r"internal compiler error|panicked at", stderr):
            return done("CRASH", "%s: %s" % (status, error_key(stderr)))
        return done("RATTLE-REJECTS", error_key(stderr))
    status, actual = execute(settings, work, exe, "second")
    with open(os.path.join(work, "second.status"), "w") as file:
        file.write(status + "\n")
    if status == "timeout":
        return done("TIMEOUT", "the program from the second compiler ran out of time")
    if actual != expected:
        ours, theirs = expected.split(b"\n"), actual.split(b"\n")
        at = next((n for n, (a, b) in enumerate(zip(ours, theirs)) if a != b), min(len(ours), len(theirs)))
        show = lambda lines: lines[at].decode("utf-8", "replace")[:60] if at < len(lines) else "(the end)"
        return done("DIFFER", "line %d: `%s` from rustc, `%s` from the second" % (at + 1, show(ours), show(theirs)))
    if status != result["reference_status"]:
        return done("DIFFER", "same output, but %s from rustc and %s from the second" % (result["reference_status"], status))
    return done("AGREE")


def one(settings, name, make):
    """Checks one program, keeps what a person needs to look into a failure, and returns the record of it."""
    path = os.path.join(settings.out, "results", "%s.json" % name)
    if os.path.exists(path):
        with open(path) as file:
            return json.load(file)
    started = time.time()
    text, about = make()
    work = os.path.join(settings.out, "work", str(name))
    shutil.rmtree(work, ignore_errors=True)
    result = check(settings, work, text)
    result.update(name=name, about=about, seconds=round(time.time() - started, 2))
    if result["class"] != "AGREE":
        kept = os.path.join(settings.out, "failing", result["class"], str(name))
        shutil.rmtree(kept, ignore_errors=True)
        os.makedirs(kept)
        for file in sorted(os.listdir(work)):
            if file == "main.rs" or file.endswith((".out", ".err", ".status")):
                shutil.copy(os.path.join(work, file), kept)
        with open(os.path.join(kept, "about.json"), "w") as file:
            json.dump(result, file, indent=1, sort_keys=True)
    if not settings.keep:
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w") as file:
        json.dump(result, file, sort_keys=True)
    os.replace(path + ".part", path)
    return result


def parse_seeds(text):
    """`A..B` is every seed from A to B, both included. `A,B,C` is those."""
    seeds = []
    for part in text.split(","):
        if ".." in part:
            low, high = part.split("..")
            seeds.extend(range(int(low), int(high) + 1))
        elif part:
            seeds.append(int(part))
    return seeds


def programs(args, settings):
    """The name of each program to check, with the function that makes its text."""
    if args.inputs:
        def read(path):
            with open(path) as file:
                return file.read(), {"themes": [], "used": [], "lines": 0, "input": os.path.basename(path)}

        folder = os.path.abspath(args.inputs)
        return [(file[:-3], lambda path=os.path.join(folder, file): read(path)) for file in sorted(os.listdir(folder)) if file.endswith(".rs")]
    return [(seed, lambda seed=seed: generate(seed, settings.size, settings.features)) for seed in parse_seeds(args.seeds)]


def summary(results, matrix=False):
    counts = {name: sum(1 for r in results if r["class"] == name) for name in CLASSES}
    if matrix:
        return "MATRIX: %d programs, %d identical, %d differing, %d rustc-rejects, %d timeouts, %d crashes" % (len(results), counts["AGREE"], counts["DIFFER"], counts["RUSTC-REJECTS"], counts["TIMEOUT"], counts["CRASH"])
    return "DIFF: %d programs, %d agree, %d differ, %d rattle-rejects, %d rustc-rejects, %d timeouts, %d crashes" % (len(results), counts["AGREE"], counts["DIFFER"], counts["RATTLE-REJECTS"], counts["RUSTC-REJECTS"], counts["TIMEOUT"], counts["CRASH"])


def groups(results):
    """The failures, grouped by class and by what was said about them, each with a few of its programs."""
    found = {}
    for r in results:
        if r["class"] != "AGREE":
            key = (r["class"], re.sub(r"\d+", "N", r["detail"]) if r["class"] in ("DIFFER", "TIMEOUT") else r["detail"])
            found.setdefault(key, []).append(r["name"])
    return sorted(found.items(), key=lambda item: (CLASSES.index(item[0][0]), -len(item[1])))


def stats(results):
    """How the programs are spread: their sizes, what they use, and how many outputs they have."""
    made = [r for r in results if r["about"].get("lines")]
    lines = sorted(r["about"]["lines"] for r in made)
    out = {"programs": len(results)}
    if lines:
        out["lines"] = {"least": lines[0], "median": int(statistics.median(lines)), "mean": round(statistics.mean(lines), 1), "most": lines[-1]}
        out["lines_by_hundred"] = {"%d-%d" % (low, low + 99): sum(1 for n in lines if low <= n < low + 100) for low in range(0, lines[-1] + 1, 100)}
        statements = sorted(r["about"]["statements"] for r in made)
        out["statements"] = {"least": statements[0], "median": int(statistics.median(statements)), "most": statements[-1]}
        traced = sorted(r.get("output_lines", 0) for r in made)
        out["output_lines"] = {"least": traced[0], "median": int(statistics.median(traced)), "most": traced[-1]}
        out["feature_share"] = {name: round(100.0 * sum(1 for r in made if name in r["about"]["used"]) / len(made), 1) for name in FEATURES}
        out["theme_share"] = {name: round(100.0 * sum(1 for r in made if name in r["about"]["themes"]) / len(made), 1) for name, _, _ in THEMES}
        out["sections_by_theme"] = {name: sum(r["about"]["themes"].count(name) for r in made) for name, _, _ in THEMES}
    outputs = [r["output"] for r in results if r.get("output")]
    out["distinct_outputs"] = len(set(outputs))
    out["with_output"] = len(outputs)
    out["statuses"] = {}
    for r in results:
        status = r.get("reference_status")
        out["statuses"][status] = out["statuses"].get(status, 0) + 1
    warnings, programs_warned = {}, {}
    for r in results:
        for lint, count in r.get("warnings", {}).items():
            warnings[lint] = warnings.get(lint, 0) + count
            programs_warned[lint] = programs_warned.get(lint, 0) + 1
    out["warnings"] = {lint: {"count": warnings[lint], "programs": programs_warned[lint]} for lint in sorted(warnings, key=lambda lint: -warnings[lint])}
    out["seconds"] = round(sum(r.get("seconds", 0) for r in results), 1)
    return out


def harness(args):
    settings = Settings(args)
    os.makedirs(settings.out, exist_ok=True)
    stamp = os.path.join(settings.out, "settings.json")
    if args.fresh:
        for part in ("results", "work", "failing"):
            shutil.rmtree(os.path.join(settings.out, part), ignore_errors=True)
    elif os.path.exists(stamp):
        with open(stamp) as file:
            if json.load(file) != settings.fingerprint():
                print("%s holds results of a run with other settings; pass --fresh or another --out" % settings.out, file=sys.stderr)
                return 2
    with open(stamp, "w") as file:
        json.dump(settings.fingerprint(), file, sort_keys=True)
    todo = programs(args, settings)
    started = time.time()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for at, result in enumerate(pool.map(lambda entry: one(settings, *entry), todo), 1):
            results.append(result)
            if not args.quiet and (result["class"] != "AGREE" or at % 250 == 0):
                print("%s %s%s" % (result["name"], result["class"], ": " + result["detail"] if result["detail"] else ""), flush=True)
    for (name, detail), members in groups(results):
        print("%s x%d: %s (for one, %s)" % (name, len(members), detail, ", ".join(str(m) for m in members[:5])))
    if args.stats:
        spread = stats(results)
        with open(os.path.join(settings.out, "stats.json"), "w") as file:
            json.dump(spread, file, indent=1)
        print("STATS: " + json.dumps(spread, sort_keys=True))
    print("wall time: %.0f s with %d jobs" % (time.time() - started, args.jobs))
    print(summary(results, settings.matrix))
    # A rejection by the second compiler alone doesn't fail the run. A timeout does, since every program ends.
    bad = sum(1 for r in results if r["class"] in ("DIFFER", "CRASH", "RUSTC-REJECTS", "TIMEOUT"))
    return 1 if bad else 0


def parser():
    p = argparse.ArgumentParser(description="Runs generated programs under rustc and a second compiler, and compares them.")
    p.add_argument("--seeds", default="1..100", help="`A..B` with both ends, or `A,B,C`")
    p.add_argument("--inputs", help="a folder of `.rs` files to check, in place of generated programs")
    p.add_argument("--second", help="the second compiler: a program called as `SECOND main.rs main`, or `none`")
    p.add_argument("--out", required=True, help="the folder for results; a run with the same settings goes on from them")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    p.add_argument("--size", type=int, help="sections in a program; by default the seed picks from 2 to 6")
    p.add_argument("--features", default="", help="switches, as `-closures,+debug_fmt`")
    p.add_argument("--timeout", type=float, default=60, help="seconds that a program may run; a busy machine can hold up a short program for ten")
    p.add_argument("--compile-timeout", type=float, default=300)
    p.add_argument("--panics", action="store_true", help="end each program by a panic, and take every status of a panic for the same")
    p.add_argument("--matrix", action="store_true", help="compare rustc with itself, at -O0 and -O3, with and without overflow checks")
    p.add_argument("--stats", action="store_true", help="say how the programs are spread")
    p.add_argument("--fresh", action="store_true", help="forget the results in --out")
    p.add_argument("--keep", action="store_true", help="keep the folder that each program was built in")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--self-test", action="store_true", help="check the harness itself, with compilers that are wrong on purpose")
    return p


def main():
    args = parser().parse_args()
    if args.self_test:
        import selftest

        return selftest.main(args)
    return harness(args)


if __name__ == "__main__":
    sys.exit(main())
