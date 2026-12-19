# BACKLOG: open faults in AnTT and Rattle

Dated 2026-12-18. One entry for each fault that the repository's own documents record as still open. Nothing here was found by new testing: every entry points at a line of one of two sources, and those sources remain the authority.

- **SR** = `antt/docs/soundness-record.md`, AnTT's record of soundness faults, row by row. `SR:726` means line 726 of that file.
- **TM** = `rattle/docs/THREAT_MODEL_DETAILS.md`, Rattle's threat model. `TM:266` means line 266 of that file.

Line numbers are of the files as they stand on branch `prod-hardening` at commit `3237c1496`.

## How "open" was decided

**AnTT (SR).** Each row of the record's tables ends in a cell headed "fixed" or "fixed / open". The record states the convention at SR:96: *"a row stays "open" unless its text was run under the new one and the fault was gone."* SR:11 adds that the rows' texts were run again on the tactics that replaced the old ones on Dec 15: *"five open rows are shut by that, and no cured row on limits, axioms or seals is back; the others are left as they stood."* SR:16 defines which rows count as a false statement and ends *"By this rule eight are known to be open"*, naming them. So:

- A row is **open** if its last cell begins with the word `open` (the forms that occur are `open`, `open (listed)`, `open (fix)`, `open (ask)`, `open (as designed)`, `open (same door; not listed)` and `open (listed; breaks the contract)`; the record does not define the words in parentheses, and they are copied here as they stand).
- A row is **cured** if its last cell begins with a date, with or without a reason ("Dec 11", "Dec 16: gone with the old tactics"). Cured rows have no entry.
- A row whose last cell gives a date and also says that something is left, or says only "as specified" or "left as designed" without the word `open`, is listed in section A.9, "Unclear status", and is not counted as open.
- Eight rows are closed, with a date, by a statement that the behaviour is the rule or a stated limit (R42, R77, C75, E31, E33, E35, E219, E259), as is part of E274. They are treated as cured and have no entry.

**Rattle (TM).** The threat model has no marker for a cured item: its sections "Known holes", "Known bugs in the front end" and "Contracts that mislead" are lists of what stands now, in the present tense. Every bullet in them is taken as open. Two bullets of "Known holes" only point at the other two lists; they keep an id and are marked as umbrella entries. From "How it has been tested" only open items that no other entry covers were taken.

## Reading an entry

`- **id** · kind · phase · source line · status — description` (the status, copied from the row's last cell, is given for AnTT rows only)

- **id**: the source's own row id for AnTT. Rattle's bullets have none, so these were made up here and are stable within this file: `RH-nn` known holes, `RF-nn` front-end bugs, `RC-nn` contracts that mislead, `RT-nn` open items from the testing section, `AX-nn` open items that the AnTT record states in prose with no row.
- **kind** (AnTT, the record's own letters, SR:13): **F** a false statement was admitted as checked; **S** the item was well typed, but stale or not what the text meant; **N** a rule was not enforced, and nothing false followed; **Q** a query gave a wrong answer, and nothing was admitted.
- **phase**: which phase of the hardening plan should take it. **P2** AnTT checker (cache, axioms whose statements depend on inferred terms, kernels, 32-bit counters); **P3** Rattle front end (miscompilations, misleading contracts); **P4** guarantees (stack bounds, linker hardening, recheck); **P5** x86/Linux model; **P6** library and docs; **LATER** none of these.
- The description is a paraphrase for a newcomer. Where it and the source differ, the source is right.

How phases were assigned to AnTT rows: every cache row, every F row, the kernel-API and native-extension rows, and the rows that the record names as having yielded ⊥ under an accepted axiom are P2. The other elaborator rows (a tactic's choice, a text read another way, a privacy or scoping rule not enforced, the editor and formatter) are LATER one by one. Curing class C116 or E280 in P2 at the level of the mechanism (for example by refusing inferred terms or doubtful parses inside an axiom's statement) would take the sting out of many LATER rows without fixing them.

Words that recur, as the sources use them:

- **host**: a Rust program that drives AnTT through its API instead of the `antt` command; Rattle's compiler is one. "For hosts" means the command line alone does not reach the fault.
- **plug-in**: a tactic or piece of syntax that a host supplies.
- **accepted (allowed) axiom**: an axiom that the build lists as permitted. A fault "in or beneath an axiom's statement" changes what that axiom says, so it can make it say ⊥.
- **`_`, omitted term, implicit**: something the author left out and AnTT fills in. "Unforced" means AnTT picked a solution although more than one fits.
- **list entry**: one lemma or term in the list handed to a tactic such as `rw`, `simp` or `first_of`. A tactic call in AnTT is itself a term.
- **data goal**: a goal whose type has several distinct elements, so which term a tactic picks changes the meaning.
- **written-out version (twin)**: the same text with the inferred part written by hand. The two should mean the same term.
- **step, part, interface**: a build can be split into steps; a lower step hands on parts and interface files that later steps read in place of the source. **Warm cache**: checked files from an earlier run are reused. **Stale**: such a file no longer matches the source.
- **mount**: a library attached under a name by the project file. **Facade**: a module that only re-exports other modules' names.
- **`unfold … in`, sealed**: a definition can be sealed so that its body is hidden; `unfold … in` opens it locally, and AnTT makes a hidden constant for the result.
- **catch-all clause**: a clause that covers every remaining case and is copied once for each.

## Summary

| source | kind | entries |
|---|---|---|
| SR (AnTT) | F: false statement admitted, counted open by the record | 8 |
| SR (AnTT) | F: marked open, not counted by the record (native extensions) | 3 |
| SR (AnTT) | S: the cache gave a stale answer, or another than a fresh check | 22 |
| SR (AnTT) | S: a tactic's choice moved | 78 |
| SR (AnTT) | S: a text meant another term than it reads | 65 |
| SR (AnTT) | S: marked open, not counted by the record (kernel API) | 1 |
| SR (AnTT) | N: rule not enforced | 82 |
| SR (AnTT) | Q: wrong query answer | 1 |
| SR (AnTT) | **rows marked open, total** | **260** |
| SR (AnTT) | unclear status (not counted as open) | 15 |
| SR (AnTT) | open items stated in prose, with no row | 7 |
| TM (Rattle) | known holes (two are umbrella bullets) | 18 |
| TM (Rattle) | front end: silently runs other code | 61 |
| TM (Rattle) | front end: safe code can corrupt memory in an unproved build | 10 |
| TM (Rattle) | front end: unsafe code can use freed memory | 5 |
| TM (Rattle) | contracts that mislead | 78 |
| TM (Rattle) | open items from "How it has been tested" | 16 |
| TM (Rattle) | **total** | **188** |
| both | **all entries** | **470** |

By phase: P2 73, P3 155, P4 17, P5 3, P6 6, LATER 216.

## Cross-check against `antt/docs/overview.md`

The overview's table under "How it has been attacked" gives open counts by kind. SR:15 says how it sorts the rows: F; N; and S in three parts, a tactic's choice (148 rows listed by id), "the cache's other rows", and the rest.

| kind in the overview | overview | sorted strictly by table and kind letter | under the reading below |
|---|---|---|---|
| a false statement was checked | 8 | 8 | 8 |
| the cache gave a stale yes, or another answer than a fresh check | 21 | 19 of kind S; 21 with C46 and C28 | 21 (19, C46, R15) |
| a text meant another term than it reads | 65 | 66 (+1) | 65 |
| a tactic's choice moved | 78 | 78 | 78 |
| a rule wasn't enforced | 82 | 82 | 82 |
| total | 254 | 255 (+1) | 254, and C28 outside the five |

F, the tactic rows and N match with no judgement needed: the eight F rows are named at SR:18 to SR:25; 78 of the 148 listed tactic rows are marked open; and 82 open rows have kind N (27 R, 51 E, 4 C).

The other two match only under one reading, which is an inference. Sorting strictly by table, the open cache rows of kind S number 19, the open S rows of the other tables that are not tactic rows number 66 (36 E, 29 R with R15, 1 T), and two more open cache rows carry no S: C46 (kind F, of which a stale yes is left) and C28 (kind "-", "the class: no known instance"). That is 255 open rows where the overview has 254, and the record's own table by layer (SR:31 to SR:36) also sums to 255 (cache 30, elaborator 122, new elaborator 102, reading of text 1). The reading that makes all five numbers come out: the stale-cache 21 is the 19 cache rows, C46's leftover, and the one new-elaborator row that SR:36 counts as "1 stale" (taken here to be R15, the only such row that speaks of a verdict by folder against one by interface); the misread 65 is then 66 less R15; and C28, a class with no known case and no kind letter, is in none of the five. The other reading (C28 counted as the 21st cache row, R15 as misread) gives 21 and 66, one over the overview's 65. Section A.3 below holds C28 and R15 together, so it has 22 entries.

Not in the overview's five numbers at all, and so not part of the comparison: A6 and A10 (the kernel's Rust API; the overview says a Rust caller's misuse is not counted) and N1 to N3 (a trusted extension; SR:16 says they are not counted).

## A. AnTT (source: SR)

### A.1 F: a false statement was admitted — the eight that the record counts as open (8)

The descriptions follow the record's own summaries at SR:18 to SR:25 as well as the rows.

- **C93** · F · P2 · SR:391 · open (listed) — A link between build steps identifies an axiom by its name alone, so a changed axiom passes when steps were not run again (after an edit that no step read, a changed project file, an added, removed or unreadable file, or a folder standing in for another) or through a host's doing (its own resolver, a save during the check, a check that overlaps a running step, two working copies sharing an output folder, long checksums that agree in their last 32 bytes, a file overwritten in place while it is read); ⊥ has been accepted this way, in some of these cases with no axiom at all. Still open; `open_row_c93_…` now shows it.
- **C104** · F · P2 · SR:402 · open (listed) — The list of axioms that a re-exporting module (a facade) rests on leaves out the axioms of what it merely passes on, so over a stale facade, or for a file that only re-exports a name or a module, an axiom nobody accepted goes unlisted; a check of `src` or of a single file also omits the axioms of a dependency's module that is re-exported whole and used by no text. **Narrowed** on `prod-hardening`: a check of a folder below a library's root now lists what the folder passes on whole. The stale facade stays open, shown by `open_row_c104_…`.
- **C116** · F · P2 · SR:414 · open (fix) — A class: terms that AnTT infers in or beneath an accepted axiom's statement (a tactic's result, an instance, an implicit argument, the hidden constant of an `unfold … in`) depend on the order of unfolding, on limits and on spelling, which differ between runs, caches and routes, so the axiom can state ⊥ in one run and not in another. Standing faces include `grind`'s choice at data goals, `simp` under another step limit, the alternative `first_of` takes, interfaces versus sources, and hosts that lend files or list libraries in another order; ⊥ was drawn by the plain command at default limits. Still open; `open_row_c116_…` now shows it.
- **C117** · F · P2 · SR:415 · open (listed) — For a host: when a plug-in, or a flat module name, falls back on a refused path inside an accepted axiom's statement, different runs (warm, cold, or over a lent file) cut a cycle of paths at different points, so the axiom reads differently and ⊥ is accepted.
- **C125** · F · P2 · SR:422 · open (fix) — For a host: when the old files in a build step's folder cannot be moved aside as a check begins (a rename fails), new files are written beside them and the check above accepts the mixture for good; over a plug-in's fallback an accepted axiom can then read differently, and ⊥ is accepted. The record's workaround is to give each step an empty folder. Still open: a fix that refuses a step whose old parts can't be moved away was tried and dropped: it also refused a check over a cache folder that can't be written, which five existing tests require to warn and go on (`a_cache_that_cannot_be_written_is_told`, `an_unwritable_cache_directory_is_said_once_and_changes_nothing_else` and three in `tests::below`).
- **E273** · F · P2 · SR:708 · open (listed) — For a host: a library's root file that is missing or unreadable counts as empty, so under `open … use *` a name silently leaves the library for an opened record field, an accepted axiom reads differently, and ⊥ is accepted (narrowed on Dec 13 to a host's term, where another library's line that led to a plug-in tactic's own set is changed, or mounts are swapped).
- **E280** · F · P2 · SR:715 · open (listed) — A class: where AnTT reads a name, an operator, a fixity or an import otherwise than its rules say, the text is accepted with another meaning instead of being refused, and in or beneath an accepted axiom's statement that can give ⊥ from ordinary source. Its own case: an operator that is hidden, shadowed further down or refused by a host is read as another operator, as a plain name, at the refused one's precedence, or as the built-in connective. Four cures were tried and each refused a legitimate notation; most members found since Dec 15 have no row of their own. Still open; `open_row_e280_…` now shows it.
- **E291** · F · P2 · SR:726 · open (listed) — A path that AnTT cannot inspect (very deep, behind some 40 symbolic links, in a folder closed to the reader, or below a module whose header does not parse) is taken at face value or as absent: a mount can be served another library's folder, a left-over interface can stand in for source that is there, a module's second file is listed and not read, and a link that vanishes during the check makes a library count as external. An accepted axiom then reads differently, and ⊥ has been accepted. **Fixed** on `prod-hardening` (commit "antt: refuse where it can't look (row E291)"), with tests in `antt/crates/antt/tests/cli_out_of_sight.rs`.

### A.2 F: marked open, not counted by the record (3)

Native extensions are trusted code (SR:16, SR:790), so the record does not count what one computes.

- **N1** · F · P2 · SR:279 · open (listed) — A native extension's operation can be bound to a definition it was not written for, which gives a closed proof of ⊥; the trust report names the extension. The record does not count this, because enabled extensions are trusted.
- **N2** · F · P2 · SR:280 · open (same door; not listed) — Through the same door as N1, an honest native extension can be bound to a declaration that is stricter than the one it implements.
- **N3** · F · P2 · SR:281 · open (listed) — A host's own native extension registered under one of AnTT's built-in names is bound to the main kernel's operations by number, and its values are read in the kernel's encoding (narrowed on Dec 11).

### A.3 S: the cache gave a stale answer, or another answer than a fresh check (22)

C46 has kind F in its row; what is left of it is a stale yes. C28 has no kind letter. R15 sits in the new elaborator's table and is placed here by the inference explained in the cross-check.

