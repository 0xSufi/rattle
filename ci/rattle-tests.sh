#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Runs Rattle's tests with an existing rattle/build/rattle (from ci/bootstrap.sh or a release).
#   ci/rattle-tests.sh tests     the tests, and the proofs of the logic, library and examples
#   ci/rattle-tests.sh proofs    the compiler's own proofs
#   ci/rattle-tests.sh           both
# The tests run unverified programs: use a sandbox or a machine that you can throw away.
source "$(dirname "$0")/common.sh"
need bazel cc
require_gnu
cd rattle
[ -x build/rattle ] || { echo "error: rattle/build/rattle is missing; run ci/bootstrap.sh first" >&2; exit 2; }
status=0
case ${1:-all} in
  tests | all) bazel test --define checked=off //... || status=$? ;;&
  proofs | all) bazel test //compiler:proved //compiler:verdicts || status=$? ;;&
  tests | proofs | all) ;;
  *) echo "usage: ci/rattle-tests.sh [tests|proofs]" >&2; exit 2 ;;
esac
exit $status
