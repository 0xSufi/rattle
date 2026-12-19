# SPDX-License-Identifier: Apache-2.0
# Sourced by the scripts in this folder. Leaves the shell at the repository's root.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export LC_ALL=C

# need COMMAND...: stops with a clear message if a tool is missing.
need() {
  local tool
  for tool in "$@"; do
    command -v "$tool" > /dev/null || { echo "error: $tool is not on PATH (see ci/README.md)" >&2; exit 2; }
  done
}

# GNU coreutils and gawk are required; uutils and mawk differ in ways the build scripts rely on.
require_gnu() {
  ls --version 2> /dev/null | grep -q 'GNU coreutils' ||
    { echo "error: ls is not GNU coreutils; put GNU's tools first on PATH" >&2; exit 2; }
  awk --version 2> /dev/null | grep -q 'GNU Awk' ||
    { echo "error: awk is not GNU Awk; put gawk first on PATH as awk" >&2; exit 2; }
}
