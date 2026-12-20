# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""The harness's test of itself, which `differential.py --self-test --out DIR` runs.

It checks the generator's promises without a compiler, and then runs the harness and the reducer with second
compilers that are rustc behind a script: one that is right, and others that are wrong on purpose in a known
way. Each wrong one has to be caught on exactly the programs that it is wrong about. The last line printed is
`SELF-TEST: N checks, F failed`.
"""

import json
import os
import shutil
import subprocess
import sys

from generator import FEATURES, THEMES, generate
from generator.program import WORDS

HERE = os.path.dirname(os.path.abspath(__file__))
OVERFLOWS = ["(small + small)", "1u64 << by", "(-lowest)"]


class Checks:
    def __init__(self, out, jobs):
        self.out, self.jobs = out, jobs
        self.count, self.failed = 0, 0

    def check(self, name, holds, note=""):
        self.count += 1
        if not holds:
            self.failed += 1
        print("%s %s%s" % ("ok  " if holds else "FAIL", name, " (%s)" % note if note and not holds else ""), flush=True)

    def harness(self, name, *options, env=None):
        """Runs the harness in a folder of its own. Returns its status, its output and its records by name."""
        out = os.path.join(self.out, name)
        command = [sys.executable, os.path.join(HERE, "differential.py"), "--out", out, "--jobs", str(self.jobs), "--quiet"] + list(options)
        done = subprocess.run(command, env=dict(os.environ, **(env or {})), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        records = {}
        results = os.path.join(out, "results")
        for file in os.listdir(results) if os.path.isdir(results) else []:
            with open(os.path.join(results, file)) as handle:
                records[file[: -len(".json")]] = json.load(handle)
        return done.returncode, done.stdout, records

    def last(self, text):
        return text.strip().split("\n")[-1] if text.strip() else ""


def fake(name):
    return os.path.join(HERE, "fakes", name + ".sh")


def seeds_with(word, count):
    """Some seeds whose programs have this word, and as many whose programs don't."""
    yes, no = [], []
    seed = 0
    while len(yes) < count or len(no) < count:
        seed += 1
        (yes if word in generate(seed)[0] else no).append(seed)
    return yes[:count], no[:count]


def section_of(text, k):
    lines = text.split("\n")
    start = next(at for at, line in enumerate(lines) if line in ("fn sec_%d() {" % k, "mod sec_%d {" % k))
    return lines[start : lines.index("}", start) + 1]


