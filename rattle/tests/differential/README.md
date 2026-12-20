# Differential tests against rustc

A file of the [Rust dialect](../dialect/README.md) should do under Rattle what it does under rustc. This folder makes small programs that both compilers should accept, builds each with both, runs both, and compares what they print and how they end.

| File | What it is |
|---|---|
| `generate.py`, `generator/` | Writes the program of a seed |
| `run.sh`, `differential.py` | Builds and runs each program both ways, and counts |
| `reduce.py` | Cuts a failing program down to a small one that fails the same way |
| `selftest.py`, `fakes/`, `selftest/` | Checks the harness with second compilers that are wrong on purpose |
| `compilers/rattle.sh` | How the harness calls Rattle |
| `cases/` | Reduced programs that once differed, each with the bug it shows |

It is a script to run by hand, and no Bazel target. It needs a `rustc` and a `python3` on the host, and `bazel test //...` must not depend on either.

## Running it

```sh
cd rattle
bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
export RATTLE=$PWD/build/rattle RATTLE_LIBRARY=$PWD/bazel-bin/library
tests/differential/run.sh --seeds 1..5000 --second tests/differential/compilers/rattle.sh --out /tmp/diff --jobs 16
```

`run.sh` uses the stable toolchain's rustc if rustup is there, and otherwise the `rustc` on the path. Set `RUSTC` to choose another. `--seeds A..B` includes both ends. A second run with the same `--out` and settings goes on from the first one's results, and `--fresh` forgets them.

The second compiler is any program that is called as `SECOND main.rs main` and writes the executable `main`, or fails with its errors on the standard error. `compilers/rattle.sh` builds one `.rs` file with `rattle build --unproved`, against the library's interfaces in `$RATTLE_LIBRARY`. Such a build proves nothing, which is what is wanted here: the question is what the front end and the back end make of the program, and not whether it has proofs.

Other ways to run it:

| Command | What it does |
|---|---|
| `run.sh --seeds 1..5000 --second none --out DIR --stats` | Checks the generator alone: rustc has to accept and run every program. Prints how the programs are spread |
| `run.sh --seeds 1..200 --matrix --out DIR` | Compares rustc with itself, at `-O0` and `-O3`, with and without overflow checks |
| `run.sh --inputs tests/differential/cases --second ... --out DIR` | Checks the `.rs` files of a folder in place of generated programs |
| `run.sh --self-test --out DIR` | Checks the harness, the generator and the reducer |
| `generate.py --seed 7` | Prints one program. `--list-features` prints the switches |
| `reduce.py --seed 7 --second ... --out DIR` | Reduces the program of a seed. `--input FILE` reduces a file |

## Reading a result

Each program falls in one class.

| Class | Meaning | Fails the run |
|---|---|---|
| `AGREE` | Both programs print the same bytes and end with the same status | no |
| `DIFFER` | They print different bytes or end differently | yes |
| `RATTLE-REJECTS` | rustc accepts the program and the second compiler reports errors | no |
| `RUSTC-REJECTS` | rustc reports errors, or its program panics or dies. This is a mistake of the generator's | yes |
| `TIMEOUT` | A compiler or a program ran out of time. Every generated program ends, so this is a mistake too | yes |
| `CRASH` | A compiler died by a signal or an internal error, in place of reporting errors. The detail starts with `rustc died` if it was rustc | yes |

A program from the second compiler that dies by a signal is a `DIFFER`, since the program from rustc didn't. The standard error of a program is kept and not compared.

The last line of a run is for a machine to read:

```
DIFF: 5000 programs, 4990 agree, 3 differ, 7 rattle-rejects, 0 rustc-rejects, 0 timeouts, 0 crashes
```

Before it, each kind of failure is listed with its count and a few of its programs. Failures of one class count as one kind when the first error is the same but for names and numbers.

| In `--out` | What it holds |
|---|---|
| `results/SEED.json` | The class, what was said, what the program is made of, and rustc's warnings by lint |
| `failing/CLASS/SEED/main.rs` | The program |
| `failing/CLASS/SEED/reference.out`, `second.out` | What each program printed, and `.status` how it ended |
| `failing/CLASS/SEED/second.err` | The second compiler's errors |
| `stats.json` | With `--stats`: sizes, the share of programs that use each feature, and the number of distinct outputs |

## How rustc is called

```
rustc --edition 2024 -C opt-level=0 -C overflow-checks=on -C debug-assertions=on -C panic=abort
```

