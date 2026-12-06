#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Build the public greybeard-ale repo (issue #150): a fresh git repo with ONE commit holding the
# tracked tree at REF, minus the paths in tools/public_export.exclude.
#
#   tools/public_export.sh [--ref REF] [--repo DIR] [--exclude FILE] OUTDIR
#
#   --ref REF       the commit to export (default HEAD)
#   --repo DIR      the repo to export from (default: the checkout holding this script)
#   --exclude FILE  the exclude list (default: DIR/tools/public_export.exclude)
#
# What it does:
#   1. Reads the exclude list. Each entry must exist at REF, so a misspelt entry stops the
#      export instead of letting the real path through.
#   2. OUTDIR must be absent, empty, or an earlier export made by this script (which it
#      empties and rebuilds). Anything else is refused.
#   3. Writes the tree at REF, minus the excluded paths, into OUTDIR with git archive.
#   4. Writes each submodule (.ai-rules) as its plain files at the commit REF pins, from the
#      submodule's own git dir (.git/modules/NAME) or its checkout. .gitmodules is left out,
#      so no URL of a private repo goes public. A symlink such as CLAUDE.md -> .ai-rules/CLAUDE.md
#      then resolves to a real file inside the export.
#   5. Refuses, before committing, when an excluded path is on disk in OUTDIR, when a file to be
#      committed lies under an excluded path, when a symlink dangles or points outside the
#      export, or when any .gitmodules or nested .git is left.
#   6. Commits once, as the repo's configured user, dated as REF, with a neutral message. The
#      same REF gives the same export commit.
#   7. Checks the result: the export's index equals REF's tree (minus the excludes, plus the
#      submodule files) blob for blob; nothing untracked on disk; one commit with no parent,
#      one branch, no remote, no unreachable objects.
#
# It never pushes, never touches REF's repo (git archive, ls-tree, cat-file and config reads
# only) and writes nothing outside OUTDIR. Its scratch is OUTDIR/.git/export-scratch.
#
# Exit status: 0 done; 1 refused or a check failed (OUTDIR is then not a finished export);
# 2 usage.
set -euo pipefail
export LC_ALL=C

say() { echo "public_export: $*" >&2; }
die() { echo "public_export: REFUSED: $*" >&2; exit 1; }
usage() { sed -n '4,12p' "$0" >&2; exit 2; }

REF=HEAD REPO= EXCLUDE= OUT=
while [ $# -gt 0 ]; do
  case $1 in
    --ref) [ $# -ge 2 ] || usage; REF=$2; shift 2 ;;
    --repo) [ $# -ge 2 ] || usage; REPO=$2; shift 2 ;;
    --exclude) [ $# -ge 2 ] || usage; EXCLUDE=$2; shift 2 ;;
    -h|--help) usage ;;
    -*) echo "public_export: unknown option $1" >&2; usage ;;
    *) [ -z "$OUT" ] || usage; OUT=$1; shift ;;
  esac
done
[ -n "$OUT" ] || usage

[ -n "$REPO" ] || REPO=$(cd "$(dirname "$0")/.." && pwd)
REPO=$(git -C "$REPO" rev-parse --show-toplevel) || die "$REPO is not a git checkout"
COMMON=$(cd "$REPO" && cd "$(git rev-parse --git-common-dir)" && pwd)
[ -n "$EXCLUDE" ] || EXCLUDE=$REPO/tools/public_export.exclude
[ -f "$EXCLUDE" ] || die "no exclude list at $EXCLUDE"
COMMIT=$(git -C "$REPO" rev-parse --verify --quiet "$REF^{commit}") || die "$REF is not a commit in $REPO"

