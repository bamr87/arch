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
printf '# Shop\n\nSells things. Run it with `docker compose up`.\n' >"$work/code/shop/README.md"
# A landscape of two systems: `till` has a design that is out of date, `stock` has none.
mkdir -p "$work/code/estate/_data" "$work/code/estate/projects/till" "$work/code/estate/projects/stock/docs/adr"
cat >"$work/code/estate/_data/projects.yml" <<'YAML'
- {name: till, slug: till, submodule_path: projects/till, repo_url: "https://github.com/acme/till"}
- {name: stock, slug: stock, submodule_path: projects/stock, repo_url: "https://github.com/acme/stock"}
YAML
cat >"$work/models/estate.arch.yml" <<'YAML'
schema: arch-model/v1
name: Estate
elements:
  - {id: till, kind: system, type: system, name: till, design: till}
  - {id: stock, kind: system, type: system, name: stock}
YAML
cat >"$work/models/till.arch.yml" <<'YAML'
schema: arch-model/v1
name: till
elements:
  - {id: till, kind: system, type: system, name: till}
  - {id: web, kind: container, type: webapp, name: web, parent: till, source: compose.yml}
YAML
printf 'services:\n  web: {image: acme/till, depends_on: [db]}\n  db: {image: "postgres:18"}\n' >"$work/code/estate/projects/till/compose.yml"
printf 'services:\n  api: {image: acme/stock}\n' >"$work/code/estate/projects/stock/compose.yml"
printf '# ADR 0001 — Count every night\n\n- **Status**: accepted\n' >"$work/code/estate/projects/stock/docs/adr/0001-count-every-night.md"

export ARCH_MODELS_DIR="$work/models" ARCH_SOURCE_ROOTS="$work/code"
"${PYTHON:-$root/backend/.venv/bin/python}" -m archstudio serve &
server=$!
wait "$server"
