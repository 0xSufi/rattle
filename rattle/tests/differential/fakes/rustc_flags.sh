# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# The flags that every fake compiler gives rustc, which are the harness's own but for the level.
flags=(--edition 2024 -C overflow-checks=on -C debug-assertions=on -C panic=abort -A warnings)