# ---- 1. the exclude list --------------------------------------------------------------------
EXCL=()
while IFS= read -r line || [ -n "$line" ]; do
  e=$(printf '%s' "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
  case $e in ''|'#'*) continue ;; esac
  e=${e%/}
  case $e in
    /*|*[*?[]*|..|../*|*/../*|*/..|.|./*) die "exclude entry '$e' in $EXCLUDE: give a plain repo-relative path" ;;
  esac
  git -C "$REPO" cat-file -e "$COMMIT:$e" 2>/dev/null \
    || die "exclude entry '$e' is not in $REF: a misspelt entry would let the real path through"
  EXCL+=("$e")
done < "$EXCLUDE"
[ ${#EXCL[@]} -gt 0 ] || die "$EXCLUDE lists no paths"

excluded() {  # excluded PATH: true when PATH is an excluded path or lies under one
  local e
  for e in "${EXCL[@]}"; do
    [[ $1 == "$e" || $1 == "$e"/* ]] && return 0
  done
  return 1
}

# ---- 2. the output directory ----------------------------------------------------------------
if [ -e "$OUT" ] || [ -L "$OUT" ]; then
  [ -d "$OUT" ] && [ ! -L "$OUT" ] || die "$OUT exists and is not a directory"
  if [ -f "$OUT/.git/public-export" ]; then
    say "emptying the earlier export in $OUT"
    find "$OUT" -mindepth 1 -maxdepth 1 -exec /bin/rm -rf -- {} +
  elif [ -n "$(ls -A "$OUT")" ]; then
    die "$OUT is not empty and is not an earlier export: nothing is written over it"
  fi
fi
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
case $REPO/ in "$OUT"/*) die "$OUT holds the repo being exported" ;; esac
[ "$OUT" != "$REPO" ] || die "$OUT is the repo being exported"

git init -q --template= -b main "$OUT"
: > "$OUT/.git/public-export"
G=(git -C "$OUT" --literal-pathspecs -c core.hooksPath=/dev/null -c commit.gpgsign=false -c core.autocrlf=false)
S=$OUT/.git/export-scratch
mkdir "$S"

# ---- 3. the tree at REF, minus the excludes -------------------------------------------------
: > "$S/expect"          # "MODE HASH\tPATH\0" for every file the export commit must hold
SUBS=()                  # "COMMIT PATH" of each kept gitlink
n_excl=0 dropped_gitmodules=0
while IFS= read -r -d '' rec; do
  meta=${rec%%$'\t'*} path=${rec#*$'\t'}
  read -r mode type hash <<<"$meta"
  if excluded "$path"; then n_excl=$((n_excl + 1)); continue; fi
  case $type in
    commit) SUBS+=("$hash $path") ;;
    blob)
      if [ "$path" = .gitmodules ]; then dropped_gitmodules=1; continue; fi
      printf '%s %s\t%s\0' "$mode" "$hash" "$path" >> "$S/expect" ;;
    *) die "unexpected $type at $path" ;;
  esac
done < <(git -C "$REPO" ls-tree -r -z --full-tree "$COMMIT")

specs=(.)
for e in "${EXCL[@]}"; do specs+=(":(exclude)$e"); done
git -C "$REPO" archive --format=tar "$COMMIT" -- "${specs[@]}" | tar -x -C "$OUT"
[ "$dropped_gitmodules" = 0 ] || /bin/rm -f -- "$OUT/.gitmodules"

# ---- 4. submodules as plain files -----------------------------------------------------------
for s in ${SUBS[@]+"${SUBS[@]}"}; do
  sub=${s%% *} path=${s#* }
  name=$(git -C "$REPO" config --blob "$COMMIT:.gitmodules" --get-regexp '^submodule\..*\.path$' 2>/dev/null \
         | awk -v p="$path" '$2 == p { sub(/^submodule\./, "", $1); sub(/\.path$/, "", $1); print $1; exit }') || true
  mod=
  for cand in ${name:+"$COMMON/modules/$name"} "$COMMON/modules/$path" "$REPO/$path"; do
    [ -e "$cand" ] || continue
    [ "$cand" != "$REPO/$path" ] || [ -e "$cand/.git" ] || continue
    if git -C "$cand" cat-file -e "$sub^{commit}" 2>/dev/null; then mod=$cand; break; fi
  done
  [ -n "$mod" ] || die "submodule $path: commit $sub is not in $COMMON/modules/${name:-$path} or a checkout at $REPO/$path"
  nested=$(git -C "$mod" ls-tree -r --full-tree "$sub" | awk '$2 == "commit"' | head -1)
  [ -z "$nested" ] || die "submodule $path holds a submodule of its own; not handled"
  mkdir -p "$OUT/$path"
  git -C "$mod" archive --format=tar "$sub" | tar -x -C "$OUT/$path"
  while IFS= read -r -d '' rec; do
    meta=${rec%%$'\t'*} p=${rec#*$'\t'}
    read -r mode type hash <<<"$meta"
    printf '%s %s\t%s\0' "$mode" "$hash" "$path/$p" >> "$S/expect"
  done < <(git -C "$mod" ls-tree -r -z --full-tree "$sub")
  say "submodule $path written as plain files at ${sub:0:12}"
done

# ---- 5. refuse anything that would leak -----------------------------------------------------
for e in "${EXCL[@]}"; do
  [ ! -e "$OUT/$e" ] && [ ! -L "$OUT/$e" ] || die "excluded path $e is in the export"
done
while IFS= read -r -d '' rec; do
  p=${rec#*$'\t'}
  ! excluded "$p" || die "$p would go into the export under an excluded path"
  [ "${p##*/}" != .gitmodules ] || die "$p would go into the export: no .gitmodules goes public"
