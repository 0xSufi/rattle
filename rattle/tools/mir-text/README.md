# MIR as text

This prints the MIR of a crate's functions as AnTT definitions, so that a proof by hand can be about the code that the compiler makes. `mir_text` in `defs.bzl` runs it on a program, and `mir_text_test` checks that a module still ends with what it prints, but for the layout.

It knows only functions with no generics, on integers and `bool`s, with loops and direct calls. It refuses any other statement or value, and any type but those, `()` and the pointers that unused variables have.

**It isn't proved,** so a proof about its output says nothing of a crate if it prints the wrong text. `tests/programs/stack_bound` uses it.
