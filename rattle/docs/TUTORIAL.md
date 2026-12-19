# A tutorial

This page takes you from an ordinary Rust program to a proved one. It assumes that you know Rust, and nothing about proof assistants. [The guide](GUIDE.md) covers the same ground in more depth.

The programs are in [`tutorial/`](tutorial), and you can edit them as you go. Where a link to a file stands above a block, the block is that file without its license lines, and a test checks that. So the line numbers in an error are 3 higher than in the block.

## What you need

You need an x86-64 Linux machine, Bazelisk installed as `bazel`, and the compiler in `build/rattle`. [Getting started](../README.md#getting-started) lists the rest, and [building from source](../README.md#building-from-source) says how to make the compiler, which takes hours. Run every command below in the folder that has `build/`.

Bazel also prints its own progress, which we leave out. The first build that needs proofs checks the library too, so it takes minutes. Later ones reuse that.

## A first program

[`tutorial/hello/src/main.rs`](tutorial/hello/src/main.rs)

```rust
fn average(readings: &[u32]) -> u32 {
    let mut total = 0;
    for reading in readings {
        total += reading;
    }
    total / readings.len() as u32
}

fn main() {
    let readings = [18, 21, 24];
    println!("The average of {} readings is {}", readings.len(), average(&readings));
}
```

This is plain Rust. A `.rs` file is in [the Rust dialect](../tests/dialect/README.md), where an overflow panics as it does in a debug build.

To run it without any proof, first build the library's code, and then use the compiler by itself:

```sh
bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
build/rattle build --unproved --crate-name hello --output build/hello \
    --library-crates core,os,access,heap,global,alloc,std \
    $(for c in core os access heap global alloc std; do echo $c=bazel-bin/library/$c/$c.rti; done) \
    hello=docs/tutorial/hello/src/main.rs,core,std
build/hello
```

```
note: this build checks no proof, so no theorem covers it
The average of 3 readings is 21
```

As the note says, nothing is guaranteed about a program that is built like this. Bazel builds the same file with proofs, and runs it only if they check:

```sh
bazel run //docs/tutorial/hello
```

```
The average of 3 readings is 21
```

You wrote no contract, so you learn only that the program is safe: it has no undefined behavior. It may still panic. `average` does if you give it an empty slice, since it then divides by zero.

## A first contract

The next function is in a `.rt` file, so it is in Rattle itself. Its `ensures` says what is true when it returns.

[`tutorial/fares/src/lib.rt`](tutorial/fares/src/lib.rt)

```rattle
#[total]
pub fn fare(price: u32, discount: u32) -> u32
    ensures { (result ≤ price) × (price ≤ result + discount) }
{
    if discount < price { price - discount } else { 0 }
}
```

- The text in the braces is a proposition in AnTT, the proof assistant. It never runs.
- `result` is what the function returns, and `price` and `discount` are its arguments. They are natural numbers there, so `result + discount` can't overflow.
- `×` means "and". The fare is at most the price, and the discount takes off no more than it says.

A crate is a folder with a Bazel file, its code in `src/` and its proofs in `proofs/`.

[`tutorial/fares/BUILD.bazel`](tutorial/fares/BUILD.bazel)

```python
load("//bazel:rules.bzl", "rattle_library")

rattle_library(name = "fares")
```

[`tutorial/fares/proofs/Lib.antt`](tutorial/fares/proofs/Lib.antt)

```antt
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic
```

That one line asks a tactic, which is a program that looks for proofs, to try each fact that has to be proved. Now try it:

```sh
bazel run //docs/tutorial/fares:fares.dev
```

```
fares passes its trial. Only a build checks the rest, and gives a verdict.
```

A trial is quick, and rechecks only what you changed. When you are done, build the crate, which checks all of it. It fails if any proof does, and otherwise says nothing about proofs:

```sh
bazel build //docs/tutorial/fares
```

The subtraction was proved too. Rattle itself has no overflow check at run time, so `price - discount` needs a proof that `discount` isn't larger, and the `if` gives it.

### `#[total]` and `#[never_panics]`

An `ensures` speaks only of a function that returns. These two marks say more:

- `#[never_panics]`: the function doesn't panic.
- `#[total]`: it doesn't panic, and it also ends.

`fare` is total, and the build proved that as well. A total function can only call others that are total.

## When a proof fails

This crate has the same function, but its contract says that the fare and the discount always add up to the price.

[`tutorial/wrong/src/lib.rt`](tutorial/wrong/src/lib.rt)

```rattle
#[total]
pub fn fare(price: u32, discount: u32) -> u32
    ensures { result + discount ≡ price }
{
    if discount < price { price - discount } else { 0 }
}
```

Its `proofs/` holds only the line that names the tactic:

[`tutorial/wrong/proofs/Lib.antt`](tutorial/wrong/proofs/Lib.antt)

```antt
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic
```

```sh
bazel run //docs/tutorial/wrong:wrong.dev
```

[`tutorial/wrong/expected.txt`](tutorial/wrong/expected.txt)

```
error: `fare` has goals that its tactic doesn't prove
 --> docs/tutorial/wrong/src/lib.rt:5:1
  |
5 | pub fn fare(price: u32, discount: u32) -> u32
  | ^
      this-call : ThisCall
      args : { price : ℕ; discount : ℕ; }
      ranges : { price : args.price < (2 ^ 32); discount : args.discount < (2 ^ 32); }
      if-discount-price : { is : args.discount < args.price; }
      -- no longer known: if-discount-price
      if-discount-price : { value : ℕ; branch :
      | inl way
        if-discount-price : { is : args.discount < args.price; }
        value-is : if-discount-price.value ≡ args.price - args.discount
      | inr way
        if-discount-price : { is : args.price ≤ args.discount; }
        value-is : if-discount-price.value ≡ 0
      }
      ranges-if-discount-price : { value : if-discount-price.value < (2 ^ 32); }
    goal returns, line 8 : ⟦result + discount ≡ price⟧ where price = args.price, discount = args.discount, result = if-discount-price.value
      -- change the statement, or bring in a hypothesis that rules out the values shown — `grind_qf`: the goal does not follow.
      -- The hypotheses hold, and the goal fails, where it asks for `Rattle.wrong.contracts.fare-ensures-as-written {𝓁} record {} known.this-call known.args.price known.args.discount known.if-discount-price.value`
      -- at `known.args.discount` = `1`, `known.args.price` = `0`, `known.if-discount-price.value` = `0`
    if a goal is false, fix the code, its contract or an invariant
    otherwise answer each goal in proofs/, like this:
      from RattleGenerated.Prelude use ThisTarget
      mod proofs ⦃this_target : ThisTarget⦄ where
      from Rattle.wrong.crate.needs use fare-returns-goal
      pub fare-returns {𝓁} : fare-returns-goal {𝓁}
      -- A tactic sees inside an `unfoldable` spec only with the line `unfolding NAME` here.
      fare-returns known = grind_qf

found 1 error
```

Read it in this order:

1. **The goal** is what has to be proved. `goal returns, line 8` is the `ensures`, where the function returns.
2. **The counterexample** is in the two lines that start with "The hypotheses hold". With a discount of 1 and a price of 0, the result is 0, and 0 + 1 isn't 0. You don't always get one.
3. **What is known** is the list above the goal. `inl way` is the first branch of the `if`, and `inr way` the second.
4. **The advice** is at the end. It says to fix a goal that is false, and shows how to start a proof of one that is true.

Here the contract is wrong, since a discount can be more than the price. The first version's contract allows for that.

## A loop, and a vector

The last crate has two functions.

[`tutorial/readings/src/lib.rt`](tutorial/readings/src/lib.rt)

```rattle
#![targets("x86_64-linux")]

#[total]
pub fn count_above(readings: &[u32], limit: u32) -> usize
    ensures { result ≡ specs.count_above limit readings.now }
{
    let mut count = 0;
    for &reading in readings {
        if reading > limit {
            count += 1;
        }
    }
    count
}

/// Keeps the first reading of each ten, if the tens never fall.
pub fn one_per_ten(mut readings: Vec<u32>) -> Option<Vec<u32>>
    ensures {
        elim result [
            | Some kept ↦ specs.TensNeverFall readings × (kept ≡ specs.one_per_ten readings)
            | None ↦ ¬ specs.TensNeverFall readings
        ]
    }
{
    let in_order = readings.is_sorted_by(
        |x: &u32, y: &u32| -> bool ensures { result ≡ leb (x.now / 10) (y.now / 10) } { *x / 10 <= *y / 10 },
    );
    if !in_order {
        return None;
    }
    readings.dedup_by_key(
        |reading: &mut u32| -> u32
            ensures { (result ≡ reading.old / 10) × (reading.new ≡ reading.old) }
        { *reading / 10 },
    );
    Some(readings)
}
```

Their contracts use words of our own, which are defined in the crate's `specs/`:

[`tutorial/readings/specs/Lib.antt`](tutorial/readings/specs/Lib.antt)

```antt
from Prim.Native.Nat use ℕ, ◌+◌, ◌/◌
from Rattle.alloc.specs.Lists use dedup_onto
from Rattle.core.specs.Sequences.Search use AllNeighbors
from native.Bool use eqb, leb, ltb
from native.List use length
from std.Bool use cond
from std.List use List, [], ◌∷◌

abbrev pub count_above : ℕ → List ℕ → ℕ
count_above _ [] = 0
count_above limit (x ∷ rest) = cond (ltb limit x) 1 0 + count_above limit rest

abbrev pub TensNeverFall : List ℕ → Type 0
TensNeverFall readings = AllNeighbors (λ x y. leb (x / 10) (y / 10)) readings (length readings)

abbrev pub one_per_ten : List ℕ → List ℕ
one_per_ten = dedup_onto (λ x latest. eqb (x / 10) (latest / 10)) []
```

`count_above` is a recursive function on lists: an empty list has none, and any other has 1 or 0 for its first item, plus those of the rest. `readings.now` is the list that the slice points to.

### The loop's invariant

A proof about a loop needs an invariant, which is a fact that holds each time around. Only you can give it.

[`tutorial/readings/proofs/Invariants.antt`](tutorial/readings/proofs/Invariants.antt)

```antt
from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where
from Prim.Native.Nat use ◌+◌, ◌≤◌
from Rattle.readings.crate.given use count_above-given
from Rattle.readings.specs use count_above as above
from native.List use length
from std.Path use ◌≡◌

abbrev pub count_above {𝓁} : count_above-given {𝓁, _}
count_above = record {
  loop-reading = λ now.
      (now.count + above now.limit now.reading-iterator ≡ above now.limit now.readings.now)
      × (now.count + length now.reading-iterator ≤ length now.readings.now);
}
```

The loop is called `loop-reading`, after its variable, and `now.reading-iterator` is what it has yet to visit. The invariant has two halves:

- What we have counted, plus what is above the limit in the rest, is the answer. At the end the rest is empty, so `count` is the answer.
- `count` plus the length of the rest is at most the slice's length. So `count += 1` can't overflow.

The tactic proves that both hold at first, that each turn keeps them, and that they give the `ensures`. The loop ends because a slice does, so `#[total]` needs nothing more.

### Using the library's contracts

`one_per_ten` calls two methods that take a closure, and has no loop of its own. Its contract says what each result means:

- `elim result [ .. ]` is a `match`, with an arm for `Some` and one for `None`.
- `TensNeverFall` says that each reading's tens are at most the next one's. `¬` is "not".
- `dedup_onto` is the library's definition of dropping what repeats the latest item that was kept.

The proof needs what the two methods promise, in [`sortedness.rt`](../library/core/src/slice/sortedness.rt) and [`removing.rt`](../library/alloc/src/vec/removing.rt):

- `is_sorted_by` returns `true` exactly if every two neighbors pass the test that the closure computes.
- `dedup_by_key` leaves what `dedup_onto` gives for the key that the closure computes, if the closure changes nothing.

The closures have contracts of their own, which say what they compute. `reading` is a `&mut`, so `reading.old` is the item before the call and `reading.new` the one after it.

[`tutorial/readings/proofs/Lib.antt`](tutorial/readings/proofs/Lib.antt)

```antt
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
use Rattle.readings.crate.needs as needs
from Prim.Native.Nat use ◌/◌
from native.Bool use leb
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic

pub one_per_ten-returns-then-not-in_order {𝓁} : needs.one_per_ten-returns-then-not-in_order-goal {𝓁}
one_per_ten-returns-then-not-in_order known =
    grind (known.is_sorted_by-in_order.ensures.value
      (λ x y. leb (x / 10) (y / 10)) λ _ _ _ _ _ gives. gives.lower)

pub one_per_ten-returns {𝓁} : needs.one_per_ten-returns-goal {𝓁}
one_per_ten-returns known =
    grind (
      known.is_sorted_by-in_order.ensures.value
        (λ x y. leb (x / 10) (y / 10)) (λ _ _ _ _ _ gives. gives.lower),
      known.dedup_by_key.ensures.value (λ x. x / 10) (λ _ _ _ _ _ gives. gives.lower))
```

Each proof has the name of its goal, which the trial prints if you leave the proof out. `known` holds the facts at that point, such as each call's `ensures`. Both methods promise something for any function that the closure computes, so we give that function first, as in `λ x. x / 10`, which is like `|x| x / 10`. Then we show that the closure computes it. That is the closure's own contract, which is `gives.lower`. `grind` is a tactic that puts the facts together.

```sh
bazel run //docs/tutorial/readings:readings.dev
bazel build //docs/tutorial/readings
```

```
readings passes its trial. Only a build checks the rest, and gives a verdict.
```

`one_per_ten` isn't marked `#[total]`, because the library doesn't promise that `is_sorted_by` ends.

## What a verdict tells you

A library that builds isn't a verdict on a whole program. This program uses the last crate, so building it checks everything that it runs:

[`tutorial/report/src/main.rs`](tutorial/report/src/main.rs)

```rust
use readings::{count_above, one_per_ten};

fn main() {
    let readings = vec![12, 17, 25, 31, 38];
    println!("{} of {} readings are above 20", count_above(&readings, 20), readings.len());
    match one_per_ten(readings) {
        Some(kept) => println!("One per ten: {kept:?}"),
        None => println!("The readings are out of order"),
    }
}
```

```sh
bazel run //docs/tutorial/report
```

[`tutorial/report/expected.txt`](tutorial/report/expected.txt)

```
3 of 5 readings are above 20
One per ten: [12, 25, 31]
```

It tells you that, if what we trust is right:

- The program has no undefined behavior, for any input.
- Each function that it calls meets its contract.

It doesn't tell you that:

- **The program does what you want.** Nobody checks that a contract says what you meant. `main` has none here, so nothing is proved about what it prints.
- **It doesn't panic or run forever**, unless a mark says so.
- **It has enough stack or heap.** Any proved program may still abort for lack of either. By the theorem about executables, every call may overflow the stack, even in a total function. So run your program as well.
- **The tools are right.** You trust AnTT, the part of the compiler that reads your code and contracts, the library's contracts, the models of the processor and of Linux, and the build itself. Some holes are known.

[The threat model](THREAT_MODEL.md) has the whole list. Read it before you rely on a verdict.

## Where to go next

- [The guide](GUIDE.md) is the next thing to read. It has invariants of types, models, `unsafe` code and what is missing.
- [The reference](REFERENCE.md) has the detailed rules.
- [Proofs by hand](BY_HAND.md) is for code with raw pointers, and for goals that no tactic proves.
- [The examples](../examples) are larger proved programs, such as [a compiler](../examples/exprc/README.md) and [zlib](../examples/zlib/README.md). [The test programs](../tests/programs/README.md) are smaller, and each shows one thing.
