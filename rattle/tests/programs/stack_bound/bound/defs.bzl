# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""A test that broken variants of an antt library are refused."""

load("//bazel:antt.bzl", "AnttLibraryInfo")

def _refusals_test_impl(ctx):
    info = ctx.attr.library[AnttLibraryInfo]
    passed = ctx.actions.declare_file(ctx.label.name + ".passed")
    arguments = ctx.actions.args()
    arguments.add_all([ctx.executable._antt, ctx.file._lay_out, info.folder, passed])
    arguments.add_all(info.layout)
    arguments.add("--")
    arguments.add_all(info.checked, expand_directories = False)
    ctx.actions.run(
        executable = ctx.executable._refusals,
        arguments = [arguments],
        inputs = depset(transitive = [info.sources, info.checked]),
        tools = [ctx.executable._antt, ctx.file._lay_out],
        outputs = [passed],
        use_default_shell_env = True,
        mnemonic = "AnttRefusals",
    )
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, "#!/bin/sh\ncat %s\n" % passed.short_path, is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([passed]))]

refusals_test = rule(
    doc = "Passes if `refusals.sh` does on the library.",
    implementation = _refusals_test_impl,
    attrs = {
        "library": attr.label(providers = [AnttLibraryInfo], mandatory = True),
        "_antt": attr.label(default = "@antt_src//:antt", executable = True, cfg = "target"),
        "_lay_out": attr.label(default = "//bazel:lay_out.sh", allow_single_file = True),
        "_refusals": attr.label(default = ":refusals.sh", allow_single_file = True, executable = True, cfg = "exec"),
    },
    test = True,
)
