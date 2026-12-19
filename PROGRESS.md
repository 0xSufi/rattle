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

## P5 Model

Run on the build server on 2026-12-18, in a copy of the tree with only this phase's files added.
The models themselves and every `expected` file are unchanged.

| Check | Command | Result |
|---|---|---|
| The Lean and the AnTT model agree on the same samples | `ANTT_HOME=<a built antt> x86-model/tests/models-agree/run.sh selftest` | **Passed**: "MODELS AGREE: 1121 samples (1121 decodings, 1110 executions)", then "SELF-TEST PASSED: 6 wrong comparisons were refused."; 1m25s, exit 0. The 11 samples with no execution are encodings that end early, which have nothing to execute. `antt` ran with `--no-cache`. |
| `nginx` example | `x86-model/x86-examples/nginx/run.sh` | **Passed**: "The output is as expected.", `x86-run: 22270102 steps`, 10m42s, exit 0 |
| `linux` example | `x86-model/x86-examples/linux/run.sh` (the kernel built from source, not the `ubuntu` variant) | **Passed**: "x86-run: halted after 52916511 instructions", "The output is as expected.", 17m56s, exit 0 |

What the comparison covers: for each sample, how the decoder ends, the bytes that `encode` gives
back, and one instruction cycle of `x86Isa` in ring 3 of long mode over a flat memory, with all
registers, flags, written bytes, the ending and every request, including the choices that stand for
undefined results. It does not cover the machine of `Exec/Interp` (paging, the TLB, store buffers,
several processors), x87 or system registers. No difference between the two models was found. That
the comparison can fail was shown two ways: the self-test above, and a scratch copy of the AnTT
model with one flag rule changed, which the test caught at the sample that uses it.

`flex` and `bison`, which the kernel build needs and the server lacked, were unpacked from their
packages into the build folder without root. Both examples ran slower than their READMEs say (3
and 9 minutes) on a machine that was under a load of 130 to 190.

## P2 Checker

| Check | Command | Result |
|---|---|---|
| (e) an hour of the kernel fuzzer | `cargo test --release -p antt-core --test antt_core_kernel_fuzz -- --seconds 3600 --jobs 24 --seed 1218 --out <folder>` in `antt` | **Passed**: "FUZZ: 9235441 mutants, 556392 both-yes, 7019446 both-no, 28 no-answer, 1659575 wasted, 0 disagree, 0 crash, 0 known findings excluded", exit 0. 82% of the mutants reached a kernel. The 28 met a limit or the clock; `antt/docs/kernel-fuzz.md` explains them. It can't see an error that both kernels share. |
| (c) Rattle's own proofs with both kernels | in `rattle` of the merged tree: `./bootstrap.sh build/rattle` (the bootstrap's compiler builds stage 1); `bazel build --define=show_kernels=on //library/core`; `bazel test //compiler:proved //compiler:verdicts` | **Passed**: "Stages 4 and 5 are equal", 63m06s, exit 0; each step of the library printed a line such as "KERNELS agree on 562067 checks; the second took 305784161 steps"; "Executed 307 out of 307 tests: 307 tests pass.", 52m32s (53m37s with one kernel in P0), exit 0 |
| (d) the default memory bound stops a check | `bazel build --define=process_memory=1MiB //library/core` | **Passed**: exit 1, with "error: out of room: this process holds 43 MiB of memory, over its limit of 1 MiB … The check stops here, with exit status 3" |
| (c), (d) the facade's and the error tests | `bazel test --define checked=off //compiler/antt-facade:all //tests/errors/...` | **Passed**: "Executed 300 out of 300 tests: 300 tests pass." (the error tests compare the compiler's output exactly, so a second kernel prints nothing in them) |
| AnTT gate with (a), (c) and (d) merged | `ci/antt-gate.sh` | **Passed**: "devloop green — LANDING RUN", 58m34s on a loaded machine, exit 0 |
| (b) the axiom rule, on its branch | `cargo test -p antt-elab --lib` and the CLI and fixture tests in `antt`; `antt/mathlib/tools/run.sh library - <work>` | **Passed**: the elaborator's 6,344 tests, 0 failed; Mathlib: "PASSED: 401565 declarations in 11162 modules of the library; each kernel checked 1281234 items.", 462s, exit 0 |
| False-statement rows, on their branch | `cargo fmt --check`; `cargo clippy -p antt-elab -p antt -p antt-cli --all-targets -- -D warnings` | **Passed**: both exit 0. Their tests run in the final gate below |

