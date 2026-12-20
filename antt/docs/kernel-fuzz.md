# The kernel fuzzer: mutants of core texts through both kernels

AnTT has two kernels, `antt-judge` (`kernel/judge.md`) and `antt-proved` (`kernel/proved.md`). Of one text the two must give the same yes or no.
The fixtures are some 2,300 core texts that people wrote. The fuzzer asks both kernels about each of them as it stands, and then about texts that nobody wrote: it changes a core text a little, asks both kernels about the result, and compares.
A text on which one kernel says yes and the other no is a finding. So is a text on which a kernel panics or ends its process.

It is a test program of `antt-core`, `crates/antt-core/tests/kernel_fuzz/`, because that crate already links both kernels and no elaborator. It changes no kernel and nothing that `antt-core` exports.

**What it cannot see.** It compares the kernels with each other. A wrong yes that both give is invisible to it, and so is a wrong no that both give. The front end (lexer, parser, scope checker, the session's tables) is the same code in both sessions, so a fault there is invisible too. It says nothing about the elaborator, the cache, or surface text.

## Running it

```
# its own tests: what `cargo test` and the gate run (under a minute in a debug build)
cargo test -p antt-core --test antt_core_kernel_fuzz

# a run: an hour on 24 processes; findings are written to the folder
cargo test --release -p antt-core --test antt_core_kernel_fuzz -- --seconds 3600 --jobs 24 --seed 7 --out /tmp/fuzz

# one text again, through both kernels and through the two programs `antt-core --kernel new|proved`
cargo test --release -p antt-core --test antt_core_kernel_fuzz -- --replay /tmp/fuzz/disagree-seed7-mutant123.core.antt
```

Build it in release for a run. The workspace's release profile keeps the overflow checks, without which the proved kernel does not open.

| argument | meaning |
|---|---|
| none | the program tests itself (below) |
| `--seconds N`, `--mutants N` | how long the run is, by the clock or by count; 60 s if neither is given. With `--mutants N` the run makes the mutants 0 to N-1, whatever `--jobs` is |
| `--jobs N` | worker processes; as many as the machine has processors, up to 8, by default |
| `--seed N` | the seed, 1 by default |
| `--out FOLDER` | where findings are written |
| `--corpus FILE-OR-FOLDER` | texts to mutate, in place of the usual ones; may be given several times |
| `--step-limit N`, `--memory-limit BYTES`, `--arena-nodes N`, `--stack-size BYTES` | the limits of each session: 2,000,000 steps, 256 MiB, 1,048,576 nodes and a stack of 256 MiB by default |
| `--timeout-ms N` | how long one kernel may take over one text before its process is ended; 5,000 by default |
| `--known FILE`, `--no-known` | the file of known findings (below); `tests/kernel_fuzz/known-findings.txt` by default |
| `--keep N` | how many findings are written out at most, 200 by default; the rest are counted |
| `--minimize N`, `--minimize-seconds N` | how many findings are made smaller at the end of the run, and for how long each: 5 and 120 by default |
| `--plant FAULT` | a fault in one kernel, for the program's own tests (below) |
| `--replay FILE` | asks both kernels about one text and prints what each says |
| `--minimize-file FILE` | writes a smaller text that shows the same finding, beside the file |
| `--mutant N` | prints mutant N of the seed |
| `--check-one judge\|proved FILE` | one kernel on one text, as the other modes ask it in a process of its own |

The exit status is 0 if the kernels agreed on every text, 1 if there is a finding, 2 if the program was called wrongly or could not go on.

## The corpus

By default: every `.core.antt` file under `fixtures/accept` and `fixtures/reject`, the Kan rules of `kernels/judge/tests/rules.core.antt`, the texts under `bench/`, the built-in `crates/antt-core/built-in/prim.core.antt`, and `third_party/cubical/fixtures/accept`. That is 2,310 files.
A fixture's first line, `-- expect: …`, is cut off: it is not true of a mutant.
Rejected fixtures are mutated like accepted ones. A mutant of a rejected text is often refused at another item or for another reason, and sometimes accepted.

A file is chosen in proportion to the number of its blocks, up to 64, so that a long text is mutated more often than a short one and still does not take all the time. (A block is a declaration, or the signature or the body of a definition.) A fixture whose first line says that the front end refuses it counts a quarter of that, since few of its mutants reach a kernel.

Not in the corpus: core texts that tests hold in string literals; the texts that need native extensions or other modules (`kernels/judge/tests/natives.core.antt`, `long_runs.core.antt`, `built-in/nat.core.antt` and the like), which a bare session refuses; and anything that only the elaborator produces.

## The mutations

The text is read with `antt-text`'s own lexer and parser. The parser gives a tree with the place of each term, and `antt-text` has no printer for that tree, so a mutation replaces text at the places that the tree gives. A mutant is made by one to four mutations, each on the result of the one before.
Each term has a class (term, dimension, cofibration) from where it stands, and the names in scope at it are known. A replacement is of the same class as a rule, and a name that means nothing at the new place gives way to one that does. That is what lets most mutants reach a kernel: some 80% in the runs on record.

| name | what it does |
|---|---|
| `subterm` | a term gives way to another term of the same text |
| `foreign` | a term gives way to a term of another file of the corpus |
| `constant` | a term gives way to a small closed one: `Type 0`, `Type 1`, `{}`, `record {}`, `*`, `[]`, `𝕀`, `0`, `1`, `⊤`, `⊥`, an equation of a dimension in scope; one time in seven its class is chosen at random, so that it may be one that cannot stand there |
| `hoist` | a term gives way to one of its own parts: a binder, an argument or a projection goes |
| `wrap` | a term gets a `λ`, a `⟨i⟩`, an `in_s`, an `out_s`, a projection, an `@ 0`, a system, a `coe` or an `hcom` around it |
| `rename` | a name gives way to another name in scope |
| `endpoint` | a dimension gives way to `0`, `1` or another dimension |
| `universe` | a universe or a level argument goes up or down by one, or gives way to another level |
| `parts` | two arguments change places, or one is dropped or written twice; also the dimensions after `@` |
| `pair` | the two ends of a `coe`, `hcom`, `box` or `cap`, the two sides of an equation, the two ends of a `PathP`, the two types of a `V`, the two parts of a `vin` or `vproj` change places, or one is written for both |
| `list` | the faces of a system or of a tube, the fields of a record, the components of a product, the level arguments: two change places, or one is dropped or written twice |
| `binders` | the names after a `λ`, in `⟨⟩`, in `(x y : A)` or among a declaration's levels: one is dropped or added, or two change places |
| `connective` | `∧` for `∨`, or the other way |
| `splice` | a definition's type or body gives way to the type or the body of another |
| `like-body` | a definition's body gives way to the body of another whose type has the same outline, in this file or another |
| `items` | two declarations change places, or one moves to the end, is dropped, or is made twice under two names |
| `token` | a token is dropped or doubled, changes places with the next, or gives way to another of its kind |
| `character` | a character is dropped or doubled, or gives way to another (one mutation in eighty) |

## The oracle

Each kernel gets the mutant in a fresh session of its own, made as `antt-core` makes one for `--kernel new` and `--kernel proved`, with the same limits. A session checks a text item by item and stops at the first item that is refused.
What a kernel says is one of: yes; no, with the kind and the item; refused by the front end; a limit was met; it had to be ended after `--timeout-ms`; it broke. Whether a refusal came from the kernel or from the front end is read off the kernel's last answer on the wire, not off the kind.

| class | when |
|---|---|
| `both-yes` | both say yes |
| `both-no` | both refuse the same definition, whatever kind or place within it each names |
| `no-answer` | either met a limit or had to be ended, at an item that the other did not refuse earlier |
| `wasted` | the front end refused the text, or the text holds nothing that a kernel is asked about |
| `DISAGREE` | one says yes and the other no. Also: one refuses an item that the other went past, for the other said yes to it |
| `CRASH` | either panicked with something that is no limit, or ended its process |

The kinds are not compared: the proved kernel may name another kind for the same refusal. Limits are no answer: the two count steps differently, and the proved kernel meets a limit on some texts that the other finishes (`kernel/proved.md`).
A kernel that met a limit at a later item than the one the other refused did say yes to that item, so that is a `DISAGREE` and not `no-answer`.

A worker process asks about its share of the mutants and says each step on its output. The run's main process reads that, and ends a worker whose kernel does not answer in time: that mutant is `no-answer`, and the count of such ends is printed. If a worker's process ends while it asks a kernel, both kernels are asked again about that mutant, each in a process of its own; a kernel that ends its process again is a `CRASH`.

## Reading a run's output

A run ends with its counts: the classes, the share of mutants that reached a kernel, the share that changed the answer of their file (from yes to no or from no to yes), how often a kernel had to be ended and which limits were met, what each kernel said by kind, and the three figures for each mutation. Then each finding, and the last two lines, which a program can read:

```
FUZZ-SHARES: reached=0.822 changed=0.519 no-answer=0.000 per-second=2941.1 timeouts=0 program-faults=0
FUZZ: 117990 mutants, 7222 both-yes, 89770 both-no, 0 no-answer, 20998 wasted, 0 disagree, 0 crash, 0 known findings excluded
```

A run that reaches few kernels or changes few answers finds nothing because it asks nothing. Look at `reached` and `changed` before you take a run for clean.
A corpus file on which the kernels differ as it stands is a finding too, and is counted with the mutants.

## A finding

A finding is written to the `--out` folder as `disagree-seedS-mutantN.core.antt` or `crash-…`: three comment lines with the class and what each kernel said, a line with the seed, the number, the corpus file and the mutations, then the text. The first few are also made smaller, as `….min.core.antt`: declarations are dropped, then terms give way to their parts or to constants, as long as both kernels answer as before.

To work on one:

1. Replay it: `--replay FILE` prints both answers again, each kernel in a process of its own, and then the output and exit status of `antt-core --kernel new FILE` and `antt-core --kernel proved FILE`. Those two programs build their sessions with other code, load the built-in `Prim` text first, and refuse an axiom that is not allowed by name; the replay allows the file's axioms and passes the step limit on, and no other limit. `--mutant N --seed S` makes the text again from nothing.
2. Read the smaller text. Decide which kernel is wrong from the theory (`kernel/theory.md` and its companions). The proved kernel has a proof and is the likelier to be right, and that is not certain: its proof covers what `kernel/proved.md` says it covers.
3. If it is a limit, a timeout, or the two refusing one text at different items for reasons that are both right, the classification is at fault: change `oracle.rs`, not a kernel.
4. If one kernel accepts what the other rightly refuses, it is a soundness bug of that kernel; if it refuses what the other rightly accepts, a completeness bug. Add the smaller text to `fixtures/reject` or `fixtures/accept` as `fixtures/README.md` says, and record a wrong yes in `soundness-record.md`.

## Known findings

`crates/antt-core/tests/kernel_fuzz/known-findings.txt` lists findings that are known and not yet resolved: a line is the SHA-256 of a text, without the comment lines above its first declaration, then a note. `--replay` prints the hash.
A run leaves such a text out of `disagree` and `crash` and counts it as `known findings excluded`, which the last line always shows. A text is left out by its hash alone, never by its class or its kind, so a second text that shows the same bug is a finding again until it is listed or the bug is fixed.
A run is clean only if that count is 0 as well. The file is empty now.

## What the program tests of itself

Run with no argument, it tests itself both ways (`selftest.rs`):

- A run of 2,500 mutants with seed 1 on the fixtures must find nothing, must reach a kernel with at least a third of its mutants, and must change the answer of at least one in twenty.
- A run on a kernel with a planted fault must report it and end with status 1. `--plant judge-accepts` turns about half of that kernel's refusals into a yes, `judge-refuses` about half of its acceptances into a no, and the same for `proved-`. The finding must replay as a `DISAGREE` against the faulty kernel and as none against the kernels as they are, `--mutant` must make its text again, and the smaller text must still show it.
- `--plant judge-panics`, `judge-dies` (and `proved-`) must give a `CRASH`; `judge-hangs` must be ended by the clock and counted as `no-answer`, with status 0.
- A finding whose hash is listed as known is left out and counted, and a run with one finding that is not listed still ends with status 1.
- The classification is tested case by case, and the reading of the fixtures against the parser.

A fault is planted at the door between session and kernel, by the bytes of the frame, so the same text shows it again.

## Runs on record

| date | commit of the program | seed | jobs | length | mutants | both-yes | both-no | no-answer | wasted | disagree | crash | known excluded |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-18 | `40d452bb7` | 20261218 | 24 | 300 s | 625,517 | 37,871 | 475,052 | 5 | 112,589 | 0 | 0 | 0 |
| 2026-12-18 | `2c553a5be` | 1218 | 24 | 3,600 s | 9,235,441 | 556,392 | 7,019,446 | 28 | 1,659,575 | 0 | 0 | 0 |

Both were release builds with the usual corpus and limits, on 24 of 32 processors that other work shared. The commits are of the branch on which the program was written.

The run of an hour made 2,565 mutants a second. 82.0% of them reached a kernel. Of the mutants of files that both kernels answer as they stand, 51.8% changed the answer: 4,644,992 from yes to no and 47,342 from no to yes; 1,607,950 more were refused like their file, at another item or for another reason.
All 2,310 corpus files got an answer as they stand: both kernels accept 1,133 (every accepted fixture and the 17 other texts), both refuse 978, and the front end refuses 199 (rejected fixtures whose kind is the front end's).
Among the 28 without an answer, `antt-judge` met the limit of steps 22 times and `antt-proved` 21 times, `antt-proved` met the limit of bytes 4 times, and 3 times a kernel was ended after 5 s. Asked again alone, two of the three get the same answer from both kernels within 1.3 s, so the machine's load ended them. Over the third, mutant 6705524 (of `bench/memo-shared.core.antt`), both meet the limit of steps: `antt-judge` in 0.7 s and `antt-proved` in 65 s. That is the difference in how the two count steps that `kernel/proved.md` describes, and no difference in the answer.