| Flag | Why |
|---|---|
| `--edition 2024` | A `.rs` file gets the 2024 edition's rules in the dialect. The programs show where they matter: a temporary of a block's last expression, and of an `if let`'s scrutinee |
| `-C overflow-checks=on` | In the dialect, overflow panics. The programs never overflow, so that the flag changes nothing: `--matrix` checks that it doesn't |
| `-C debug-assertions=on` | The dialect has `debug_assertions` on by default, and the programs print `cfg!(debug_assertions)` |
| `-C panic=abort` | In the dialect a panic aborts, with no unwinding and no destructors |
| `-C opt-level=0` | The level changes nothing that a program of this subset can see, and `-O0` compiles fastest. `--matrix` checks that too |

Warnings are counted by lint and never fail a run. The dialect has no lints.

## What the programs are, and why they mean one thing

A program is one file with no dependencies. It has a few helpers, some sections, and a `main` that calls each section. The helper `t(tag, value)` prints a line and folds it into a checksum, and the last line printed is the checksum. Half of the programs then end by `std::process::exit` with a status from 0 to 60 that the checksum gives.

Each rule below keeps a program's behavior to what the Rust reference and the library's documentation fix, so that two correct compilers can't differ on it.

- **No panics.** A panic ends a program from rustc by `SIGABRT` and one from Rattle by `SIGILL`, and loses output differently, so the default programs never panic. The generator follows a range for every integer expression. `+`, `-`, `*`, unary `-`, `abs`, `<<` and `>>` appear only where the ranges show no overflow, `/` and `%` only where the divisor's range leaves out zero and the quotient fits, and an index only below the length. Elsewhere the program says what it wants: `wrapping_`, `checked_`, `saturating_` and `overflowing_` forms. Sums by `Iterator::sum` are over masked or widened values, since `sum` panics on overflow like `+`.
- **Panics only when asked.** `--panics` turns the `panics` feature on. Each program then ends by one panic after its checksum line: an overflow, a bad index or shift, a division by zero, an `unwrap` or an `assert!`. The harness takes rustc's abort and Rattle's for the same ending. This is the only place where a program depends on the dialect's README saying that those operations panic.
- **Every loop and recursion ends.** A `for` runs over a literal range, an array or a collection of known size. A `while` counts to a literal bound with a counter that its body can't write. A `loop` breaks on such a counter. A function calls only functions made before it, and the recursive functions of the `recursion` theme count down to zero or stop at a depth. A budget bounds how much a section prints.
- **No unspecified order.** The only maps are `BTreeMap` and `BTreeSet`. Sorts run on integers and on types whose derived order is total, with no printing in a comparison. A closure that prints is passed only to adaptors that fix when they call it, so not under `zip`, `skip`, `step_by`, `nth`, `last`, `count` or `cycle`.
- **No addresses, layouts or timing.** Nothing prints a pointer, compares function pointers, or measures a type that has no fixed layout: `size_of` is only asked of integers and of arrays of them. `usize` is 64 bits on the only target.
- **Floats by their bits.** Only operations that IEEE 754 rounds correctly appear: the four operations, `%`, `sqrt`, rounding to an integer, `abs`, negation, comparisons and casts. A float is printed as its bits, and every NaN as one fixed number, since a NaN's sign and payload are not fixed. `min` and `max` are left out, since they may return either zero of `0.0` and `-0.0`.
- **No `{:?}` by default.** The dialect's README doesn't promise what a derived `Debug` prints. The `debug_fmt` feature is off unless asked for.
- **No dependence on names that the library may add.** A trait that a program gives to a built-in type has method names that rustc's unstable library doesn't have. A section's items are inside the section's module or function, so that its traits give no methods to another section.
- **Destructors and temporaries by the reference's rules.** The `drops`, `temporaries` and `eval_order` themes print from destructors and from operands. They use only orders that the reference states: scopes in reverse, fields in declaration order, a vector's elements front to back, operands left to right, an assignment's value before its place. They leave out what is not fixed: a closure holds at most one value with a destructor, since the order of its captures isn't stated, and nothing depends on the order in which `truncate` or a map drops.
- **Nothing unsafe, no threads, no input.** The one static is the checksum's atomic, which only `main`'s thread touches.

Two things keep a program honest about the above. Running the generator alone (`--second none`) must give no `RUSTC-REJECTS` and no `TIMEOUT`: rustc's own overflow checks and bounds checks catch a mistake in the ranges, since such a program panics. And `--matrix` must find rustc identical with itself across both levels and both settings of overflow checks.

### Seeds, sizes and switches

`generate.py --seed N` always prints the same program, under any Python and any hash seed. `--size S` is the number of sections, and without it the seed chooses from 2 to 6. Section `k` is made from the seed and `k` alone, so `--sections 0,3` gives those two sections exactly as the whole program has them, with the same tags on their lines.

