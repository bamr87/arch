#!/usr/bin/env bash
# File: tools/instance.sh
# Description: Run arch for another owner: their landscape, designs and documents, in the folder instance/ of a fork.
# Usage: tools/instance.sh new OWNER   write instance/ from the registry in OWNER/.github
#        tools/instance.sh refresh     read the code again: say what differs, add the designs that are missing
#        tools/instance.sh docs        write instance/docs again, after a change to a design
#        tools/instance.sh check       what CI checks: the designs are tidy, and the documents are theirs
#        tools/instance.sh fetch       only bring the code up to date
#   ARCH_CODE_DIR is a folder of clones to read instead. Nothing in it is changed, so nothing is fetched then.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ ! -d "$root/backend/.venv" ]] || PATH="$root/backend/.venv/bin:$PATH"
models="$root/instance/models" docs="$root/instance/docs"
landscape="$models/fleet.arch.yml"
code="${ARCH_CODE_DIR:-$root/instance/code}"

# Without anybody's credentials, so a private repository is never read, on a laptop either.
clone() {
  local repo="$1" to="$code/${1##*/}"
  export GIT_TERMINAL_PROMPT=0 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ && "${repo##*/}" != . && "${repo##*/}" != .. ]] ||
    { echo "$repo is not the address of a repository" >&2; return 1; }
  if [[ -d "$to/.git" ]]; then
    git -C "$to" fetch --quiet --depth 1 origin HEAD && git -C "$to" checkout --quiet --detach FETCH_HEAD
  else
    git clone --quiet --depth 1 "https://github.com/$repo.git" "$to"
  fi || { echo "$repo: not public, or not there" >&2; return 1; }
}

# The repositories of the systems that are the owner's own, as OWNER/NAME.
repositories() {
  python -c '
import sys
from pathlib import Path
from archstudio.store import loads

for e in loads(Path(sys.argv[1]).read_text(encoding="utf-8")).elements:
    if e.kind == "system" and not e.external and e.properties.get("repo"):
        print(e.properties["repo"])
' "$landscape"
}

fetch() {
  if [[ -n "${ARCH_CODE_DIR:-}" ]]; then
    echo "The code is read as it is in $code"
    return
  fi
  mkdir -p "$code"
  repositories | xargs -r -P 4 -n 1 bash -c 'clone "$1"' _
}

# `archstudio` answers 1 when a design differs from the code. That is news here, not a failure.
told() { "$@" || [[ $? == 1 ]]; }

# The landscape is described in instance/docs, and each system in a folder of its own there.
describe() {
  local model="$1" id to="$docs"
  id="$(basename "$model" .arch.yml)"
  shift
  [[ "$id" == fleet ]] || to="$docs/$id"
  archstudio generate "$model" arc42 -o "$to" "$@" && archstudio generate "$model" svg -o "$to/diagrams" "$@"
}

documents() {
  printf '%s\0' "$models"/*.arch.yml | xargs -0 -P 4 -I{} bash -c 'describe "$@"' _ {} "$@"
}

export docs code
export -f clone describe

need() { [[ -f "$landscape" ]] || { echo "There is no instance here yet: tools/instance.sh new OWNER" >&2; exit 1; }; }

case "${1:-}" in
  new)
    owner="${2:?whose repositories? tools/instance.sh new OWNER}"
    [[ ! -e "$landscape" ]] || { echo "$landscape is there already: tools/instance.sh refresh" >&2; exit 1; }
    mkdir -p "$models"
    [[ -n "${ARCH_CODE_DIR:-}" ]] || clone "$owner/.github"
    archstudio extract "$code" --only fleet -o "$landscape"
    fetch
    # Now that the code is here, what the repositories take from each other can be read too.
    archstudio extract "$code" --only fleet -o "$landscape" --force
    told archstudio populate "$landscape" "$code"
    documents
    ;;
  refresh)
    need
    fetch
    told archstudio drift "$landscape" "$code"
    told archstudio populate "$landscape" "$code"
    documents
    ;;
  fetch) need && fetch ;;
  docs) need && documents ;;
  check)
    need
    archstudio check "$landscape" --strict
    archstudio format "$models"/*.arch.yml --check
    documents --check
    ;;
  *)
    sed -n '3,9s/^# //p' "$0"
    exit 2
    ;;
esac
