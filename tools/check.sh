#!/usr/bin/env bash
# File: tools/check.sh
# Description: Everything CI checks except the browser tests and the image, the same way on a laptop and in CI.
# Usage: tools/check.sh [setup|backend|frontend|models]   (no argument: all of them)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="${PYTHON:-$root/backend/.venv/bin/python}"

setup() {
  if [[ ! -x "$python" ]]; then
    env -u PYTHONPATH python3 -m venv "$root/backend/.venv"
    env -u PYTHONPATH "$python" -m pip install --quiet -e "$root/backend[dev]"
  fi
  [[ -d "$root/frontend/node_modules" ]] || (cd "$root/frontend" && npm install --no-audit --no-fund)
}

backend() {
  cd "$root/backend"
  "$python" -m ruff check .
  "$python" -m ruff format --check .
  "$python" -m pytest -n auto
}

frontend() {
  cd "$root/frontend"
  npm run --silent lint
  npm run --silent format:check
  npm run --silent types:check
  npm test --silent
  npm run --silent build
}

# The studio is described with itself: its model passes its own checks, says
# what the code says, and the committed documents are what it generates.
models() {
  cd "$root"
  # The two that describe the whole have to be clean. The design of another repository shows what is
  # wrong with it, so there only a file that cannot be read, or is not tidy, is a failure here.
  "$python" -m archstudio check models/arch.arch.yml models/fleet.arch.yml --strict
  "$python" -m archstudio format models/*.arch.yml --check
  "$python" -m archstudio drift models/arch.arch.yml .
  "$python" -m archstudio generate models/arch.arch.yml arc42 -o docs --check
  "$python" -m archstudio generate models/arch.arch.yml svg -o docs/diagrams --check
  "$python" -m archstudio generate models/arch.arch.yml adr -o docs --check
  # A fork for another owner has their designs too.
  [[ ! -d instance ]] || tools/instance.sh check
}

case "${1:-all}" in
  setup | backend | frontend | models) "$1" ;;
  all)
    setup
    failed=0
    for part in backend frontend models; do
      echo "== $part"
      "$0" "$part" || failed=1
    done
    exit "$failed"
    ;;
  *)
    sed -n '2,4s/^# //p' "$0"
    exit 2
    ;;
esac
