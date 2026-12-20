# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""A seeded generator of small Rust programs that both rustc and Rattle's Rust dialect should accept."""

from .features import FEATURES, parse_features
from .program import THEMES, default_size, generate

__all__ = ["FEATURES", "THEMES", "default_size", "generate", "parse_features"]