def generator_checks(c):
    defaults = {name for name, (on, _) in FEATURES.items() if on}
    c.check("a seed gives the same program twice", all(generate(seed)[0] == generate(seed)[0] for seed in range(1, 40)))
    texts = []
    for hash_seed in ("1", "2"):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        texts.append([subprocess.run([sys.executable, os.path.join(HERE, "generate.py"), "--seed", str(seed)], env=env, stdout=subprocess.PIPE, text=True).stdout for seed in range(1, 13)])
    c.check("a seed gives the same program in another process", texts[0] == texts[1] and texts[0] == [generate(seed)[0] for seed in range(1, 13)])
    c.check("two seeds give two programs", len({generate(seed)[0] for seed in range(1, 60)}) == 59)

    stable = True
    for seed in range(1, 25):
        whole, about = generate(seed)
        for k in about["sections"]:
            alone, about_alone = generate(seed, sections={k})
            stable &= about_alone["sections"] == [k] and section_of(alone, k) == section_of(whole, k)
    c.check("a section alone is the section that the whole program has", stable)

    c.check("the size is the number of sections at most", all(len(generate(seed, size)[1]["sections"]) <= size for seed in range(1, 20) for size in (0, 1, 4)))
    c.check("a program of no sections still prints its checksum", "checksum" in generate(5, 0)[0] and "sec_" not in generate(5, 0)[0])

    by_feature = {feature: name for name, feature, _ in THEMES if feature}
    seen, clean, unused = set(), True, True
    for seed in range(1, 120):
        text, about = generate(seed)
        seen.update(about["themes"])
        clean &= "{:?}" not in text and "panic!" not in text
    c.check("every theme comes up in a hundred programs", seen == {name for name, _, _ in THEMES}, str(sorted({name for name, _, _ in THEMES} - seen)))
    c.check("no program of the defaults prints with `{:?}` or ends by a panic", clean)
    for feature in sorted(FEATURES):
        if feature in ("panics", "debug_fmt", "exit_status"):
            continue
        for seed in range(1, 30):
            text, about = generate(seed, feats=defaults - {feature})
            unused &= feature not in about["used"] and by_feature.get(feature) not in about["themes"]
            body = text[text.index("sec_") :] if "sec_" in text else ""
            unused &= not any(word in body for word in WORDS.get(feature, []))
    c.check("a feature that is switched off is not used", unused)

    # This switch swaps one method for another and leaves the rest of a program as it was.
    plain = lambda text: [line for line in text.replace("wrapping_div_euclid", "wrapping_div").replace("wrapping_rem_euclid", "wrapping_rem").split("\n") if not line.startswith("// ")]
    with_euclid, only_swapped = 0, True
    for seed in range(1, 120):
        text = generate(seed)[0]
        without = generate(seed, feats=defaults - {"wrapping_euclid"})[0]
        with_euclid += "wrapping_div_euclid" in text or "wrapping_rem_euclid" in text
        only_swapped &= "wrapping_div_euclid" not in without and "wrapping_rem_euclid" not in without and plain(text) == plain(without)
    c.check("the `wrapping_euclid` feature brings the wrapping Euclidean divisions in", with_euclid > 0)
    c.check("and without it a program differs only in those calls", only_swapped)
    c.check("the `panics` feature ends a program by a panic", all(any(line in generate(seed, feats=defaults | {"panics"})[0] for line in OVERFLOWS + ["panic!", "unwrap()", "xs[", "/ zero", "expect(", "assert!(ck", "text[2..]"]) for seed in range(1, 30)))
    with_debug = sum("{:?}" in generate(seed, feats=defaults | {"debug_fmt"})[0] for seed in range(1, 200))
    c.check("the `debug_fmt` feature brings `{:?}` in", with_debug > 0)


