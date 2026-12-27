#!/usr/bin/env bash
# File: tools/generated.sh
# Description: Regenerate every committed file that is made from code or from the studio's own model.
# Usage: tools/generated.sh
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="${PYTHON:-$root/backend/.venv/bin/python}"
cd "$root"

mkdir -p schema docs
"$python" -m archstudio schema >schema/arch-model.schema.json
"$python" -m archstudio openapi >backend/openapi.json
"$python" -m archstudio reference >docs/reference.md
if [[ -d frontend/node_modules ]]; then
  (cd frontend && npm run --silent types)
  # The public site writes in the studio's font, and brings it along.
  font=frontend/node_modules/@fontsource-variable/ibm-plex-sans
  cp "$font/files/ibm-plex-sans-latin-wght-normal.woff2" backend/src/archstudio/generate/web/plex-sans.woff2
  cp "$font/LICENSE" backend/src/archstudio/generate/web/plex-sans.LICENSE.txt
fi
"$python" -m archstudio generate models/arch.arch.yml arc42 -o docs
"$python" -m archstudio generate models/arch.arch.yml svg -o docs/diagrams
"$python" -m archstudio generate models/arch.arch.yml adr -o docs
