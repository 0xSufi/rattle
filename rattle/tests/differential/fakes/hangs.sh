#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler whose programs never end, if they have a `BTreeSet`.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
if grep -q BTreeSet "$1"; then
  printf '#!/bin/bash\nexec sleep 1000\n' > "$2"
  chmod +x "$2"
  exit 0
fi
exec "${RUSTC:-rustc}" "${flags[@]}" -C opt-level=0 -o "$2" "$1"
