#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Runs the differential harness, as `run.sh --seeds 1..5000 --second compilers/rattle.sh --out DIR`.
# It finds the stable rustc once, since asking rustup for each of thousands of programs is slow.
set -eu
here=$(realpath -s "$(dirname "$0")")
if [ -z "${RUSTC:-}" ]; then
  RUSTC=$(rustup which --toolchain stable rustc 2> /dev/null || command -v rustc)
fi
export RUSTC
exec python3 "$here/differential.py" "$@"
