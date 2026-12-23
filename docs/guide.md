# Guide

> From an undocumented repository to a design that stays true, and how to teach the studio something new.

## Describe a repository

1. **Read it.** `archstudio extract . -o docs/shop.arch.yml`, or **Import from code** in the studio. The warnings say what could not be read. An element's `source` says which file it came from.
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

If the repository has code the design should not cover, name the sources that matter: `archstudio drift docs/shop.arch.yml . --only compose --only python`.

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

Give Claude Code the server in another repository:

```bash
claude mcp add arch -- archstudio mcp
```

Set `ARCH_MODELS_DIR` to the folder with your models, and `ARCH_SOURCE_ROOTS` to the code it may read. Ask for the outcome: "read this repository into a model, add trust zones, and tell me what the checks find". It returns YAML for you to save.

## Extend it

- **An extractor** is a function in `backend/src/archstudio/extract/` that takes a `Builder` and adds elements and relations, with its entry in `EXTRACTORS`. Test it on a small folder with the awkward cases.
- **A generator** is a function in `backend/src/archstudio/generate/` from a model and options to a dictionary of path and content, with its entry in `GENERATORS`. Test it with the tool that reads the result: a parser, `tofu validate`, a compiler.
- **A rule** is a function in `checks.py` under `@rule(...)`. It yields the elements, what is wrong and the fix. Test one model where it fires and one where it must not.
- **A library page** is a Markdown file ([`library/README.md`](../library/README.md)).

The studio, the command line, MCP and the reference pick up a new entry by themselves. Run `tools/generated.sh` afterwards.
