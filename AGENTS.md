<!-- kit: sdlc v0.2.1 · AGENTS.md is the CANONICAL agent instructions file (UPS-AGENT-07); CLAUDE.md only imports it. -->
# arch

> The fleet's architecture studio: one typed model of a system, read out of code, drawn, checked, and written back out as code, infrastructure and documents.

## What this repo is

One application with three doors onto one core. The core is the Python package `archstudio`: the model (`arch-model/v1`), extractors that write it from code, rules that judge it, and generators that turn it into files. The doors are an HTTP API with a React studio on top, a command line, and an MCP server for agents. Beside it are the library (frameworks, patterns, templates, reference designs) and the models of this repository and of the fleet.

A change is done when `tools/check.sh` passes, `npm run e2e` in `frontend/` passes for a change to the studio, and `README.md` or [docs/guide.md](docs/guide.md) says what changed for the person using it.

## Stack & commands

Python 3.12 or later: FastAPI, pydantic 2, ruamel.yaml, python-hcl2, sqlglot, typer, the MCP SDK. Node 24: React 19, Vite, TypeScript, Tailwind 4, React Flow, CodeMirror. No database.

```bash
tools/check.sh setup                       # once: backend/.venv and frontend/node_modules
tools/check.sh                             # everything CI checks except the browser tests and the image
tools/check.sh backend                     # one part: backend, frontend or models
tools/generated.sh                         # rebuild every committed file that is generated
(cd backend && .venv/bin/python -m pytest tests/test_views.py -q)   # one file
(cd frontend && npx vitest run src/lib/geometry.test.ts)            # one file
(cd frontend && npm run build && npm run e2e)                       # the studio in a real browser
backend/.venv/bin/archstudio serve --reload                         # API on 127.0.0.1:8121
(cd frontend && npm run dev)                                        # web with hot reload on 127.0.0.1:5116
docker compose up -d --build --wait && python3 tools/smoke.py       # the image, checked from outside
```

## Layout

- `backend/src/archstudio/model.py`: the model. Everything else depends on it and it depends on nothing.
- `backend/src/archstudio/extract/`: code to model, one function per kind of source. `extract/django.py` follows Django's URL files and `extract/records.py` reads decision records. `views.py`: what a view shows and where it goes. `checks.py`: rules and threats. `edit.py`: changes to a model, as data. `landscape.py`: the designs inside a landscape. `drift.py`: design against code, and taking the code's side. `generate/`: model to files.
- `backend/src/archstudio/repository.py`: what a repository says about itself: documents, features, owners. `graph.py`: those and the design as one graph. `changes.py`: change control, a design against its earlier version. `brief.py`: what to know before working on a repository. `publish.py`: brings them together for a site and for an agent. `generate/site.py`: the public site, with `generate/web/` for its style and scripts.
- `backend/src/archstudio/store.py`: model files, with comments kept and conflicts refused. `library.py`: library pages. `config.py`: `ARCH_*` settings.
- `backend/src/archstudio/{app,cli,mcp_server}.py`: the three doors.
- `frontend/src/lib/`: the model in the browser, without components. `studio/`: the editor. `pages/`: model list and library. `ui/`: shared parts. `theme.css`: the colours. `e2e/`: browser tests.
- `library/`: Markdown pages and reference models ([`library/README.md`](library/README.md)).
- `models/`: `arch.arch.yml` (this repository), `fleet.arch.yml` (the fleet), and a design of each repository of the fleet, linked from there.
- `schema/`, `backend/openapi.json`, `frontend/src/lib/api.gen.ts`, `docs/reference.md`, `docs/ARCHITECTURE.md`, `docs/adr/`, `docs/diagrams/`: generated.
- `instance/`: only in a fork for another owner, with their landscape, designs and documents. `tools/instance.sh` writes it, and the studio opens it instead of `models/`. Nothing else in such a fork differs from here.
- `tools/`: `check.sh`, `generated.sh`, `smoke.py`, `instance.sh`, and `site.sh`, which `action.yml` runs. `.github/workflows/architecture.yml` publishes the site here and is called by other repositories.

## Conventions

- **The model is the only contract.** A new idea goes into `model.py` first, with a description. Then run `tools/generated.sh`. An extractor or a generator never talks to another one.
- **Behaviour lives in the core, never in a door.** What the studio can do, the command line and MCP can do too. The constraint `doors-on-top` in the model holds this.
- **Code that is read is never run.** Extractors parse. No import, no build, no subprocess, and nothing outside the named folder.
- **Agents can do what people can.** Every route of the API has an MCP tool, and `test_mcp.py` fails until a new one does. A tool that saves goes through `Workspace` with the revision the agent read, and is refused when the studio is read-only.
- **Edits are alike everywhere.** `edit.py` and `frontend/src/lib/model.ts` change a model in the same way, held together by `backend/tests/edit_cases.json`: change both.
- **Generators are pure and stable:** the same model gives the same bytes. No clock, no random value, no network. A secret is written as a `${NAME}` reference, never as a value.
- **A rule fires only on what the model states**, names the elements and says how to fix it. When a fact is missing it stays quiet or asks for the fact.
- **The public site is for everybody.** It is built from `public(model)` and `read_repository`, never from a model directly, and what is left out is tested in `test_site.py`. Every page works without JavaScript, from disk and in a folder of another site, so links are relative. Nothing comes from another host, except a picture that a document links to.
- **There is one layout engine**, `views.py`. `ends()` in `geometry.ts` and `_curve()` in `diagrams.py` draw lines by the same rule, and the SVG palette equals `theme.css`, as does the one in `generate/web/site.css`: change all.
- **Change the design with the code.** A new module, service or dependency fails `tools/check.sh models` until `models/arch.arch.yml` describes it. A decision that is hard to undo goes into its `decisions`, which become `docs/adr/`. `archstudio changes` says which change needs one, and a pull request fails without it.
- **Generated files are never edited by hand.** Change the source and run `tools/generated.sh`.
- **No sign-in means loopback only.** Never publish the port on another interface ([SECURITY.md](SECURITY.md)).
- **Dependencies are always latest:** no pins, no ceilings, no committed lockfile.
- **Commits:** Conventional Commits. **Branches:** `feature/`, `fix/`, `docs/`, `refactor/`, `test/` or `chore/` off `main`; open a pull request, never push to `main`.
- **Markdown** is one paragraph per line.
- **Never:** commit secrets or lockfiles, suppress type errors, or leave empty exception handlers.

## Fleet context

A member of the bamr87 fleet, mounted in the hub as the submodule `projects/arch` (registry: `_data/projects.yml` in <https://github.com/bamr87/bamr87>). Commit and push here first; the hub bumps its pointer afterwards. CI calls the hub's shared gate (`standard-ci.yml@v2`) and adds two jobs: the browser tests, and the image with the smoke script. Image versions in the `Dockerfile` follow the hub's `_data/fleet.yml`. Port 8121 of the API is registered in the hub's `_data/ports.yml`; 5116, the web in development, is not yet.

It starts at the hub's `experiment` tier, so only the lite kit is here. The hub's fleet graph stays the source for workflows, agents and spend; this repository models what repositories are and take from each other. Refresh that model from a hub checkout with its submodules: `archstudio drift models/fleet.arch.yml ~/bamr87` says what is out of date, and `archstudio populate models/fleet.arch.yml ~/bamr87` does the same for the design of each repository. This repository is public, so a private repository never gets a design here.

## Standard deviations

None.
