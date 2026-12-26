# Guide

> From an undocumented repository to a design that stays true, and how to teach the studio something new.

## Describe a repository

1. **Read it.** `archstudio extract . -o docs/shop.arch.yml`, or **Import from code** in the studio. The warnings say what could not be read. An element's `source` says which file it came from. Tests, fixtures and examples are left out, because they are not the system. Decision records in an `adr` or `decisions` folder become decisions, each with the file it came from.
2. **Say what the code can't.** Add the people who use it, the systems it talks to, who owns each part, trust zones and data classes. Those last two are what the security rules and the threat list work from.
3. **Draw what you need to show.** A view is a slice: a level, a scope, and what to hide. Four small views say more than one that has everything. Drag things if the layout needs help; **Tidy up** forgets where they were.
4. **Check it.** Fix what the rules find, or accept a finding with a reason. The reason stays in the file, so the next person doesn't ask again.
5. **Commit the file** with the code.

Names are yours to change. Drift recognises an element by its `id`, or by a name that still says the same. Keep the `id` when you rename something.

## Start from an idea instead

Create a model from a reference design in the library, or from nothing, and draw. Then generate what is worth having: `sql` for the schema, `openapi` and `fastapi` for a service that runs, `typescript` for its client, `compose` to try it, `tofu` or `kubernetes` for a place to run it. The files are yours from then on. Mark what does not exist yet as `status: planned`, and drift won't miss it.

## Keep it true

In the repository's own CI:

```yaml
- uses: actions/setup-python@v7
  with:
    python-version: "3.14"
- run: pip install "archstudio @ git+https://github.com/bamr87/arch#subdirectory=backend"
- run: archstudio check docs/shop.arch.yml
- run: archstudio drift docs/shop.arch.yml .
- run: archstudio generate docs/shop.arch.yml svg -o docs/diagrams --check
```

`drift` says what is in the code only (undocumented), in the design only (missing), or different. `generate --check` fails when a committed picture is older than the model.

When the code is right, `archstudio drift docs/shop.arch.yml . --take` writes its side of every difference into the design.

Decision records count too, once the design has any decisions: a new record is undocumented, a deleted one is missing, and one that was accepted or superseded since is different. A decision made in the design itself is never missed in the code. A design without data, endpoints or the parts of a container isn't told about them by `drift` until it has some, so a picture of the containers alone stays quiet. The designs of a [landscape](#many-systems-at-once) are meant to be whole, and are told about all of it.

If the repository has code the design should not cover, name the sources that matter: `archstudio drift docs/shop.arch.yml . --only compose --only python`.

## Many systems at once

A landscape is a model whose elements are whole systems. Each can point at the model that shows its inside: set **Design** under Links, and the studio offers **Open its design**.

For a folder of repositories with a registry, such as the bamr87 hub, one command does the rest:

```bash
archstudio populate models/fleet.arch.yml ~/bamr87 --dry-run
archstudio populate models/fleet.arch.yml ~/bamr87
```

It makes a design for each system that has none, with the name, description and owner the landscape gives it, and links the two. A design that is there is compared with its code and left alone. `--take` writes the code's side into it, and `--system` names the ones to do. An agent has the same as `populate_landscape`.

In the studio, the landscape's **Systems** page does the same. It lists each system with what its design holds: elements, data, endpoints, flows, decisions, and what waits for an answer. Choose the folder of repositories under **Compared with** and it says which designs still match their code. A number of differences opens that design's own **Drift** page with the comparison made, so you can look before you take anything.

The code can't say who uses a system, what must be kept private, or what should change. Add that by hand or [with an agent](#work-with-an-agent). Something you would change goes in as a decision with the status `proposed`: the list of models counts them, and `archstudio proposals models/*.arch.yml` prints all of them.

## Rules of your own

A constraint is part of the model and is checked with the built-in rules:

```yaml
constraints:
  - id: web-through-the-api
    description: Web apps reach data only through the API.
    source: { type: webapp }
    target: { type: database }
```

A selector matches on `id`, `kind`, `type`, `tag`, `zone` or `under` (anything inside an element). With `allow: true` the rule turns around: the source may relate to the target and to nothing else.

## Work with an agent

Connect it to the studio you have open:

```bash
claude mcp add --transport http arch http://127.0.0.1:8121/mcp
```

Or let it start its own server, which needs no running studio. Set `ARCH_MODELS_DIR` to the folder with your models, and `ARCH_SOURCE_ROOTS` to the code it may read:

```bash
claude mcp add arch -e ARCH_MODELS_DIR=docs -e ARCH_SOURCE_ROOTS=. -- archstudio mcp
```

Any other MCP client takes the same address or command. Then ask for the outcome: "read this repository into a model, add trust zones, and fix what the checks find". Four whole jobs come as prompts: describe a repository, review a design, design a system, and bring a design up to date.

- **It sees what you see.** Every ability of the studio is a tool; [the reference](reference.md#mcp-tools) lists them. `studio_link` gives an address such as `/m/shop?view=containers&select=api`, which you can click and an agent with a browser can open.
- **It edits like you do.** `edit_model` takes small changes and carries every reference along. It has to name the revision it read, so it can't overwrite work it hasn't seen.
- **You see what it does.** An open studio shows an agent's save within a few seconds. Undo brings back what you had, and Save keeps it. If you have unsaved changes, yours stay, and the studio asks when you save.
- **You decide how much it may do.** `archstudio mcp --read-only` gives an agent every tool and refuses the saves. `ARCH_READ_ONLY=true` does that for the whole studio. Commit a model before you let an agent work on it, because only git brings back a deleted file.

Without MCP, the same edits work from a script: `archstudio edit shop.arch.yml changes.json`, or `POST /api/v1/edits`.

```json
[
  { "op": "rename", "section": "elements", "id": "api", "to": "orders-api" },
  { "op": "put", "section": "elements", "id": "orders-api", "fields": { "zone": "private" } },
  { "op": "put", "section": "relations", "fields": { "from": "orders-api", "to": "db" } },
  { "op": "accept", "finding": "undescribed:db", "reason": "The name says it." }
]
```

## Extend it

- **An extractor** is a function in `backend/src/archstudio/extract/` that takes a `Builder` and adds elements and relations, with its entry in `EXTRACTORS`. Test it on a small folder with the awkward cases.
- **A generator** is a function in `backend/src/archstudio/generate/` from a model and options to a dictionary of path and content, with its entry in `GENERATORS`. Test it with the tool that reads the result: a parser, `tofu validate`, a compiler.
- **A rule** is a function in `checks.py` under `@rule(...)`. It yields the elements, what is wrong and the fix. Test one model where it fires and one where it must not.
- **A library page** is a Markdown file ([`library/README.md`](../library/README.md)).

The studio, the command line, MCP and the reference pick up a new entry by themselves. Run `tools/generated.sh` afterwards.
