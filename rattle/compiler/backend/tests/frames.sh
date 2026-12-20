#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Checks that `.debug_frame` describes functions, and that a debugger can walk the stack by it. It needs
# `readelf`, and `gdb` for the walk. Without `gdb` it says that it left the walk out.
#
# The baseline and the quick generator's functions have entries. Those of -O3 don't.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
mkdir -p "$1"
cd "$1"

# is_described NAME: whether an entry begins at the symbol's address.
is_described() {
    local address
    address=$(readelf --symbols --wide app | awk -v name="$1" '$8 == name { print $2 }')
    [[ $address ]] || stop "there is no symbol $1"
    grep -q "FDE.* pc=$address\.\." entries
}

# walks_through NAME...: whether these are the program's own functions on the stack, from the innermost one.
walks_through() {
    [[ $(sed -En 's/^#[0-9]+ .* in ([^ ]+) \(.*/\1/p' stack | grep -E '^(app::.*|_start)$' | xargs) == "$*" ]]
}

# stop MESSAGE
stop() {
    echo "with '$level', $1"
    cat entries stack
    exit 1
}

# holds COMMAND...
holds() {
    "$@" || stop "this should hold: $*"
}

# fails COMMAND...
fails() {
    ! "$@" || stop "this should fail: $*"
}

for level in "" --baseline -O3; do
    : > stack
    "$rattle" build --unproved $level --crate-name app --library-crates core --output app \
        "core=$here/../../../library/core/src/lib.rt" "app=$here/frames.rt,core" 2> notes

    # `readelf` has nothing to complain of, and Linux doesn't load the section.
    readelf --debug-dump=frames --wide app > entries 2> complaints
    [[ ! -s complaints ]] || stop "$(cat complaints)"
    holds grep -qE '\.debug_frame +PROGBITS +0000000000000000 ' <(readelf --sections --wide app)
    holds is_described _start

    if [[ $level == -O3 ]]; then
        fails is_described app::first
        continue
    fi
    for name in first second third main; do
        holds is_described app::$name
    done

    if ! command -v gdb > /dev/null; then
        echo "with '$level', the walk is left out, since there is no gdb"
        continue
    fi
    gdb -nx -batch -iex 'set debuginfod enabled off' -ex run -ex backtrace app > stack 2>&1 < /dev/null
    holds walks_through app::third app::second app::first app::main _start
    fails walks_through app::third app::second app::main _start
    fails walks_through app::third

    # Without the section, the walk gets lost.
    objcopy --remove-section .debug_frame app app.stripped
    gdb -nx -batch -iex 'set debuginfod enabled off' -ex run -ex backtrace app.stripped > stack 2>&1 < /dev/null
    fails walks_through app::third app::second app::first app::main _start
done
