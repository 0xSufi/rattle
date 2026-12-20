# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""A crate's MIR as AnTT's text, for proofs about it."""

load("//bazel:rules.bzl", "CrateInfo")

def _mir_text_impl(ctx):
    crate = ctx.attr.program[CrateInfo]
    printed = ctx.actions.declare_file(ctx.label.name + ".txt")
    arguments = ctx.actions.args().add(ctx.attr.crate).add_all(ctx.attr.functions).add("--").add_all(crate.mir)
    ctx.actions.run_shell(
        command = "\"$@\" > %s" % printed.path,
        arguments = [ctx.executable._tool.path, arguments],
        inputs = crate.mir,
        tools = [ctx.executable._tool],
        outputs = [printed],
        mnemonic = "MirText",
    )
    return [DefaultInfo(files = depset([printed]))]

mir_text = rule(
    doc = "Prints these functions of a crate.",
    implementation = _mir_text_impl,
    attrs = {
        "crate": attr.string(mandatory = True),
        "functions": attr.string_list(mandatory = True),
        "program": attr.label(providers = [CrateInfo], mandatory = True),
        "_tool": attr.label(default = "//tools/mir-text:mir_text", executable = True, cfg = "target"),
    },
)

# One word or bracket a line, since `antt fmt` breaks a module's lines elsewhere.
_COMPARE = """#!/bin/sh
words() {{ sed 's/[][()]/ & /g' "$1" | tr -s '[:space:]' '\\n' | sed '/^$/d'; }}
words {printed} > $TEST_TMPDIR/printed
[ -s $TEST_TMPDIR/printed ] || exit 1
words {module} | tail -n "$(wc -l < $TEST_TMPDIR/printed)" | diff $TEST_TMPDIR/printed -
"""

def _mir_text_test_impl(ctx):
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, _COMPARE.format(
        printed = ctx.file.printed.short_path,
        module = ctx.file.module.short_path,
    ), is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([ctx.file.printed, ctx.file.module]))]

mir_text_test = rule(
    doc = "Checks that a module ends with what a `mir_text` prints, but for its layout.",
    implementation = _mir_text_test_impl,
    attrs = {
        "module": attr.label(allow_single_file = [".antt"], mandatory = True),
        "printed": attr.label(allow_single_file = True, mandatory = True),
    },
    test = True,
)