def harness_checks(c):
    seeds = "1..24"
    code, text, records = c.harness("like_rustc", "--seeds", seeds, "--second", fake("like_rustc"), "--stats")
    c.check("a second compiler that is rustc agrees on every program", code == 0 and c.last(text) == "DIFF: 24 programs, 24 agree, 0 differ, 0 rattle-rejects, 0 rustc-rejects, 0 timeouts, 0 crashes", c.last(text))
    c.check("the statistics count the outputs", '"distinct_outputs": 24' in text, text[-400:])
    stamp = os.path.join(c.out, "like_rustc", "results", "1.json")
    before = os.stat(stamp).st_mtime_ns
    code, text, _ = c.harness("like_rustc", "--seeds", "1..26", "--second", fake("like_rustc"))
    c.check("a second run goes on from the first one's results", code == 0 and os.stat(stamp).st_mtime_ns == before and "DIFF: 26 programs, 26 agree" in text, c.last(text))
    code, text, _ = c.harness("like_rustc", "--seeds", seeds, "--second", fake("flips_a_line"))
    c.check("a folder of results is not mixed with another compiler's", code == 2, c.last(text))

    code, text, records = c.harness("flips_a_line", "--seeds", seeds, "--second", fake("flips_a_line"))
    wrong = sorted(name for name, r in records.items() if int(r["checksum"][-2:]) % 3 == 0)
    differ = sorted(name for name, r in records.items() if r["class"] == "DIFFER")
    agree = sum(1 for r in records.values() if r["class"] == "AGREE")
    c.check("a compiler that prints a wrong line is caught on each program that it is wrong about, and on no other", len(records) == 24 and differ == wrong and 0 < len(wrong) < 24 and agree == 24 - len(wrong), "%s against %s" % (differ, wrong))
    c.check("and the run fails", code == 1 and c.last(text) == "DIFF: 24 programs, %d agree, %d differ, 0 rattle-rejects, 0 rustc-rejects, 0 timeouts, 0 crashes" % (agree, len(wrong)), c.last(text))
    kept = os.path.join(c.out, "flips_a_line", "failing", "DIFFER", wrong[0]) if wrong else ""
    c.check("a failing program is kept with both outputs", bool(wrong) and all(os.path.exists(os.path.join(kept, file)) for file in ("main.rs", "reference.out", "second.out", "about.json")))

    yes, no = seeds_with("BTreeMap", 3)
    code, text, records = c.harness("rejects", "--seeds", ",".join(str(s) for s in yes + no), "--second", fake("rejects"))
    right = all(records[str(s)]["class"] == "RATTLE-REJECTS" and "BTreeMap" in records[str(s)]["detail"] for s in yes) and all(records[str(s)]["class"] == "AGREE" for s in no)
    c.check("a compiler that rejects a program is recorded with its error, and the run passes", right and code == 0 and c.last(text) == "DIFF: 6 programs, 3 agree, 0 differ, 3 rattle-rejects, 0 rustc-rejects, 0 timeouts, 0 crashes", c.last(text))

    yes, no = seeds_with("VecDeque", 2)
    code, text, records = c.harness("crashes", "--seeds", ",".join(str(s) for s in yes + no), "--second", fake("crashes"))
    right = all(records[str(s)]["class"] == "CRASH" for s in yes) and all(records[str(s)]["class"] == "AGREE" for s in no)
    c.check("a compiler that dies is a crash, and the run fails", right and code == 1 and c.last(text) == "DIFF: 4 programs, 2 agree, 0 differ, 0 rattle-rejects, 0 rustc-rejects, 0 timeouts, 2 crashes", c.last(text))

    code, text, records = c.harness("rustc_dies", "--seeds", ",".join(str(s) for s in yes + no), "--second", fake("like_rustc"), env={"RUSTC": fake("rustc_dies"), "REAL_RUSTC": os.environ.get("RUSTC", "rustc")})
    right = all(records[str(s)]["class"] == "CRASH" and records[str(s)]["detail"].startswith("rustc died") for s in yes) and all(records[str(s)]["class"] == "AGREE" for s in no)
    c.check("a rustc that dies is a crash too, and no mistake of the generator's", right and code == 1 and c.last(text) == "DIFF: 4 programs, 2 agree, 0 differ, 0 rattle-rejects, 0 rustc-rejects, 0 timeouts, 2 crashes", c.last(text))

    yes, no = seeds_with("BTreeSet", 2)
    code, text, records = c.harness("hangs", "--seeds", ",".join(str(s) for s in yes + no), "--second", fake("hangs"), "--timeout", "3")
    right = all(records[str(s)]["class"] == "TIMEOUT" for s in yes) and all(records[str(s)]["class"] == "AGREE" for s in no)
    c.check("a program that never ends is a timeout, and the run fails", right and code == 1 and c.last(text) == "DIFF: 4 programs, 2 agree, 0 differ, 0 rattle-rejects, 0 rustc-rejects, 2 timeouts, 0 crashes", c.last(text))

    code, text, records = c.harness("inputs", "--inputs", os.path.join(HERE, "selftest", "inputs"), "--second", fake("like_rustc"), "--timeout", "3")
    classes = {name: r["class"] for name, r in records.items()}
    c.check("programs that rustc rejects, or that panic or hang under it, are counted as the generator's mistakes", code == 1 and classes == {"fine": "AGREE", "rejected_by_rustc": "RUSTC-REJECTS", "panics_under_rustc": "RUSTC-REJECTS", "never_ends": "TIMEOUT"}, str(classes))

    code, text, records = c.harness("panics", "--seeds", "1..12", "--second", fake("like_rustc"), "--panics")
    c.check("programs that end by a panic agree when both compilers panic", code == 0 and c.last(text).startswith("DIFF: 12 programs, 12 agree") and all(r["reference_status"] == "panic" for r in records.values()), c.last(text))

    code, text, records = c.harness("matrix", "--seeds", "1..12", "--matrix")
    c.check("rustc agrees with itself at both levels, with and without overflow checks", code == 0 and c.last(text) == "MATRIX: 12 programs, 12 identical, 0 differing, 0 rustc-rejects, 0 timeouts, 0 crashes", c.last(text))
    code, text, records = c.harness("matrix_panics", "--seeds", "1..20", "--matrix", "--panics")
    defaults = {name for name, (on, _) in FEATURES.items() if on}
    overflows = sorted(str(seed) for seed in range(1, 21) if any(line in generate(seed, feats=defaults | {"panics"})[0] for line in OVERFLOWS))
    differ = sorted(name for name, r in records.items() if r["class"] == "DIFFER")
    c.check("and it differs from itself exactly where a program ends by an overflow", code == 1 and differ == overflows and 0 < len(differ) < 20, "%s against %s" % (differ, overflows))


