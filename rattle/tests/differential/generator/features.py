# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""The switch table: each feature, whether it is on by default, and what it adds to a program."""

FEATURES = {
    # What an expression may be made of.
    "wrapping": (True, "`wrapping_add` and the like"),
    "plain_ops": (True, "`+`, `-`, `*` and unary `-` on operands whose ranges can't overflow"),
    "bitops": (True, "`&`, `|`, `^` and `!`"),
    "shifts": (True, "`<<` and `>>` by an amount in range, rotations and the wrapping and checked shifts"),
    "casts": (True, "`as` between integers of all widths, `bool` and `char`, and `From` and `TryFrom`"),
    "divs": (True, "`/` and `%` by a divisor that isn't zero, and the wrapping, checked and Euclidean forms"),
    "wrapping_euclid": (True, "`wrapping_div_euclid` and `wrapping_rem_euclid`; without it the plain wrapping division stands in their place"),
    "checked": (True, "`checked_add` and the like, taken apart by `match`, `if let` and `unwrap_or`"),
    "saturating": (True, "`saturating_add`, `overflowing_add` and the like"),
    "int_methods": (True, "`count_ones`, `swap_bytes`, `min`, `clamp`, `abs_diff`, `to_le_bytes` and the like"),
    "wide": (True, "`i128` and `u128`"),
    "chars": (True, "`char` values, their casts and their ASCII methods"),
    "floats": (True, "`f32` and `f64` arithmetic and casts, traced by their bits, with every NaN as one value"),
    "literals": (True, "literals with no suffix, whose type comes from their use or the default, and other bases"),
    # Data.
    "tuples": (True, "tuples, nested and taken apart"),
    "arrays": (True, "arrays, their copies, comparisons and lengths"),
    "slices": (True, "slices of arrays and vectors, their ranges, methods and patterns"),
    "structs": (True, "structs with fields, nested, and struct update syntax"),
    "enums": (True, "enums with data, their methods and discriminants"),
    "options": (True, "`Option` and `Result` and their combinators"),
    "try": (True, "the `?` operator, with a conversion of the error"),
    # Control.
    "matches": (True, "`match`, `if let`, `let else` and `while let` with nested patterns, `|`, ranges, guards and `@`"),
    "loops": (True, "`for`, `while` and `loop` with a bound, `break` with a value and `continue`"),
    "labels": (True, "labeled loops and blocks"),
    "shadowing": (True, "a `let` that shadows, in the same scope and in an inner block"),
    "recursion": (True, "recursive functions with a bound, and recursive types behind a `Box`"),
    # References and functions.
    "refs": (True, "`&` and `&mut`, reborrows, and `&mut` through fields and indices"),
    "closures": (True, "closures that capture by reference and by move, as `Fn`, `FnMut` and `FnOnce`"),
    "fn_pointers": (True, "function pointers, in tables and as arguments"),
    "generics": (True, "generic functions and structs with trait bounds"),
    "traits": (True, "traits with provided methods, supertraits and static methods"),
    "assoc": (True, "associated types and constants"),
    "ref_impls": (True, "impls for references, and impls for every type that meets a bound"),
    "lookup": (True, "method lookup through auto-ref, auto-deref and `Deref`, and a method with one name in two places"),
    "operators": (True, "impls of the operator traits, `Index` and the comparisons"),
    "dyn": (True, "`dyn Trait` behind `&` and `Box`"),
    "derives": (True, "derived `Clone`, `Copy`, `PartialEq`, `Eq`, `PartialOrd`, `Ord` and `Default`"),
    "debug_fmt": (False, "`{:?}` of derived `Debug`, which the dialect's README doesn't promise to match"),
    # The library.
    "iterators": (True, "iterator chains over ranges, slices and vectors"),
    "vecs": (True, "`Vec`"),
    "strings": (True, "`String`, `&str` and parsing"),
    "boxes": (True, "`Box`"),
    "deques": (True, "`VecDeque`"),
    "btrees": (True, "`BTreeMap` and `BTreeSet`"),
    "cells": (True, "`Cell`, `RefCell` and `Rc`"),
    "fmt": (True, "`{}` of every integer type, with widths, fills, signs and bases"),
    # Where the order of events shows.
    "drops": (True, "types whose `Drop` prints: scopes, moves, fields, assignments and conditional moves"),
    "temporaries": (True, "when temporaries are dropped, by the rules of the 2024 edition"),
    "eval_order": (True, "the order of operands, arguments, fields and assignments, by calls that print"),
    "consts": (True, "`const` and `static` items, `const fn` and `const` blocks"),
    "macros": (True, "macros by example: fragments, repetition, recursion and hygiene"),
    "modules": (True, "modules, imports, globs and items in a block"),
    "exit_status": (True, "ending by `std::process::exit` with a status that depends on the checksum"),
    "panics": (False, "ending by a panic, which needs the harness's `--panics` to compare"),
}


def parse_features(text):
    """Reads `+a,-b`, `all`, `none` or `only:a,b` into the set of features that are on."""
    on = {name for name, (default, _) in FEATURES.items() if default}
    for word in filter(None, (text or "").replace(" ", "").split(",")):
        if word == "all":
            on = set(FEATURES)
        elif word == "none":
            on = set()
        elif word == "defaults":
            on = {name for name, (default, _) in FEATURES.items() if default}
        else:
            name = word.lstrip("+-")
            if name not in FEATURES:
                raise SystemExit("unknown feature `%s`; --list-features shows them" % name)
            if word.startswith("-"):
                on.discard(name)
            else:
                on.add(name)
    return on
