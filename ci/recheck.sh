#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rechecks the proofs of the compiler `verified` with AnTT alone and both kernels, and has the
# small backend build it from the MIR that was proved.
#
#   ci/recheck.sh
#
# These are the commands of rattle/bootstrap/recheck/README.md, "From source to a proved compiler",
# after ci/bootstrap.sh. The result is rattle/build/verified, whose checksum is printed.
#
#   KERNEL      both (the default here), new or proved: which kernels antt-core asks
#   JOBS        how many checks run at once; each of the last step's takes several GiB
#   RUN_UNDER   a sandbox for the steps that run what an earlier stage built; empty runs them bare,
#               which is right only if no stage could have changed this tree or AnTT
#
# With both kernels the last step needs about 41 GB of memory. The step that builds `listing`
# takes as long as the bootstrap's stage 1.
source "$(dirname "$0")/common.sh"
need bazel cargo cc sha256sum
require_gnu

cd rattle
[ -x build/rattle ] || { echo "error: rattle/build/rattle is missing; run ci/bootstrap.sh first" >&2; exit 2; }
export KERNEL=${KERNEL:-both}
case "$KERNEL" in both|new|proved) ;; *) echo "error: KERNEL is $KERNEL; it is both, new or proved" >&2; exit 2;; esac

echo "== the proofs of verified, by the compiler (bazel build //compiler/cli/verified)"
bazel build --define checked=off //compiler/cli/verified

echo "== listing, built as stage 1 is, with only AnTT (bootstrap/recheck/listing.sh)"
bootstrap/recheck/listing.sh build/listing

echo "== the MIR of verified, by listing (bootstrap/recheck/mir.sh)"
bootstrap/recheck/mir.sh build/listing compiler/cli/verified > build/verified.mir

echo "== the recheck, with KERNEL=$KERNEL (bootstrap/recheck/recheck.sh)"
caches=$(bootstrap/recheck/caches.sh compiler/cli/verified)
[ -n "$caches" ] || { echo "error: the build of verified left no cache of proofs" >&2; exit 1; }
# (the caches' paths have no spaces: Bazel's output folders)
# shellcheck disable=SC2086
MIR=$PWD/build/verified.mir LISTING=$PWD/build/listing RUN_UNDER=${RUN_UNDER-} \
  bootstrap/recheck/recheck.sh verified build/verified $caches

[ -x build/verified ] || { echo "error: the recheck left no rattle/build/verified" >&2; exit 1; }
echo "== rechecked with KERNEL=$KERNEL"
sha256sum build/verified
