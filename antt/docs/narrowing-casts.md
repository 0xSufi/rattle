# Narrowing casts outside the kernels

A cast with `as` to a narrower type keeps the low bits and says nothing: `len as u32` of a list of 2³² + 7 entries is 7.
A count that was cut names another entry, so a text can be read as another statement, and a file as another file.
Four entries of `soundness-record.md` are of this kind (K2, J4, J5, R134).
AnTT builds with overflow checks, so an `a + b` that overflows panics. A cast does not.

This page is the audit of those casts in the crates outside `kernels/`: how they are counted, which are mended, what bounds the rest, and what is open.
The kernels have their own checks and their own pages (`kernel/judge.md`, `kernel/proved.md`). Their casts are counted at the end and were not changed.

## The rule

In a crate that the table below calls clean, a narrowing `as` does not compile outside the tests.
The crate's root denies three lints of clippy: `cast_possible_truncation`, `cast_possible_wrap` and `cast_sign_loss`.
Write one of these in its place.

| what is narrowed | write | at the bound |
|---|---|---|
| a length or a place that a term, a table or a file keeps in 32 bits | `antt_terms::store::count32(n)` | the work ends at a limit (`Resource::Ids`, exit status 3) |
| the length of a run, a name or a level's atoms in the term arena | `run_len(n)` in `antt-terms/src/syntax.rs` | the arena's refusal (`ArenaFull::IdSpace`, exit status 3) |
| a place in a list of `antt-values` or `antt-refiner` | `antt_values::narrow(n)` | `Limit::Rows` |
| a count, a length or a place that a file states | `Reader::size()`, `Reader::count(what)`, `Reader::index(bound, what)`, or `u32::try_from` with `?` | the file is refused as damaged |
| a number of a JSON row that the row keeps in 32 bits | `number32` in `antt-formats/src/rows.rs` | the row is refused |
| a number as a place in a list, where a place past the end is asked for anyway | `antt_bytes::bytes::place(n)` | a place past every list's end |
| a place of a text as a span keeps it | `Span::new`, behind `Span::reaches` | no place of the text: `holds_in` refuses it |
| the low byte of a number, on purpose | `n.to_le_bytes()[0]` | nothing is lost that was meant to stay |
| a cast that cannot lose anything | the cast, under `#[expect(clippy::cast_possible_truncation, reason = "…")]` | the reason says why |

Do not use a panic that reads as a crash, and do not use `debug_assert!`: a release build would cut the count.
A check of this kind costs one comparison. Only two stand where each node of a term passes: the walk of scopes (`enter` and `seen` in `antt-terms/src/scope.rs`) and the length of each run that is interned (`run_len`).

## How the casts are counted

`tools/cast-audit/cast_audit.py` runs

```
cargo clippy --workspace --lib --message-format=json -- -W clippy::cast_possible_truncation -W clippy::cast_possible_wrap -W clippy::cast_sign_loss
```

and counts the warnings of each library that lies outside `kernels/`. So the compiler finds the casts, with their types, and no search of the text does.
Only library targets are read: a test's casts decide no verdict. `antt` and `agda2antt` have no library; their code is the command line of `antt-cli` and a translator that the kernels check after.
The tool also counts the attributes that excuse a cast, because an excused cast is no warning.

`tools/cast-audit/counts.txt` has a row for each library: its class, whether it is `clean` or `counted`, its casts and its excuses.
`cast_audit.py --check` fails where a count or a number of excuses has risen, where a clean crate has a cast, and where a library has no row.
The gate (`devloop.sh`) runs the tool's own cases early and `--check` in a lane of its own. Its clippy step holds the clean crates by their `deny`.
`cast_audit.py --list CRATE` prints each cast of a crate with its file, line and types, and `--kinds` prints the table of kinds below.

The classes go by trust.

- **A** reads bytes into kernel terms, writes them, or keeps the tables that every checker shares. A cut count here changes what a kernel is asked.
- **B** elaborates: it decides which term a text means. A cut count here can change the statement, and the kernels do not see it.
- **C** shows, edits or searches. What it makes is checked after it, or is only shown.

