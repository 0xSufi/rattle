#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Takes ANTT LAY_OUT FOLDER PASSED FOLDER=PROJECT.. -- CHECKED.., and checks that each broken variant of the library at
# FOLDER is refused for its own reason, and that a harmless edit still proves. It then writes what it did to PASSED.
set -euo pipefail

antt=$PWD/$1 lay_out=$2 folder=$3 passed=$PWD/$4
shift 4
layout=()
while [ "$1" != -- ]; do
  layout+=("$1")
  shift
done
shift

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"$lay_out" "$work/tree" "${layout[@]}"
chmod -R u+w "$work/tree"
source=$work/tree/$folder/src
cp -r "$source" "$work/original"

# Each variant starts from what the build checked, and nothing that a variant adds reaches the next.
mkdir "$work/cache"
for checked; do
  find "$PWD/$checked" -name '*.oantt' -exec ln -sft "$work/cache" {} +
done

# Takes a name, a file and sed's edits of it, and runs antt on the library with them.
check() {
  rm -rf "$source"
  cp -r "$work/original" "$source"
  sed -i "${@:3}" "$source/$2"
  if cmp -s "$work/original/$2" "$source/$2"; then
    echo "$1: the edit changes nothing in $2" >&2
    exit 1
  fi
  rm -rf "$work/own"
  cp -r "$work/cache" "$work/own"
  (cd "$work/tree" && ANTT_CACHE_DIR=$work/own "$antt" check "$folder/src") > "$work/said" 2>&1
}

proves() {
  if ! check "$@"; then
    echo "$1: expected a proof" >&2
    cat "$work/said" >&2
    exit 1
  fi
  echo "$1: proves" >> "$passed"
}

# Takes the declaration that has to fail, words of the reason, and then what `check` takes.
refused() {
  if check "${@:3}"; then
    echo "$3: antt accepted it" >&2
    exit 1
  fi
  if ! grep -F "in \`$1\`" "$work/said" | grep -qF -- "$2"; then
    echo "$3: expected \`$1\` to fail with: $2" >&2
    cat "$work/said" >&2
    exit 1
  fi
  echo "$3: refused in $1" >> "$passed"
}

proves "a larger bound" Frames.antt -e 's/^stack_bytes = 2960$/stack_bytes = 3000/'

refused main_takes "\`stack_bytes - sizes main-id\` = 2592" \
  "a bound that is one frame of leaves too small" Frames.antt -e 's/^stack_bytes = 2960$/stack_bytes = 2592/'
refused main_takes "\`stack_bytes - sizes main-id\` = 2751" \
  "a bound that is one byte too small" Frames.antt -e 's/^stack_bytes = 2960$/stack_bytes = 2959/'

refused leaves_takes "\`depth\` = 6" \
  "a contract with no bound on the depth" Bounds.antt -e '/^      → depth ≤ 5$/d' \
  -e 's/^  leaves_takes depth other result shallow =$/  leaves_takes depth other result =/' \
  -e 's/widening {program = program} _ (omega shallow)/widening {program = program} _ omega/' \
  -e 's/(leaves_takes 5 first.0 type omega)/(leaves_takes 5 first.0 type)/'
refused main_takes "the two types first differ where one has \`5\`" \
  "a main that goes one deeper" Code.antt -e 's/\[ constant (int u32) 5, /[ constant (int u32) 6, /'
refused leaves_turn "\`sizes leaves-id\` = 369" \
  "a larger frame of leaves" Frames.antt -e 's/sizes leaves-id ≤ 368/sizes leaves-id ≤ 384/'
