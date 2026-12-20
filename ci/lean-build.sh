#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Builds the Lean side of the x86 model: the machine, processes under Linux, the runner and the
# demo compiler. With ANTT_HOME set to a built AnTT, also checks the AnTT copies of the model.
source "$(dirname "$0")/common.sh"
need lake cc
cd x86-model
lake build
if [ -n "${ANTT_HOME:-}" ]; then
  export ANTT_CACHE_DIR=${ANTT_CACHE_DIR:-$(mktemp -d)}
  ./env.sh antt check x86/antt/X86
  ./env.sh antt check x86-user/antt/X86User
fi
