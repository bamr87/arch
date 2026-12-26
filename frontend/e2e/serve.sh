#!/usr/bin/env bash
# File: frontend/e2e/serve.sh
# Description: Serve the built studio over a temporary copy of the models, for the browser tests.
# Usage: started by playwright.config.ts
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
server=""
trap '[[ -z "$server" ]] || kill "$server" 2>/dev/null || true; rm -rf "$work"' EXIT
trap 'exit 0' INT TERM
mkdir -p "$work/models" "$work/code/shop"
cp "$root"/library/reference/web-app.arch.yml "$work/models/shop.arch.yml"
cat >"$work/code/shop/docker-compose.yml" <<'YAML'
services:
  web: {build: ./web, depends_on: [api]}
  api: {build: ./api, depends_on: [db], ports: ["127.0.0.1:8000:8000"]}
  db: {image: "postgres:18"}
  mailer: {image: "axllent/mailpit", depends_on: [db]}
YAML

export ARCH_MODELS_DIR="$work/models" ARCH_SOURCE_ROOTS="$work/code"
"${PYTHON:-$root/backend/.venv/bin/python}" -m archstudio serve &
server=$!
wait "$server"
