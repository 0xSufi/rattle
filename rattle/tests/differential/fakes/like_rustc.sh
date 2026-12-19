#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler that behaves like rustc: it is rustc, at another optimization level.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
exec "${RUSTC:-rustc}" "${flags[@]}" -C opt-level=2 -o "$2" "$1"
