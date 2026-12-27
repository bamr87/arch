# Reference

> What the model can say, and everything that reads, judges and writes it. Printed by `archstudio reference`.

## The model

A model is one YAML file, `<name>.arch.yml`, that starts with `schema: arch-model/v1`. [`schema/arch-model.schema.json`](../schema/arch-model.schema.json) is the full contract. These are its words:

| Where | Words |
| --- | --- |
| Element `kind`: its level | `person`, `system`, `container`, `component`, `node` |
| Element `type`: its role | `user`, `system`, `service`, `webapp`, `mobile`, `desktop`, `cli`, `worker`, `job`, `function`, `gateway`, `pipeline`, `model`, `library`, `database`, `cache`, `queue`, `storage`, `search`, `module`, `region`, `network`, `cluster`, `host`, `namespace` |
| Relation `kind` | `calls`, `reads`, `writes`, `publishes`, `subscribes`, `uses`, `depends` |
| Trust `zone`, from outside to inside | `public`, `dmz`, `private`, `restricted` |
| `data` class | `public`, `internal`, `confidential`, `regulated` |
| Field `type` | `string`, `text`, `integer`, `bigint`, `float`, `decimal`, `boolean`, `date`, `datetime`, `uuid`, `json`, `bytes` |
| View `kind` | `landscape`, `context`, `container`, `component`, `deployment`, `custom` |

## Extractors: code to model

| Id | Reads | Finds |
| --- | --- | --- |
| `compose` | docker-compose*.yml, compose*.yml | containers, ports, settings, and who depends on whom |
| `kubernetes` | manifests with apiVersion and kind | workloads, replicas, namespaces and ingress routes |
| `quadlet` | *.container | containers that systemd runs, their ports and settings |
| `cloudflare` | wrangler.toml | workers, and the databases, key stores and buckets bound to them |
| `prometheus` | prometheus*.yml | which services it collects metrics from |
| `terraform` | *.tf | AWS, Google Cloud and Azure resources, networks and references |
| `sites` | _config.yml and mkdocs.yml | Jekyll and MkDocs sites, their address, theme and collections |
| `python` | packages, and programs of one file | modules and imports, FastAPI, Flask and Django routes, Django and SQLAlchemy models, SQLite tables |
| `javascript` | package.json and src/ | apps, their framework, modules and imports, and the routes of Next.js and Azure Functions |
| `go` | go.mod and packages | services, commands and libraries, their packages, imports and routes |
| `rust` | Cargo.toml and src/ | crates, their modules, and which crate needs which |
| `gradle` | settings.gradle and each module's build file | apps, services and libraries, and which module needs which |
| `godot` | project.godot | games, their engine version, and the add-ons they share |
| `firmware` | platformio.ini | firmware, its framework and board |
| `sql` | *.sql with CREATE TABLE | entities, keys and foreign keys |
| `openapi` | openapi and swagger files | operations and schemas |
| `workflows` | .github/workflows/ | pipelines and the shared workflows they call |
| `records` | numbered Markdown files in adr/ or decisions/, or one DECISIONS.md | decisions, their status, and the parts they name |
| `mermaid` | *.mmd flowcharts | boxes, groups and arrows |
| `fleet` | _data/projects.yml and _data/fleet.yml of a hub, and each repo's manifests | every repo, and what it takes from the others |

## Generators: model to files