def reducer_checks(c):
    code, text, records = c.harness("miscompiles", "--seeds", "1..16", "--second", fake("miscompiles"))
    differ = sorted(int(name) for name, r in records.items() if r["class"] == "DIFFER")
    c.check("a compiler that adds where it should subtract differs on some programs and not on all", code == 1 and 0 < len(differ) < 16, c.last(text))
    if differ:
        out = os.path.join(c.out, "reduce_differ")
        done = subprocess.run([sys.executable, os.path.join(HERE, "reduce.py"), "--seed", str(differ[0]), "--second", fake("miscompiles"), "--out", out, "--jobs", str(c.jobs)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        reduced = os.path.join(out, "reduced.rs")
        body = open(reduced).read() if os.path.exists(reduced) else ""
        before = generate(differ[0])[0].count("\n")
        c.check("the reducer cuts such a program down to the subtraction", done.returncode == 0 and "wrapping_sub" in body and body.count("\n") <= 30 and body.count("\n") * 3 < before, "%s; %d lines" % (c.last(done.stdout), body.count("\n")))
        folder = os.path.join(c.out, "reduced_inputs")
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        if body:
            shutil.copy(reduced, os.path.join(folder, "reduced.rs"))
        code, text, records = c.harness("reduced", "--inputs", folder, "--second", fake("miscompiles"), "--fresh")
        c.check("and what it leaves still differs", code == 1 and records.get("reduced", {}).get("class") == "DIFFER", c.last(text))
        code, text, records = c.harness("reduced_right", "--inputs", folder, "--second", fake("like_rustc"), "--fresh")
        c.check("and agrees under a compiler that is right", code == 0 and records.get("reduced", {}).get("class") == "AGREE", c.last(text))

    yes, _ = seeds_with("BTreeMap", 1)
    out = os.path.join(c.out, "reduce_rejects")
    done = subprocess.run([sys.executable, os.path.join(HERE, "reduce.py"), "--seed", str(yes[0]), "--second", fake("rejects"), "--out", out, "--jobs", str(c.jobs)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    reduced = os.path.join(out, "reduced.rs")
    body = open(reduced).read() if os.path.exists(reduced) else ""
    c.check("the reducer cuts a rejected program down to what is rejected", done.returncode == 0 and "BTreeMap" in body and body.count("\n") <= 30 and "Features that it needs: " in body, "%s; %d lines" % (c.last(done.stdout), body.count("\n")))
    done = subprocess.run([sys.executable, os.path.join(HERE, "reduce.py"), "--seed", str(yes[0]), "--second", fake("like_rustc"), "--out", out + "_none", "--jobs", str(c.jobs)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c.check("the reducer says so when there is nothing to reduce", done.returncode == 2 and "nothing to reduce" in done.stdout, c.last(done.stdout))


def main(args):
    out = os.path.abspath(args.out)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    c = Checks(out, args.jobs)
    generator_checks(c)
    harness_checks(c)
    reducer_checks(c)
    print("SELF-TEST: %d checks, %d failed" % (c.count, c.failed))
    return 1 if c.failed else 0
