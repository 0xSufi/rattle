#!/bin/sh
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# run.sh [selftest]: runs the Lean and the AnTT model on the samples of ./samples.txt and compares
# what they compute. With `selftest` it then checks that the comparison can fail.
# JOBS is the number of AnTT evaluations at a time, and CHUNK the samples in each.
cd "$(dirname "$0")" || exit
set -eu
cd -P .
here=$PWD top=$(cd ../.. && pwd)
work=$here/work
jobs=${JOBS:-$(nproc)} chunk=${CHUNK:-40}

missing=
for tool in lake python3 xargs; do command -v "$tool" > /dev/null || missing="$missing $tool"; done
[ -z "$missing" ] || { echo "Install these first:$missing"; exit 1; }
"$top/env.sh" antt --version > /dev/null || exit

python3 gen.py 2> /dev/null | cmp -s - samples.txt ||
  { echo "samples.txt is not what gen.py writes. Run ./gen.py > samples.txt."; exit 1; }

rm -rf "$work"
mkdir -p "$work/cache" "$work/nf"

echo "Lean: building the model and running the samples."
(cd "$top/x86/lean" && lake -q build X86 &&
  lake env lean --run "$here/Driver.lean" "$here/samples.txt") > "$work/lean.out"

# No answer of antt below comes from a cache: each call checks the model again.
export ANTT_CACHE_DIR="$work/cache"
python3 mkantt.py samples.txt antt "$work/antt" "$chunk" > "$work/plan"
echo "AnTT: checking the model, the harness and $(wc -l < "$work/plan") modules of samples."
"$top/env.sh" antt check --no-cache "$work/antt/ModelsAgree" > "$work/check.out" 2>&1 ||
  { cat "$work/check.out"; echo "antt check failed."; exit 1; }
tail -n 1 "$work/check.out"

echo "AnTT: normal forms, $jobs at a time."
# One module and one list at a time. Exit status 255 stops xargs at the first failure.
cut -d ' ' -f 1 "$work/plan" | sed 's/$/ decodings/; p; s/decodings$/runnings/' |
  xargs -P "$jobs" -L 1 sh -c '
    "$0/env.sh" antt nf --no-cache --whole "$1/antt/ModelsAgree/$2.antt" "$3" > "$1/nf/$2.$3" 2> "$1/nf/$2.$3.err" ||
      { echo "antt nf $2 $3 failed:"; cat "$1/nf/$2.$3.err"; exit 255; }' "$top" "$work"
python3 lines.py "$work/plan" "$work/nf" > "$work/antt.out"

python3 compare.py samples.txt "$work/lean.out" "$work/antt.out" known-differences.txt

[ "${1:-}" = selftest ] || exit 0
# The same comparison must fail, and name the sample, when one side's result is changed.
echo "Self-test: each changed result must be found."
fails() {
  if python3 compare.py samples.txt "$2" "$3" known-differences.txt > "$work/selftest.out" 2>&1; then
    echo "SELF-TEST FAILED: the comparison passed with $1."; exit 1
  fi
  grep -q "^MODELS DIFFER: sample $4[, ]" "$work/selftest.out" ||
    { cat "$work/selftest.out"; echo "SELF-TEST FAILED: $1 was not reported for sample $4."; exit 1; }
  echo "  found: $(head -n 1 "$work/selftest.out")"
}
python3 perturb.py "$work/lean.out" E alu-001 rflags > "$work/lean.changed"
fails "other flags in Lean's output" "$work/lean.changed" "$work/antt.out" alu-001
python3 perturb.py "$work/antt.out" E mov-003 rip > "$work/antt.changed"
fails "another RIP in AnTT's output" "$work/lean.out" "$work/antt.changed" mov-003
sed '/^D mov-001 /s/Size\.b8/Size.b16/' "$work/antt.out" > "$work/antt.changed"
fails "another instruction in AnTT's output" "$work/lean.out" "$work/antt.changed" mov-001
sed '/^E div-003 /s/divideError/invalidOpcode/' "$work/lean.out" > "$work/lean.changed"
fails "another exception in Lean's output" "$work/lean.changed" "$work/antt.out" div-003
grep -v '^E jcc-001 ' "$work/antt.out" > "$work/antt.changed"
fails "a missing result" "$work/lean.out" "$work/antt.changed" jcc-001
printf 'alu-002 E .regs.rflags\nLean 1\nAnTT 2\n' > "$work/known.changed"
if python3 compare.py samples.txt "$work/lean.out" "$work/antt.out" "$work/known.changed" \
    > "$work/selftest.out" 2>&1 ||
  ! grep -q '^MODELS DIFFER: sample alu-002 is listed as a known difference' "$work/selftest.out"
then
  cat "$work/selftest.out"
  echo "SELF-TEST FAILED: a known difference that is not seen must fail."; exit 1
fi
echo "  found: $(head -n 1 "$work/selftest.out")"
echo "SELF-TEST PASSED: 6 wrong comparisons were refused."
