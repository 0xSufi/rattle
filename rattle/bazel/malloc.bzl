# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""The environment that the rules run the compiler in."""

# By default libc grows each thread's heap a page at a time, and the threads then queue in the kernel.
# This grows them by 64 MiB, in transparent huge pages, and lets each thread keep more freed blocks.
# TODO(allocator): remove this once the compiler has an allocator of its own.
MALLOC_TUNING = {"GLIBC_TUNABLES": "glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000"}

def compiler_environment(ctx):
    """MALLOC_TUNING, and what the build asks of the compiler's checks. A step gets no other variable.

    `--define=process_memory=15GiB` bounds what the compiler's process may hold while antt checks, in place of nine
    tenths of the machine's memory. `--define=show_kernels=on` has each check end with a line that says on how many
    checks antt's two kernels agreed. The compiler reads both from its environment (README.md).
    """
    environment = dict(MALLOC_TUNING)
    memory = ctx.var.get("process_memory", "")
    if memory:
        environment["RATTLE_PROCESS_MEMORY"] = memory
    shown = ctx.var.get("show_kernels", "off")
    if shown not in ["on", "off"]:
        fail("--define=show_kernels=%s is unknown. The values are: on, off" % shown)
    if shown == "on":
        environment["RATTLE_SHOW_KERNELS"] = "1"
    return environment
