# arch

> The fleet's architecture studio: read a design out of code, draw it, check it, and write code, infrastructure and documents back out of it.

![The studio with a reference design open](docs/studio.png)

A design here is one text file, `<name>.arch.yml`, that sits in git next to the code it describes. Everything else works on that file:

- **From code to a design.** Import a repository and get its services, modules, databases, tables, endpoints, infrastructure and decision records as a model. It reads Docker Compose, Kubernetes, OpenTofu, Python with FastAPI, Flask and Django, JavaScript and TypeScript, Go, Rust, Kotlin, Godot, firmware, Jekyll and MkDocs sites, SQL, OpenAPI, GitHub Actions and Mermaid.
- **Design.** Draw systems, containers, components and deployments on a canvas. Edit data models, APIs, flows, decisions and quality goals in tables, or type the YAML.
- **Judge.** Rules find cycles, shared databases, exposed stores, secrets and more, each with its fix. A STRIDE pass lists the threats on every trust boundary. You can add rules of your own.
- **From a design to code.** SQL, OpenAPI, a FastAPI service that runs, a TypeScript client, Docker Compose, Kubernetes, and OpenTofu for AWS, Google Cloud and Azure.
- **Documents and diagrams.** SVG, Mermaid, PlantUML C4, Structurizr, D2, an arc42 description and decision records.
- **Stay true.** Drift compares the design with the code and fails a pull request when they disagree.
- **A public site.** Everything about a repository on read-only pages for GitHub Pages: drawings, documents, features, decisions, governance, a knowledge graph and a site map, and the same as data for agents.
- **Change control.** A pull request says what it changes in the design, what that breaks for others, and which change still needs a decision that says why.
- **Many systems.** A landscape shows every system in it with what its design holds, compares them all with their code at once, and makes the designs that are missing.
- **A library.** Frameworks, patterns, templates and reference designs to start from, the studio's own among them.

## Quick start

```bash
docker compose up -d --build
```

Open <http://127.0.0.1:8121>. The studio shows the models in [`models/`](models/): this repository's own, the fleet's, and one for each repository of the fleet. Saving writes the file, and git shows what you changed. On Linux, set `ARCH_UID` and `ARCH_GID` in `.env` when your user is not 1000.

To import or compare another repository, name the folder that holds it:

```bash
ARCH_CODE_DIR=~/code docker compose up -d --build
```

Without Docker, with Python 3.12 or later and Node 24:

```bash
tools/check.sh setup
```

```bash
(cd frontend && npm run build) && ARCH_SOURCE_ROOTS=~/code backend/.venv/bin/archstudio serve
```

## On the command line

`archstudio` does everything the studio does. It isn't called `arch` because macOS and Linux already have a command with that name.

```bash
archstudio extract ~/code/shop -o shop.arch.yml     # code to model
archstudio check shop.arch.yml                      # problems, and how to fix them
archstudio generate shop.arch.yml svg -o docs       # pictures; or sql, fastapi, tofu, arc42, …
archstudio drift shop.arch.yml ~/code/shop          # exits 1 when they disagree; --take updates the design
archstudio changes main.arch.yml shop.arch.yml      # what changed, what breaks, what needs a decision
archstudio site ~/code/shop -o _site                # its public site
archstudio brief ~/code/shop                        # what to know before working on it
archstudio look-up "refund" ~/code/shop             # everything it has about something
archstudio edit shop.arch.yml changes.json          # rename, add or remove parts, references included
archstudio populate fleet.arch.yml ~/code           # a design for each system of a landscape
archstudio proposals *.arch.yml                     # every decision that waits for an answer
```

[docs/reference.md](docs/reference.md) lists every extractor, generator, rule and command. [docs/guide.md](docs/guide.md) walks through describing a repository and keeping its design true in CI.

## With an AI agent

**One repository.** An agent that starts in a repository asks for its brief first: what it is made of, what it does and for whom, what is written about it, and which rules and decisions hold. Then it looks up what it needs. This serves both for the repository you are in:

```bash
claude mcp add arch -- archstudio mcp --repo .
```

An agent that only has the address of a public site finds the same there, as `agents.md`, `llms.txt` and `api/v1/index.json`.

**The studio.** An agent can do everything the studio does: read, draw, check, create, edit and delete designs, read code into one, settle drift, generate files, and send you a link that opens the studio at what it means. While the studio runs, its MCP server is at `/mcp`:

```bash
claude mcp add --transport http arch http://127.0.0.1:8121/mcp
```

`archstudio mcp` is the same server on standard input and output, for when the studio isn't running. A Claude Code session in this repository finds that one through [`.mcp.json`](.mcp.json), once `tools/check.sh setup` has run.

An agent saves under the same rules as you: only a valid model, only in the models folder, and never over a version it hasn't read. What it saves shows up in your open studio, and Undo takes it back. `archstudio mcp --read-only` lets it look and nothing more. [The guide](docs/guide.md#work-with-an-agent) has the details.

## A public site for a repository

![The public site of this repository](docs/site.png)

Add this as `.github/workflows/architecture.yml`, and choose GitHub Actions as the source under Settings, Pages:

```yaml
on:
  push: { branches: [main] }
  pull_request:
jobs:
  architecture:
    uses: bamr87/arch/.github/workflows/architecture.yml@main
    permissions: { contents: read, pages: write, id-token: write }
```

Every pull request then says what it changes in the design, and every push publishes the site. A repository without a design gets one that is read from its code. [The guide](docs/guide.md#publish-a-site) shows how to make it a part of a site you have, what is on it, and what stays off it.

To have all this for the repositories of an organization, [set it up in a fork](docs/guide.md#set-it-up-for-another-owner).

## How it is built

![arch: containers](docs/diagrams/containers.svg)

This picture and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) come from [`models/arch.arch.yml`](models/arch.arch.yml), the studio's description of itself. CI fails when that file and the code disagree. The reasons behind the design are in [docs/adr/](docs/adr/).

The studio shows it too: **How this studio is built**, on the first page, opens the design with its drawings, API, flows, decisions and checks. A studio with other models, such as a fork's or the image's, opens the same design from its library.

## Limits

- **It has no sign-in**, so it listens on your own computer only. Read [SECURITY.md](SECURITY.md) before putting it anywhere else.
- Extraction reads files and never runs them. Routes or tables that a program makes up at run time are not found.
- Generated code and infrastructure are a starting point that you own afterwards. Check the plan and the cost before you apply anything.
- Two people can't edit one model live. The second save is refused, and git merges.

## Work on it

`tools/check.sh` runs what CI runs, apart from the browser tests (`npm run e2e` in `frontend/`) and the image. [AGENTS.md](AGENTS.md) has the layout and the rules.

[MIT](LICENSE)