- **R15** · S · P2 · SR:129 · open (listed) — Checking a library from its source folder and checking it through its interface file can give two different verdicts (the one new-elaborator row that the record's layer table counts as stale rather than misread).
- **C28** · – (class) · P2 · SR:326 · open (fix) — The cache's faults taken as a class. The row says only "the class: no known instance; tested, not proved"; it is read here as the standing possibility that a cached answer differs from a fresh check in a way no listed row covers.
- **C29** · S · P2 · SR:327 · open (as designed) — The cache trusts a plug-in's declared identity and version mark, so a plug-in that changes its behaviour without changing them leaves stale answers. Left as designed: plug-ins are trusted, and this breaks their contract.
- **C30** · S · P2 · SR:328 · open (as designed) — A plug-in that depends on data the cache does not track leaves stale answers. Left as designed: it breaks the plug-in contract.
- **C46** · F (what is left: S) · P2 · SR:344 · open (listed) — A race in which lower build steps are rebuilt while a check above them runs: the routes to a false statement are now tracked under C93, but a stale "accepted" can remain after a raced first check, as can a stale privacy line, also from the command line after switching branches during a check over interfaces.
- **C68** · S · P2 · SR:366 · open (listed) — Over prebuilt parts a module's definitions unfold in a different order, so a tactic call hits the memory limit, a retry picks another lemma, and a build step accepts a lemma that one check of the whole project refuses (the effect stays inside that step).
- **C82** · S · P2 · SR:380 · open (listed; breaks the contract) — A host whose path resolver declares mounts without a project file gets a single cache key for all mounts, so a stale "accepted" survives after a mount is moved (the host is breaking its contract; narrowed on Dec 12).
- **C84** · S · P2 · SR:382 · open (listed) — In a host's editor session, a name can resolve to a different module when a cache is in use than when it is not.
- **C85** · S · P2 · SR:383 · open (listed) — The language server reports no change when a lower build step rewrites a mounted interface file, so the editor keeps showing stale results (narrowed on Dec 12).
- **C87** · S · P2 · SR:385 · open (listed) — Through an interface over a mounted folder, a change further down to an `instance` marking or to a ruleset's lemma list goes unnoticed, leaving a stale "accepted" (narrowed on Dec 12).
- **C94** · S · P2 · SR:392 · open (listed) — Where a child module became a mount, an interface lists the name but leaves the mount out, so a stale part stands in for it and text refers to a different item; `--recheck-links` now refuses this except for stale entries that arrive through a mount.
- **C105** · S · P2 · SR:403 · open (listed) — A host's build step that is run again under other limits and refused leaves its old output file in the folder, and the check above takes that file as the step's result; more generally a file the step did not write can still count as its own.
- **C106** · S · P2 · SR:404 · open (listed) — In a host's build steps, a check over a warm cache accepts where a check from an empty cache stops, after an import route or a limit has changed (two shapes); a check from source accepts as well.
- **C107** · S · P2 · SR:405 · open (listed) — Two entries of one module share a name, one refused and one private, and over a warm cache a reader binds to the private one (narrowed on Dec 13 to a declaration's record, in a run that stays refused).
- **C108** · S · P2 · SR:406 · open (listed) — With holes allowed, an axiom that has since become a hole behind a prebuilt part is still reported as the axiom over a warm cache.
- **C112** · S · P2 · SR:410 · open (listed) — The fixity of an operator that an interface passes on is not checked against anything, so after it changes further down, text above is still parsed with the old fixity, even in a linked check.
- **C113** · S · P2 · SR:411 · open (fix) — When the main kernel hits its byte limit it starts again another way and records a plain "accepted", so the cached file is served to a run with more memory that would have stopped at the step limit: a true statement passes only when the cache is warm.
- **C114** · S · P2 · SR:412 · open (listed) — Over a stale build step, the name AnTT generates for an argument-applying import line is taken by another line of the same module, so a re-exported name refers to a private item's application.
- **C118** · S · P2 · SR:416 · open (listed) — For a host with no project file, a module whose wildcard-opened field is named like a module that later uses it stays accepted over a warm cache, where a cold check refuses it.
- **C126** · S · P2 · SR:423 · open (fix) — The project file is read more than once during a run, so if it is replaced in between, a different library is checked or is written into an interface.
- **C127** · S · P2 · SR:424 · open (fix) — A module file that appears after its folder was listed is credited with its `mod` line but is never actually checked.
- **C128** · S · P2 · SR:425 · open (listed) — A class: a plug-in tactic can learn about the session through public calls and fields that record no cache dependency (a native operation or literal, whether an item is an axiom, the instances, the clauses of a promised item), so a cached file stays accepted where a fresh check refuses, and can rest on native code that no report lists.

### A.4 S: a tactic's choice moved with spelling, order, the cache or an option (78)

These are the open rows among those that SR:15 lists as "a tactic's choice". In each, the same text can come out as a different term, because a tactic picked differently. The rows that name `rw`, `simp`, `grw`, `search`, `omega`, `cc`, `grind`, `grind_qf` or `first_of` were drawn on the tactics as they stood until Dec 15; SR:11 says their texts were run again on the replacements and these rows were left open.

- **R6** · S · LATER · SR:120 · open (listed) — A tactic call that ought to wait before choosing a term is skipped when its goal is not obviously a data type, so a different term can be chosen.
- **R13** · S · LATER · SR:127 · open (listed) — A host-supplied (plug-in) tactic is handed no hypotheses at all once 64 or more are in scope, so it can build a different term.
- **R14** · S · LATER · SR:128 · open (listed) — `simp L at h` makes its final decision while a list entry still depends on an unsolved outer `_`, so the hypothesis ends up with a different stated type.
- **R18** · S · LATER · SR:132 · open (listed) — Postponed tactic calls are finished in order of source position, so a syntax tree that a host builds can get two verdicts or two terms depending on the order of its pieces.
- **R22** · S · LATER · SR:136 · open (listed) — A list entry whose `_` would be solved by a `let` that is still being elaborated is skipped, so the `hlevel` tactic uses a different entry.
- **R23** · S · LATER · SR:137 · open (listed) — A `simp` inside a list entry succeeds although a hypothesis is not yet fully known, and that decides which alternative `first_of` picks at a data goal.
- **R27** · S · LATER · SR:141 · open (listed) — A tactic call that fails inside the lemma list of another call which is never run is silently skipped, so `first_of` picks a different alternative.
- **R32** · S · LATER · SR:146 · open (listed) — The unsolved part of a record that was split into its fields, in a listed call, is matched like an ordinary argument and receives a solution that nothing forces (narrowed on Dec 11).
- **R35** · S · LATER · SR:149 · open (listed) — Inside its own block, a constructor applied to fewer fields than it has, and listed by its full path, is skipped, so another list entry is used.
- **R38** · S · LATER · SR:152 · open (listed) — `rw` decides from the head symbol of an entry whether the list should fill its omitted arguments first, so adding an unused `let` changes which occurrence is rewritten.
- **R39** · S · LATER · SR:153 · open (listed) — A later `simp` runs before an earlier call whose result determines a hypothesis, and so solves for a different value.
- **R41** · S · LATER · SR:155 · open (listed) — A named argument is matched to the last parameter of that name, so `rw` rewrites a different occurrence than intended (narrowed on Dec 11).
- **R46** · S · LATER · SR:160 · open (listed) — Under a binder, `rw` skips an occurrence that mentions the bound variable only in an unreachable case, and rewrites elsewhere.
- **R49** · S · LATER · SR:163 · open (listed) — Under a binder, `rw` evaluates a call before matching, so it picks an occurrence that mentions the bound variable only in its unevaluated, as-written form.
- **R50** · S · LATER · SR:164 · open (listed) — A solved `_` is written out using the first of two functions that are textually alike, so `simp` applies a different lemma, or the item is recorded as resting on an axiom that its text never names.
- **R52** · S · LATER · SR:166 · open (listed) — Behind a typed `let` or a wrapper, `rw` fills an entry's arguments in the order of the side it happened to match, which can give a different rewrite than the plain form.
- **R53** · S · LATER · SR:167 · open (listed) — The memo table of the rewriting search is keyed by bound-variable names, so renaming a bound variable can change the value that is found.
- **R55** · S · LATER · SR:169 · open (listed) — `rw L at h` skips the recursive call that remains after a clause has fired and rewrites a later occurrence; ordinary code can hit this.
- **R56** · S · LATER · SR:170 · open (listed) — An omitted term that an inferred constructor introduces inside a list entry escapes from the tactic call, so later text gets to decide it.
- **R57** · S · LATER · SR:171 · open (listed) — The recursive call that remains after a clause fires is read back as a raw case split, so a later `rw` or `simp` picks a different occurrence or lemma; ordinary code can hit this.
- **R61** · S · LATER · SR:175 · open (listed) — What the `cc` tactic finds for a recursive call's omitted argument during a trial elaboration of the clause is kept, so the compiled eliminator or a value differs from the written-out version.
- **R62** · S · LATER · SR:176 · open (listed) — In a copied catch-all clause, the alternatives of a `first_of` stop sharing what they computed, so a later alternative answers instead of the first.
- **R63** · S · LATER · SR:177 · open (listed) — A plug-in tactic that is given the whole context receives induction hypotheses without their types, and so builds a different term.
- **R67** · S · LATER · SR:181 · open (listed) — A tactic fills an entry's omitted argument that the rule "all elements of an empty type are equal" leaves undetermined, so a different term comes out.
- **R70** · S · LATER · SR:184 · open (listed) — The empty-type equality rule stays switched on inside a plug-in's run after a failed `assumption` or `hlevel` call, so the plug-in chooses a different term.
- **R71** · S · LATER · SR:185 · open (fix) — In a record with more than 64 fields, a tactic call at a path type is resolved later than in a small record, so text is accepted whose small-record counterpart is refused.
- **R74** · S · LATER · SR:188 · open (fix) — The tactics' matcher caches a "no match" answer and serves it again after more has become known, so `rw l at h` skips the first occurrence.
- **R76** · S · LATER · SR:190 · open (listed) — Whether the matcher makes its second, later attempt depends on which occurrence it visited last, so `grw` skips the first occurrence.
- **R81** · S · LATER · SR:195 · open (listed) — In the matcher's second pass, a recorded variable is dropped when its type cannot be stated without another variable, so `rw` fails or rewrites a different occurrence.
- **R85** · S · LATER · SR:199 · open (listed) — Inside `first_of`, a set of instances that was itself refused is silently skipped, so a different alternative answers.
- **R86** · S · LATER · SR:200 · open (listed) — The matcher's answer at an occurrence depends on state left behind by earlier traversals, so processing one `rw` entry changes which occurrence the next entry rewrites.
- **R87** · S · LATER · SR:201 · open (listed) — Beyond a million steps, a step counter that an earlier entry started decides which occurrence a later `rw` entry rewrites.
- **R94** · S · LATER · SR:208 · open (listed) — Beyond four million steps, a tactic call that is run again discards what it had already computed, so a different `first_of` alternative answers.
- **R95** · S · LATER · SR:209 · open (listed) — After 4,096 rounds of a tail recursion, `rw` no longer sees the call at its end and rewrites a later occurrence.
- **R98** · S · LATER · SR:212 · open (listed) — In its last attempt, `search` at a data goal may take a value from instance look-up in preference to a term the user listed.
- **R104** · S · LATER · SR:218 · open (listed) — When `simp`'s case-splitting stage is cut off at its iteration limit, a later attempt leaves a different goal, so a value at a data goal depends on that limit.
- **R105** · S · LATER · SR:219 · open (listed) — The part of `grind` that runs as `grind_qf` can produce, at a data goal, a value that differs from the written-out version; in everyday code it can make up a field of the goal that nothing determines (an error or a result), with only a note saying that this path produced the term (compare class C116).
- **R106** · S · LATER · SR:220 · open (listed) — A plug-in that delegates to `grind` receives fewer hypotheses once 64 names are in scope, so adding unused names can change the value found.
- **R107** · S · LATER · SR:221 · open (listed) — Universe-level joins left behind by a traversal are counted once per copy, so the matcher can skip an occurrence purely because a counter limit was reached.
- **R108** · S · LATER · SR:222 · open (listed) — A plug-in tactic that checks a piece of text before looking up an instance is handed an instance over a variable with no type, and takes a different path.
- **R112** · S · LATER · SR:226 · open (listed) — In its last attempt, `search` may guess a composition term at a sealed type that hides data, and that guess selects a value.
- **R113** · S · LATER · SR:227 · open (listed) — `rw` does not look up an instance at an occurrence whose type has only one element, so it skips that occurrence and rewrites a later one.
- **R124** · S · LATER · SR:238 · open (listed) — Beyond 100,000 steps, a closing `simp` leaves instance arguments out, so where the goal hides data the proof can be a different one and can rest on a different axiom (compare class C116).
- **R132** · S · LATER · SR:246 · open (listed) — In `search`'s final attempt with its goal written out, a counter at the default depth can decide which value is chosen at a data goal; the same happens at a path in a type with loops, or in a universe, with no counter involved and no note.
- **R135** · S · P2 · SR:249 · open (fix) — The memo table of tactic calls is keyed by a hash that two deliberately chosen numerals can share, so a second call at a data goal reuses the first call's term on one code path and not on another (the record names a forged twin of this key as a possible face of class C116; none was drawn).
- **R139** · S · LATER · SR:253 · open (listed) — With more than 64 variables in scope, `rw` fails to notice that an omitted term is still unsolved, so its choice fixes a value outside its own call.
- **E34** · S · LATER · SR:469 · open (listed) — Under a `let`, and in a few other places, writing out an implicit argument can still change the proof that a tactic produces (users met it as a refusal; narrowed on Nov 28).
- **E39** · S · P2 · SR:474 · open (listed) — `search` and `grind` pick some term at a goal whose type is data (a type with several distinct elements), so a statement that contains such a call can mean something other than intended (met by users in an audit of Rattle's; this is the root of several faces of class C116).
- **E42** · S · LATER · SR:477 · open (listed) — In one remaining corner, elaborating a tactic call inside a type twice can still produce two different terms.
- **E54** · S · LATER · SR:489 · open (listed) — What `rw e at h` or `simp e at h` makes the hypothesis state can depend on whether an `unfolding` line is present (narrowed on Dec 8).
- **E66** · S · LATER · SR:501 · open (listed) — `rw` and `simp` go ahead while a listed term's type is still partly unknown, so the value differs from the one obtained with the implicit argument written out (narrowed on Dec 11).
- **E70** · S · LATER · SR:505 · open (listed) — A tactic call inside a term that a plug-in tactic tries out cannot be postponed, so the other term is taken and a value changes when an implicit is written out (found with Rattle; narrowed on Nov 28).
- **E77** · S · LATER · SR:512 · open (listed) — A tactic call that is run in place reads a comparison still pending outside it, and returns a different path than it does with the implicit written out (narrowed on Nov 28).
- **E81** · S · LATER · SR:516 · open (listed) — An omitted term in an entry of `rw … at` is fixed while a definition is sealed and matched once the definition unfolds, so the resulting statement changes with an `unfolding` line.
- **E83** · S · LATER · SR:518 · open (listed) — A tactic inside an author-supplied term finds hypotheses by the binders' own spellings instead of the names lent to it, so it can pick a different hypothesis.
- **E93** · S · LATER · SR:528 · open — What `simp … at h` makes the hypothesis state depends on whether an implicit argument or a universe level in an entry's type is written or inferred.
- **E96** · S · LATER · SR:531 · open (listed) — `rw (l, q)` also applies the equation that was used to fill a premise, if its type spells out a pair, a path or a unit (narrowed on Nov 28; the `grw` form is left).
- **E101** · S · LATER · SR:536 · open (listed) — `simp` treats a law such as `f x y ≡ f x x` as a permutation rule, so the order of binders decides both whether it succeeds and what is stated.
- **E104** · S · LATER · SR:539 · open (listed) — `simp` asks "no further step?" of the text as written, so under a listed loop or automorphism a closed value changes when an abbreviation is used.
- **E107** · S · P2 · SR:542 · open (listed) — The value that `grind`, `grind_qf` or `search` picks at a goal with several inhabitants changes with an `abbrev`, with η-expansion or with the position of binders (compare class C116).
- **E115** · S · LATER · SR:550 · open (listed) — `simp` and `rw` treat a lemma about a `where` function differently from one about a top-level `abbrev` with the same clauses (narrowed on Nov 28, Nov 29 and Dec 1).
- **E126** · S · LATER · SR:561 · open (listed) — `first_of`, `rw` and `simp` pick a different lemma or occurrence at `K a` than at `K tt` when `a` has the unit type, so a value changes between two spellings that are equal.
- **E133** · S · LATER · SR:568 · open (listed) — When a tactic's look-up of an entry's instance is refused it silently uses a hypothesis instead, so marking a declaration `pub` changes its statement.
- **E135** · S · LATER · SR:570 · open (listed) — `search` at a data type goes by how a solved `_` happens to be written, so a value changes with an unrelated `rw` or with a recursive call's omitted argument.
- **E138** · S · LATER · SR:573 · open (listed) — Inside a record declaration, `search` uses a hypothesis for an earlier field's instance argument, so the field's type is not what the same text means outside the record.
- **E152** · S · LATER · SR:587 · open (listed) — A tactic that enters its goal treats the signature's unbound implicit as a hypothesis, so a value changes under η-expansion.
- **E154** · S · LATER · SR:589 · open (listed) — Under a permuting law, `simp` orders a clause's variables by their positions in the compiled match, so a statement depends on another clause's recursive call (narrowed on Dec 8).
- **E162** · S · LATER · SR:597 · open (listed) — `rw` rewrites the base case of the recursive call that a clause leaves behind, so along a loop a value depends on how an equal goal is spelled (narrowed on Dec 11).
- **E218** · S · LATER · SR:653 · open (listed) — A name with no entry in scope, such as a recursive field, hides nothing from a tactic, which then takes the outer variable that should be hidden.
- **E224** · S · LATER · SR:659 · open (listed) — Under a low step limit a type's derived definitions are refused, and `first_of` then goes past `hlevel` and produces a different term.
- **E244** · S · LATER · SR:679 · open (listed) — Whether the lemma list or the match fills an omitted argument of `rw` first depends on which implicits are written.
- **E245** · S · LATER · SR:680 · open (listed) — A tactic call in a block's header picks a different entry for a public member than for a private one, so the header has two types.
- **E251** · S · LATER · SR:686 · open (listed) — Beside an unused record, `search` fills a rewriting lemma's instance with that record's field.
- **E254** · S · LATER · SR:689 · open (listed) — `rw L at h` skips the recursive call that a fired clause leaves at a variable and rewrites a later occurrence; ordinary code can hit this.
- **E255** · S · LATER · SR:690 · open (listed) — `grind` enters a goal's instance binder and fills an entry's instance with a global one, although the bound one fits too.
- **E256** · S · LATER · SR:691 · open (listed) — `first_of` in an abstract lemma carries on while an entry's own omitted term is unsolved, and a later definition that unfolds the lemma gets a different value.
- **E258** · S · LATER · SR:693 · open (listed) — `rw` tries at most 64 ways to settle a lemma's instance; past them it silently rewrites a different occurrence.
- **E263** · S · LATER · SR:698 · open (listed) — Inside a call, `hlevel` in an eliminator's first case decides before a later case forces an omitted term, and so gives a different value.

### A.5 S: a text meant another term than it reads (65)

- **R1** · S · LATER · SR:115 · open (listed) — The hidden sealed constant that AnTT creates for an `unfold … in` expression can capture a variable it never uses (under `∨` and by about a dozen other routes), so the stored term differs from the one the same text gives in its written-out form.
- **R3** · S · LATER · SR:117 · open (listed) — In the catch-all clause of a bare `elim`, or in a binder group such as `(x y : T)`, one piece of text is elaborated more than once and the copies can come out as different terms.
- **R4** · S · LATER · SR:118 · open (listed) — When a tactic call inside a type is elaborated twice, the two results are compared only where the goal is obviously a data type, so elsewhere two different readings can pass unnoticed.
- **R5** · S · LATER · SR:119 · open (listed) — Inside a type under a disjunction of faces (`∨`), a postponed check is resumed separately in each branch, so the branches can settle it differently.
- **R45** · S · LATER · SR:159 · open (listed) — In `rw L at h`, an implicit record argument is solved in full from a single known field, although nothing forces its other fields.
- **R51** · S · LATER · SR:165 · open (listed) — A `_` that occurs only beneath another `_` is solved by unfolding a call, so a lemma that should match that call no longer finds it.
- **R54** · S · LATER · SR:168 · open (listed) — A `_` at a simple pattern is solved by the call that one side has been evaluated to, so a lemma that should match that call finds nothing.
- **R60** · S · LATER · SR:174 · open (listed) — An omitted argument of a recursive call that must equal a pattern with an unnamed implicit field is generalised further than needed, so the compiled eliminator differs from the one the written-out text gives.
- **R66** · S · LATER · SR:180 · open (listed) — A `_` that occurs only beneath a proof of an empty type is solved from how that proof happens to be written, although all such proofs are equal and nothing forces the choice (narrowed on Dec 13 to an entry of a tactic's list).
- **R68** · S · LATER · SR:182 · open (listed) — Two instances that differ only beneath proofs of an empty type both match, so an instance look-up or a tactic call can take either one.
- **R69** · S · LATER · SR:183 · open (listed) — An omitted proof of a negation in a recursive call is taken to be the pattern's own proof, so the compiled eliminator differs from the written-out version.
- **R72** · S · LATER · SR:186 · open (listed) — Which variables a term is abstracted over, or the generated name it receives, depends on the term's size, in three known shapes.
- **R73** · S · LATER · SR:187 · open (fix) — Once the table of evaluated values is large enough to start forgetting entries, adding an unused `let` can give an omitted term a different solution.
- **R88** · S · LATER · SR:202 · open (listed) — A dotted path can mean two different things within one file depending on where it is written: beside a named block whose name is its first component, or after a second argument-applying import line under the same name (narrowed on Dec 12).
- **R89** · S · P2 · SR:203 · open (listed) — In a `mutual` block, a fixity declaration for an operator that an import line brought in is silently dropped, so a chain of that operator parses with a different precedence or associativity there (narrowed on Dec 12). The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **R92** · S · LATER · SR:206 · open (listed) — In a named block, an import line inside a section that brings in a constructor is not checked against the names the block declares later, so one name ends up with two meanings.
- **R101** · S · P2 · SR:215 · open (listed) — An import line that goes through a type's name can bring in a different constructor than the same path means as a term, or is accepted above the line that imports the type. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **R103** · S · LATER · SR:217 · open (listed) — An instance that is re-exported at specific arguments loses those arguments when a host lends it to a snippet, so a different value is accepted (narrowed on Dec 12).
- **R111** · S · P2 · SR:225 · open (listed) — A name from a wildcard import that is spelled like the library's own name hides the first component of an import line below the header. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **R114** · S · LATER · SR:228 · open (listed) — An omitted term is solved by a path applied at an interval variable that the path ignores, so a constant gains an unused dimension argument; and through a coercion (`coe`) a statement can still depend on what was elaborated earlier.
- **R120** · S · LATER · SR:234 · open (listed) — When an omitted record has two proof fields, one given by the text and one unsolved, the whole is replaced by the term its data fields name, so the given proof is swapped for an equal but different one.
- **R121** · S · LATER · SR:235 · open (listed) — Whether an omitted term is split into record fields, or a composition reduces, depends on what was elaborated before, so an unrelated line can change a value.
- **R126** · S · LATER · SR:240 · open (listed) — After a limit on unproductive work is reached, an omitted term takes the form of a later, still-unreduced type, so a value found through a tactic can change.
- **R128** · S · LATER · SR:242 · open (listed) — A proof argument that two calls both discard is taken from whichever argument was recorded first, so a value found through a tactic depends on the order of arguments or of `let`s.
- **R129** · S · LATER · SR:243 · open (fix) — For an indexed family whose index is a coercion along a path field, a compiled case uses the outer variable in place of its own, so a clause means a different term than written.
- **R130** · S · LATER · SR:244 · open (listed) — After a share of the step budget is spent, an omitted term is written in a different form, and pattern matching, derived definitions and the field rule read that form textually, so an eliminator or a type depends on a step count.
- **R131** · S · P2 · SR:245 · open (listed) — A library mounted behind a name that an import line applies to arguments receives none of those arguments, so its instance is looked up afresh and the resulting type differs. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **R133** · S · LATER · SR:247 · open (listed) — Instance look-up rules a candidate out because one premise has no match yet, although the goal may still supply it, so a general statement and a specialised copy of it can pick different instances.
- **T9** · S · LATER · SR:300 · open (listed) — A tab before the first line of a term that a host supplies counts as one column, so a layout-sensitive `do` block is grouped differently from how it looks (narrowed on Nov 28).
- **E29** · S · LATER · SR:464 · open (as designed) — `elim x` is a fold (a recursion), not a case split, so cases that refer to `x` under another name compute values the author may not expect. Left as designed.
- **E30** · S · LATER · SR:465 · open (as designed) — A word in a pattern that was meant as a constructor can instead bind a fresh variable, so the clause matches everything; AnTT warns and still accepts, and a misspelled pattern abbreviation gets no warning inside a block or under the file's own `mod` line (met by users; left as designed).
- **E36** · S · LATER · SR:471 · open (as designed) — A λ passed to a function or a tactic can bind an implicit-argument position, and two correct operator sections are refused. Left as designed: implicits belong to declared signatures only.
- **E37** · S · LATER · SR:472 · open (listed) — A name that the prelude brings in is silently passed over in favour of an operator that has that name as one of its parts.
- **E40** · S · LATER · SR:475 · open (listed) — A name that a declaration binds in one place silently refers to an outer item of the same name in another.
- **E41** · S · LATER · SR:476 · open (listed) — A longer multi-part operator that repeats the first part of a shorter one silently takes over a chain that belongs to the shorter one.
- **E49** · S · LATER · SR:484 · open (listed) — Under `rw … at h`, an instance that is not found is left for type inference to fill, so a value changes when an `unfolding` line is added (narrowed on Nov 27, Nov 28 and Dec 11).
- **E69** · S · LATER · SR:504 · open (listed) — In a term that a host supplies below a module, a name that the module has both privately and publicly is read as one or the other depending on what else the term names (narrowed on Nov 28).
- **E88** · S · LATER · SR:523 · open (ask) — A tuple is elaborated as a boxed value at a composite type but as a plain pair once that type has computed to a product, so a general statement and a specialised copy of it can differ. Status is "open (ask)".
- **E118** · S · LATER · SR:553 · open (listed) — Whether a clause's `where` block can see the signature's last instance argument depends on how another clause binds it (narrowed on Nov 28).
- **E124** · S · LATER · SR:559 · open (listed) — Whether instances lent by a host count inside its term is decided by scanning the term's spelling, so a value changes with a set's name or with an identity wrapper (narrowed on Nov 29).
- **E130** · S · LATER · SR:565 · open (ask) — A function's recursion structure is derived from the text of its calls, so writing out an omitted implicit by its own solution can give a function that is not interchangeable with the original. Status is "open (ask)".
- **E156** · S · LATER · SR:591 · open (ask) — The hidden sealed constant of an `unfold … in` is abstracted over exactly the variables that the spelling of its type and body mention, so two equal spellings give different stored terms. Status is "open (ask)".
- **E172** · S · P2 · SR:607 · open (listed) — An operator that is imported with two different fixities takes the first line's, so the order of `use` lines changes how an expression parses. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **E182** · S · LATER · SR:617 · open (listed) — A clause on a path constructor is dropped where an index forces the value on its boundary, so a later clause applies instead.
- **E190** · S · P2 · SR:625 · open (listed) — A record and an argument-applied module that share one name are told apart by the order of lines, or by their first component (narrowed on Dec 12 and 15). The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **E191** · S · LATER · SR:626 · open (listed) — Inside its own block, a full path to a constructor takes the block's parameter at a type that is still unknown; the same happens in operator form.
- **E214** · S · LATER · SR:649 · open (listed) — A member of a block's ruleset loses the arguments of its `use` line once the block ends.
- **E234** · S · LATER · SR:669 · open (listed) — A host's line of arguments under `unfold … in` is passed on as if it belonged to another definition.
- **E248** · S · LATER · SR:683 · open (listed) — `antt fmt` (the formatter) merges two binders whose type contains a tactic that another module re-exports under a new name, and the statement changes.
- **E265** · S · LATER · SR:700 · open (listed) — What a plug-in is told about a module behind a re-exporting row depends on an unrelated declaration further down, and so does the value it produces.
- **E267** · S · LATER · SR:702 · open (listed) — A path behind an alias for an argument-applied import reached a child module with none of the arguments, so a different instance was looked up (narrowed on Dec 12).
- **E269** · S · P2 · SR:704 · open (listed) — Behind a name that is both a module and a type, an operator means the module's in infix form and the type member's in prefix form, so a false equation is accepted with only a warning that names the member, and under an accepted axiom ⊥ is accepted from source. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **E275** · S · LATER · SR:710 · open (listed) — Where a type's derived definitions meet a limit, or the type is refused, a path to one of its members carries on into the module of the same name; the check fails, but queries still answer with that reading.
- **E277** · S · LATER · SR:712 · open (listed) — An `unfolding` line changes which side of an index equation a match solves, so a value changes along a loop.
- **E278** · S · LATER · SR:713 · open (listed) — Where a name is both a type and a module, a path that a host lends behind it is bypassed in operator form, so a different value results.
- **E281** · S · LATER · SR:716 · open (listed) — `open … use *` supplies a name that a wildcard import would bring and that the file declares further down, so a term above refers to the record field.
- **E282** · S · LATER · SR:717 · open (listed) — An edit that the editor offers for a hole is narrower than the hole, so a `do` block later on the same line shifts against its continuation lines and another term changes.
- **E283** · S · LATER · SR:718 · open (listed) — With a host's plug-ins loaded, the formatter drops the parentheses round a name that is spelled like a plug-in tactic's keyword, and the term changes.
- **E285** · S · LATER · SR:720 · open (listed) — The editor's case split at a hole above a catch-all clause leaves out the cases of path constructors, which then fall to the catch-all.
- **E286** · S · LATER · SR:721 · open (listed) — The editor treats names that a block's `use` line brings in as free, so a split's new variable can coincide with a constructor (and cases fall to a catch-all clause), or a helper's name can hide another.
- **E287** · S · LATER · SR:722 · open (listed) — The editor's case split copies a probe's text under a pattern that binds the split variable's name anew, so the copied text means a different term.
- **E288** · S · P2 · SR:723 · open (listed) — A second project file below `src` can mount another folder under a library's name, so a check of the folder and a command on a single file read the same text in two ways.
- **E296** · S · LATER · SR:727 · open (fix) — `antt fmt` writes through a symbolic link into another project's file using this project's operator fixities, so a term there changes.
- **E302** · S · P2 · SR:731 · open (listed) — Operators behind a path are matched by spelling, and the keyword `package` and a block named `«package»` are spelled alike, so beside that block's operator a library's operator takes the block's meaning: a statement that is false as written passes, and under an accepted axiom ⊥ is accepted from source. The record lists this row among the E280-class members from which ⊥ was actually drawn.
- **E303** · S · LATER · SR:732 · open (listed) — A header line that applies a module and would bring in the name of one of the file's own parameters is silently passed over, so the name means the parameter.

### A.6 S: marked open, not counted by the record (1)

- **A6** · S · P2 · SR:266 · open (as designed) — Through the kernel's Rust API, raw handles from another session (and, since Dec 3, scratch handles from another thread) are read as if they were the caller's own: the result is well typed as printed but is not the term the caller meant. Left as designed; the overview does not count API misuse.

### A.7 N: a rule was not enforced, and nothing false or misread followed (82)

- **R8** · N · LATER · SR:122 · open (listed) — The value being eliminated by an `elim` that has no motive is allowed to flow into an argument, which the rule forbids.
- **R9** · N · LATER · SR:123 · open (listed) — Ill-typed text inside a tactic-list entry that ends up unused is never checked, in four known shapes (narrowed on Dec 11).
- **R10** · N · LATER · SR:124 · open (listed) — An instance argument can be filled in without running the instance look-up that the rules require.
- **R11** · N · LATER · SR:125 · open (listed) — In a draft that still has holes, a hole can be skipped or handled late, or can hide a universe level beyond the allowed maximum.
- **R16** · N · LATER · SR:130 · open (listed) — When a trial elaboration is kept, the elaborator's own error is lost, so a plug-in's fallback ("or else") carries on past text that should have been refused.
- **R17** · N · LATER · SR:131 · open (listed) — A written `_` or a typed pattern inside a tactic-list entry can be thrown away unchecked together with the `let`, the λ or the named pattern argument around it (narrowed on Dec 11).
- **R26** · N · LATER · SR:140 · open (listed) — A recursive call whose omitted argument depends on a parameter of the enclosing block is accepted in a clause that names that argument column, where the recursion rule should refuse it.
- **R36** · N · LATER · SR:150 · open (listed) — A written `_` under a λ in a list entry is solved by η-expansion, so `rw` tries an unintended bare instance first.
- **R48** · N · LATER · SR:162 · open (listed) — A depth bound written on `search` that happens to equal the default is not applied in the tactic's second pass.
- **R58** · N · LATER · SR:172 · open (listed) — A `let` written outside an `unfold … in` is evaluated as if it were inside, so the hidden constant made for the form is abstracted over fewer variables than specified.
- **R59** · N · LATER · SR:173 · open (listed) — A function inferred as an argument is recorded as its unfolded body, so another module's private name can end up in a public statement.
- **R75** · N · LATER · SR:189 · open (listed) — From 13 nested interval dimensions on, a face condition is attached to a value that does not mention it, so a found term is written differently.
- **R78** · N · LATER · SR:192 · open (listed) — Instance look-up accepts a candidate whose type continues behind an `abbrev`, but refuses the same candidate when the abbreviation is written out.
- **R79** · N · LATER · SR:193 · open (listed) — When two instance goals look alike but resolve differently, whether a look-up succeeds or is refused depends on what was elaborated earlier.
- **R80** · N · LATER · SR:194 · open (listed) — In corner cases, a proof that uses `unfold … in` inside a public field is exposed as its hidden constant, or under a private marker (narrowed on Dec 12).
- **R84** · N · LATER · SR:198 · open (listed) — A public set of instances can carry a member that its module does not export, and that member can then appear in a client's public signature.
- **R90** · N · LATER · SR:204 · open (listed) — When a host lends a single named block to another check, the whole file that contains it becomes visible.
- **R97** · N · LATER · SR:211 · open (listed) — After an error in the first opening of a block, a second opening re-reads the block header with instances that were declared later already in scope.
- **R99** · N · LATER · SR:213 · open (listed) — Three small rules are not enforced in named blocks: that a module has one name, that an import line's permission to unfold ends where it should, and that a built-in symbol outranks the block's own operator.
- **R100** · N · LATER · SR:214 · open (listed) — An instance look-up that fails on its own succeeds after another look-up has already evaluated part of it, in two known shapes (narrowed on Dec 12).
- **R102** · N · LATER · SR:216 · open (listed) — A public signature with two `unfold … in` expressions, where the second's type mentions the first, exposes a private name.
- **R117** · N · LATER · SR:231 · open (listed) — Instances brought in by import lines below the header are tried in written order, so when two equal candidates fit, the order of lines decides which is used and therefore which axioms the item rests on (narrowed on Dec 13 to one instance given different terms by two lines, and to a file's own blocks).
- **R118** · N · LATER · SR:232 · open (listed) — `rw (law a) at h` silently takes the first of two candidate instances that differ only in universe level.
- **R119** · N · LATER · SR:233 · open (listed) — An omitted record whose proof fields are filled last stays in record form inside a case of a local match, so it is written differently from the written-out version and can expose a private lemma.
- **R122** · N · LATER · SR:236 · open (listed) — Instance look-up can put an instance that carries the arguments of an argument-applying import line into a public signature, although those arguments name something private.
- **R136** · N · LATER · SR:250 · open (listed) — An expensive comparison is postponed, so the rule that a case of `elim v` may not mention `v` is not enforced and the unmatched value is accepted.
- **R137** · N · LATER · SR:251 · open (listed) — For a host, a plug-in call that is waiting for its goal proceeds as if it stood outside a type, so a module is reported as accepted although a discarded alternative contained a hole (the admitted term itself has none).
- **C55** · N · P2 · SR:353 · open (listed) — When checking over prebuilt parts, mounting a library at a name that collides with a child module is not refused if no interface file records that child (narrowed on Dec 13).
- **C74** · N · P2 · SR:372 · open (listed) — A module that a host adds later in a session can be given a name underneath an imported library and thereby see that library's private items.
- **C96** · N · P2 · SR:394 · open (listed) — Over an interface, a library can be mounted at the name of a type, export row or block that the interface shows (or at the interface's own mount), although the same mount is refused when the source folder is checked.
- **C119** · N · P2 · SR:417 · open (listed) — A prebuilt part that a build step merely carries along can stand in for a module whose source file is gone, so a linked check passes although nobody looks at that module's refused child or at its unaccepted axiom.
- **E32** · N · LATER · SR:467 · open (listed) — The check of recursive calls in drafts with holes gives some wrong verdicts: a correct draft is refused and incorrect drafts are accepted.
- **E52** · N · LATER · SR:487 · open (listed) — `first_of` throws away the checks owed by the lemma-list entries of an alternative that is never run or finds nothing, so that text goes unchecked (narrowed on Nov 27 and Dec 8; also holds the remainder of E62).
- **E73** · N · LATER · SR:508 · open (listed) — After a case that is left open, a clause's omitted term is accepted although only another clause's face condition would fill it (narrowed on Nov 28).
- **E84** · N · LATER · SR:519 · open (listed) — Small textual rules are not applied to declaration groups that a host builds directly: `unfold` of another module's axiom, and a universe-level name declared twice (narrowed on Nov 28).
- **E111** · N · LATER · SR:546 · open (listed) — An omitted term in the header of a `module _` block is solved separately by each member, so one `_` can end up with two solutions.
- **E145** · N · LATER · SR:580 · open (listed) — A case of an `elim` in a publicly visible body may name the constructors of a private type.
- **E160** · N · LATER · SR:595 · open (listed) — A check that is resumed inside a recursive call's argument may mention the scrutinee in a case, which the same text with the type written out may not (narrowed on Dec 11).
- **E170** · N · LATER · SR:605 · open (listed) — A field of an induction-hypothesis binder `(x → ih)`, or a punned field, may be spelled like the function that is being defined.
- **E174** · N · LATER · SR:609 · open (listed) — The `pattern` marking is accepted on a record with the labels 0 and 1, although every use of it is refused.
- **E177** · N · LATER · SR:612 · open (listed) — An instance whose type is an `abbrev` for a function type is given the instance marking, against the rule.
- **E178** · N · LATER · SR:613 · open (listed) — Under `--allow-holes`, an instance's marking, its privacy or a forced position is judged differently from how it is judged once the hole is filled.
- **E179** · N · LATER · SR:614 · open (listed) — `rw` can update, and `grind` can project, a record field that is private to another module.
- **E181** · N · P2 · SR:616 · open (listed) — `pub use` of a ruleset whose list includes an unaccepted axiom passes without that axiom being listed.
- **E184** · N · LATER · SR:619 · open (listed) — The bare name of a refused definition, in the lemma list of an alternative that `first_of` never runs, is never checked.
- **E186** · N · LATER · SR:621 · open (listed) — A λ binder group with a face condition between the names gets two types from a single tactic call.
- **E193** · N · LATER · SR:628 · open (listed) — A tactic call in a type under a disjunction of faces (`∨`) is run once on each side, and the two results are never compared.
- **E194** · N · LATER · SR:629 · open (listed) — A `use` line in a block can name a module that an `open` further down hides.
- **E195** · N · LATER · SR:630 · open (listed) — The permission to unfold that a block's `use` line grants stays in force after the block ends.
- **E196** · N · LATER · SR:631 · open (listed) — A face of an extension type can mention an outer interval variable under `∀`.
- **E198** · N · LATER · SR:633 · open (listed) — Text beside a refused tactic call in a `let`'s value goes unchecked while an omitted term is unsolved.
- **E203** · N · LATER · SR:638 · open (listed) — A universe-level placeholder from outside is solved inside an `unfold … in`.
- **E204** · N · LATER · SR:639 · open (listed) — An omitted universe level is solved separately on each face, or in each copy of a clause.
- **E205** · N · LATER · SR:640 · open (listed) — An instance inside a list entry that ends up unused is never looked up.
- **E207** · N · LATER · SR:642 · open (listed) — A public signature can refer to a private record through the projection of a public field.
- **E208** · N · LATER · SR:643 · open (listed) — The type family of a constructor's path type is set without an instance look-up where it is an instance argument.
- **E213** · N · LATER · SR:648 · open (listed) — A constructor applied to too few fields leaves its parameter unstated in a binder group's type, which is then elaborated a second time.
- **E216** · N · LATER · SR:651 · open (listed) — A `use` line that is refused still fails to hide the instance that it would cover.
- **E221** · N · LATER · SR:656 · open (listed) — The header of a host-built block that contains only a ruleset is never elaborated.
- **E222** · N · LATER · SR:657 · open (listed) — `simp L at h` uses a marked entry after an inner step although an unmarked one fits.
- **E223** · N · LATER · SR:658 · open (listed) — A module that a host adds later can enter a `module _` block a second time.
- **E226** · N · LATER · SR:661 · open (listed) — A universe bound stated through an earlier bound can exceed the largest level.
- **E227** · N · LATER · SR:662 · open (listed) — In a copied catch-all clause, an omitted universe level can differ from copy to copy.
- **E228** · N · LATER · SR:663 · open (listed) — A public signature can name a host's abstract definition under a generated name, or a generated member of a private type (narrowed on Dec 12).
- **E232** · N · LATER · SR:667 · open (listed) — Under `--allow-holes`, an `abbrev` that unfolds a hole is not sealed.
- **E237** · N · LATER · SR:672 · open (listed) — A private value can still reach a public interface through a private helper's or field's type, a parent module's name, or a host-built tree (narrowed on Dec 12).
- **E246** · N · LATER · SR:681 · open (listed) — A `pub use` line that gives arguments can re-export a private module under another path.
- **E247** · N · LATER · SR:682 · open (listed) — A library that the file's own library does not declare can be read once an import line brings its root in under that name.
- **E249** · N · LATER · SR:684 · open (listed) — The alias of a `use` line placed among declarations is not checked to be a valid name.
- **E252** · N · LATER · SR:687 · open (listed) — Inside a `mutual` block, a member marked `instance` is not a candidate, so an older instance is used.
- **E253** · N · LATER · SR:688 · open (listed) — `search` with `arith` applies a lemma at depth 0.
- **E260** · N · LATER · SR:695 · open (listed) — An unused `unfold … in` carries a parent module's private axiom into a public signature or a `pub use` line.
- **E261** · N · LATER · SR:696 · open (listed) — An `unfold … in` that an instance look-up or a search introduces ends up in a public unfoldable body without the line that the rule requires.
- **E262** · N · LATER · SR:697 · open (listed) — A member of a public ruleset can pass to other modules a private term that a search found in a later line's argument.
- **E266** · N · LATER · SR:701 · open (listed) — A child module's `pub` line with arguments can re-export the parent's private type, constructor, field, `abbrev`, ruleset or inferred value.
- **E279** · N · LATER · SR:714 · open (listed) — A plug-in's bracket syntax and an operator of the same spelling in one header are not refused; the plug-in's reading is silently taken.
- **E284** · N · LATER · SR:719 · open (listed) — On a file's own module line the scanner ends a plug-in's bracket by counting pairs while the parser uses the plug-in's own extent, so a `mod` line inside a comment there makes a private child module nameable.
- **E289** · N · P2 · SR:724 · open (listed) — The guard against a project path that reads as one folder and is another compares characters only, so `..` behind a symbolic link makes a check read a different folder from the one in sight.
- **E290** · N · P2 · SR:725 · open (listed) — Paths are printed raw, so control characters in a folder's real name can forge or hide lines of a check's output or of a printed listing on a terminal (Rattle's threat model notes the same for its list of axioms).
- **E297** · N · P2 · SR:728 · open (fix) — Beside an instance that was refused or stopped at a limit, a tactic's look-up carries on without it and picks another entry; the run fails as a whole, but the records of the modules above say "accepted", even of ⊥ under an accepted axiom.
- **E304** · N · LATER · SR:733 · open (listed) — The rule that refuses an operator part which is also a name in scope does not consider operators reached through a module, so such text is silently accepted.
- **E306** · N · LATER · SR:735 · open (listed) — A block's private name that is hidden by a member of the like-named type gets no warning.

### A.8 Q: a query gave a wrong answer (1)

- **A10** · Q · P2 · SR:270 · open (listed) — Public query calls of the kernel's Rust API can be fooled in eight known ways (for example `infer` gives a closed term the type `Empty`); the call that actually admits items refused every case that was followed up, so nothing was admitted.

### A.9 Unclear status (15)

The last cell of these rows does not begin with `open`, so they are not counted above; but it either gives a date and says that something is left, or declares the behaviour intended without changing it. Someone who knows the code should decide each.

- **N4** · F · P2 · SR:282 · unclear — Two of a host's own native extensions shipped one module and a cached read of it counted as the build's, so ⊥ passed over a warm cache. Dated "Dec 13", but the same cell says what is left: parts do not state the list of extensions, so a private name can pass, and ⊥ under an accepted axiom (linked too); and two copies that differ only in their Rust code are trusted alike and pass ⊥ over one folder. The head of the record says this remainder is not counted.
- **T4** · S · LATER · SR:295 · unclear — The block-comment opener `{-` can swallow honest text, and a look-alike character can hide a comment's end. Status reads "left as designed, Oct 22": neither marked open nor cured.
- **C62** · S · P2 · SR:360 · unclear — The kernel's conversion shortcut compares memory nodes, so `search` with a step ceiling took a different term over the cache and a lemma passed that a fresh check refuses. Dated "Nov 28: the roads from text", but "the root stays, with no wrong yes drawn".
- **C103** · S · P2 · SR:401 · unclear — Where the copies of a parent's part cannot be joined, a stale child module still counts as public, so text refers to a different item. Dated "Dec 13", but the stated cure is only that `--recheck-links` refuses it; nothing is said about a run without that flag.
- **C111** · F · P2 · SR:409 · unclear — An old child's interface left below its parent's made text mean the old item, and under `--interfaces` alone ⊥ was accepted. Dated "Dec 13: the parent's step is refused", but "a mix that is left wants `--interfaces` alone, which takes files on trust".
- **E9** · S · LATER · SR:444 · unclear — Ill-typed text was read and then dropped unchecked, in six kinds of place. Dated "Oct 22-29", but "the rest stays as a limit".
- **E53** · S · LATER · SR:488 · unclear — `rw` skipped the end of a path under a binder, so two spellings stated two different types. Dated "Nov 28", but "two forms are left".
- **E62** · N · LATER · SR:497 · unclear — Under `unfold … in`, the unused argument of a `where` function is not checked. Status is "narrowed on Nov 27; the rest is counted under row E52", and E52 is open, so the remainder is live but has no status of its own.
- **E97** · S · LATER · SR:532 · unclear — The tactics' matcher treated two stuck `coe` or `hcom` terms as the same when they shared a memory node, so inlining a `let` changed what `simp … at h` states. Dated "Nov 28", but "an applied `hcom` still fits by node; no value drawn".
- **E105** · S · LATER · SR:540 · unclear — An `open` over a bare name looked its instance up again at each use, so a use could be a field of another value than the line opened. Dated "Nov 28: the instance", but "a refusal stays".
- **E121** · S · LATER · SR:556 · unclear — Under a catch-all clause, the first copy's recursion widened the others, so the term did not match the clauses written out. Dated "Dec 8", but "an absurd catch-all's block is left".
- **E173** · S · LATER · SR:608 · unclear — A name brought in by an argument-applying `use` line means the prelude's name on the `module` line below it. Status is "as specified: such a line is read after the `mod` line", with no date: declared intended, behaviour unchanged.
- **E300** · S · P2 · SR:729 · unclear — `mod X {h} where` is read both as a first opening with a universe level and as a later opening over an implicit parameter, so a hypothesis can be read as a level and a text can read as a proof of ⊥; where the first opening is out of reach, an axiom there loses its hypothesis. Status is "as specified" (`antt info` shows the first opening's line): declared intended, behaviour unchanged.
- **E301** · S · LATER · SR:730 · unclear — `assumption` tries a goal in rounds, and a round that can build a record does so before the next one looks, so unused fields can change the value that is found. Status is "as specified" (a note is printed at data goals).
- **E305** · N · LATER · SR:734 · unclear — A mount inside the library's own tree that has no `mod` line silently gives way to an export row or block of the same name, although the same clash at the top level is refused. Status is "as specified".

### A.10 Open items that the record states in prose, with no row (7)

None of these is in the record's or the overview's counts. The record gives them no kind letter; the kind shown is this file's reading.

- **AX-01** · S · P2 · SR:11 — The replacement tactics (in force since Dec 15) have a known fault with no row: where a goal or a premise asks for data, `grind` and `grind_qf` above all, and calls that go through them, can take a value or an instance that nothing forces, or another value past a count, in part with no note. It matters wherever others read the chosen term: in a statement, an `abbrev`, or a body that an `unfolding` line opens. The record says this is "not counted".
- **AX-02** · test gap · P2 · SR:75 — Of the 7,081 faults planted in the main kernel, about 160 are neither caught by the test suite nor argued harmless ("about 160 are open").
- **AX-03** · cost · P2 · SR:76 — Some 60 kinds of cost fault are open in the main kernel: it hits a limit, gives no answer or uses much memory where the old kernel answers; in one of them a limit depends on the order of threads. The record does not enumerate them.
- **AX-04** · cost · P2 · SR:91 — Proved kernel: a forged input file can keep it running past its limits.
- **AX-05** · wrong no · P2 · SR:91 — Proved kernel: a deliberately constructed collision of a 64-bit hash makes it refuse a true text.
- **AX-06** · N · P2 · SR:91 — Proved kernel: a counter that wraps lets a crafted file of about 4 GiB skip the class check of its variables (nothing false followed).
- **AX-07** · unknown · P2 · SR:755 — In the nightly check of the laws of matches (39,996 conversion and 30,959 substitution pairs), one pair is "flagged and not yet traced".

### A.11 Mentioned as open, but not listed by the sources (no entries)

- SR:21: "most members found since Dec 15 have no row of their own, and are not counted" (members of class E280).
- SR:52: two known faults of the old kernel "which are argued and have no case".
- SR:785: "some forty open known faults are marked "unproved"".
- `antt/docs/overview.md:88`: unpublished lists "of some 750 open faults, and of some 1,200 from the attacks since the new elaborator came, mostly right programs refused, costs and poor messages".
- SR:783 to SR:794 ("Argued, not proved") lists what is trusted without proof. Those are assumptions, not faults, and have no entries.

## B. Rattle (source: TM)

### B.1 Known holes (18)

- **RH-01** · hole · P4 · TM:266 — A library can build and still have a false contract, because its proofs assume the contracts of foreign functions, of `extern "Rattle"` functions with no proved body yet and of modules listed as `unproved`, and assume that the files below it come from one build; only a whole program's verdict checks these.
- **RH-02** · hole · P4 · TM:267 — A library's theorem can be false of a `dyn` (trait object) whose impl sets a ghost member: proofs assume the default members, and one contract for all `dyn`s or function pointers of one type, so the theorem covers only impls and calls that agree, and the library's `unsafe` code can be reached wrongly from unproved safe code.
- **RH-03** · hole · P4 · TM:268 — A library's closure or `async` block can have a false clause or be unsafe to call: its proof gives a `dyn` in a bound's method the contract of another `dyn` of that type which the closure takes or captures, so an unproved caller can reach undefined behaviour.
- **RH-04** · hole · P4 · TM:269 — A library's plain function can have a false clause in the same way: a `dyn` or function pointer written in a trait bound's binding (as in `type M: Mk<O = &'static dyn Fn()>`) or in a supertrait silently takes the contract of a `dyn` of that type among the function's own parameters.
- **RH-05** · hole · P4 · TM:270 — A library's contract can be false of a `dyn` whose trait's contracts speak of all values of a hidden type (for example `ensures { (a b : Self) → a ≡ b }`), and a function that calls such a method then proves any contract; a proved caller is refused.
- **RH-06** · hole · P4 · TM:271 — A library's theorem is empty under any trait bound that the source language counts as met and the logic does not (known for `Send` and `Sync` with certain futures, or where imported `Send`/`Sync` rules disagree), so the function proves any contract and unproved safe code can call it; the test that refuses some such bounds is trusted and has been broken by reviews several times.
- **RH-07** · hole · P4 · TM:272 — A bound or a `dyn` can ask more than any honest impl gives (several listed shapes of lifetime bounds, a method's `where` with `Unconditional` or `ExactClone`, and clauses that rely on the bounds' own members), so a library's theorem covers no real impl: its clauses can be false and its `unsafe` code can let an unproved caller read freed memory.
- **RH-08** · hole · P4 · TM:273 — A hand-written proof can let a destructor pass something marked `may_dangle` to a function pointer or a `dyn`, which the proof generator refuses; the library still gets its theorem, and an unproved client may then read freed memory.
- **RH-09** · hole (umbrella) · P3 · TM:274 — Umbrella bullet: the front end silently miscompiles some programs and accepts some that it should refuse. The individual cases are the RF entries below; this entry exists only so that every bullet of the section has an id.
- **RH-10** · hole · P3 · TM:275 — A verdict on a `.rs` (Rust-dialect) file is about Rattle's own data layouts, which differ from Rust's (for example a `&P` under `P: ?Sized` is one word even for text), and generic code that measures sizes sees the difference.
- **RH-11** · hole · P3 · TM:276 — A named impl can reach the dialect's maps and sets and leave their keys out of order or repeated; the program stays memory safe and can still get a verdict.
- **RH-12** · hole · P3 · TM:277 — A named impl can give one type two impls of an `unsafe trait`, so unproved unsafe code cannot count on there being only one.
- **RH-13** · hole (umbrella) · P3 · TM:278 — Umbrella bullet: a contract can say something other than it appears to. The individual cases are the RC entries below; this entry exists only so that every bullet of the section has an id.
- **RH-14** · hole · P4 · TM:279 — Outside Bazel, a copied source tree can carry stale proofs: staleness is judged by file path, so a copy with absolute paths is checked against the original, and with `--untracked` a proof's own sources, options and interfaces are not checked at all.
- **RH-15** · hole · P4 · TM:280 — Outside Bazel, nothing makes you run a library's `typing` step, and until it runs the library's theorem may rest on a false description of a static (a program's verdict does make that check).
- **RH-16** · hole · P4 · TM:281 — A stale `.axioms` file can be left behind if another tool writes over a verdict's executable, so the file on disk may not describe the binary beside it.
- **RH-17** · hole · P4 · TM:282 — An optimized build's bytes can vary between runs if two types share a hash, so such builds are not reproducible.
- **RH-18** · hole · LATER · TM:283 — The compiler can hang, or run out of stack or memory, even on a valid program, and can panic inside AnTT or inside its facade when given a wrong number or too large a term.

### B.2 Front end: it silently runs other code than you would expect (61)

Such a program can get a verdict, which is about the code that runs (TM:289). RF-57 to RF-61 are the five library faults that the paragraph at TM:348 names in one breath.

- **RF-01** · miscompile · P3 · TM:291 — In either dialect a method call can resolve to a different method than in standard Rust, mostly because Rattle's library has other methods and impls and no type is unsized.
- **RF-02** · miscompile · P3 · TM:292 — A derived `partial_cmp` calls `cmp`, and a derived `clone` copies bitwise, even where `Ord` or `Copy` is derived in a separate attribute.
- **RF-03** · miscompile · P3 · TM:293 — A derive does not require its trait of certain associated-type projections (such as `<K as ToOwned>::Owned`, or one fixed by a bound), so the derived impl applies too widely and `(&s).clone()` can clone `s` instead of the reference.
- **RF-04** · miscompile · P3 · TM:294 — A function's name takes up a pointer's space in a constant, behind a `dyn`, and if the function is `async` or `unsafe`; and a `#[track_caller]` function called through a variable, a field or a macro's argument can be given the line that named it instead of the call site.
- **RF-05** · miscompile · P3 · TM:295 — Two pointers to one function can compare unequal (a constructor, a `#[track_caller]` function, a generic whose bounds are met in different ways), and a constant holding one is still accepted as a pattern, which may then fail to match.
- **RF-06** · miscompile · P3 · TM:296 — A `repr(transparent)` struct, or an `Option` of a reference, is not passed the way its field or a pointer is, so a call through a function pointer that was transmuted between such types passes garbage.
- **RF-07** · miscompile · P3 · TM:297 — If nothing decides the type of `f()?`, it becomes `()` instead of `!`.
- **RF-08** · miscompile · P3 · TM:298 — A built-in derive that is imported under a derive macro's name (as by `use std::clone::Clone as Debug`) runs that macro instead.
- **RF-09** · miscompile · P3 · TM:299 — A path such as `<&str>::name` or `<&Path>::name` runs the target type's method in place of a trait's method for the reference.
- **RF-10** · miscompile · P3 · TM:300 — A dependency's impl of another crate's trait for another crate's type (as in `impl From<Marker> for i32`) is visible only if one of the dependency's own types can be reached in it, so type inference can settle on a different impl.
- **RF-11** · miscompile · P3 · TM:301 — A name that is ambiguous among a dependency's glob imports is not exported, so a glob import of that module does not hide an outer item of that name.
- **RF-12** · miscompile · P3 · TM:302 — The type expected of a call such as `map` is also imposed on its closure's body, so where a `Deref` coercion follows a generic call there, the call's argument is coerced in place of its result.
- **RF-13** · miscompile · P3 · TM:303 — The type expected of a closure's own call also decides its unwritten parameter types, so the argument is coerced in place of the result and a generic function runs at another type (also for calls of a `fn(_) -> _` or `dyn Fn(_) -> _`, and for any coercion).
- **RF-14** · miscompile · P3 · TM:304 — In the dialect, a call's expected type reaches its arguments through some associated types and not through others, so an argument is coerced in place of the result (or the reverse) and a generic function runs at another type.
- **RF-15** · miscompile · P3 · TM:305 — The right-hand side of `<` and similar operators gets no expected type from a reference, array, tuple or struct on the left, so a call's result is coerced in place of its arguments, a block's value is dereferenced only after its locals have dropped, and a literal in a closure there can run a trait's method in place of the number's.
- **RF-16** · miscompile · P3 · TM:306 — `nth` and `nth_back` called on a `dyn` iterator skip the hidden type's own implementations.
- **RF-17** · miscompile · P3 · TM:307 — A function that is given a named impl can still run the default one, by way of a blanket impl, another parameter, a bound that has the type only as its trait's argument, or an impl's bound beside its method's.
- **RF-18** · miscompile · P3 · TM:308 — A type parameter's default such as `O = <T as Widen>::Wide` takes a blanket impl's type even when `T` is given a named impl.
- **RF-19** · miscompile · P3 · TM:309 — A type that holds an impl of `native::PartialEq` gets a different type id than the same type written with the dialect's `PartialEq`.
- **RF-20** · miscompile · P3 · TM:310 — In a generic function, a call through a borrowed table of functions (as in `&[block_on]`) can trap if one of them is used at a closure's or an async block's type.
- **RF-21** · miscompile · P3 · TM:311 — A `|` alternative that binds a variable in a very long pattern is tested twice, so if a constant's `==` changes its answer the program can trap or silently bind another alternative.
- **RF-22** · miscompile · P3 · TM:312 — On a `Box<F>` or a `&mut F`, the generic `Future::poll` runs in place of `F`'s own `poll`.
- **RF-23** · miscompile · P3 · TM:313 — A constant may read a writable static through a raw pointer, and a constant that is not a scalar can then see later writes.
- **RF-24** · miscompile · P3 · TM:314 — If `A: Send`, a method of `impl dyn A + Send` can run on a `&dyn A`, because the two are treated as one type.
- **RF-25** · miscompile · P3 · TM:315 — A tuple of 13 or more fields has `Default`, so method lookup can take an impl that needs it in place of a later method.
- **RF-26** · miscompile · P3 · TM:316 — Comparing two lists can give a literal in one the other's element type instead of its default type (as when both are `Cow`s, or the right one's element type is not yet known).
- **RF-27** · miscompile · P3 · TM:317 — `needs_drop` is false for the stand-in of a `?Sized` type parameter.
- **RF-28** · miscompile · P3 · TM:318 — A `Copy` closure that is `FnOnce` only through the supertrait of a `for<'a>` bound is taken for `FnMut`, so it keeps its state between calls.
- **RF-29** · miscompile · P3 · TM:319 — The variables of an array pattern are dropped from last to first, even after a `..`.
- **RF-30** · miscompile · P3 · TM:320 — A `Display` impl's output is gathered whole before a writer sees it, so a writer that caps its output cannot stop the impl from filling memory, and one that acts on each write (such as an indenter) produces other output.
- **RF-31** · miscompile · P3 · TM:321 — If only later code shows an operand's type (as in `|x, y| x < y`), it gets the other operand's type, so a later `Deref` coercion can bypass the user's impl for the two types; the same goes for a value typed by a cast to `*const _`.
- **RF-32** · miscompile · P3 · TM:322 — If `w` has two impls of `AsRef`, `s.cmp(w.as_ref())` on a `&[u8]` can pick the wrong one.
- **RF-33** · miscompile · P3 · TM:323 — An empty text from a `Display` impl or a passed `fmt::Arguments` never reaches the writer, so that writer's error is missed.
- **RF-34** · miscompile · P3 · TM:324 — In a closure that writes through a `&mut` whose variable `p` has no `mut`, `&p` is the address of the closure's own copy.
- **RF-35** · miscompile · P3 · TM:325 — A glob import can swap `core`'s silent `panic!` and assertions for `std`'s printing ones, and a dependency's macro can replace a prelude macro by writing a `macro_rules!` or a `use`.
- **RF-36** · miscompile · P3 · TM:326 — Several macro behaviours differ from Rust: fragments follow Rattle's grammar (so `pin x` matches a `$p:pat`), `local_inner_macros` does not reach a macro that another crate's macro writes, and `stringify!` and `column!` space, count and keep carriage returns in their own way, so another macro rule can run.
- **RF-37** · miscompile · P3 · TM:327 — Any crate's macro may write `builtin # NAME`; with `option_env` or `with_tests` the tokens after it count as the caller's own, so the macro can read or change the caller's variables.
- **RF-38** · miscompile · P3 · TM:328 — A dependency can forge a test's entry by exporting the name `__test_ID`.
- **RF-39** · miscompile · P3 · TM:329 — If an argument expression changes a `&mut` through a raw pointer, a method that is called on it (or a `+=` of a reference) can get the new target.
- **RF-40** · miscompile · P3 · TM:330 — What is left of an array after a pattern is dropped from first to last, and a derived `==` compares fields in their written order.
- **RF-41** · miscompile · P3 · TM:331 — A cast between raw pointers does not give `_` the other side's target type, so later code can decide it, and a copy, read or write can have another size.
- **RF-42** · miscompile · P3 · TM:332 — A `move` closure can reborrow captured `&mut`s in place of moving them (when the first arm of a `match` or element of an array is coerced to a later one's type); it then is not `FnOnce`, so its captures drop at the end of its scope and not in its call.
- **RF-43** · miscompile · P3 · TM:333 — A `move` closure does not capture a value that it only matches by an arm like `_ | None` or by a range that covers every value (such as `0..=255`), so that value is dropped later, with its first owner.
- **RF-44** · miscompile · P3 · TM:334 — A variable that one of the library's macros binds can be read as the caller's item of that name, so a unit struct named `value` makes `dbg!` build a second value.
- **RF-45** · miscompile · P3 · TM:335 — `core`'s silent `panic!`, `todo!` and assertions do not use a variable that only their format string names, so a closure around one does not capture it and it is dropped later.
- **RF-46** · miscompile · P3 · TM:336 — In a closure, `let _ = *a.0` through a reference or a raw pointer counts as a use of `a`, so the closure's captures can drop in another order.
- **RF-47** · miscompile · P3 · TM:337 — A `dyn` hides which impls its trait's arguments were given, so a method's own bound on such an argument, or generic code handed the `dyn`, gets the caller's impl, which may be another, and both run.
- **RF-48** · miscompile · P3 · TM:338 — An imported named impl can be passed over for the default one (inside a default impl for a type with the same outermost constructor, for `as_ref` from `String` to `&str`, and for `==` between different types of text or sequences), and conversely an imported impl that compares a `&str`, `&[T]` or `&Path` with its own type also runs for their other forms.
- **RF-49** · miscompile · P3 · TM:339 — A `.rs` file written for an older Rust edition gets most of the newest edition's rules (what a closure captures, what an array's `into_iter()` gives, what `$e:expr` matches, and when temporaries drop unless the build names its edition).
- **RF-50** · miscompile · P3 · TM:340 — A closure passed inside `Some(..)`, `Box::new(..)`, an array or a struct is `FnOnce` only if the callee's bound says so; if the callee gives it back, calling it drops its captures early.
- **RF-51** · miscompile · P3 · TM:341 — A borrowed `const` block may compute the size of an `async` block without the function's type parameters, if only a variable that is never assigned names them. **Fixed** on `prod-hardening` (7db0260f6), with a regression test.
- **RF-52** · miscompile · P3 · TM:342 — A derive macro can miss its type's own doc comment, so another of the macro's rules can match.
- **RF-53** · miscompile · P3 · TM:343 — An ambiguous macro call, after a `#[macro_use] mod` that redefines the macro in one expansion, can run the older definition.
- **RF-54** · miscompile · P3 · TM:344 — In a `.rs` file, `r#gen` matches a macro rule's `gen` and a `$t:ty` takes `gen`, so another rule can run.
- **RF-55** · miscompile · P3 · TM:345 — A `where` clause can change how a number's type is decided (one about a type with no parameter is taken as a hint, one about `<W<T> as A>::Out` is not), so a literal can get a different type unless its type is written.
- **RF-56** · miscompile · P3 · TM:346 — A user's impl of the library-only trait `DerefMove` for a `&dyn A` or `&mut dyn A` is accepted, and calls of its `deref` and `deref_mut` are then left out after a move out of such a pointer and where a pattern such as `_` reads nothing. **Fixed** on `prod-hardening` (8aa86f394), with a regression test.
- **RF-57** · miscompile · P6 · TM:348 — Library: some collections drop their contents in an unusual order.
- **RF-58** · miscompile · P6 · TM:348 — Library: forgetting (leaking) a `drain` also loses the items before its range.
- **RF-59** · miscompile · P6 · TM:348 — Library: `zip` may take an extra item from one of its iterators.
- **RF-60** · miscompile · P6 · TM:348 — Library: an impossible atomic ordering passed in a variable does not panic.
- **RF-61** · miscompile · P6 · TM:348 — Library: an exit can lose an unfinished line of output that another thread is slow to write.

### B.3 Front end: safe code can corrupt memory in an unproved build (10)

TM:352: no case that was tried gets a verdict, but some stop only because proofs do not support them yet.

- **RF-62** · unsound when unproved · P3 · TM:354 — In an unproved build a safe function's `requires` is not checked, and neither are a trait's laws: for example `vec::at` and `SliceIndex`'s `index` check no bound (and the latter is found before your own trait's `index`), so safe code can index out of bounds.
- **RF-63** · unsound when unproved · P3 · TM:355 — A closure, a function's name, an async block or a returned `impl Trait` can count as `'static` while its associated type still borrows, which allows a use after free.
- **RF-64** · unsound when unproved · P3 · TM:356 — A signature can lose a lifetime in an associated type whose value goes through another impl.
- **RF-65** · unsound when unproved · P3 · TM:357 — A reference to a closure, an async block, a returned `impl Trait` or its associated type is taken to live no longer than its function's lifetimes, although such a type can outlive them, so a closure or impl that takes one at every lifetime can make any borrow `'static`.
- **RF-66** · unsound when unproved · P3 · TM:358 — An impl can meet a bound on an associated type by way of itself, so any type can pass as `Copy` or `Send`, and calling that bound's method traps.
- **RF-67** · unsound when unproved · P3 · TM:359 — A lifetime that appears only in a named impl (as in `S<N<'a>>`) can decide an impl's associated type or a function's result with nothing checking it, which can make any borrow `'static`. **Fixed** on `prod-hardening` (9ff8f0449), with a regression test.
- **RF-68** · unsound when unproved · P3 · TM:360 — A borrowed constant whose type names an `async` block is laid out without the function's type parameters (if only a never-assigned variable names them), so safe code can read past it. **Fixed** on `prod-hardening` (7db0260f6), with a regression test.
- **RF-69** · unsound when unproved · P3 · TM:361 — A `const` block whose type names a closure is checked as if its function's type parameters had no size, so repeating a crafted one can give two `Vec`s one buffer. **Fixed** on `prod-hardening` (a24cead60), with a regression test.
- **RF-70** · unsound when unproved · P3 · TM:362 — The dialect lends `&mut` to an unmarked field of a pinned value, so safe code can move a field that unsafe code pinned by hand; it also pins a variable or field for a method taking `Pin<&mut Self>`, while safe code can still change its parts afterwards.
- **RF-71** · unsound when unproved · P3 · TM:364 — Other programs that the front end wrongly accepts, with an unchecked bound or lifetime, are mentioned but not listed: no way to misuse them is known, yet they can get a verdict.

### B.4 Front end: unsafe code can use freed memory where you wouldn't expect it (5)

TM:368: no case that was tried gets a generated proof.

- **RF-72** · unsafe code misled · P3 · TM:370 — Moving a field out of a `Box` frees the box, so a raw pointer to another field dangles; so does a raw pointer into an array once a pattern moves an element out.
- **RF-73** · unsafe code misled · P3 · TM:371 — A raw pointer to a constant can dangle unless it was made in one of the documented ways that keep the constant alive.
- **RF-74** · unsafe code misled · P3 · TM:372 — After `let x = &mut boxed.x;`, a use of the box's fields (or a call or `+=` through a `&mut`) can go to the old box or load from freed memory if a later operand redirects it through a raw pointer; the compiler catches only some plain forms and misses a long list of others.
- **RF-75** · unsafe code misled · P3 · TM:373 — An index expression that replaces a `Box` through a raw pointer can use the old box, and `v[grow()]` uses the `Vec`'s old length and buffer if `grow` pushes to it behind a raw pointer.
- **RF-76** · unsafe code misled · P3 · TM:375 — A match guard that writes through a raw pointer can change which arm runs.

### B.5 Contracts that mislead (78)

The compiler accepts each of these with no warning (TM:112). One entry for each bullet; a bullet that names several cases is still one entry.

**Easy to write by accident (TM:112)** (30)

- **RC-01** · misleading contract · P3 · TM:114 — In a contract clause, a constant's or a parameter's name inside a pattern binds a fresh variable, so `Some LIMIT` matches any `Some`; a misspelled constructor after the first case, or a variant's own name for some recursive types, does the same, and AnTT's warning is not shown.
- **RC-02** · misleading contract · P3 · TM:115 — A variant's name (alone or as `Color::Red`) also binds a variable wherever the matched value is not the enum itself (a reference, a cell, a wrapper, a type parameter), so `Some Color::Red` matches any `Some` of an `Option<&Color>`.
- **RC-03** · misleading contract · P3 · TM:116 — A literal with a suffix, a sign or quotes (`Some 1u8`, `Some -1`, `Some 'a'`) binds a variable and matches anything, as does an AnTT constructor that is not in scope, such as `zero`.
- **RC-04** · misleading contract · P3 · TM:117 — In a `let` pattern, `Hue::Warm` or `1u8` binds a variable, so the `let` tests nothing; and an operator written with no spaces around it (`x∷[]`, `n+1`) is part of a single variable name.
- **RC-05** · misleading contract · P3 · TM:118 — `T-Trait` and `result-Trait` go by a trait's declared name, so with a renamed import they can mean another bound than the one that is written.
- **RC-06** · misleading contract · P3 · TM:119 — A clause is AnTT, not Rust: `--` starts a comment, `^` is a power, `-` stops at 0 and a division by 0 gives 0.
- **RC-07** · misleading contract · P3 · TM:120 — A name or operator that a clause imports means whatever its crate defines, and in an ordinary function's `spec` an operator can take a whole requires/body/ensures triple and give it another meaning.
- **RC-08** · misleading contract · P3 · TM:121 — An item inside a function sees none of the generics, parameters or variables around it, so in its clauses and imports such a name can silently be the prelude's or an import's.
- **RC-09** · misleading contract · P3 · TM:122 — `types.SAFE` does not name a constant that the crate root only imports, nor one in a module, an impl or a body, nor one that runs at each use; it can then silently mean a variant, or a struct of that name.
- **RC-10** · misleading contract · P3 · TM:123 — `types.LIMIT` is whatever the code defines, so editing that constant changes every claim that cites it with no edit to any contract.
- **RC-11** · misleading contract · P3 · TM:124 — Inside a module, `types.LIMIT` is still the crate root's constant; the module's own has to be written `types.window-LIMIT`.
- **RC-12** · misleading contract · P3 · TM:125 — A `λ`, a `let` or a quantifier in a clause may silently bind a parameter's name again.
- **RC-13** · misleading contract · P3 · TM:126 — A trait's clauses use the trait's names for the parameters, even if an impl swaps them.
- **RC-14** · misleading contract · P3 · TM:127 — `min` and the prelude's other names are never the crate's own functions or types, and a mistaken name can also be the prelude's in a closure's clause, a `spec`, or an impl's `total_if` or `panics_only_if`.
- **RC-15** · misleading contract · P3 · TM:128 — An impl for `str` or `[T]` need not meet its trait's supertraits, the bounds on its parameters, or those of a returned `impl Trait`.
- **RC-16** · misleading contract · P3 · TM:129 — A mark on a trait's default method body does not bind an impl that overrides it.
- **RC-17** · misleading contract · P3 · TM:130 — A tactic, an instance or an `unfold` in a spec's definition may choose otherwise in a build than over the texts read together, or when specs are split into crates differently.
- **RC-18** · misleading contract · P3 · TM:131 — If a type parameter is named `bounds` and has an associated type `panic` or `end`, then `bounds-panic` or `bounds-end` in a clause can mean that type.
- **RC-19** · misleading contract · P3 · TM:132 — A spec with operators can be read another way than it looks where one of them is hidden, shadowed or refused at that place, or where precedence levels clash inside a longer operator (the Rattle-side view of AnTT's class E280).
- **RC-20** · misleading contract · P3 · TM:133 — A reference's `.new` (its value when the borrow ends) in a precondition or an invariant can make a contract empty; the check for this reads only the text and misses many listed forms.
- **RC-21** · misleading contract · P3 · TM:134 — An existential over a struct ignores the struct's invariant, so a proof can make up a value that no program could hold, and a wrong body may then meet the claim.
- **RC-22** · misleading contract · P3 · TM:135 — Files of `specs/`, closures' clauses, another crate's variants, a variant imported from `specs/` and an `impl Owns` take parameters and fields by position, so reordering any of them silently changes what is said.
- **RC-23** · misleading contract · P3 · TM:136 — Reordering two impls whose names differ only by a count swaps their members in `specs/Impls.antt`.
- **RC-24** · misleading contract · P3 · TM:137 — An entry of `specs/Allows.antt` (the file that limits what a function may do) does not limit `main`, an `async` function or block, or some other functions, even if it names one.
- **RC-25** · misleading contract · P3 · TM:138 — An `Allows` entry is for every item of its name, so one that frees `fn run` also frees the default methods of a `trait run`, and one for a type `Pool` is accepted if any function has that name, though it does not limit `impl Pool`.
- **RC-26** · misleading contract · P3 · TM:139 — A `spec` that ends in `requires run ensures` (and any `spec` on a closure) replaces the crate's `#![total]` or `#![never_panics]` with no `#[partial]` on the function; on `main` it can replace `#![total]`, and the program may then panic or run forever.
- **RC-27** · misleading contract · P3 · TM:140 — On an impl of a generic method, such a `spec` is read as a mark by its text, and AnTT does not check that reading directly.
- **RC-28** · misleading contract · P3 · TM:141 — Impls for `S` and `&S` are numbered together, as are those for `u8` and `(u8,)`, so `Allows` entries for `impl-S` and `impl-S-2` may each limit the wrong one.
- **RC-29** · misleading contract · P3 · TM:142 — An `Allows` entry for a trait does not limit the trait's methods that have no body.
- **RC-30** · misleading contract · P3 · TM:143 — An `Allows` entry for a function also covers a module with the same path.

**Equality can say less than it does in code (TM:145)** (6)

- **RC-31** · misleading contract · P3 · TM:147 — A clause sees nothing inside a `Cell`, `RefCell`, `Mutex`, atomic, `Weak` and similar types (except a lock's level), so `result ≡ a` holds of a function that takes two cells and returns `b`.
- **RC-32** · misleading contract · P3 · TM:148 — Any two C function pointers are equal in a clause, as are any two `Waker`s and any two `Weak`s of a `dyn`.
- **RC-33** · misleading contract · P3 · TM:149 — Any two `MaybeUninit`s that a clause sees as `None` are equal whatever bytes they hold, in a foreign import's clause too.
- **RC-34** · misleading contract · P3 · TM:150 — Equal `dyn`s behind a pointer have the same impls, but a hand-written proof picks how their hidden values are read, so those may differ; and any two guards of a `dyn` (such as `Ref`s or `MutexGuard`s) are equal.
- **RC-35** · misleading contract · P3 · TM:151 — Equal function pointers are the same function, but a hand-written proof can show that two pointers to one function differ; likewise two values of some recursive types may differ though their fields are equal.
- **RC-36** · misleading contract · P3 · TM:152 — For `KeyedCell`, `KeyedMutex`, `KeyedOnce`, `Seen` and several things behind a `&` (an `UnsafeCell`'s content, the `.new` of a `&mut`, a guard's `.debt`, a future's state), what a clause sees is only loosely tied to the real content, so a hand-written proof can pick it; a `File`'s history means nothing unless it was opened under a claim.

**Some claims cover less than they seem to (TM:154)** (19)

- **RC-37** · misleading contract · P3 · TM:156 — `proofs/Invariants.antt` may describe a crate's static or thread local with a model that the proof's author picks, so anyone relying on a library's theorem without a verdict of their own has to read those descriptions.
- **RC-38** · misleading contract · P3 · TM:157 — Describing a static that nothing uses puts it into the executable, so `proofs/` can change the executable's size and addresses, and so whether it has room to start.
- **RC-39** · misleading contract · P3 · TM:158 — In a function with a level parameter, a static whose name clashes with a loop's generated name can be described wrongly, even as another crate's private static; a library's theorem accepts that, and only a program's verdict requires the description to be true.
- **RC-40** · misleading contract · P3 · TM:159 — If `main`'s contract allows it (the default in the dialect), a function whose own contract shows no IO can still do some, or exit.
- **RC-41** · misleading contract · P3 · TM:160 — `always io` says nothing of a `File` that its function is given, so a function that allows no IO may still close it.
- **RC-42** · misleading contract · P3 · TM:161 — Outside `main`, a function with `requires io` or `ensures io` may leave out `always io`, so `ensures io { result ≡ 1 }` alone allows any IO.
- **RC-43** · misleading contract · P3 · TM:162 — `main`'s `always io` holds only after each call that completes, says nothing of a call that never returns, and a proof may share the calls out among sessions in any way or add session starts that never happened.
- **RC-44** · misleading contract · P3 · TM:163 — `main`'s `ensures` sees an exit status only modulo 256, and covers only arguments and environments that fit in memory beside the statics.
- **RC-45** · misleading contract · P3 · TM:164 — `bytes_in` and `bytes_out` miss calls like `pwrite64`, and a descriptor that is opened again.
- **RC-46** · misleading contract · P3 · TM:165 — A total function also needs the thread locals that it reaches to be alive, which can fail in a destructor.
- **RC-47** · misleading contract · P3 · TM:166 — A generic function's `#[total]` or `#[never_panics]` holds only if its bounds' methods carry that mark, implied bounds included, so a `#[total]` function may loop at every instantiation.
- **RC-48** · misleading contract · P3 · TM:167 — A `const fn`'s `requires` does not bind a constant that calls it, an invariant does not bind a value that a constant drops, and a constant can call an unproved function without the verdict refusing; a proved library can also hand unproved code a constant or read-only static that breaks its invariant.
- **RC-49** · misleading contract · P3 · TM:168 — A library's theorem does not show the `requires` of a function that one of its statics, or an impl's constant, points to, so unproved safe code can call it that way.
- **RC-50** · misleading contract · P3 · TM:169 — A precondition on the locks that a thread holds can contradict itself, and then any body meets the contract.
- **RC-51** · misleading contract · P3 · TM:170 — An impl of `Display` can meet its contract simply by returning an error.
- **RC-52** · misleading contract · P3 · TM:171 — A function need not prove the `Unconditional` or `ExactClone` on its returned `impl Trait`; a proved caller that relies on it has to.
- **RC-53** · misleading contract · P3 · TM:172 — Code under `S: Dup<K>` need not prove a `K: ExactClone` that the impl's header has or that a method adds, so an unproved caller can pick an impl that breaks that code's contract.
- **RC-54** · misleading contract · P3 · TM:173 — Through a `dyn`, a starred clause's `Self-name` and a ghost parameter under `for<'a>` are read at the lifetime `'static`.
- **RC-55** · misleading contract · P3 · TM:174 — Under a `for<..>` bound, a header that names an associated type such as `<P as Parse<..>>::Out` inside another bound, a field or an impl's associated type may have it at `'static` or at another binder's lifetime, so the function's theorem does not cover a call as the source reads, and can be empty or false there.

**Rarer (TM:176)** (23)

- **RC-56** · misleading contract · P3 · TM:178 — A trait or type that is imported or aliased under another name still goes by its own name in clause names such as `T-Shape` and `result-Shape`.
- **RC-57** · misleading contract · P3 · TM:179 — With two returned `impl Trait`s, `result-Shape` is the first's, even if only the second writes `Shape`. Still open: a fix (commit "RC-57: refuse result-Trait if another returned impl Trait writes that trait") was merged, then dropped, because its own case in `//tests/prover:refusals` fails on the merged tree (`expected an error with: each returned \`impl Trait\``; the goal is stated and no error is given). That fix changed only the descriptions crate; the goal is stated by the statements crate's `result_members`. The same check added there (`rattle/compiler/proving/statements/src/functions/futures.rt`) did not make the case fail either, rebuilt by `./bootstrap.sh` from a given compiler. On its work branch the case passed with RC-73's commit on top, so the refusal may come from RC-73's change to `prover/src/headers.rt`; that is not yet checked. See TOOL-05.
- **RC-58** · misleading contract · P3 · TM:180 — With several `dyn`s or function pointers in a header, `dyn-Shape` and `the-fn` may not be the first that is written; the same holds for `Queue-ghosts` with a `Queue<u8>` and a `Queue<u16>`. **Fixed** on `prod-hardening` (79da454f5), with a regression test.
- **RC-59** · misleading contract · P3 · TM:181 — An impl's generated name drops signs, `&`, `*`, brackets, parentheses and a word's leading `_`, so `types.impl-T-for-S-K` may be the constant of the impl for `&S`. **Fixed** on `prod-hardening` (46307a468), with a regression test.
- **RC-60** · misleading contract · P3 · TM:182 — A constant, a ghost field or an associated type does not hide an import of the same name in `ghost { .. };`.
- **RC-61** · misleading contract · P3 · TM:183 — An imported constructor or `pattern` turns a pattern's variable of that name into a match.
- **RC-62** · misleading contract · P3 · TM:184 — If a clause leaves out an instance, an imported generic one is passed over, so another import can fill it.
- **RC-63** · misleading contract · P3 · TM:185 — A ghost member in `specs/Impls.antt` gets a signed const parameter's raw bits, so `-5i8` is 251 there.
- **RC-64** · misleading contract · P3 · TM:186 — A tactic such as `search` in a definition of `specs/` means whatever term it found, since the kernel checks only that term's type.
- **RC-65** · misleading contract · P3 · TM:187 — In a macro's rules, `--` starts no comment in code or even in a closure's `spec`, and brackets after it count, so the macro can swallow the items and marks that follow.
- **RC-66** · misleading contract · P3 · TM:188 — A variable named `types` or `specs` hides that module only in the clauses that can see the variable.
- **RC-67** · misleading contract · P3 · TM:189 — A tuple of one is its content, so `t.0` on `((u8, u8),)` is the first byte; that is not caught in a closure, a generic field, a trait's argument or associated type, or an `async fn`'s result.
- **RC-68** · misleading contract · P3 · TM:190 — In a closure's clause, `Self` is the closure's own type, `x` can be a shadowed variable that a macro captures, and `x.now` can be the captured reference's and not a field of that name.
- **RC-69** · misleading contract · P3 · TM:191 — A type has more values in a clause than in a program (a `u8` field may be any number, an enum with no variants has one value, a struct's values ignore its invariant), which can make a claim's premise false and the claim empty.
- **RC-70** · misleading contract · P3 · TM:192 — A file of `specs/` can give a library's name to its own child module or import, so its `from std.Path use ◌≡◌` need not bring AnTT's equality.
- **RC-71** · misleading contract · P3 · TM:193 — An import's name can look like another, such as `result`, by using a letter from another alphabet. **Fixed** on `prod-hardening` (8b8d7d651, 88e81456f), with a regression test.
- **RC-72** · misleading contract · P3 · TM:194 — An `impl Model` or `impl Owns` applies to every instance of its type, whatever bounds it adds. **Fixed** on `prod-hardening` (f2916485f), with a regression test.
- **RC-73** · misleading contract · P3 · TM:195 — A name that the compiler makes (such as a thread local's `types.POOL-stage`) hides a constant that would have that name, except that a static's `types.X-id` means the constant `X::id` if there is one.
- **RC-74** · misleading contract · P3 · TM:196 — Nothing checks the order of fields if a clause's constructor is a macro's `$name`, nor of parameters in a triple that an import in `ghost { .. };` renames.
- **RC-75** · misleading contract · P3 · TM:197 — Text that looks like an AnTT comment can be code and hide what follows, even `main`: `--` starts no comment after a tab or a no-break space, in a macro's arguments, or in a rule outside a clause.
- **RC-76** · misleading contract · P3 · TM:198 — In the definition of an `extern` function, a name in a `prove!` can mean a ghost in place of a parameter.
- **RC-77** · misleading contract · P3 · TM:199 — Where variables share a name, a `prove!` or a loop's invariant can mean another of them than the code does (several listed shadowing cases).
- **RC-78** · misleading contract · P3 · TM:200 — The definition of an `extern` function keeps its declaration's `total_if` and `panics_only_if` even under its own crate's `#![total]`, and an allocator's definition also ignores its crate's limits.

### B.6 Open items from "How it has been tested" that no other entry covers (16)

Most are gaps in testing or in procedure, not faults in code. What that section says of AnTT's open operator fault and of its cache is covered by E280, C93, C116 and the other SR rows above.

- **RT-01** · open item · P3 · TM:379 — Front-end testing gap: the program generator makes no floats, threads, linear types or lifetime parameters, and parts of the front end have had no full review; macros, dialects and most of the library were compared only separately and later.
- **RT-02** · open item · P4 · TM:381 — Backend testing gap: the AI agents' comparisons of unoptimized, fuelled and O3 builds were run on earlier versions of the compiler, not on this one.
- **RT-03** · open item · P5 · TM:382 — The Linux model's tests against builds of Linux 6.18 skip about half of the programs that use threads.
- **RT-04** · open item · P5 · TM:382 — The Linux model refused a few real traces for no known cause.
- **RT-05** · open item · P5 · TM:382 — Only the Linux model's twin in Lean is tested; the copy that Rattle's proofs use is taken to be equal to it, untested.
- **RT-06** · open item · P4 · TM:384 — Prover testing gap: most false claims were tried only with the default tactic, some were refused before the goal they aimed at, and tests, forged files and the model of Linux were mostly only read.
- **RT-07** · open item · P2 · TM:385 — AnTT's kernels, `antt-core`, the tables of terms and the code that loads from the cache all changed after Rattle's last reading; those changes were read only quickly, and the proved kernel's not at all.
- **RT-08** · open item · P2 · TM:386 — Outside its kernels AnTT does not check every 32-bit count, so a text that takes 16 GiB or more to check might be read as another statement.
- **RT-09** · open item · P4 · TM:386 — `rattle` does not bound its own memory, so untrusted code has to be checked under an outside limit on resident memory (such as 15 GiB); `ulimit -v` will not do.
- **RT-10** · open item · P4 · TM:387 — A verdict counts only if each of its steps began with an empty cache folder of its own and an output that no other run writes; Bazel's steps do, and the `.dev` workflow does not.
- **RT-11** · open item · P4 · TM:387 — Only a step that accepts a library's axiom has to take the logic from `--checked-logic`; other steps do not, that folder's files and list are trusted, and a second run of the logic's step may read an axiom otherwise, which only the verdict's link would refuse.
- **RT-12** · open item · P2 · TM:387 — A cached set of instances is taken on the word of its stated hash until one of its members is needed.
- **RT-13** · open item · P2 · TM:388 — If two crates' lists of logic libraries differ by about 20 libraries or more, a library's theorem can rest on another reading of an axiom than the program's, and only the verdict refuses that.
- **RT-14** · open item · P2 · TM:388 — Even with one list of libraries throughout, an axiom whose statement contains inferred terms can be false in a build and print the same text as when it is true; so can one with a name that falls back on an opened field (the Rattle-side view of AnTT's C116 and E273).
- **RT-15** · open item · P2 · TM:388 — Rattle has not ruled out that the other contrived ways, listed in AnTT's record, for an axiom to read differently between steps or runs give a false verdict.
- **RT-16** · open item · P6 · TM:392 — The December 2026 read-through found about 40 front-end bugs, about ten in the support for foreign code and over a dozen more ways for a contract to mislead; some are still open and the threat model does not list them all.

### B.7 Stated limits outside the listed sections (pointers, no entries)

These are things the threat model says it does not claim. They are not recorded as faults, so they have no entry, but phases P4 and P5 name them.

- TM:21 to TM:27: the compiler's theorem allows a stack overflow at any call, and "there is no way to state or prove a program's stack requirements" (P4, stack bounds).
- TM:259: "the executables that our linker writes have no RELRO" (P4, linker hardening).
- TM:226: an audit found several ways round each pass's own checks with crafted names in a build with no verdict, "and more may remain" (P4).
- TM:256: a lost-wake bug planted in the lock passed std's proofs (P6).
- TM:240: the model of the machine "is known to miss some rare runs" (P5).

## C. Tasks that the hardening work itself left open

Found while the plan's phases ran (`PROGRESS.md` has the evidence for each). These are not faults recorded by SR or TM.

- **TOOL-01** · P1 · Move AnTT's pin from `nightly-2026-08-15` to stable Rust. Tried with rustc 1.100.1: the gate fails. Done when: (1) the lints that stable's clippy adds are fixed in a way that also passes the pinned nightly (at least `needless_range_loop` at `antt/tools/agda2antt/src/emit/decl.rs:2979` and four in `antt-elab`; clippy stopped there, so run `cargo clippy --workspace --all-targets --keep-going` to get the rest); (2) the Miri records (`miri.sh` in `crates/antt-appendvec`, `kernels/judge`, `kernels/proved`) are keyed on a nightly that is pinned for Miri alone, beside the stable compiler's version, since Miri ships only with nightly; (3) `rattle/MODULE.bazel` and `rattle/.bazelrc` pin the same stable release with its checksums, so that the bootstrap's stage 0 and Bazel build AnTT with one compiler; (4) `ci/antt-gate.sh`, `ci/bootstrap.sh` and both `bazel test` commands pass, and stages 4 and 5 are still equal.
- **TOOL-02** · P3 · The library has no `wrapping_div_euclid` or `wrapping_rem_euclid` on any integer type, so the compiler refuses every `.rs` program that calls them (1,587 of the differential harness's first 5,000). Shown by `rattle/tests/differential/cases/wrapping_euclid.rs`. Done when: both methods are in `rattle/library/core` for every integer type with contracts and proofs, and the harness's switch `-wrapping_euclid` is no longer needed.
- **TOOL-03** · P4 · Connect the stack-bounds prototype (`rattle/docs/STACK_BOUNDS.md`) to a program's verdict. The example's theorem takes two things about the executable as hypotheses, `HasFrames` and `KeepsRoom`. Done when: (1) the backend's theorem shows that a function's check for room fails only when the frames on the stack don't fit, which means carrying the list of frames through the backend's invariant; (2) the size of each frame comes from that theorem and not from a tool; (3) a contract can state the bound, and the example's verdict claims it with neither hypothesis.
- **TOOL-04** · P4 · Give the linker's executables RELRO and line tables. Done so far: `.debug_frame` for baseline and quick code (commit "Describe functions' frames in .debug_frame"), and `rattle/compiler/backend/tests/protection.sh`, which pins what an executable protects today: its stack and data can't be run, its code and constants can't be written, and a constant that holds a pointer stays writable. Not done: (1) a `PT_GNU_RELRO` segment over the constants that hold pointers, with the model's statement of what a loaded image may write narrowed to match and its proofs redone, and `protection.sh` changed to expect a fault on that write; (2) `.debug_line`, which needs each generator to carry a source place through to the encoder; (3) `.debug_frame` entries for O3 code, table routines and `asm fn`. Done when: (1) and (2) are in, `bazel test //compiler:proved //compiler:verdicts` and the backend's tests pass, and a bootstrap still gives equal stages 4 and 5. Tried: the agent that started this stopped on a usage limit after the two commits named above.
- **TOOL-05** · P3 · Finish and verify the front-end fixes that were left on work branches. Fixed and merged: RF-51, RF-56, RF-67, RF-68, RF-69, RC-58, RC-59, RC-71 and RC-72. Left: (0) RC-57, whose fix was dropped (see its entry); (1) RF-02, RF-05, RF-07, RF-08, RF-09, RF-10, RF-21, RF-22, RF-23 and RF-24 have commits, but on that branch one proof target fails to build (`missing field(s) of Rattle.types.types.item-Impl: has_companion`, in `//compiler/lower/tests/statement`), four tests fail (`tests/errors:dialect/{implied_marker,undecided_question,written_equality}` and `tests/prover:refusals`) and two fail to build (`tests/language/patterns/moved_elements`); (2) RC-73's commit makes `tests/prover:refusals` fail (`expected an error with: the compiler gives \`types\` this name too`), and RC-57's case in that test may depend on it; (3) RF-26 to RF-50 and RC-01 to RC-39 have unfinished, unverified work only. Done when each is fixed with a regression test, or recorded here with what blocks it, and `bazel test --define checked=off //...`, the compiler's proofs and a bootstrap with equal stages 4 and 5 pass on the merged tree. Tried: agents worked on each range until a usage limit stopped them.
- **TOOL-06** · P2 · Close or re-test the open false-statement rows (A.1, A.2). Fixed with tests: E291. Narrowed: C104 (the folder case). Shown by tests that hold the fault, so that they pass while it stays and fail once it is gone: C93, C104's stale facade, C116, E280 and C125 (`open_row_c125_…`: a step over parts it can't move away is accepted, and leaves new records beside old parts). C125: a fix that refuses a step whose old parts can't be moved away was tried and dropped: it also refused a check over a cache folder that can't be written, which five existing tests require to warn and go on (`a_cache_that_cannot_be_written_is_told`, `an_unwritable_cache_directory_is_said_once_and_changes_nothing_else` and three in `tests::below`); a fix has to tell an unwritable cache apart from old parts that lie there. C117: re-tested by `c117_a_cycle_of_two_fall_backs_is_cut_at_one_edge_on_every_road`: a cycle of two plug-ins' fall-backs is cut at one edge in either order of the root's imports, and a warm check after an edit that closes the cycle agrees with one from scratch; the row stays open for a host's flat names of modules and a lent file, which the test does not take. Left with no work: the three rows of A.2, native extensions, which the record counts as trusted code. E273: re-tested by `e273_a_hosts_call_with_its_set_only_by_another_librarys_line_is_refused`: a host's call with its set only by another library's line is refused on both roads that test takes; swapped mounts are not tested. A fix in `scope/tactic_calls.rs` was tried and left out. Done when each is fixed with an accept and a reject fixture, or re-tested and marked with what it needs.

## Needs outside people or calendar time (not attempted)

None of these four can be done by the hardening work itself. Each is given a definition of done so that it can be handed over.

### 1. An external human audit of AnTT's main kernel and of the code that feeds it

Why: SR:79 lists "a reading by a person" as not done, and the overview says "No person has read it line by line" and "no outside person has audited it". The kernel is `antt/kernels/judge` (about 17,000 code lines; the overview gives 17,238). The code that feeds it is whatever stands between bytes on disk and a kernel verdict: the loader and the compiler to bytecode (the five wrong yeses J1 to J5 were in its devices for speed, its compiler to bytecode and its loader), `antt-core`, and the code that loads checked items from the cache.

Done when:

- at least two reviewers who did not write the code, are not employed by its authors, and are people (not the family of models that wrote and attacked it) have read every line of `antt/kernels/judge` and of the feeding code, against the rule pages in `antt/docs/kernel/`;
- their written report is in the repository and names the commit read, each file with who read it, and each finding with a severity and a text that reproduces it;
- every finding that admits a false statement is fixed, has a row in SR, and the fix has been read by a reviewer;
- the lines "not done … a reading by a person" (SR:79) and their twins in the overview are changed to say what was read and by whom.

### 2. An independent third proof checker, written from the rule documents

Why: the overview says "no checker here was written apart from the main kernel". The proved kernel was written from the main kernel's code (SR:85), and the writers of the main kernel read the reference checker.

Done when:

- a checker exists that was written only from the pages in `antt/docs/kernel/` and the export format, by people or models that have not read `antt/kernels/judge`, `antt/kernels/proved`, the old kernel or the reference checker, with a signed log of what its writers did read;
- it reads what AnTT exports and answers yes, no or "no answer" for each item;
- over all of AnTT's libraries, the ports and Rattle's logic it refuses nothing that the main kernel accepts, and it refuses every must-refuse core fixture, with every "no answer" listed;
- every disagreement with the main kernel has been traced to a fault in the rule pages, in the main kernel or in the new checker, and each fault in the first two has a row in SR;
- it runs on every release and its source is published.

### 3. A six-month soak with continuous differential fuzzing

Why: the overview's "Against" paragraph says AnTT is three months old and both kernels are days old; the last F row was found on Dec 16 (SR:34).

Done when:

- for 183 consecutive days a fuzzer has run continuously, comparing on generated and mutated texts (a) the main kernel, the proved kernel and, once it exists, the third checker, (b) a warm cache against an empty one, and (c) a check over interfaces against a check over sources;
- no new row of kind F (a false statement admitted) has been added to SR in that time; a new F row restarts the 183 days, and so does a change to a kernel's rules or to the cache's format;
- the log is published: the dates, the commits covered, CPU-hours, the number of texts compared, and each disagreement with what it was traced to;
- the open F rows of section A.1 were closed before the clock started, or are listed as excluded with the reason.

### 4. On-chip conformance tests for the x86 model

Why: `x86-model/x86/docs/CLAIM.md:16` says "The tests on chips ran on server parts only and left out the newest extensions. They are not part of this repository, whose checks miss most wrong results of instructions."

Done when:

- a test suite that anyone can run on a physical processor is in the repository, and for each instruction and each fault that the model covers it compares the chip's result (registers, flags, memory, exception) with what the model allows;
- it has been run on at least one Intel part from Haswell on, one Intel small core (Gracemont or later) and one AMD part from Zen on, with at least one client (non-server) part among them, and the results for each named family are checked in;
- every difference is either fixed in the model or written into `CLAIM.md` as an assumption or a known gap;
- the instructions that the Rattle backend can emit, and the `asm fn` routines, are covered in full, and the extensions that `CLAIM.md` lists as never run on a chip are either run or still listed as untested;
- the sentence at `CLAIM.md:16` is changed to say what was run and where the tests are.
