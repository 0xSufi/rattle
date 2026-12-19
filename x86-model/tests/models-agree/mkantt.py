#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Writes the samples as AnTT modules that apply the harness to them.

    ./mkantt.py SAMPLES SOURCE PROJECT CHUNK

PROJECT becomes a copy of the project SOURCE (`antt` here), with the same mounts and with the
samples beside the harness.  Module `Samples<k>` gets CHUNK samples: for each a `Sample`, and the
lists `decodings` and `runnings` whose normal forms `antt nf` prints.  Prints the plan, one line for
each module: its name and the names of its samples, those to run marked with `!`.
"""
import json
import os
import shutil
import sys


def read(path):
    """The samples of a list: name, what to compare, and the other fields as written."""
    samples = []
    for line in open(path):
        words = line.split("#")[0].split()
        if words:
            assert len(words) == 15, line
            samples.append(words)
    return samples


def numeral(word):
    return "0x" + word[2:].upper() if word.startswith("0x") else word


def record(words):
    (name, what, mode, vendor, number, wish, seed, rip, flags, fs, gs, unmapped, pointers, gpr,
     code) = words
    return "record {\n" + "".join("  %s = %s;\n" % field for field in (
        ("wide", "true" if mode == "64" else "false"), ("vendor", "Vendor." + vendor),
        ("number", number), ("wish", "true" if wish == "1" else "false"), ("seed", seed),
        ("rip", numeral(rip)), ("flags", numeral(flags)), ("fsBase", numeral(fs)),
        ("gsBase", numeral(gs)), ("unmapped", numeral(unmapped)),
        ("pointers", numeral(pointers)),
        ("gpr", "[ " + ", ".join(numeral(v) for v in gpr.split(",")) + " ]"),
        ("code", "[ " + ", ".join(
            "%s # 8" % numeral("0x" + code[i:i + 2]) for i in range(0, len(code), 2)) + " ]"),
    )) + "}"


def ident(name):
    return "s_" + name.replace("-", "_")


def module(samples):
    out = ["-- Written by mkantt.py from the list of samples.",
           "use ModelsAgree.Harness.{Decoding, Running, Sample, decoding, running}",
           "use X86.Config.Config.{Vendor}",
           "use X86.Init.{List, [], false, true, ◌#◌, ◌∷◌}", ""]
    for words in samples:
        out += ["%s : Sample" % ident(words[0]), "%s = %s" % (ident(words[0]), record(words)), ""]
    run = [words for words in samples if words[1] == "run"]
    for name, call, chosen in (("decodings", "decoding", samples), ("runnings", "running", run)):
        out += ["%s : List %s" % (name, call.capitalize()),
                "%s = [ %s ]" % (name, ", ".join("%s %s" % (call, ident(w[0])) for w in chosen))
                if chosen else "%s = []" % name, ""]
    return "\n".join(out)


def main():
    path, source, project, chunk = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
    samples = read(path)
    src = os.path.join(project, "ModelsAgree")
    shutil.copytree(os.path.join(source, "ModelsAgree"), src)
    # A mount is a path from the project's folder.
    config = json.load(open(os.path.join(source, "antt-project.json")))
    config["mounts"] = {name: os.path.relpath(os.path.join(source, to), project)
                        for name, to in config["mounts"].items()}
    json.dump(config, open(os.path.join(project, "antt-project.json"), "w"), indent=2)
    lib = open(os.path.join(src, "Lib.antt")).read()
    for k in range(0, len(samples), chunk):
        part = samples[k:k + chunk]
        name = "Samples%03d" % (k // chunk)
        open(os.path.join(src, name + ".antt"), "w").write(module(part))
        lib += "mod %s\n" % name
        print(name, " ".join(w[0] + ("!" if w[1] == "run" else "") for w in part))
    open(os.path.join(src, "Lib.antt"), "w").write(lib)


if __name__ == "__main__":
    main()
