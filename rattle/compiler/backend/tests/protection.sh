#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Checks what Linux protects in an executable's memory, by its headers and by writing there. It needs `readelf`.
#
# The file is a static, position-independent executable. Its stack and its data can't be run, and its code
# and its constants can't be written. A constant that holds a pointer is the exception: the runtime fills
# that in before `main`, so the linker puts the constant in `.data`, which stays writable. There is no
# RELRO, as docs/THREAT_MODEL_DETAILS.md says. Once the runtime protects those constants, the last write
# below has to fault as the write to `.rodata` does, and the file has to say so with a `GNU_RELRO` header.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
mkdir -p "$1"
cd "$1"

segv=139

# build PLACE LEVEL...: makes `app`, which writes to the static of that number.
build() {
    sed "s/^const PLACE: u8 = 0;/const PLACE: u8 = $1;/" "$here/protection.rt" > app.rt
    grep -qFx "const PLACE: u8 = $1;" app.rt
    "$rattle" build --unproved "${@:2}" --crate-name app --library-crates core --output app \
        "core=$here/../../../library/core/src/lib.rt" app=app.rt,core 2> notes
}

# rights_of KIND: the rights of each program header of that kind, in the file's order. `RE` is read and execute.
rights_of() {
    readelf --program-headers --wide app |
        awk -v kind="$1" '$1 == kind { rights = ""; for (i = 7; i < NF; i++) rights = rights $i; print rights }'
}

# has_headers KIND RIGHTS...: whether the file has exactly these headers of that kind.
has_headers() {
    [[ $(rights_of "$1" | xargs) == "${*:2}" ]]
}

# is_in NAME SECTION: whether that section holds the static.
is_in() {
    local number
    number=$(readelf --symbols --wide app | awk -v name="app::$1" '$8 == name { print $7 }')
    [[ $(readelf --sections --wide app | tr -d '[]' | awk -v number="$number" '$1 == number { print $2 }') == "$2" ]]
}

# ends_with STATUS: whether the program ends so.
ends_with() {
    local status=0
    ./app 2> /dev/null || status=$?
    [[ $status == "$1" ]]
}

# stop MESSAGE: shows the file's headers too.
stop() {
    echo "with '$level', $1"
    readelf --program-headers --sections --wide app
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
    build 0 $level
    holds is_in COUNTER .data
    holds ends_with 0

    # No segment can be both written and run, and the stack can't be run. Linux loads the file by itself, at
    # any address. Nothing asks for part of the data to become read-only.
    holds has_headers LOAD R RE RW
    holds has_headers GNU_STACK RW
    holds has_headers INTERP
    holds has_headers GNU_RELRO
    holds grep -q 'Type: *DYN' <(readelf --file-header app)

    # Each of these checks refuses a wrong answer.
    fails has_headers LOAD R RE
    fails has_headers LOAD R RWE RW
    fails has_headers GNU_STACK RWE
    fails has_headers GNU_STACK
    fails has_headers GNU_RELRO R
    fails is_in COUNTER .rodata
    fails ends_with $segv

    build 1 $level
    holds is_in PLAIN .rodata
    holds ends_with $segv
    fails ends_with 0

    build 2 $level
    holds is_in HOLDER .data
    holds ends_with 0
done
