#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# AnTT's gate for an ordinary change: formatting and lock checked, not rewritten.
# Pass --kernel for a change to a kernel, or no --landing at all for the whole gate:
#   ci/antt-gate.sh              the landing gate
#   ci/antt-gate.sh --kernel     the landing gate and the steps for a kernel
#   ci/antt-gate.sh --whole      everything devloop.sh has
source "$(dirname "$0")/common.sh"
need cargo cc python3
require_gnu
need prlimit
cd antt
# Some tests time a program that dies by a signal. Where the kernel pipes core dumps to a handler
# (apport, systemd-coredump), each death waits for that handler, and a limit of 0 doesn't stop it.
# A limit of exactly one byte is the kernel's own sign for "no dump" there (core(5)).
run=()
if [[ $(cat /proc/sys/kernel/core_pattern 2> /dev/null) == \|* ]]; then run=(prlimit --core=1); fi
case ${1:-} in
  --whole) shift; FMT_CHECK=1 exec "${run[@]}" ./devloop.sh "$@" ;;
  *) FMT_CHECK=1 exec "${run[@]}" ./devloop.sh --landing "$@" ;;
esac