done < "$S/expect"
while IFS= read -r -d '' l; do
  t=$(realpath -e -- "$l" 2>/dev/null) || die "symlink ${l#"$OUT"/} dangles in the export"
  case $t in "$OUT"/.git|"$OUT"/.git/*) die "symlink ${l#"$OUT"/} points into .git" ;; "$OUT"/*) ;; *)
    die "symlink ${l#"$OUT"/} points outside the export" ;; esac
  ! excluded "${t#"$OUT"/}" || die "symlink ${l#"$OUT"/} points at an excluded path"
done < <(find "$OUT" -path "$OUT/.git" -prune -o -type l -print0)
left=$(find "$OUT" -path "$OUT/.git" -prune -o \( -name .git -o -name .gitmodules \) -print | head -1)
[ -z "$left" ] || die "${left#"$OUT"/} is in the export"

# ---- 6. the one commit ----------------------------------------------------------------------
: > "$S/paths"
while IFS= read -r -d '' rec; do printf '%s\0' "${rec#*$'\t'}" >> "$S/paths"; done < "$S/expect"
"${G[@]}" add -f --pathspec-from-file="$S/paths" --pathspec-file-nul

NAME=$(git -C "$REPO" config user.name) || die "no user.name in $REPO's git config"
EMAIL=$(git -C "$REPO" config user.email) || die "no user.email in $REPO's git config"
DATE=$(git -C "$REPO" log -1 --format=%cI "$COMMIT")
GIT_AUTHOR_NAME=$NAME GIT_AUTHOR_EMAIL=$EMAIL GIT_AUTHOR_DATE=$DATE \
GIT_COMMITTER_NAME=$NAME GIT_COMMITTER_EMAIL=$EMAIL GIT_COMMITTER_DATE=$DATE \
  "${G[@]}" commit -q --no-verify -m "greybeard-ale" \
    -m "The greybeard-ale source tree, published as a new repository."

# ---- 7. check the result --------------------------------------------------------------------
fail() { echo "public_export: CHECK FAILED: $*" >&2; exit 1; }
"${G[@]}" ls-files -s -z | while IFS= read -r -d '' rec; do
  meta=${rec%%$'\t'*} p=${rec#*$'\t'}
  read -r mode hash _ <<<"$meta"
  printf '%s %s\t%s\0' "$mode" "$hash" "$p"
done | sort -z > "$S/got"
sort -z "$S/expect" > "$S/want"
cmp -s "$S/got" "$S/want" || fail "the export's files differ from $REF's tree minus the excludes"
[ -z "$("${G[@]}" status --porcelain --ignored --untracked-files=all)" ] || fail "files on disk that are not in the commit"
[ "$("${G[@]}" rev-list --all --count)" = 1 ] || fail "more than one commit"
[ "$("${G[@]}" rev-list --parents -n 1 HEAD | wc -w)" = 1 ] || fail "the commit has a parent"
[ "$("${G[@]}" for-each-ref --format='%(refname)')" = refs/heads/main ] || fail "refs other than main"
[ -z "$("${G[@]}" remote)" ] || fail "a remote is configured"
[ -z "$("${G[@]}" fsck --no-progress --unreachable --no-reflogs 2>&1)" ] || fail "objects outside the commit"
/bin/rm -rf -- "$S"

files=$("${G[@]}" ls-files | wc -l)
bytes=$(find "$OUT" -path "$OUT/.git" -prune -o -type f -printf '%s\n' | awk '{s += $1} END {print s + 0}')
say "done: $OUT, commit $("${G[@]}" rev-parse --short=12 HEAD), $files files, $bytes bytes;" \
    "$n_excl excluded at $(git -C "$REPO" rev-parse --short=12 "$COMMIT") (${EXCL[*]})"
