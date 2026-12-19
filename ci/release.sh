#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Packs the toolchain's binaries with their checksums.
#
#   ci/release.sh [OUT]     OUT defaults to dist/
#
# It packs rattle/build/rattle (from ci/bootstrap.sh), and builds antt and antt-core with Cargo's
# release profile and the locked dependencies. The result is one archive, a MANIFEST that says what
# it was built from, and SHA256SUMS over both. Unpack the archive at the repository's root to get
# rattle/build/rattle and antt/target/release/{antt,antt-core}, where the build files expect them.
#
# A release is refused from a tree with uncommitted changes, unless ALLOW_DIRTY=1.
# With RECHECK=1 the proofs of the compiler `verified` are first rechecked with AnTT alone and both
# kernels (ci/recheck.sh), and the archive also has rattle/build/verified, the compiler that the
# recheck built from the MIR that was proved. That step needs about 41 GB of memory and hours.
source "$(dirname "$0")/common.sh"
need cargo cc git sha256sum tar gzip
require_gnu

out=$(realpath -m "${1:-dist}")
compiler=rattle/build/rattle
[ -x "$compiler" ] || { echo "error: $compiler is missing; run ci/bootstrap.sh first" >&2; exit 2; }
if [ -n "$(git status --porcelain)" ] && [ "${ALLOW_DIRTY:-}" != 1 ]; then
  echo "error: the tree has uncommitted changes; commit them, or set ALLOW_DIRTY=1" >&2
  exit 2
fi

commit=$(git rev-parse HEAD)
name=rattle-$(git rev-parse --short=12 HEAD)-x86_64-linux
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT

if [ "${RECHECK:-}" = 1 ]; then
  KERNEL=both ci/recheck.sh
fi

(cd antt && cargo build --release --locked -p antt -p antt-core)

install -D -m 755 "$compiler" "$stage/rattle/build/rattle"
[ "${RECHECK:-}" != 1 ] || install -D -m 755 rattle/build/verified "$stage/rattle/build/verified"
install -D -m 755 antt/target/release/antt "$stage/antt/target/release/antt"
install -D -m 755 antt/target/release/antt-core "$stage/antt/target/release/antt-core"
install -D -m 644 LICENSE "$stage/LICENSE"
install -D -m 644 NOTICE "$stage/NOTICE"

mkdir -p "$out"
{
  echo "name: $name"
  echo "commit: $commit"
  echo "dirty: $([ -n "$(git status --porcelain)" ] && echo yes || echo no)"
  echo "rechecked: $([ "${RECHECK:-}" = 1 ] && echo "yes: rattle/build/verified, by antt-core with both kernels" || echo no)"
  echo "rustc: $(cd antt && rustc --version)"
  echo "antt: $("$stage/antt/target/release/antt" --version)"
  echo "files:"
  (cd "$stage" && find . -type f -printf '%P\n' | sort | xargs sha256sum | sed 's/^/  /')
} > "$out/$name.MANIFEST"

# A fixed order, owner and time, so that two runs over the same binaries give the same archive.
tar --create --directory "$stage" --sort=name --owner=0 --group=0 --numeric-owner \
  --mtime="@$(git log -1 --format=%ct)" . | gzip --no-name > "$out/$name.tar.gz"

(cd "$out" && sha256sum "$name.tar.gz" "$name.MANIFEST" > "$name.SHA256SUMS" && sha256sum --check --strict --quiet "$name.SHA256SUMS")
echo "wrote $out/$name.tar.gz, .MANIFEST and .SHA256SUMS"
cat "$out/$name.SHA256SUMS"
