#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler that has no `BTreeMap`, and says so as a compiler would.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
if line=$(grep -n -m 1 BTreeMap "$1"); then
  echo "error: \`BTreeMap\` is not in this library, at $1:${line%%:*}" >&2
  exit 1
fi
exec "${RUSTC:-rustc}" "${flags[@]}" -C opt-level=0 -o "$2" "$1"
