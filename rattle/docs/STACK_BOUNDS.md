# Stack bounds: a prototype

A verdict says nothing about running out of stack. The machine that runs MIR may abort at every call, and the compiler's theorem lets an executable do the same, so a program that overflows as it starts meets any contract. This note says how a bound on the stack could be stated and proved, and what a prototype shows of one small program.

**Status.** This is a design, with a prototype beside the compiler and not in it. No contract has a clause for the stack yet, no verdict depends on anything here, and the compiler and its theorem are unchanged. The general part is [`logic/stack`](../logic/stack/README.md), and the example is `tests/programs/stack_bound`, with its proof in `bound/`.

## What the logic has today

- **MIR names each place that can run out.** A function's tree starts with the operation `reserve for_frame`. A `with_witness` has `reserve for_scope`, generic code has `reserve for_tables`, and storage for a variable whose address is taken is `allocate_stack`. The machine's step `exhausts` may abort at any of them, whatever came before ([`Machine.antt`](../logic/semantics/machine/src/Machine.antt)).
- **MIR has no sizes.** A frame's size is known only after code generation. It depends on the backend and its options, and inlining moves a callee's frame into its caller's.
- **The compiler's theorem has no sizes either.** `IsCompiledFrom` explains each run of the executable by a run of MIR. It says nothing of when that run may take the step `exhausts`, and `status_for` shows every abort but a panic as `overflowed`.
- **A limit doesn't help.** `limited_to` and the words of `Allowed.antt` can ban the heap's abort, but have no word for the stack's. `#[total]` and `#[never_panics]` both allow it.

## 1. Where a bound is stated

The clause would stand beside a function's others, in bytes. No compiler reads it yet:

```text
fn leaves(depth: u32) -> u32
    requires { depth ≤ 5 }
    stack_at_most { (depth + 1) * types.frame-leaves + types.frame-weigh + types.frame-digit }
```

It bounds the stack from the call itself to the deepest point below it. So it counts the function's own frame, with the return address and whatever else a call pushes.

- **Callers.** A bound is the function's own frame, plus the largest bound among its callees. Calls that follow each other share the same room. At each call, the caller owes the goal that the callee's bound, at these arguments, is at most what is left.
- **Loops.** An iteration gives back all that it took, so a loop needs no bound of its own. It needs an invariant only if a callee's bound depends on an argument.
- **Recursion.** The bound is a function of the arguments or of a ghost parameter, as a measure is. The goal at the recursive call is the same as at any other, and the proof is by induction on what falls. A function whose depth its contract doesn't bound has no finite bound, so that goal can't be proved.
- **Indirect calls.** A function pointer, a closure or a `dyn` has to bring the bound in its contract's type. For a closure or a generic method, that is a member of the bound's contract beside `pre`, `post` and `allows`. A call through a pointer with no such bound is refused in a function that has one.
- **Foreign code.** Its bound would be assumed, like the rest of its contract. There is already a number for what it may use, `--foreign-stack`.
- **An `asm fn`.** Its own theorem is about its machine code, so its bound can be proved there with no table.

## 2. At which level a bound is proved

The prototype proves it of MIR, for a table of frame sizes that it takes as given. In place of the clause, a theorem in AnTT states the bound of each function's calls, as `TakesAtMost`.

- **A ledger** lists, for each thread, the sizes of the frames on its stack. It isn't part of the machine's state. It is a function of the steps that a run has taken: a call adds the callee's size, and a return removes the last one.
- **A run keeps room** if it takes the step `exhausts` at a `reserve for_frame` only where that thread's ledger adds up to more than the stack has. Other steps are free.
- **A tree fits** in some room if each call that it can reach has a size that fits, and the callee's tree fits in what that leaves. It also may not reach an operation that claims stack or tables in another way, start a thread, or abort for anything but a panic. This predicate covers every answer that memory, the kernel and a callee can give.
- **The theorem** says that if `main`'s tree fits, no run that keeps room ever aborts, unless by a panic.

### What is assumed

