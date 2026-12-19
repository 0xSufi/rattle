#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# rattle.sh main.rs main: builds one file of the Rust dialect with Rattle, with no proofs.
# RATTLE is the compiler. RATTLE_LIBRARY is the folder that holds the library's interfaces as
# `core/core.rti`, with the files that `bazel build --output_groups=code` leaves beside each.
# RATTLE_OPTIONS, if set, has more words for the build, such as `-O3` or `--baseline`.
set -eu
library=(core os access heap global alloc std)
interfaces=()
for crate in "${library[@]}"; do
  interfaces+=("$crate=$RATTLE_LIBRARY/$crate/$crate.rti")
done
names=$(IFS=,; echo "${library[*]}")
read -ra options <<< "${RATTLE_OPTIONS:-}"
exec "$RATTLE" build --unproved "${options[@]}" --crate-name main --output "$2" --library-crates "$names" "${interfaces[@]}" "main=$1,core,std"
