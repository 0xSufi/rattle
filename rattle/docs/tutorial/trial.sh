#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# trial.sh SCRIPT EXPECTED: the trial of a crate whose contract is false fails, and prints exactly this.
set -eu
status=0
RATTLE_DEV_STATE=$TEST_TMPDIR/state "./$1" > "$TEST_TMPDIR/output" 2>&1 || status=$?
diff -u "$2" "$TEST_TMPDIR/output"
[ $status = 1 ] || { echo "exited with $status"; exit 1; }
