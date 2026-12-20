# Continuous integration

The workflows in `.github/workflows` only call the scripts here, so each check runs the same way on a
runner and by hand. Run them from anywhere; each moves to the repository's root.

| Script | What it runs | When | Roughly |
|---|---|---|---|
| `antt-gate.sh` | AnTT's gate, `antt/devloop.sh --landing`, checking the formatting and lock instead of rewriting them. `--kernel` adds the steps for a change to a kernel, and `--whole` runs everything. | Every change under `antt/` | 16 minutes on 32 cores (about 4.5 core-hours); 25 GB of disk |
| `lean-build.sh` | `lake build` of the x86 model, the runner and the demo compiler. With `ANTT_HOME` set, also checks the AnTT copies of the model. | Every change under `x86-model/` | 12 core-minutes |
| `bootstrap.sh` | The compiler's bootstrap from source, which fails unless its last two builds are equal byte for byte. Prints the result's checksum. | Weekly | 4 to 6 hours on 12 cores; 32 GiB |
| `rattle-tests.sh` | `bazel test --define checked=off //...` and `bazel test //compiler:proved //compiler:verdicts`, with the compiler in `rattle/build/rattle`. | Nightly | 135 minutes on 12 cores; 32 GiB, 100 GB of disk |
| `recheck.sh` | Rechecks the proofs of the compiler `verified` with AnTT alone and both kernels (`KERNEL=both`), and builds it from the MIR that was proved: the commands of `rattle/bootstrap/recheck/README.md`. | A release | As long as the bootstrap's first stage, then 35 minutes on 16 cores; 41 GB |
| `release.sh` | Packs `rattle`, `antt` and `antt-core` into one archive with a manifest and SHA-256 sums. `RECHECK=1` first runs `recheck.sh`. | A release | About five hours more with `RECHECK=1` (5h14m on the build server); 41 GB |

## The runner

The gate, the bootstrap and Rattle's tests are too large for a hosted runner. Their jobs ask for a
self-hosted one with the labels `self-hosted, linux, x64, rattle-large`:

- x86-64 Linux with AVX2. The tests of the AVX-512 code need a processor that has it.
- 32 GiB of memory, 41 GB for a release, and 150 GB of free disk.
- gcc, git, python3, curl, `prlimit`, [rustup](https://rustup.rs), [elan](https://github.com/leanprover/elan)
  and [Bazelisk](https://bazel.build/install/bazelisk) installed as `bazel`.
- **GNU coreutils and GNU Awk, first on `PATH`.** The build scripts use options that uutils and
  mawk lack or read differently. On Ubuntu 25.10 and later, where `ls` is uutils, link the
  `gnu`-prefixed tools of the package `gnu-coreutils` under their usual names in a folder ahead of
  `/usr/bin`, and install `gawk`. The scripts refuse to start otherwise.
- A sandbox or a disposable machine: the tests run unverified programs.

The Lean build runs on a hosted runner.

## What we found on a new machine

- **A piped core handler breaks tests that time a crash.** Where `/proc/sys/kernel/core_pattern`
  starts with `|` (apport, systemd-coredump), every process that dies by a signal waits for the
  handler, and `ulimit -c 0` does not stop that. `tools/nesting-floor/floor.py --cases` then fails
  with "did not end in 1 seconds". `antt-gate.sh` runs the gate under `prlimit --core=1`, which is
  the kernel's own sign for "no dump" to a piped handler.
- **Keep caches off a small home folder.** Set `RUSTUP_HOME`, `CARGO_HOME`, `ELAN_HOME`,
  `BAZELISK_HOME` and `XDG_CACHE_HOME`, and give Bazel its folder with
  `startup --output_user_root=...` in `rattle/user.bazelrc`, which git ignores.

## Actions that the workflows use

`actions/checkout` and `actions/upload-artifact`, by major version. Pin them to commit hashes
before the repository takes changes from people you don't know. The nightly job fetches the
compiler with `gh`, which the runner has, and checks it against its recorded checksum.