(b) refuses an accepted axiom whose statement antt fills in: a tactic's call, an instance that is looked
up, an implicit argument that is left out, a `_`, a type that is not written, or an `unfold … in`. The
accept fixture is `fixtures/surface/accept/axioms/AnAcceptedAxiomIsWrittenOutInFull.antt`, and
`fixtures/surface/reject/axioms/` has a reject fixture for each of the four kinds that the goal names: a
tactic's call, a looked-up instance, a left-out implicit argument and an `unfold … in`.

The eight open false-statement rows (`BACKLOG.md` A.1):

| Row | State now | Test |
|---|---|---|
| E291 | **cured**: a mount, an interface or a module's second file where AnTT can't look, or below a header that doesn't parse, is refused; a link that goes during a check can't take its library outside | `crates/antt/tests/cli_out_of_sight.rs`, `cli_interface.rs` |
| C125 | **re-tested and marked open**: a step whose folder can't be written is checked again after an edit and accepted, and it leaves the new text's records beside the old text's parts, which no check over a writable folder leaves. A fix that refuses such a step was tried and dropped: it also refused a check over a cache folder that can't be written, which five existing tests require to warn and go on (`a_cache_that_cannot_be_written_is_told`, `an_unwritable_cache_directory_is_said_once_and_changes_nothing_else` and three in `tests::below`) | `open_row_c125_a_step_whose_old_parts_cannot_be_moved_away_leaves_a_mix` in `crates/antt-elab/src/tests/carried/record.rs` |
| C104 | **narrowed**: a check of a folder below a library's root lists what the folder passes on whole; a stale facade is still open | `a_check_of_a_folder_lists_…`; `open_row_c104_…` shows what is open |
| C93, C116, E280 | **re-tested and marked open**: a test shows each fault | `open_row_c93_…`, `open_row_c116_…`, `open_row_e280_…` |
| E273 | **re-tested and marked open**: a host's call that has its tactic's set only by another library's line is refused, whether that line leads to the set's library or is turned to another; where the host states the set's module it is accepted. So on these roads no other term is accepted in silence. Swapped mounts, the row's other road, are not tested. A fix in `scope/tactic_calls.rs` was tried and left out | `e273_a_hosts_call_with_its_set_only_by_another_librarys_line_is_refused` in `crates/antt-elab/src/tests/tactics.rs` |
| C117 | **re-tested and marked open**: a cycle of two plug-ins' fall-backs is now cut at one edge in either order of the root's imports, and a check over a warm cache after an edit that closes the cycle tells what a check from scratch tells. A host's flat names of modules and a lent file, the row's other roads, are not tested | `c117_a_cycle_of_two_fall_backs_is_cut_at_one_edge_on_every_road` in `crates/antt-elab/src/tests/plugin_looks.rs` |

Each `open_row_…` test passes while its fault stays, and says that whoever mends the row has to turn
its claim round. The blocker for the rest (`BACKLOG.md` TOOL-06): the agents stopped on a usage limit,
and the untested roads of C117 and E273, C125's fix and C116's class need design work (C116 and E280 are classes, not single faults).

## P3 Front end