For class B each cast was read and put in one of these kinds, by what is narrowed and by what the result is used for.
The table counts all casts of the four crates as they stood before the changes.
The kinds come from a reading, and no tool checks them. In `antt-refiner` the size of a list's entries was taken, for some local lists, from what the site pushes and not from the type's definition.

| what is narrowed | `antt-elab` | `antt-refiner` | `antt-values` | `antt-matches` |
|---|---|---|---|---|
| the length of a list whose entries take 4 bytes or more, or a place in one | 544 | 300 | 63 | 24 |
| a number that a check nearby holds in range, or a `u32` that was widened and is read back | 121 | 72 | 139 | 0 |
| one half of a packed word, or the low bits of a hash | 6 | 1 | 46 | 0 |
| a place or a length in the source text | 37 | 2 | 0 | 0 |
| the length of another text | 31 | 0 | 1 | 0 |
| the length of a list of one-byte entries | 5 | 1 | 0 | 0 |
| another number | 13 | 2 | 0 | 2 |
| all | 757 | 378 | 249 | 26 |

## The crates

"Before" is the count on the tree before this audit, and "now" the count that `counts.txt` holds.

| crate | class | before | now | excused | status |
|---|---|---|---|---|---|
| `antt-bytes` | A | 30 | 0 | 1 | clean: the lints are denied |
| `antt-formats` | A | 29 | 0 | 0 | clean |
| `antt-text` | A | 191 | 0 | 0 | clean |
| `antt-terms` | A | 69 | 0 | 5 | clean |
| `antt-core` | A | 17 | 0 | 0 | clean |
| `antt-native` | A | 3 | 0 | 1 | clean |
| `antt-export` | A | 0 | 0 | 0 | clean |
| `antt-appendvec` | A | 5 | 5 | 0 | counted: five masks, below |
| `antt-tree` | B | 12 | 0 | 1 | clean |
| `antt-elab` | B | 757 | 738 | 0 | counted: the bounds below |
| `antt-refiner` | B | 378 | 377 | 0 | counted |
| `antt-values` | B | 249 | 247 | 0 | counted |
| `antt-matches` | B | 26 | 26 | 0 | counted |
| `antt-tactics` | C | 293 | 293 | 0 | counted |
| `antt-lsp` | C | 11 | 11 | 0 | counted |
| `antt-cli` | C | 7 | 7 | 0 | counted |
| `antt-ide` | C | 1 | 1 | 0 | counted |
| `antt-meter` | C | 0 | 0 | 0 | clean |
| `antt-process-sys` | C | 0 | 0 | 0 | clean |
| all | | 2,078 | 1,705 | 8 | |

By kind, before: 1,655 of the 2,078 were `usize` to `u32`, 170 `u64` to `usize`, 138 `u64` to `u32`, and most of the rest took a part of a wider number. Clippy named 2,055 for truncation, 12 for a lost sign and 11 for a wrap into a signed type.
A cast from `u64` to `usize` loses nothing on a 64-bit machine. In class A it is checked all the same, because the crates also compile for 32 bits.

The eight excused casts, each with its reason in the source:

- `antt-bytes/src/span.rs`, `said`: `LineMap::new` cuts the text to `u32::MAX` bytes first.
- `antt-terms/src/syntax.rs`, `finals`: a final table holds fewer than 2³⁰ entries, because `SharedTerms::reserve` refuses more.
- `antt-terms/src/syntax.rs`, `within`: each caller has tested the place against a run's length, which is a `u32`.
- `antt-terms/src/syntax.rs`, `level_of_atoms`: each parameter was written from a `u32`.
- `antt-terms/src/globals.rs`, `Shelves::of`: the top bits of a hash, below the count of shelves.
- `antt-terms/src/prelude.rs`, `BUILT_IN`: a constant, the count of the built-in definitions.
- `antt-tree/src/syntax.rs`, `within`: each caller asserts the count against a list's length on the line before.
- `antt-native/src/nat.rs`, `low_half`: the low word of a sum, whose high word is the carry.

## What bounds the counts that are still cast

No cast of class B that feeds an identity or a size narrows a count that an input sets directly, after the changes below.
What is left is bounded by one of these.

