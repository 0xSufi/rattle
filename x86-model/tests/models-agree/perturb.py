#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""For the self-test: prints an output with one result changed.

    ./perturb.py OUTPUT KIND NAME FIELD

In the line `KIND NAME …` of OUTPUT, a file of the Lean driver or of lines.py, adds one to the
number that FIELD holds: `FIELD := 12` there and `FIELD = 12` here.
"""
import re
import sys

path, kind, name, field = sys.argv[1:5]
changed = 0
for line in open(path, encoding="utf-8"):
    if line.startswith("%s %s " % (kind, name)):
        line, n = re.subn(r"\b(%s :?= )(\d+)" % re.escape(field),
                          lambda m: m.group(1) + str(int(m.group(2)) + 1), line, count=1)
        changed += n
    sys.stdout.write(line)
if changed != 1:
    sys.exit("perturb.py: %d places are the %s of %s %s." % (changed, field, kind, name))
