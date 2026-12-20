#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Takes ANTT JOBS SECOND FOLDER OUT AXIOM,.. FOLDER=PROJECT.. -- CHECKED.., and checks the library that is placed at FOLDER.
# Each CHECKED is the OUT of a library below it, which antt takes on trust. SECOND is on if ANTT was built to ask its
# proved kernel after each yes of its main one, and off if it asks the main one alone.
set -euo pipefail

antt=$1 jobs=$2 second=$3 folder=$4 out=$5
IFS=, read -ra axioms <<< "Prim.Axiom.lem,Prim.Axiom.ac,$6"
shift 6
layout=()
while [ "$1" != -- ]; do
  layout+=("$1")
  shift
done
shift

# Any other path could place a library where the search for axioms doesn't look.
for path in "$folder" "${layout[@]%%=*}"; do
  if [[ ! $path =~ ^[[:alnum:]_-]+(/[[:alnum:]_-]+)*$ ]]; then
    echo "$path: a library's folder has to be a relative path of letters, digits, - and _" >&2
    exit 1
  fi
done

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"$(dirname "$0")/lay_out.sh" "$work/tree" "${layout[@]}"

# antt accepts whichever axioms a project file lists. A backslash could spell that key another way.
projects=$(find "$work/tree" -name antt-project.json -exec cat {} +)
for name in "${axioms[@]}"; do
  projects=${projects//"\"$name\""/}
done
projects=$(sed -zE 's/"axioms": *\[[,[:space:]]*\]//g' <<< "$projects")
if [[ $projects =~ axioms|\\ ]]; then
  echo "$folder: a project file can't have a backslash, or any \"axioms\" but ${axioms[*]}" >&2
  exit 1
fi

mkdir "$work/cache"
for checked; do
  find "$PWD/$checked" -name '*.oantt' -exec ln -sft "$work/cache" {} +
done

antt=$PWD/$antt
if ! said=$(cd "$work/tree" && ANTT_CACHE_DIR=$work/cache "$antt" check -j "$jobs" "$folder/src" 2>&1); then
  grep -v ' 0 rejected, 0 with holes$' <<<"$said" >&2
  exit 1
fi
# The antt that asks two kernels says on how many checks they agreed, and where they differed. One that was built to
# ask both and says nothing asks one, so its word doesn't count here.
case $second in
  on)
    if ! grep -q '^KERNELS agree on [0-9]* checks' <<<"$said"; then
      echo "$folder: antt didn't say that its two kernels agree, so it wasn't built to ask both" >&2
      exit 1
    fi
    ;;
  off) echo "$folder: antt's main kernel alone checked this (--define=second_kernel=off)" >&2 ;;
  *)
    echo "$folder: the second kernel has to be on or off, not $second" >&2
    exit 1
    ;;
esac
grep '^KERNELS' <<<"$said" >&2 || true
find "$work/cache" -maxdepth 1 -type f -name '*.oantt' -exec mv -t "$out" {} +