| Id | Group | Makes | Needs | Options |
| --- | --- | --- | --- | --- |
| `svg` | Diagrams | Standalone pictures that follow the reader's light or dark theme |  | `view` |
| `mermaid` | Diagrams | Views, the entity diagram and the flows, ready for GitHub Markdown |  | `view`, `entity` |
| `plantuml` | Diagrams | C4-PlantUML, one file per view |  | `view` |
| `structurizr` | Diagrams | One workspace with every C4 level |  |  |
| `d2` | Diagrams | D2 source, one file per view |  | `view` |
| `sql` | Code | CREATE TABLE statements in dependency order, one file per database | entities | `dialect` |
| `openapi` | Code | An OpenAPI 3.1 document per service | operations | `element` |
| `fastapi` | Code | A service that runs: models, routes, tests and a Dockerfile | operations | `element` |
| `typescript` | Code | Types and a typed fetch client per service | operations | `element` |
| `compose` | Infrastructure | A stack for one machine, on loopback ports | containers |  |
| `kubernetes` | Infrastructure | Workloads, services, volumes and an ingress | containers |  |
| `tofu` | Infrastructure | Managed services on AWS, Google Cloud or Azure behind the same variables | containers | `cloud` |
| `arc42` | Documents | The twelve sections, with diagrams, threats and risks filled in |  |  |
| `adr` | Documents | One Markdown file per decision | decisions |  |
| `site` | Documents | A read-only site for GitHub Pages: drawings, documents, decisions, governance, the graph and data for agents |  | `url`, `documents` |
| `graph` | Documents | Parts, data, flows, features, decisions and documents, and what ties them, as JSON |  |  |

## Rules

`archstudio check` runs these and the model's own `constraints`. A finding you accept goes into `accepted` with a reason.

| Rule | Severity | Finds | Why |
| --- | --- | --- | --- |
| `dependency-cycle` | error | Dependency cycle | Parts that need each other cannot be built, released or understood one at a time. |
| `shared-database` | warning | Database shared between services | Two services on one database share its schema, so neither can change it alone. |
| `orphan` | warning | Nothing connects to it | A part with no relations is either unused or not modelled yet. |
| `hub` | info | Everything goes through it | A part most others depend on is where change is slowest and an outage is widest. |
| `single-instance` | warning | One instance in a request path | When the only instance stops, everything that calls it stops too. |
| `deprecated-in-use` | warning | Deprecated part still in use | New work keeps landing on something that is meant to go away. |
| `sync-chain` | info | Long chain of synchronous calls | Latency adds up along the chain and availability multiplies down it. |
| `exposed-store` | error | Datastore in a public zone | A store the internet can reach is one leaked credential away from a breach. |
| `zone-skip` | warning | Relation that jumps a trust zone | Traffic from the public zone straight to a restricted one skips the layer meant to check it. |
| `plaintext` | error | Sensitive data in the clear | Confidential data on an unencrypted connection can be read by anyone on the path. |
| `literal-secret` | error | Secret written in the model | The model is committed and shared. A value in it is a leaked value. |
| `no-owner` | info | No owner | When it breaks, nobody knows whose job it is. |
| `undescribed` | info | No description | A box with only a name makes every reader ask the same question. |
| `no-primary-key` | warning | Entity without a primary key | Rows that cannot be told apart cannot be updated, joined or replicated safely. |

## MCP tools

`brief_repository` is where an agent starts. The tools that save say so, and are refused when the studio is read-only.

