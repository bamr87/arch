#!/usr/bin/env bash
# File: tools/site.sh
# Description: Write the public site of the repository in this folder, as action.yml does: with what changed
#   since the version that is published now, and with Mermaid when a document has a diagram.
# Usage: URL=https://owner.github.io/name/ OUTPUT=_site tools/site.sh
#   Settings are the inputs of action.yml: OUTPUT, URL, HOME_URL, DESIGN, LANDSCAPE, DOCUMENTS, DIAGRAMS.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

arguments=(. --output "${OUTPUT:-_site}" --landscape "${LANDSCAPE:-$root/models/fleet.arch.yml}"
  --documents "${DOCUMENTS:-pages}" --date "$(date -u +%F)")
[[ -z "${DESIGN:-}" ]] || arguments+=(--design "$DESIGN")
[[ -z "${HOME_URL:-}" ]] || arguments+=(--home "$HOME_URL")

if [[ -n "${URL:-}" ]]; then
  arguments+=(--url "$URL")
  mkdir -p "$work/before/api/v1"
  for file in model.json changes.json; do
    # There is nothing to read the first time. Anything else that goes wrong would lose the list of changes.
    status="$(curl --silent --show-error --location --retry 3 --max-time 60 \
      --output "$work/$file" --write-out '%{http_code}' "${URL%/}/api/v1/$file")"
    case "$status" in
      200) mv "$work/$file" "$work/before/api/v1/$file" ;;
      404) ;;
      *) echo "${URL%/}/api/v1/$file answered $status, and the list of changes is in there" >&2; exit 1 ;;
    esac
  done
  arguments+=(--before "$work/before")
fi

if [[ "${DIAGRAMS:-true}" == true ]] && git grep --quiet --untracked '^[[:space:]]*```mermaid' -- '*.md'; then
  (cd "$work" && npm pack --silent mermaid >/dev/null && tar xzf mermaid-*.tgz package/dist/mermaid.min.js)
  arguments+=(--mermaid "$work/package/dist/mermaid.min.js")
fi

archstudio site "${arguments[@]}"