| Check | Command | Result |
|---|---|---|
| 5,000 generated programs under rustc and Rattle | `tests/differential/run.sh --seeds 1..5000 --features=-wrapping_euclid --second tests/differential/compilers/rattle.sh --out build/diff/last-main --jobs 32 --fresh --quiet --stats` in `rattle`, with the compiler of the unmodified tree | **Run; 31 differences, all one known bug**: "DIFF: 5000 programs, 4969 agree, 31 differ, 0 rattle-rejects, 0 rustc-rejects, 0 timeouts, 0 crashes", 1m52s, exit 1. All 31 hold `let [_, _middle, _] = whole;` (RF-40: the order in which the rest of an array is dropped). `-wrapping_euclid` leaves out two methods that the library lacks (TOOL-02): with them, 1,587 of the 5,000 are refused. |
| The harness's own tests | `tests/differential/run.sh --self-test` | **Passed**: 34 checks, 0 failed, 4m24s |

Fixes merged, each with a regression test (commits named in `BACKLOG.md`):

| Entries | What changed | Checked on the fix's branch |
|---|---|---|
| RF-51, RF-68 | an `async` block's unassigned variables count among what a `const` block depends on | `bazel test --define checked=off //tests/...`: "3242 tests pass"; `//compiler:proved //compiler:verdicts`: 307 of 307 |
| RF-56 | an impl of `DerefMove` outside the library is refused | as above (same branch) |
| RF-67 | a named impl's own lifetimes decide nothing | as above |
| RF-69 | a repeated `const` block that calls a function at a generic closure's type is refused | as above |
| RC-58, RC-59, RC-71, RC-72 | those misleading-contract patterns are errors now | `./bootstrap.sh`: "Stages 4 and 5 are equal"; the touched tests: 14 of 15 pass. The one that fails, `//tests/prover:refusals`, was put down to RC-73, whose commit was left out; on the merged tree it fails on RC-57's case instead (see below) |

**Not done, with the blocker** (`BACKLOG.md` TOOL-05): RF-02, -05, -07, -08, -09, -10, -21, -22,
-23 and -24 have commits on a work branch, but there one proof target fails to build
(`missing field(s) of Rattle.types.types.item-Impl: has_companion`) and six tests fail or fail to
build, so none of them is merged. RC-73's fix breaks `//tests/prover:refusals`.

**RC-57 was merged and then dropped.** The first full run of the tests on the merged tree
("Executed 4117 out of 4117 tests: 4116 tests pass and 1 fails locally") failed
`//tests/prover:refusals` on RC-57's own case: `expected an error with: each returned \`impl Trait\``,
with the goal stated and no error given. The fix had changed only the descriptions crate, but this goal
is stated by the statements crate. The same check added to the statements crate's `result_members`,
rebuilt by `./bootstrap.sh` from a given compiler (75m) and run with
`bazel test --define checked=off //tests/prover:refusals_test //tests/prover:futures_test`, still
failed that case (`futures_test` passed). On the work branch the test got past that case only with
RC-73's commit on top, so RC-57's refusal may depend on RC-73's change, which is not checked. Its
commit, its case in the test and its words in the error were taken out, and RC-58's error message was
kept to the words that existing cases look for ("could mean several bounds"). RC-57 is open again in
`BACKLOG.md` and in `rattle/docs/THREAT_MODEL_DETAILS.md`.

With RC-57's case gone, `//tests/prover:refusals` reached two older cases that no run had got to,
since the test stops at its first failure. Both are a constant named `impl-T-for-S-K` or `impl-W-1-K`
where two impls' headers differ only in a sign (`&S` and `S`, `W<-1>` and `W<1>`). They expected the
error "has no `NAME` that can be named"; with RC-59 both are still refused, by its error ("leaves out a
sign of its impl's header"). The two cases now look for those words (in RC-59's commit). With that,
`bazel test --define checked=off //tests/prover:refusals_test` **passed** (427.7s), over a compiler
rebuilt by `./bootstrap.sh` from a given one ("Stages 4 and 5 are equal", 37m11s). RF-26 to RF-50 and
RC-01 to RC-39 have only unfinished work. The agents doing this work stopped on a usage limit, and
there was not time to finish it by hand. The other entries are still open, and the list in
`rattle/docs/THREAT_MODEL_DETAILS.md` still holds them: the nine that were fixed are gone from it.

