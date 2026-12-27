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

If the repository has code the design should not cover, list it in a file `.archignore`, with the patterns that `.gitignore` has. Or name the sources that matter: `archstudio drift docs/shop.arch.yml . --only compose --only python`.

## Control what changes

`drift` compares a design with code. `changes` compares a design with itself, before and after:

```bash
git show main:docs/shop.arch.yml | archstudio changes - docs/shop.arch.yml
```

It sorts what it finds into what breaks for others, what changes the shape of the system, and details. A change that is hard to undo needs a decision that says why: a container or an outside system that comes or goes, another technology, data or an operation that goes away, a trust zone that opens, a rule that is loosened. Add the decision in the same change, name the elements it is about, and give it the status `proposed`. A person accepts it.

With two folders instead of two files it compares every design in them. `--require-decisions` exits 1 while a change of the repository's own design has no decision. The [workflow for the public site](#publish-a-site) does this on every pull request: the summary of its run has the report, and `require-decisions: true` makes it a check that has to pass.

## Publish a site

`archstudio site . -o _site` writes a folder of static pages about the repository. Open `_site/index.html` to look at it; it needs no server.

| Page | What is on it |
| --- | --- |
| Overview | What it is, for whom, in which state, and where to go next |
| Architecture, Data, Flows, API | Every view as a drawing whose boxes open, and a page for every part with its connections, code and decisions |
| Features | What `features/features.yml` lists, with the parts and documents of each |
| Documents | Every Markdown file, with what it links to and what links to it |
| Graph | All of the above as one graph to move through, and as lists |
| Decisions | Each with its context, options and consequences |
| Governance | The rules a program checks, the decisions that wait, who reviews what, how to change something, and everything that was published before |
| About | Facts, where to find the standing pages, and how complete the repository is |
| For agents | The brief, the data files, and how to connect the MCP server |
| Site map | Every page, for people. `sitemap.xml` has them for search engines |

**What it is made from.** The design is the `*.arch.yml` file with the repository's name, or the only one there is. Without a file it is read from the code, and the site says so. Everything else comes from files the repository has anyway.

**On its own.** The [README](../README.md#a-public-site-for-a-repository) has the workflow. It takes three inputs: `design` for a design it can't find by itself, `documents: links` to list documents and lead to GitHub, and `require-decisions`. The version of arch that does the work is the one after the `@`. Until GitHub Pages is on, it says so and publishes nothing.

**As a part of a site you have.** A repository has one GitHub Pages site. When it is taken, let the action write a folder of that site before the build is uploaded:

```yaml
- uses: bamr87/arch@main
  with:
    output: _site/architecture
    url: https://owner.github.io/name/architecture/
    home: ../index.html
    documents: links   # when the site shows the documents already
```

**What stays off it.** The site is for everybody, and a repository also holds things that aren't. Findings about security, threats, the reasons a finding was accepted, and settings are left out, and the Governance page says that they were. So is a document that has `site: exclude`, `audience: internal`, `status: draft`, `published: false` or `draft: true` at its top, one that `.siteignore` lists, one that git ignores, and one with something in it that looks like a key. The action refuses a repository that isn't public. Read the site once before you publish it: nothing can tell a secret that is written in plain words. The first 600 documents are read, and a warning says how many were not.

**For many systems.** `archstudio portfolio models/fleet.arch.yml ~/bamr87 -o _site` makes the site of a landscape, with a list of its systems and the site of each one inside. Only a system with a design gets a site, because nothing in a folder says whether its repository is public.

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

## Set it up for another owner

An organization, or another person, gets their own arch from a fork. Everything of theirs is in one folder, `instance/`, which this repository doesn't have. The rest of the fork stays as it is here, so an update is GitHub's **Sync fork** and never a conflict.

1. Fork this repository, and switch on Actions in the fork.
2. On a branch of the fork, run `tools/check.sh setup` and then `tools/instance.sh new OWNER`. It reads the registry in `OWNER/.github`, brings the code of the repositories that it lists into `instance/code/`, which git ignores, and writes a landscape, a design for each repository, and their documents.
3. Read what it made, because the fork is as public as the repositories are. Add what the code can't say, and run `tools/instance.sh docs`.
4. Merge it, and choose GitHub Actions as the source under Settings, Pages. The fork's site is then a site about all the repositories, with the site of each one inside. It is built again after every change in the fork, and once a week.

| In `instance/` | |
| --- | --- |
| `models/fleet.arch.yml` | The landscape. The studio, the command line and agents in this checkout open this folder instead of `models/` |
| `models/*.arch.yml` | A design for each repository |
| `docs/` | The landscape as a document, with its decisions and diagrams, and a folder with the same for each repository |

The registry is `_data/projects.yml`: a list with a `name` and a `repo_url` for each repository, and if you like a `description`, `stack`, `category`, `status` and `live_url`. Beside it, `_data/fleet.yml` says whose repositories they are:

```yaml
hub:
  repo: shop-org/.github
  owners: [shop-org]
```

A repository that the registry doesn't list can be added to the landscape by hand. Its property `repo`, as `owner/name`, is where its code comes from. The code is read without your credentials, so a private repository is never in it.

`tools/instance.sh refresh` later reads everything again: it says where a design and the code differ, and makes the designs that are missing. `ARCH_CODE_DIR=~/code tools/instance.sh refresh` reads clones that you have already, and changes nothing in them. A repository of the owner calls the fork's workflow, `OWNER/arch/.github/workflows/architecture.yml@main`, and its site then knows the systems around it.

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

In one repository, this is where an agent starts:

```bash
claude mcp add arch -- archstudio mcp --repo .
```

`brief_repository` tells it what to know before it changes anything, from four sides: technical, functional, contextual and governance. `look_up` finds what the repository has about a question, or gives one part, document or decision in full with what it is tied to. `review_changes` says what its change breaks and which decision is missing, before it asks for a review. Put this into `.mcp.json` of the repository, and every session has it:

```json
{ "mcpServers": { "arch": { "command": "archstudio", "args": ["mcp", "--repo", "."] } } }
```

With `--landscape ../arch/models/fleet.arch.yml`, the brief also says what is around the repository, and a repository without a design of its own uses the one that is kept there.

To work on designs in the studio, connect it to the one you have open:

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
