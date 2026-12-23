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
fi
"$python" -m archstudio generate models/arch.arch.yml arc42 -o docs
"$python" -m archstudio generate models/arch.arch.yml svg -o docs/diagrams
"$python" -m archstudio generate models/arch.arch.yml adr -o docs