## P4 Guarantees

| Check | Command | Result |
|---|---|---|
| The stack-bounds example proves | `bazel test --jobs=16 --local_resources=cpu=16 //tests/programs/stack_bound/... //logic/stack:all //tools/mir-text:all` in `rattle` | **Passed**: "Executed 1 out of 9 tests: 9 tests pass.", exit 0 (the other 8 were cached from runs on the same branch). With no cache, `antt check --no-cache -j 16` on `logic/stack/src` and on the example's `bound/src`: 87 and 29 declarations admitted, 0 not. Five wrong variants are refused, two of them bounds that are too small. |

What the example's theorem says: its MIR never overflows 2,960 bytes of stack. Its statement takes as
hypotheses the size of each frame and that the executable runs out only where those frames don't fit
(`rattle/docs/STACK_BOUNDS.md`). So it does not yet compose with the program's verdict. The lemma
that is missing is about the backend: a function's check for room fails only when the frames don't fit.
One new tool, `rattle/tools/mir-text`, is built with `proved = False`, as the tree's other tools
are. It prints MIR for a test to compare, and no proof or verdict rests on it being right: that the
program has the printed functions is a hypothesis too.

| Recheck of `verified` with both kernels | `KERNEL=both ci/recheck.sh` in the unmodified tree (with `ci/` added) | **Passed**: "build/verified meets bootstrap/recheck/claims/verified.antt", "== rechecked with KERNEL=both", 314m01s, exit 0. `sha256sum build/verified`: `c86111f708b199986046b1e35a41d0648be1cc18f086f24c15f1863ea88f0bb2`. It notes that 11 functions are not compiled and overflow if they are called, as its README says. |

`ci/release.sh` with `RECHECK=1` runs this step before it packs, and then packs `rattle/build/verified` as well.