| Tool | What it does |
| --- | --- |
| `brief_repository` | Start here. What to know before working on a repository, from four sides: technical, functional, contextual and governance. Name its model, the folder of its code as root-name/sub/folder, or both. The code is found by the model's id when it can be, and the design is read from the code when nobody has written one. |
| `look_up` | Parts, data, flows, features, decisions and documents of a repository that a question is about, best first. Each says what it is tied to, and the best comes with its full text. Ask with an id from an answer (`doc:docs/guide.md`, `part:api`, `decision:files-in-git`) to get that one thing. |
| `review_changes` | What changed between two versions of a design, each a saved model's id or YAML (the one before often comes from `git show main:path`). Says what breaks for others, and what still needs a decision that says why. |
| `studio_info` | Its version and address, whether it can save, and the roots of code it may read. |
| `list_capabilities` | Every generator with its options, every extractor and every rule. |
| `studio_link` | The address that opens a saved model at a page, to show a person or to open in a browser. `view` is a view's id. `select` names elements or relations (`from:kind:to`) on the design page, or the one entity, flow or decision to open on its own page. A page of "" is the design. |
| `list_models` | Every saved architecture model: id, name, description, size, open findings and proposed decisions. |
| `get_model` | A saved model as YAML, comments included, and then its revision. A change needs that revision. |
| `model_schema` | The JSON Schema of arch-model/v1. Read it before writing a model. |
| `create_model` | Save a new model from YAML, under an id of lower-case letters, digits and dashes. |
| `edit_model` | Add, change, rename or remove parts of a model, accept a finding, or describe it. All edits apply, or none. `put` adds an item or changes only the fields you name. `rename` and `remove` carry every reference along. Moving a box is a `put` on its view's `positions`. A saved model needs the revision from get_model. With dry_run, or when `model` is YAML, nothing is saved and the new YAML comes back. |
| `save_model` | Write a saved model's whole file exactly as given. Prefer edit_model for anything less than a rewrite. |
| `delete_model` | Delete a saved model's file. Only git can bring it back, so ask the person first. |
| `check_model` | Problems in a design, each with its fix. With threats=true, also the STRIDE threats per trust boundary. |
| `format_model` | YAML in the standard layout, comments kept. Says what is wrong when it is not a valid model. |
| `suggest_views` | The views worth having for a model, whatever views it has now. |
| `draw_view` | One view as Mermaid or SVG, or as `boxes`: what shows, where, and which lines join it. `view` is the id of a view, or a view you describe here without saving it. |
| `generate_files` | Diagrams, code, infrastructure, documents or a public site, as path to content. An unknown generator lists the known ones. `path` is the folder of the repository, for `site` and `graph`, which read its documents too. `only` names the files you want when there are many. Pictures and fonts come as empty text. |
| `list_folders` | Folders of code the studio may read: the roots, or what is inside one of them. |
| `extract_model` | Read a model out of code: a folder, as root-name/sub/folder, or `files` as path to content. Saves nothing. |
| `find_drift` | Where a design and the code it describes disagree. No differences means they match. |
| `take_from_code` | Bring differences that find_drift reported into a saved design: all of them, or those with these `ids`. Says what still differs. With `ids`, the relations of an element that was just added can show up there. |
| `populate_landscape` | Make the design that each system of a saved landscape lacks, link it, and compare the others with their code. `path` is the folder with the registry and the systems' code. `take` writes the code's side of every difference into the designs that were there. Try `dry_run` first, or name a few `systems`: a large landscape takes a while. |
| `search_library` | Architecture frameworks, patterns, templates and reference architectures. No query lists everything. |
| `read_library` | One library page: Markdown, or the YAML of a reference architecture to start from. |

## Commands

`archstudio <command> --help` has the options. Exit codes: 0 fine, 1 the answer is no, 2 the request made no sense.

| Command | What it does |
| --- | --- |
| `version` | Print the version. |
| `extract` | Read a model out of code. |
| `generate` | Turn a model into diagrams, code, infrastructure or documents. |
| `check` | Judge models. Exits 1 on an error that nobody accepted. |
| `proposals` | List the decisions that wait for an answer, in all of these models. |
| `edit` | Change parts of a model from a list of edits, keeping its references valid and its comments. |
| `threats` | List the STRIDE threats on every trust boundary. |
| `drift` | Compare a model with the code it describes. Exits 1 when they disagree. |
| `populate` | Make the design that each system of a landscape lacks, and compare the others. Exits 1 when some differ. |
| `site` | Make the public, read-only site of a repository: design, documents, decisions, governance and graph. |
| `portfolio` | Make the site of a landscape, with the site of each of its systems inside it. |
| `brief` | Say what to know before working on a repository: technical, functional, contextual and governance. |
| `look-up` | Find what a repository has about something, and what that is tied to. Exits 1 when there is nothing. |
| `changes` | Say what changed between two versions of a design, what it breaks, and which decisions explain it. |
| `format` | Rewrite model files in the standard layout, keeping comments. |
| `schema` | Print the JSON Schema of arch-model/v1. |
| `reference` | Print the reference: the model's words, extractors, generators, rules, MCP tools and commands. |
| `openapi` | Print the OpenAPI document of the studio's API. |
| `serve` | Run the studio. |
| `mcp` | Run the MCP server on standard input and output, for AI agents. A running studio also has it at /mcp. |