**The source text is shorter than 2 GiB.** `crate::token::reached` refuses a longer text (`FileTooLarge`) before any lexer is made of it:
a whole file (`lex_with`, `lex_header`), a stretch (the text up to the stretch's end, which is all that its lexer reads) and a host's text from a place on (`antt_end`, `use_tree_end`).
`NameTable::new` asserts the same of a text that a host gives it.
So every place, line, column and count of bytes that the lexer, the layout, the parser and the scope checker narrow is below 2³¹, and none is taken for a ticket (`Span::placed`).
The core-text reader of `antt-text` keeps its places as `usize` and has no such bound to need.
This covers the 39 casts of places in the source.

**Ids end before 32 bits do.**
A final table of terms holds fewer than 2³⁰ entries (`SharedTerms::reserve`), and scratch ids are counted as they are drawn.
A list that names its entries by position ends at `u32::MAX − 1` (`store::table::next_id`, `Resource::Ids`).
`antt-values` keeps its heap within 2³² words, its stack within 2³⁰ cells, a context within 2¹⁸ entries, and the term store within 2³¹ words (`machine.rs`, `globals/need.rs`); a place in one of its lists goes through `narrow`.
`antt-tree` refuses an array that 32 bits cannot count where it is added to (`add_list`) and where its length is noted.
This and the checks beside each cast cover the 332 casts of numbers that are held in range.

**A list of 2³² entries of 4 bytes takes 16 GiB.**
The 931 casts of the lengths of such lists are not checked one by one.
One of them loses bits only when a single list holds 2³² entries, which is 16 GiB of memory or more in that list.
The limit on one task (`--memory-limit`, 8 GiB) does not bound this by itself, because part of the elaborator's lists is not charged to a task. The bound is `--process-memory`: see "The 16 GiB figure".

**A mask is meant.** The 53 casts that take one half of a packed word keep the other half beside it.

## Class C

What these crates compute is either shown to a person or checked afterward by the elaborator and a kernel.

- `antt-tactics` (293). A tactic gives a term, and that term is elaborated and checked like one that was written. A cut count makes a tactic fail or give another term, which is then refused or accepted on what it is. It cannot change the statement that is being proved.
- `antt-lsp` (11) and `antt-ide` (1). Lines, columns and token kinds for an editor.
- `antt-cli` (7). Three are numbers of the command line (`-j`), exact on a 64-bit machine. Four are places in a text for `antt info` and for a listing.
- The messages of the elaborator are of this kind too: 233 casts inside the crates of class B, 143 in `antt-elab`, 54 in `antt-refiner`, 18 in `antt-values` and 18 of the 26 in `antt-matches`. A cut number there is printed wrong.

## The sites that changed

Each line gives a file, how many casts it had, and what stands there now. All counts fell to zero unless a line says otherwise.

`antt-bytes`

- `bytes.rs` (1): `put_uint` takes the low byte by `to_le_bytes`. New: `place`, and `Reader::size`, which `Reader::bytes` uses.
- `wire.rs` (2): `put` takes the low byte by `to_le_bytes`.
- `items.rs` (9): `Reader::index` and `Reader::str` compare the whole number. New: `Reader::size` and `Reader::count`. `read_level`, `read_tables` and `read_pnode` hold each count to the bytes that are left before they reserve room.
- `reads.rs` (4): `size()`.
- `span.rs` (8): `Span::new` keeps a place that 32 bits cannot say as `u32::MAX`, which holds in no text. `LineMap::new` maps the part of a text that 32 bits reach. `line_col` compares the whole length.
- `straight.rs` (6): the numbers of items, of names told to a door and of references are `u32::try_from`, and their sums are `checked_add`. A file past 32 bits is refused as unread.

`antt-formats`

- `rows.rs` (10): `number32` reads a fixity level, a field's index, the numbers of what a name stands for, of blocks and of derived names. `Object::takes` gives a `Result`, and `Rows.takes` a `Read<u32>`. A tail position is read as 32 bits. Before, a JSON number of 2³² + 1 in a cached interface was read as 1.
- `parts/index.rs` (9): `marks_of` gives `None` where the levels of a line do not fit the 24 bits of the marks; before, 2²⁴ levels were written as none. Every word of an index is `u32::try_from`, and a part that is too large is refused ("divide the module"). `links` holds each pointer to its list as the whole number.
- `directory.rs` (6): `count` and `below` compare the whole number. Before, a pointer of 2³² was read as the entry 0.
- `archive.rs` (2), `parts.rs` (1), `head.rs` (1): `size()` and `try_from`.

`antt-terms`

- `store/mod.rs`: new, `count32`.
- `syntax.rs` (24): `run_len` for the length of each run, name and list of level atoms, taken before anything is written; `finals` and `within` for the two excused kinds; `no_such_final` takes a `usize`.
- `data.rs` (17), `data/as_stated.rs` (8), `globals.rs` (6), `scope.rs` (6), `record.rs` (1), `scope/met.rs` (1), `sexp.rs` (2): `count32`. In `scope.rs` a depth that 32 bits cannot say is outside every binder, and a variable past them is free.
- `native.rs` (2): an extension's number is `u8::try_from`.
- `syntax/scratch.rs` (1), `prelude.rs` (1): a compared `try_from`, and an excused constant.

`antt-text`

- `binary.rs` (67): each count and length of a checked file is `size()` or `place`, and each number of 32 bits is `count32`.
- `copy.rs` (65), `copy/known.rs` (3), `data.rs` (7), `digest.rs` (11), `print.rs` (7), `scope.rs` (5), `show.rs` (5), `session.rs` (3), `door/write.rs` (4), `door/read.rs` (1): `count32`. In `digest.rs` one of them is a count that is fed into a hash.
- `door/client.rs` (1): toil that 64 bits cannot say makes the bytes no answer.
- `wire.rs` (6): a varint's bytes by `to_le_bytes`; a signed number of 128 bits goes as its two halves by `to_be_bytes`.
- `pool.rs` (3): a time of the statistics is shown as the most that 64 bits say. `ide.rs` (3): a site that an editor's 32 bits cannot say is marked nowhere.

`antt-core`

- `direct.rs` (13): `count32` for each number of an item, a field, a constructor and a level; the length of a name that goes in a byte is `u8::try_from`, or the input is unread.
- `files.rs` (1), `lib.rs` (3): the size of an archive's member, and the numbers of the command line.

`antt-native`, `antt-tree`

- `antt-native/src/nat.rs` (3): the low half of a sum by `low_half`, the low byte of a shifted pair and the last short word by `to_le_bytes`.
- `antt-tree/src/syntax.rs` (9), `call.rs` (1), `bytes.rs` (2): `counted` refuses an array that 32 bits cannot count where its length is noted (`lengths`, `add_block`, `add_list`, `Item::key`), as `add_list` did for a list's end only; `within` for `List::skip` and `List::take`.

`antt-elab`, `antt-refiner`, `antt-values` (their counts fell by 19, 1 and 2)

- `token.rs`, `token/header.rs`: `reached` stands before every lexer. Before, `plugin::term_end`, `plugin::use_tree_end` and `FmtScope::antt` lexed a host's text of 4 GiB or more with places cut to 32 bits, and a stretch that ended past 2 GiB got places that read as tickets.
- `judged.rs` (2): the number of a line's name and of an edge in the cache's record is `u32::try_from`. Before, 2³² + k was read as the name k and passed the check that followed.
- `trees/rows.rs` (1), `elab/mod.rs` (1): a tail position that 32 bits cannot say is no argument's.
- `incr/reuse.rs` (2): two counters of a cached record.
- `elab/shows/mod.rs` (3), `names.rs` (1), `scope/open.rs` (1), `token.rs` (1), `incr/mod.rs` (1), `session/checks.rs` (1), `session/files.rs` (2), `session/prelude.rs` (1): `count32` for the lengths of lists of one-byte entries, of names and of texts.
- `antt-refiner/src/task/forms/reserve.rs` (1): `narrow` for the length of a list of one-byte marks.
- `antt-values/src/term.rs` (1): `Builder::name` narrows a name's length before it looks at it. Before, a name of 2³² + k bytes with k below 8, from a part taken in on trust, became a short name of its first bytes.
- `antt-values/src/globals/shape.rs` (1): how many arguments a type former takes is kept in 31 bits beside a mark; more is `Limit::Rows`. Before, the top bit was shifted out.

## Tests

Each kind of change has a test of both sides: a number in range is taken, and one past the bound is refused and not cut.

- `antt-terms`: `tests/ids_end.rs` (`count32`), `syntax.rs` (`run_len`).
- `antt-bytes`: the tests at the ends of `bytes.rs`, `items.rs` and `wire.rs`, and in `span.rs`.
- `antt-formats`: the tests at the ends of `rows.rs`, `directory.rs` and `parts/index.rs`. The crate had none.
- `antt-text`: `wire.rs` (the halves of a wide number), `door/client.rs` (toil).
- `antt-values`: `limit.rs` (`narrow`).
- `antt-elab`: `judged.rs` (a forged record), and `tests/plugin.rs` for a host's text of 2 GiB. That test holds 2 GiB of memory, so it is ignored by default; run it with `cargo test -p antt-elab --lib -- --ignored a_hosts_text_of_2_gib`.

No test fills a list with 2³² entries. So the sites of `straight.rs`, `direct.rs` and `antt-tree`, and the bound in `shape.rs`, are tested only through the conversions of the standard library that they call.

## What is open

- **`antt-appendvec`, 5.** `index.rs` takes the low bits of a hash as a slot, and the low 32 bits of a slot as an id whose high bits it has just compared. Nothing is lost that was meant to stay. They are not excused in the source, because the gate holds that crate's files to the record of its last Miri run, and a change wants a new run.
- **The 931 unchecked lengths of class B.** Bounded by memory alone: the next section.
- **`antt-refiner/src/matches/calls.rs`, `visit`.** `!(x.0 as u32)` puts the low half of a value's word into the key by which a where-function's elaborated texts are found again. For the four constants that word is small. Whether another value without flags can stand there was not settled. It is no count, and no size of input is needed.
- **`antt-tree` refuses by a panic.** Its words are "a short list", "a short text" and "a handle". The crate links nothing that has a limit to raise.
- **`antt-elab/src/session/texts.rs`.** The number of a native module's file is counted down from the top of 32 bits. It wraps where a host program registers some 2²⁵ native modules; no input sets it.
- **A number that a tactic says.** Six casts in the messages of `antt-elab` and `antt-refiner` take a plug-in tactic's 2³² + k for k. They are shown only. `elab/shows/told/tactics.rs` also lets such a number size a list.
- **Wraps that need more than 16 GiB in one list.** `antt-values/src/globals/shape.rs` adds two lengths before it narrows them (2³¹ fields); `forced.rs` keeps 31 bits of a count of 8-byte values; `term.rs`, `positions`, uses a length as a memo key.
- **32-bit targets.** In class B and C a `u64` to `usize` is unchecked. Verdicts are vouched for on 64-bit Linux alone (`overview.md`).
- **The kernels.** Not changed. Their libraries have 379 such casts: `antt-judge` 218, `antt-proved-kernel` 112, `antt-proved` 28, `antt-proved-store` 20, `antt-proved-wide` 1. `soundness-record.md` records one open count of the proved kernel's reader, in `kernels/proved/src/grammar.rs`.

## The 16 GiB figure

16 GiB is 2³² entries of 4 bytes: the least memory that one list must hold before a cast of its length to 32 bits loses anything, where an entry takes 4 bytes or more.
A list of one-byte entries, a text or a name would wrap at 4 GiB. Every such cast that feeds an identity or a size is now checked, or stands behind the 2 GiB bound on the source.
The kernel's entry J4 had the same figure for another reason: the limit on one task's memory at which a list of the compiler to bytecode could come to 2³² places.

Whether a run can hold 16 GiB in one list is set by two limits.

- `--memory-limit` is 8 GiB for one task (`Limits::DEFAULT_MAX_BYTES`). It counts a task's values and the lists that are charged to it. Part of the elaborator's lists is not charged, and the session's lists belong to no task.
- `--process-memory` bounds the whole process, and stops it with exit status 3. Its default is nine tenths of the machine's memory or of the container's (`antt_meter::default_limit`).

So on a machine with less than about 17.8 GiB of memory the defaults keep the process below 16 GiB, and no cast that is left can lose a bit.
On a larger machine the defaults do not: a wrap then needs a single list of 16 GiB, which no text is known to make, and which no limit rules out.
To rule it out, run with `--process-memory 15GiB` or less. The watch looks every 10 ms near the bound, so a GiB of room is ample.
A host that links the crates has no such watch unless it sets one up (`antt_meter::run`).