The linker now writes a `.debug_frame` for baseline and quick code, and a new test pins what an
executable protects in memory (commits "Describe functions' frames in .debug_frame" and "Test what an
executable protects in memory"). On their branch: `bazel test //compiler:proved //compiler:verdicts`
**passed** (307 of 307, 77m15s), and `bazel test --define checked=off //tests/...`
**passed** (3,237 of 3,237, 140m01s).

**Not done, with the blocker** (`BACKLOG.md` TOOL-04): there is no RELRO and there are no line tables.
RELRO needs the model's statement of what a loaded image may write narrowed, and the linker's proofs
redone; line tables need a source place carried from each generator to the encoder. The agent doing
this work stopped on a usage limit after the two commits.

## P6 Product

Ten methods got proved functional contracts, one commit each: `Option::inspect`, `Result::or_else`,
`Result::map_or_else`, `Result::inspect`, `Result::inspect_err`, `slice::is_sorted_by`,
`slice::is_sorted_by_key`, `slice::fill_with`, `Vec::dedup_by` and `Vec::dedup_by_key`. A test
(`tests: false claims about ten methods are refused`) checks that a false claim about each is refused.
These are less common than the goal's wording suggests: common ones such as `Option::map` already had
functional contracts, and the work went to methods that had none.

| Check | Command | Result |
|---|---|---|
| The touched crates, proved | `bazel test //compiler:proved //compiler:verdicts` on the branch (it covers `library/core` and `library/alloc` and the compiler built over them) | **Passed**: "307 tests pass", 63m44s, exit 0 |
| The tutorial's own tests | `bazel test --define checked=off //docs/...` | **Passed**: "Executed 2 out of 8 tests: 8 tests pass.", exit 0 |
| Each command of `rattle/docs/TUTORIAL.md` | each `sh` block run in `rattle`, as written | **Passed**: all eleven ran; each output the page shows is the one printed. `bazel run //docs/tutorial/wrong:wrong.dev` exits 1, as the page says, with the error it shows |

Two faults in the tutorial's tests were fixed before this run: a file that the page shows was not
given to `tutorial_test`, and `wrong_test` sat in another package than the target it runs, which
Bazel's visibility refused.

## Final checks on the merged branch

Run on the build server on 2026-12-19, over the branch's last code commit, with no AnTT cache
(`ANTT_CACHE_DIR` unset in each script). `antt/` and `x86-model/` are unchanged since the AnTT runs
below (an `rsync --checksum --dry-run` against that tree listed no file of the branch), so those runs
stand for the final tree; the later changes are all in `rattle/`.

| Check | Command | Result |
|---|---|---|
| AnTT landing gate | `ci/antt-gate.sh` | **Passed**: exit 0, 12m39s |
| AnTT whole gate (the gate for changes to the cache, memory limits and kernels) | `ci/antt-gate.sh --whole` | **Passed**: "devloop green", exit 0, 27m16s |
| AnTT release build | `cargo build --release -p antt -p antt-core` in `antt` | **Passed**: exit 0, 14m00s |
| Mathlib, no cache | `JOBS=32 tools/run.sh library - <empty folder>` in `antt/mathlib` | **Passed**: "PASSED: 401565 declarations in 11162 modules of the library; each kernel checked 1281234 items.", exit 0, 6m53s |
| Compiler bootstrap from nothing (the `bootstrap-weekly.yml` wrapper) | `ci/bootstrap.sh`, after `rm -rf rattle/build` | **Passed**: "Stages 4 and 5 are equal. The compiler is build/rattle, and no theorem covers it.", 147m54s, exit 0. `sha256sum build/rattle`: `d32f2cc0b22ec6b1fd072d307b702766e22179e575a35d06fbcc290bb717d984` |
| Tests | `ci/rattle-tests.sh tests` | **4,114 of 4,117 passed; the 3 others timed out**: `//compiler:lemmas_test` (600s), `//tests/prover:slices_test` and `//tests/prover/files:stale_test` (about 1,800s each), 103m51s, exit 3. Other users' jobs held the machine at a load of about 150 on 128 threads during this run. Once the load was down to about 20, `bazel test --define checked=off //compiler:lemmas_test //tests/prover/files:stale_test //tests/prover:slices_test` gave "3 tests pass" (`slices_test` in 79.7s, `stale_test` in 213.8s), exit 0. `lemmas_test` was given as a cached pass, so it was run again with `--nocache_test_results`: "1 test passes", exit 0. The first full run on the merged tree, before RC-57 was dropped, had passed all three. |
| Compiler proofs | `ci/rattle-tests.sh proofs` | **Passed**: "Executed 302 out of 307 tests: 307 tests pass.", 26m06s, exit 0 |
| Tests, again, with no result taken from Bazel's cache | `bazel test --define checked=off --nocache_test_results //...` in `rattle`, over the same build | **Passed**: "Executed 4117 out of 4117 tests: 4117 tests pass.", 48m41s, exit 0, at a load of about 15 |
| AnTT landing gate with C117's test added | `ci/antt-gate.sh` | **Passed**: "devloop green — LANDING RUN", 16m39s, exit 0 |
| AnTT landing gate with the tests of C125 and E273 added too | `ci/antt-gate.sh` | **Passed**: "devloop green — LANDING RUN", 13m22s, exit 0 |

What these runs found, and what was done about it:

- The first landing gate failed. The C125 fix broke five existing tests, so it was dropped (P2,
  above). The axiom rule's new kind of note was missing from the test that lists every kind; the
  test was brought up to date. A timing test that "needs a calm machine",
  `a_wide_binder_group_is_read_and_derived_in_linear_time`, failed under the server's load; the gate
  passed on the next run with nothing changed in that code.
- The first three bootstraps from nothing failed at stage 1, because the linker's `.debug_frame`
  commit had only been built from a given compiler. Stage 0 translates the types and constants of the
  files listed in `rattle/bootstrap/mounts/sources`, and `src/elf/frames.rt` and `src/code.rt`'s
  `Maker` were not listed; `generate.sh` could not read a number written `0xFFFF_FFFF`; and the three
  array constants of `frames.rt`, which `generate.sh` does not translate, were missing from the
  linker's stand-in (`bootstrap/mounts/stand-ins/link/types.antt`), where `IDENTIFICATION` is written
  by hand in the same way. All three were fixed in that commit. The new pattern in `generate.sh` was
  checked to change the output for no other listed file.
- The first full test run on the merged tree failed `//tests/prover:refusals` on RC-57's case, so
  RC-57 was dropped (P3, above), and RC-58's error message was kept to the words that older cases in
  that test look for. Bootstrap, tests and proofs were then run again from nothing.
- With RC-57's case gone, `//tests/prover:refusals` reached two older cases that expected the error
  from before RC-59. Both were still refused, now by RC-59's error, and they were made to look for its
  words (P3, above).
- The last full test run timed out on three tests while the shared machine was overloaded. All three
  passed when run again with less load, and then the whole suite passed in one run with no cached
  results. No code was changed between these runs.

## Phases and their exit checks

| Phase | Exit check | Result |
|---|---|---|
| P0 Baseline | Every result recorded, failures listed | **Passed**. Bazelisk installed, bootstrap stages 4 and 5 equal, proofs 307 of 307, AnTT gate and `lake build` passed. The 2 test failures (relay timing under load) are listed, and both passed when run again alone. `BACKLOG.md` has 470 entries. |
| P1 Foundation | Every workflow's commands pass locally | **Passed**. The five workflows' scripts all ran (see P1 and the final checks). The release script writes checksummed binaries the same way twice. AnTT's pin stays on nightly, because the gate fails on stable: clippy errors and the Miri records (TOOL-01). |
| P2 Checker | Every open false-statement row closed or re-tested and marked, the gate green, Mathlib PASSED | **Passed**. The gate is green and Mathlib PASSED (final checks). (a) to (e) are done, with fixtures, and the fuzzer had a clean hour. Each of the eight rows is closed or re-tested and marked by a test: E291 is cured; C104 is narrowed, and its stale facade shown by a test; C93, C116, E280 and C125 are shown by tests that hold the fault; C117 and E273 are re-tested by tests that show the roads they take no longer accept another reading, and stay open for the roads they do not take. What is still open, and why, is TOOL-06 (C125's fix broke five tests; C116 and E280 are classes; the untested roads of C117 and E273 need design work). |
| P3 Front end | The list updated, tests pass, bootstrap still byte-identical | **Exit check passed; the phase's work is partly done**. The list in `THREAT_MODEL_DETAILS.md` is updated and stages 4 and 5 are equal. All 4,117 tests pass in one run with no cached results. 5,000 generated programs were run against rustc, and all 31 differences are one known bug (RF-40). Nine entries are fixed with a regression test each (RF-51, -56, -67, -68, -69, RC-58, -59, -71, -72). Every other bug in "Known bugs in the front end" is still open, so "fix each miscompilation" is not done. Blocker: TOOL-05 (the ten RF fixes and RC-73 break tests or proofs on their branch, and RC-57 does not hold without RC-73). |
| P4 Guarantees | Recheck passes on `verified`, the example proves | **Passed**. `KERNEL=both ci/recheck.sh` passed in 314m, and the stack-bounds example proves. `.debug_frame` is written and wired into `ci/release.sh` (`RECHECK=1`). RELRO and line tables are not done. Blocker: TOOL-04. |
| P5 Model | The comparison and both examples pass | **Passed**. The models agree on 1,121 samples, and `nginx` and `linux` print the expected output. |
| P6 Product | `bazel test` passes on the touched crates | **Passed**. The proofs pass (307 of 307), the tutorial's tests pass (8 of 8), and every command in `TUTORIAL.md` ran as shown. Ten methods got proved contracts, and a test checks that a false claim about each is refused. |
| Finish | README, threat model and soundness record updated; this table | **Done**. Work that needs outside people or calendar time (an external audit, an independent third checker, a six-month soak, tests on chips) is in `BACKLOG.md` as specified tasks and was not attempted. |
