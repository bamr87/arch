#!/usr/bin/env bash
# File: tools/site.sh
# Description: Write the public site of the repository in this folder, as action.yml does: with what changed
#   since the version that is published now, and with Mermaid when a document has a diagram.
#   In a fork that is set up for another owner (tools/instance.sh), the site is about all their repositories.
# Usage: URL=https://owner.github.io/name/ OUTPUT=_site tools/site.sh
#   Settings are the inputs of action.yml: OUTPUT, URL, HOME_URL, DESIGN, LANDSCAPE, DOCUMENTS, DIAGRAMS.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

own=instance/models/fleet.arch.yml
if [[ -f "$own" ]]; then
  # arch as somebody has set it up for their repositories: their landscape, with the site of each of them.
  tools/instance.sh fetch
  code="${ARCH_CODE_DIR:-instance/code}"
  folders=("$code"/*/ "$code"/.github/)
  arguments=(portfolio "$own" "$code")
else
  folders=(.)
  [[ -f "$root/$own" ]] || own=models/fleet.arch.yml
  arguments=(site . --landscape "${LANDSCAPE:-$root/$own}")
  [[ -z "${DESIGN:-}" ]] || arguments+=(--design "$DESIGN")
  [[ -z "${HOME_URL:-}" ]] || arguments+=(--home "$HOME_URL")
fi
arguments+=(--output "${OUTPUT:-_site}" --documents "${DOCUMENTS:-pages}" --date "$(date -u +%F)")

# Get a file as it is published now. There is nothing the first time. Anything else that goes wrong would
# lose the list of changes.
published() {
  local status to="$work/before/$1"
  mkdir -p "$(dirname "$to")"
  status="$(curl --silent --show-error --location --retry 3 --max-time 60 \
    --output "$to" --write-out '%{http_code}' "${URL%/}/$1")"
  case "$status" in
    200) ;;
    404) rm -f "$to" ;;
    *) echo "${URL%/}/$1 answered $status, and the list of changes needs it" >&2; exit 1 ;;
  esac
}

if [[ -n "${URL:-}" ]]; then
  arguments+=(--url "$URL")
  inside=("")
  if [[ "${arguments[0]}" == portfolio ]]; then
    # The sites inside it that are published now.
    published sitemap-all.xml
    while read -r id; do inside+=("$id/"); done < <(
      sed -n 's|.*/\([^/<]*\)/sitemap\.xml</loc>.*|\1|p' "$work/before/sitemap-all.xml" 2>/dev/null
    )
  fi
  for place in "${inside[@]}"; do
    published "${place}api/v1/model.json"
    published "${place}api/v1/changes.json"
  done
  arguments+=(--before "$work/before")
fi

diagrams() {
  local folder
  for folder in "${folders[@]}"; do
    git -C "$folder" grep --quiet --untracked '^[[:space:]]*```mermaid' -- '*.md' && return
  done
  return 1
}

if [[ "${DIAGRAMS:-true}" == true ]] && diagrams; then
  (cd "$work" && npm pack --silent mermaid >/dev/null && tar xzf mermaid-*.tgz package/dist/mermaid.min.js)
  arguments+=(--mermaid "$work/package/dist/mermaid.min.js")
fi

archstudio "${arguments[@]}"
