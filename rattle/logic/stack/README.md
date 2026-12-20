# Stack bounds

A prototype, which no contract and no verdict uses. [The design note](../../docs/STACK_BOUNDS.md) says what it is for and what it leaves out.

MIR has no frame sizes, so everything here takes a table of them, `Sizes`, as given.

- `Ledger.antt` has the frames on each thread's stack, which follow from a run's steps, and `KeepsRoom`: the run reports no lack of room for a frame unless the frames are larger than the stack.
- `Fits.antt` has `TakesAtMost`, the bound that a contract would state of a call. A tree that claims stack in any way but by calls, or that starts a thread, doesn't fit.
- `Proofs/Runs.antt` proves `never_runs_out`: if `main` takes at most the stack's bytes, then nothing but a panic aborts a run that keeps room.
- `Proofs/Bodies.antt` has a rule for each kind of statement in code on numbers with loops and calls.

**`TakesAtMost` allows a fault**, since a verdict rules those out. So a bound alone says nothing of undefined behavior.
