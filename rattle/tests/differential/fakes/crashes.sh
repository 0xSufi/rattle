#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler that dies on a `VecDeque`, as a compiler with a bug of its own does.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
if grep -q VecDeque "$1"; then
  kill -SEGV $$
fi
exec "${RUSTC:-rustc}" "${flags[@]}" -C opt-level=0 -o "$2" "$1"
