#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# A second compiler whose programs print a wrong first line, when the last two digits of the checksum are a
# multiple of 3. The harness has to call those programs DIFFER, and no others.
set -eu
. "$(dirname "$0")/rustc_flags.sh"
"${RUSTC:-rustc}" "${flags[@]}" -C opt-level=0 -o "$2.real" "$1"
cat > "$2" <<'END'
#!/bin/bash
status=0
"$0.real" > "$0.printed" || status=$?
digits=$(tail -n 1 "$0.printed" | tr -dc 0-9 | tail -c 2)
if [ $((10#$digits % 3)) -eq 0 ]; then
  sed -i '1s/$/0/' "$0.printed"
fi
cat "$0.printed"
exit $status
END
chmod +x "$2"
