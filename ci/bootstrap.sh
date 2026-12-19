#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Bootstraps the Rattle compiler from source and prints the checksum of the result.
# bootstrap.sh itself fails unless stages 4 and 5 are equal, byte for byte.
source "$(dirname "$0")/common.sh"
need cargo rustup cc bazel
require_gnu
(cd antt && rustup target add x86_64-unknown-linux-musl)
cd rattle
./bootstrap.sh "$@"
diff --recursive --brief build/stage4 build/stage5
sha256sum build/rattle
