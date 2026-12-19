# Progress on the production plan

Branch `prod-hardening`. Each exit check is logged here with its command and result.

## Where the checks run

The owner's desktop has a standing rule against build processes, so every build and test below ran
on a separate build server over ssh: 128 threads (AMD EPYC 7532: AVX2, no AVX-512), 499 GB of
memory, Ubuntu 25.10, Linux 6.17. The branch and its commits stay in this checkout; the server gets
a copy of the working tree by rsync. The server is shared, so jobs run under `nice` on a fixed set
of cores, and times below are slower than on an idle machine.

What that machine needed before anything passed (now written down in `ci/README.md`):

- GNU coreutils and GNU awk first on `PATH`. Its defaults are uutils and mawk.
- A core-dump limit of 1 byte around the AnTT gate (`prlimit --core=1`). Its crash handler is a
  pipe, which `ulimit -c 0` does not stop, and with it the gate's first run failed after 67 s at
  `tools/nesting-floor/floor.py --cases` ("did not end in 1 seconds", twice).
- All toolchains and caches under one folder on a large disk: Bazel's output root, rustup, cargo,
  elan and the temporary folder.

One slip on the server, found and undone the same hour: two builds started inside `tmux` without
the environment file, so rustup put the pinned nightly (614 MB) and cargo six crates (about 5 MB)
into the home folder on that machine's full system disk, where nothing was meant to be written. A
tmux session takes its environment from the tmux server, not from the ssh command that made it.
Both were removed (`rustup toolchain uninstall`, and the six crates by name), every job now sources
the environment file inside its tmux command, and no result below came from those two builds'
toolchain being elsewhere: it was the same compiler version.

Earlier, during the assessment and before the desktop's rule was known, four runs were made on the
desktop: an AnTT release build, `lake build` in `x86-model`, a check of the Mathlib library and
CPython on the x86 model. The owner was told. No result below rests on them.

## P0 Baseline

All on the unmodified tree of commit `3237c1496`, 2026-12-18.

| Check | Command | Result |
|---|---|---|
| Bazelisk installed | `bazel --version` (Bazelisk, resolving `rattle/.bazelversion`) | Bazel 9.3.1 |
| Lean model builds | `lake build` in `x86-model` | **Passed**: "Build completed successfully (1103 jobs)", 3m06s on 32 cores, exit 0 |
| AnTT gate | `ci/antt-gate.sh`, which runs `FMT_CHECK=1 ./devloop.sh --landing` in `antt` | **Passed** on the second run: "devloop green — LANDING RUN", 15m55s on 32 cores, exit 0. The first run failed for the machine's crash handler (above), not for the tree. |
| Compiler bootstrap, stages 4 and 5 equal | `./bootstrap.sh` in `rattle`, then `diff --recursive --brief build/stage4 build/stage5` | **Passed**: "Stages 4 and 5 are equal. The compiler is build/rattle, and no theorem covers it.", 149m25s on 96 cores (24 core-hours), exit 0; the `diff` printed nothing. `sha256sum build/rattle`: `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0` |
| Tests | `ci/rattle-tests.sh tests`, which runs `bazel test --define checked=off //...` | **2 of 4,092 failed**: "Executed 4092 out of 4092 tests: 4090 tests pass and 2 fail locally.", 66m30s, exit 3. The two are `//tools/tracer/tests/relay:relay.baseline_test` and `relay.o3_test`, both at one check, that the thread's share of time has two digits before the point. Run again by hand outside Bazel, from the same build, each passed 3 times of 3, so they depend on the machine's load. |
| Compiler proofs | `ci/rattle-tests.sh proofs`, which runs `bazel test //compiler:proved //compiler:verdicts` | **Passed**: "Executed 304 out of 307 tests: 307 tests pass.", 53m37s, exit 0 |
| Backlog of open faults | `BACKLOG.md` | Written: 470 entries |

