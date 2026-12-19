#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# blocks.sh PAGE FILE...: the page shows each of these files as it is, though it may leave out a BUILD.bazel.
#
# A line with only a link to a file says that the code block after it is that file's text, without its license.
set -euo pipefail
page=$1
shift
folder=$(dirname "$page")

without_license() {
  awk '!body && /^(\/\/|--|#) (Copyright|SPDX-License-Identifier)/ { next } !body && /^$/ { next } { body = 1; print }' "$1"
}

# compare PAGE FILE...: fails if a block isn't its file's text, or if no block has one of the files.
compare() {
  local blocks status=0 name file
  blocks=$(mktemp -d "$TEST_TMPDIR/blocks.XXXX")
  awk -v out="$blocks" '
    BEGIN { tick = sprintf("%c", 96); fence = tick tick tick }
    inside && $0 == fence { inside = 0; if (target) close(target); target = ""; next }
    inside { if (target) print > target; next }
    index($0, fence) == 1 {
      inside = 1
      if (name) { target = out "/" ++count; print name > (target ".name"); close(target ".name"); printf "" > target }
      name = ""
      next
    }
    $0 == "" { next }
    name { print "no block follows the link to " name; bad = 1; name = "" }
    /^\[`tutorial\/[^`]*`\]\(tutorial\/[^)]*\)$/ {
      split($0, parts, tick)
      name = parts[2]
      if ($0 != "[" tick name tick "](" name ")") { print "the link names another file: " $0; bad = 1 }
    }
    END { if (inside || name) { print "the last block or link has no end"; bad = 1 } exit bad }
  ' "$1" || status=1

  for name in "$blocks"/*.name; do
    [[ -e $name ]] || break
    file=$folder/$(< "$name")
    [[ -f $file ]] || { echo "the page shows $(< "$name"), which this test isn't given"; status=1; continue; }
    diff -u --label "$(< "$name")" --label 'the page' <(without_license "$file") "${name%.name}" || status=1
  done
  for file in "${@:2}"; do
    [[ $file != */BUILD.bazel ]] || continue
    grep -qxF "${file#"$folder"/}" "$blocks"/*.name || { echo "the page doesn't show $file"; status=1; }
  done
  return $status
}

compare "$page" "$@"

# An edit to a block, and a block that lost its link, each have to be noticed.
refused() {
  ! compare "$TEST_TMPDIR/edited.md" "${@:2}" > "$TEST_TMPDIR/log" || { echo "not refused: $1"; exit 1; }
}
sed 's/price - discount/price + discount/' "$page" > "$TEST_TMPDIR/edited.md"
refused 'another body' "$@"
grep -vF '[`tutorial/fares/src/lib.rt`]' "$page" > "$TEST_TMPDIR/edited.md"
refused 'a file that the page no longer shows' "$@"
