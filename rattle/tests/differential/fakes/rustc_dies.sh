#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A first compiler, in rustc's place, that dies on a `VecDeque` as rustc does on a bug of its own: it ends by 101.
# REAL_RUSTC is the rustc behind it. The program is the last word of the call.
set -eu
if grep -q VecDeque "${!#}"; then
  echo "rustc-LLVM ERROR: no such bug" >&2
  exit 101
fi
exec "$REAL_RUSTC" "$@"
