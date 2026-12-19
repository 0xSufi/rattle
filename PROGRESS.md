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
| Tests | `ci/rattle-tests.sh tests`, which runs `bazel test --define checked=off //...` | **2 of 4,092 failed**: "Executed 4092 out of 4092 tests: 4090 tests pass and 2 fail locally.", 66m30s, exit 3. The two are `//tools/tracer/tests/relay:relay.baseline_test` and `relay.o3_test`, both at one check, that the thread's share of time has two digits before the point. Run again by hand outside Bazel, from the same build, each passed 3 times of 3. Then `bazel test --define checked=off --local_test_jobs=1 --runs_per_test=3` on the two: "Executed 2 out of 2 tests: 2 tests pass." So they depend on the machine's load. |
| Compiler proofs | `ci/rattle-tests.sh proofs`, which runs `bazel test //compiler:proved //compiler:verdicts` | **Passed**: "Executed 304 out of 307 tests: 307 tests pass.", 53m37s, exit 0 |
| Backlog of open faults | `BACKLOG.md` | Written: 470 entries |

## P1 Foundation

Workflows: `.github/workflows/{antt,lean,rattle-nightly,bootstrap-weekly,release}.yml`. Each only calls
a script under `ci/`, so "passes locally" is a run of that script on the build server.

| Workflow | Command | Result |
|---|---|---|
| `antt.yml` | `ci/antt-gate.sh` | **Passed**: the P0 run above (15m55s, exit 0) |
| `lean.yml` | `ci/lean-build.sh` | **Passed**: "Build completed successfully (1103 jobs)", 4m23s, exit 0 |
| `bootstrap-weekly.yml` | `ci/bootstrap.sh` | **Passed**, by its parts: `./bootstrap.sh`, the `diff` of stages 4 and 5 and the checksum are the P0 run above (149m25s, exit 0). The wrapper itself is run on the final tree. |
| `rattle-nightly.yml` | `ci/rattle-tests.sh tests`, then `proofs` | The P0 runs: `tests` ended with 2 of 4,092 failed on a loaded machine, and both passed when run again alone; `proofs` **passed** (307 of 307). A nightly machine should have no other load. |
| `release.yml` | `ci/bootstrap.sh`, then `ci/release.sh dist` | **Passed**: the script refuses a tree with uncommitted changes (exit 2); with `ALLOW_DIRTY=1` it wrote the archive, MANIFEST and SHA256SUMS (21m37s, exit 0); a second run over the same build gave the same three files byte for byte; and the archive unpacks to the same `rattle`. The recheck before packing is P4's. |

**The pin stays on `nightly-2026-08-15`: the gate does not pass on stable Rust.** Tried on
2026-12-18 with `RUSTUP_TOOLCHAIN=stable` (rustc 1.100.1) over the unmodified tree:

1. `ci/antt-gate.sh` failed after 8m55s at its step "clippy (-D warnings)": one error,
   `needless_range_loop` at `antt/tools/agda2antt/src/emit/decl.rs:2979`.
2. With that one loop allowed (in a scratch copy only), the same step failed after 6m35s with four
   more errors in `antt-elab`: a `.fold` that clippy wants as another method, a guard that returns a
   boolean literal, and two more `needless_range_loop`. Clippy stopped at that crate, so the count
   for the crates above it is not known.
3. Past the lints the gate cannot pass by its own design. Its step on the Miri records
   (`devloop.sh`, "unchanged since Miri last passed them") compares a key that includes
   `rustc --version` (`crates/antt-appendvec/miri.sh`, and the two kernels' scripts). Miri ships
   only with nightly, so under a stable pin the three records are stale and cannot be made again
   with the pinned compiler.
4. `rattle/MODULE.bazel` pins the same nightly, with checksums, for the AnTT that Bazel builds into
   `rattle`. Moving only `antt/rust-toolchain.toml` would have the bootstrap's stage 0 and Bazel
   build AnTT with two different compilers.

A release build of `antt` and `antt-core` does compile on stable with no warning (seen with 1.98.1
during the assessment), so nothing in the code needs nightly; the gate does. The move is specified
as a task in `BACKLOG.md` (TOOL-01).