A section has one theme. The `core` theme writes random typed statements and expressions over a few types and functions of its own: every expression has a type and a range, so the section type-checks by construction. The other themes fill templates about one subject each, with random types, values and choices.

`generate.py --list-features` prints the switch table. `--features=-closures,-vecs` switches features off, and `--features=none,+wrapping,+loops` starts from nothing. The `=` is needed where the list starts with a `-`. A switch works at three levels:

- A theme's switch (`closures`, `drops`, `macros` and so on) leaves the theme's sections out.
- An expression's or statement's switch (`wrapping`, `casts`, `shifts`, `loops` and so on) leaves that production out of the `core` theme and of the tables of integer operations.
- For `wide`, `floats`, `chars`, `dyn`, `vecs`, `strings`, `boxes`, `deques`, `btrees`, `cells`, `fmt`, `macros` and `debug_fmt`, a section whose text still names the feature is left out as a whole. So with `-boxes` no `Box` is left in the program.

The second level doesn't reach the fixed text of a template: with `-wrapping`, a template of the `traits` theme still calls `wrapping_mul`. The reducer's second step is there for that.

## Reducing a failure

`reduce.py` takes a seed or a file that is `DIFFER`, `RATTLE-REJECTS`, `CRASH` or `TIMEOUT`, and writes `reduced.rs`.

1. For a seed, it asks the generator for less. It keeps the one section that still fails, or else drops sections one by one. Then it switches off each feature that the program uses, and keeps it off if the failure stays. What can't be switched off is printed as the features that the failure needs.
2. It deletes lines. The generator writes one statement to a line, ends a line that opens a block with `{` and starts one that closes it with `}`, so a program is a tree of lines. The reducer deletes runs of items, then runs of statements at each depth, from long runs down to single lines, and takes a block's statements out of the block.

After each cut both compilers run again. A cut stays only if rustc still accepts the program and runs it to its end, and the second compiler still fails the same way: a different output, a different status with the same output, or a rejection with the same first error.

## The self-test

`run.sh --self-test --out DIR` needs rustc and no Rattle. It checks that a seed gives one program, that a section alone is the section of the whole program, and that a feature that is off is not used. Then it runs the harness with second compilers from `fakes/`, which are rustc behind a script:

| Fake | What has to happen |
|---|---|
| `like_rustc.sh` | Every program is `AGREE`, and the run passes |
| `flips_a_line.sh` | `DIFFER` on exactly the programs whose output it changes, and the run fails |
| `rejects.sh` | `RATTLE-REJECTS` with its error on exactly the programs with a `BTreeMap`, and the run passes |
| `rustc_dies.sh`, in rustc's place | `CRASH` on exactly the programs with a `VecDeque`, with rustc named, and the run fails |
| `crashes.sh` | `CRASH` on exactly the programs with a `VecDeque`, and the run fails |
| `hangs.sh` | `TIMEOUT` on exactly the programs with a `BTreeSet`, and the run fails |
| `miscompiles.sh` | It adds where it should subtract, and the reducer cuts a differing program down to a few lines around one `wrapping_sub` |

It also checks that a program which rustc rejects, or which panics or hangs under rustc, is counted against the generator, and that `--matrix --panics` differs exactly on the programs that end by an overflow.

## The cases

`cases/` holds one small program for each kind of difference that a run has found, made from what the reducer left. Each starts with a comment that names the bug it shows, by the words of [the list of known bugs](../../docs/THREAT_MODEL_DETAILS.md) or of the reference, or says `NEW`. `run.sh --inputs tests/differential/cases --second ...` runs them again: a case that has become `AGREE` shows a bug that is fixed.

| Case | Class | What it shows |
|---|---|---|
| `array_rest_drop_order.rs` | `DIFFER` | What a pattern such as `[_, x, _]` leaves of an array is dropped from first to last, and rustc drops it from last to first |
| `wrapping_euclid.rs` | `RATTLE-REJECTS` | The library lacks `wrapping_div_euclid` and `wrapping_rem_euclid` |

rustc has bugs too: 1.100.1 dies on seed 12803 at `-O0` with `Unable to copy EFLAGS physical register!`, which is a `CRASH` that names rustc. That is not a case, since it says nothing about Rattle.

A third of the default programs call one of those two methods, and Rattle rejects each. `--features=-wrapping_euclid` writes `wrapping_div` and `wrapping_rem` in their place and changes nothing else, so that those programs are compared too.

Few of the known bugs can show up here, since most need something that the generator doesn't write, such as a second crate, a named impl, a raw pointer or an `async` block. A clean run says nothing about those.
