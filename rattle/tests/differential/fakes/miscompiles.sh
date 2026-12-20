#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler that adds where it should subtract. The reducer's test cuts a program down to that mistake.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
sed 's/wrapping_sub/wrapping_add/g' "$1" > "$2.rs"
exec "${RUSTC:-rustc}" "${flags[@]}" -C opt-level=0 -o "$2" "$2.rs"