Two things about the executable enter the example's theorem as hypotheses, where its statement shows them. Neither is an axiom. A third, `HasCode`, says which functions the program has.

1. **The table.** The size of each frame, as a function from a function's id to bytes. The theorem holds for any table whose sizes are no larger than the numbers that its statement gives.
2. **That the executable keeps room.** Its behavior is explained by a run of MIR, as the compiler's theorem says, and this run keeps room for that table and that stack.

The second one is what a backend would have to prove. It would take a stronger `Explanation`, with one more field, and these parts:

- Each function's prologue claims at most the number in the table. The unoptimized backend's prologue has that number in its bytes, and it reaches the theorem through the proof of each function's code.
- The code's stack pointer is always at least the initial one less the sum of the ledger, so the invariant that relates the two machines has to carry the ledger.
- The check in a prologue fails only where that difference is larger than the stack. Today the proof doesn't look at why it fails.
- Inlining, specialization and the jump for a last call each need a rule for how they change the table.

## 3. What is proved of the whole program

`example_never_overflows` in `bound/src/Theorem.antt` says this of the example, with `B` = 2,960:

> If the program's frames are no larger than the table's, and its executable keeps room for a stack of `B` bytes, then the executable never shows the status `overflowed`.

It is stated of any `Explanation`, which is what the compiler's theorem gives for an executable. But that theorem only says that there is one, and not that its run keeps room. So the two don't compose until the backend proves the second hypothesis, and no theorem here is about the example's own executable.

With that, they would compose like this. The verdict says that no run faults, that the program ends on a fair run, and what it returns unless it aborts. This adds that it doesn't overflow, so the verdict would no longer be vacuous for this program.

### The example

`main` calls `leaves(5, ..)`, which calls itself twice at each depth down to 0, and there `weigh`, which calls `digit` in a loop.

| Function | Frame | Bound |
|---|---|---|
| `digit` | 256 | 256 |
| `weigh` | 288 | 544 |
| `leaves` | 368 | 2,752, if `depth ≤ 5` |
| `main` | 208 | 2,960 |

[`stack-depth`](../tools/stack-depth/README.md) measures these frames in the baseline code, rounded up for each call's return address, parameters and thunk. `frames_test` checks that they fit 2,960 bytes, and `small_stack_test` that they don't fit 2,959. So the tests fix the sum and not each number. A dev build's frames may be larger, and nothing measures those.

`refusals_test` checks that antt refuses a bound that is one frame or one byte too small, `leaves` without its bound on the depth, a `main` that goes one deeper, and a larger frame. Being refused only shows that this proof fails, and not that the smaller bound is false.

## 4. What the prototype leaves out

- **The table and its use.** No proof connects either hypothesis to machine code. The tool that measures the frames reads the prologues of the unoptimized backend's objects, and its build isn't proved.
- **MIR's text.** The example's proof is about a file that has its MIR in AnTT's syntax. [Another unproved tool](../tools/mir-text/README.md) prints that, and `code_test` compares the two. That the program has these functions is the hypothesis `HasCode`.
- **The start-up code and the runtime.** The stack also holds the arguments, the environment and what the runtime keeps for itself before `main`. The bound is for what `main` takes below that.
- **Growing the stack.** Linux grows the first stack as it is touched, and can refuse. The gap below it, guard pages and `ulimit -s` aren't in the statement, and neither is how the executable finds out how much there is.
- **Threads.** A program that starts one doesn't fit. The ledger already has a list for each thread, so this needs a bound at each spawn and not a new model.
- **Signal frames.** The executable installs no handler, but a kernel's frame for one would come on top.
- **Other claims on the stack.** Storage for a variable whose address is taken, `with_witness`, thread locals and generic code's tables are refused. Each would need a size too. MIR has no `alloca`.
- **The vDSO.** Reading a clock runs the kernel's code on this stack. The compiler's theorem assumes that it takes at most 4,088 bytes.
- **Other builds.** The numbers hold for one build. Another level, or another version of the compiler, has another table.
