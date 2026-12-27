# arch: architecture

> The architecture studio: one typed model of a system, read from code, drawn, checked, and written back out as code.

Generated from the architecture model. Change the model and generate again.

## 1. Introduction and goals

### Who it is for

| Person | Needs |
| --- | --- |
| Architect or developer | Designs a system, or needs to understand one. |
| Reader | Wants to understand a repository without installing or running anything. |

## 2. Constraints

| Constraint | Severity |
| --- | --- |
| The core never depends on a door. What the API can do, the command line and MCP can do too. | error |
| The browser reaches models only through the API, so there is one place that validates and one that detects conflicts. | error |

## 3. Context and scope

| Outside system | Purpose |
| --- | --- |
| AI agent | Does over MCP what a person does in the studio: reads, judges, draws, changes and generates designs. |
| bamr87/bamr87 | The fleet's hub. Owns the shared CI gate and the standards this repository follows. |
| Code repositories | The systems being designed. Read, never executed. |
| GitHub Pages | Serves the public site: static files, for people and for agents. |

## 4. Solution strategy

| Technology | Used by |
| --- | --- |
| GitHub Actions | CI |
| Markdown, YAML | Library |
| Python, FastAPI | Studio server |
| TypeScript, React | Web app |
| YAML | Model files |

## 5. Building blocks

### Context

```mermaid
flowchart LR
  n_architect(["Architect or developer"])
  n_agent["AI agent"]
  n_arch["arch"]
  n_bamr87_bamr87["bamr87/bamr87"]
  n_repositories["Code repositories"]
  n_github_pages["GitHub Pages"]
  n_arch -->|"standard-ci.yml"| n_bamr87_bamr87
  n_architect -->|"draws and checks designs, extracts +2"| n_arch
  n_agent -->|"works on designs"| n_arch
  n_arch -->|"text files, by kind"| n_repositories
  n_arch -->|"publishes the site"| n_github_pages
```

### Containers

```mermaid
flowchart TB
  n_architect(["Architect or developer"])
  n_agent["AI agent"]
  subgraph n_arch["arch"]
    n_arch_web["Web app<br/><small>TypeScript, React</small>"]
    n_archstudio["Studio server<br/><small>Python, FastAPI</small>"]
    n_ci["CI<br/><small>GitHub Actions</small>"]
    n_models[("Model files<br/><small>YAML</small>")]
    n_library[("Library<br/><small>Markdown, YAML</small>")]
  end
  n_bamr87_bamr87["bamr87/bamr87"]
  n_repositories["Code repositories"]
  n_github_pages["GitHub Pages"]
  n_ci -->|"standard-ci.yml"| n_bamr87_bamr87
  n_architect -->|"draws and checks designs"| n_arch_web
  n_architect -->|"extracts, generates +1"| n_archstudio
  n_agent -->|"works on designs"| n_archstudio
  n_arch_web -->|"loads, saves +2"| n_archstudio
  n_archstudio -->|"one file per model"| n_models
  n_archstudio -->|"pages and references"| n_library
  n_archstudio -->|"text files, by kind"| n_repositories
  n_ci -->|"check, drift +1"| n_archstudio
  n_ci -->|"publishes the site"| n_github_pages
```

### Backend

```mermaid
flowchart TB
  n_architect(["Architect or developer"])
  n_agent["AI agent"]
  subgraph n_arch["arch"]
    n_arch_web["Web app<br/><small>TypeScript, React</small>"]
    subgraph n_archstudio["Studio server"]
      n_archstudio_app["app<br/><small>Python</small>"]
      n_archstudio_checks["checks<br/><small>Python</small>"]
      n_archstudio_cli["cli<br/><small>Python</small>"]
      n_archstudio_config["config<br/><small>Python</small>"]
      n_archstudio_drift["drift<br/><small>Python</small>"]
      n_archstudio_extract["extract<br/><small>Python</small>"]
      n_archstudio_generate["generate<br/><small>Python</small>"]
      n_archstudio_library["library<br/><small>Python</small>"]
      n_archstudio_mcp_server["mcp_server<br/><small>Python</small>"]
      n_archstudio_model["model<br/><small>Python</small>"]
      n_archstudio_store["store<br/><small>Python</small>"]
      n_archstudio_views["views<br/><small>Python</small>"]
      n_archstudio_edit["edit<br/><small>Python</small>"]
      n_archstudio_landscape["landscape<br/><small>Python</small>"]
      n_archstudio_brief["brief<br/><small>Python</small>"]
      n_archstudio_changes["changes<br/><small>Python</small>"]
      n_archstudio_graph["graph<br/><small>Python</small>"]
      n_archstudio_publish["publish<br/><small>Python</small>"]
      n_archstudio_repository["repository<br/><small>Python</small>"]
    end
    n_ci["CI<br/><small>GitHub Actions</small>"]
    n_models[("Model files<br/><small>YAML</small>")]
    n_library[("Library<br/><small>Markdown, YAML</small>")]
  end
  n_repositories["Code repositories"]
  n_archstudio_app --> n_archstudio_checks
  n_archstudio_app --> n_archstudio_config
  n_archstudio_app --> n_archstudio_drift
  n_archstudio_app --> n_archstudio_extract
  n_archstudio_app --> n_archstudio_generate
  n_archstudio_app --> n_archstudio_library
  n_archstudio_app --> n_archstudio_model
  n_archstudio_app --> n_archstudio_store
  n_archstudio_app --> n_archstudio_views
  n_archstudio_checks --> n_archstudio_model
  n_archstudio_cli --> n_archstudio_app
  n_archstudio_cli --> n_archstudio_checks
  n_archstudio_cli --> n_archstudio_config
  n_archstudio_cli --> n_archstudio_drift
  n_archstudio_cli --> n_archstudio_extract
  n_archstudio_cli --> n_archstudio_generate
  n_archstudio_cli --> n_archstudio_mcp_server
  n_archstudio_cli --> n_archstudio_model
  n_archstudio_cli --> n_archstudio_store
  n_archstudio_drift --> n_archstudio_extract
  n_archstudio_drift --> n_archstudio_model
  n_archstudio_extract --> n_archstudio_model
  n_archstudio_extract --> n_archstudio_views
  n_archstudio_generate --> n_archstudio_checks
  n_archstudio_generate --> n_archstudio_model
  n_archstudio_generate --> n_archstudio_views
  n_archstudio_library --> n_archstudio_store
  n_archstudio_mcp_server --> n_archstudio_checks
  n_archstudio_mcp_server --> n_archstudio_config
  n_archstudio_mcp_server --> n_archstudio_drift
  n_archstudio_mcp_server --> n_archstudio_extract
  n_archstudio_mcp_server --> n_archstudio_generate
  n_archstudio_mcp_server --> n_archstudio_library
  n_archstudio_mcp_server --> n_archstudio_model
  n_archstudio_mcp_server --> n_archstudio_store
  n_archstudio_store --> n_archstudio_model
  n_archstudio_views --> n_archstudio_model
  n_architect -->|"extracts, generates +1"| n_archstudio_cli
  n_agent -->|"works on designs"| n_archstudio_mcp_server
  n_arch_web -->|"loads, saves +2"| n_archstudio_app
  n_archstudio_store -->|"one file per model"| n_models
  n_archstudio_library -->|"pages and references"| n_library
  n_archstudio_extract -->|"text files, by kind"| n_repositories
  n_ci -->|"check, drift +1"| n_archstudio_cli
  n_archstudio_app --> n_archstudio_mcp_server
  n_archstudio_drift --> n_archstudio_store
  n_archstudio_mcp_server --> n_archstudio_views
  n_archstudio_app --> n_archstudio_edit
  n_archstudio_cli --> n_archstudio_edit
  n_archstudio_drift --> n_archstudio_edit
  n_archstudio_edit --> n_archstudio_checks
  n_archstudio_edit --> n_archstudio_model
  n_archstudio_edit --> n_archstudio_store
  n_archstudio_edit --> n_archstudio_views
  n_archstudio_mcp_server --> n_archstudio_edit
  n_archstudio_cli --> n_archstudio_landscape
  n_archstudio_landscape --> n_archstudio_drift
  n_archstudio_landscape --> n_archstudio_extract
  n_archstudio_landscape --> n_archstudio_model
  n_archstudio_landscape --> n_archstudio_store
  n_archstudio_mcp_server --> n_archstudio_landscape
  n_archstudio_app --> n_archstudio_landscape
  n_archstudio_app --> n_archstudio_brief
  n_archstudio_app --> n_archstudio_changes
  n_archstudio_app --> n_archstudio_publish
  n_archstudio_app --> n_archstudio_repository
  n_archstudio_brief --> n_archstudio_checks
  n_archstudio_brief --> n_archstudio_graph
  n_archstudio_brief --> n_archstudio_model
  n_archstudio_brief --> n_archstudio_repository
  n_archstudio_changes --> n_archstudio_model
  n_archstudio_cli --> n_archstudio_brief
  n_archstudio_cli --> n_archstudio_changes
  n_archstudio_cli --> n_archstudio_publish
  n_archstudio_cli --> n_archstudio_repository
  n_archstudio_generate --> n_archstudio_brief
  n_archstudio_generate --> n_archstudio_changes
  n_archstudio_generate --> n_archstudio_graph
  n_archstudio_generate --> n_archstudio_repository
  n_archstudio_graph --> n_archstudio_model
  n_archstudio_graph --> n_archstudio_repository
  n_archstudio_mcp_server --> n_archstudio_brief
  n_archstudio_mcp_server --> n_archstudio_changes
  n_archstudio_mcp_server --> n_archstudio_publish
  n_archstudio_mcp_server --> n_archstudio_repository
  n_archstudio_publish --> n_archstudio_brief
  n_archstudio_publish --> n_archstudio_checks
  n_archstudio_publish --> n_archstudio_drift
  n_archstudio_publish --> n_archstudio_extract
  n_archstudio_publish --> n_archstudio_landscape
  n_archstudio_publish --> n_archstudio_generate
  n_archstudio_publish --> n_archstudio_graph
  n_archstudio_publish --> n_archstudio_model
  n_archstudio_publish --> n_archstudio_repository
  n_archstudio_publish --> n_archstudio_store
  n_archstudio_repository --> n_archstudio_extract
```

### Web app

```mermaid
flowchart TB
  n_architect(["Architect or developer"])
  subgraph n_arch["arch"]
    subgraph n_arch_web["Web app"]
      n_arch_web_lib["lib<br/><small>TypeScript</small>"]
      n_arch_web_main["main<br/><small>TypeScript</small>"]
      n_arch_web_pages["pages<br/><small>TypeScript</small>"]
      n_arch_web_shell["shell<br/><small>TypeScript</small>"]
      n_arch_web_studio["studio<br/><small>TypeScript</small>"]
      n_arch_web_ui["ui<br/><small>TypeScript</small>"]
    end
    n_archstudio["Studio server<br/><small>Python, FastAPI</small>"]
  end
  n_arch_web_main --> n_arch_web_lib
  n_arch_web_main --> n_arch_web_pages
  n_arch_web_main --> n_arch_web_shell
  n_arch_web_main --> n_arch_web_studio
  n_arch_web_pages --> n_arch_web_lib
  n_arch_web_pages --> n_arch_web_studio
  n_arch_web_pages --> n_arch_web_ui
  n_arch_web_shell --> n_arch_web_lib
  n_arch_web_shell --> n_arch_web_studio
  n_arch_web_shell --> n_arch_web_ui
  n_arch_web_studio --> n_arch_web_lib
  n_arch_web_studio --> n_arch_web_ui
  n_arch_web_ui --> n_arch_web_lib
  n_architect -->|"draws and checks designs"| n_arch_web
  n_arch_web -->|"loads, saves +2"| n_archstudio
```

### Containers

| Container | Technology | Responsibility | Owner |
| --- | --- | --- | --- |
| Web app | TypeScript, React | The studio in the browser: canvas, tables, checks and the YAML itself. | Amr |
| Studio server | Python, FastAPI | One Python package behind three doors: the HTTP API, the command line and MCP. It also serves the web app. | Amr |
| CI | GitHub Actions | Runs the repository's checks, the browser tests and the image on every pull request. | Amr |
| Model files | YAML | One *.arch.yml file per system, in git. | Amr |
| Library | Markdown, YAML | Frameworks, patterns and templates as Markdown, reference designs as models. | Amr |

## 6. Runtime

### From code to a design

A repository without documentation becomes a model somebody can edit.

```mermaid
sequenceDiagram
  autonumber
  actor n_architect as Architect or developer
  participant n_arch_web as Web app
  participant n_archstudio_app as app
  participant n_archstudio_extract as extract
  participant n_archstudio_store as store
  n_architect->>n_arch_web: chooses a folder of code
  n_arch_web->>n_archstudio_app: the text files that matter
  n_archstudio_app->>n_archstudio_extract: read them
  n_archstudio_extract-->>n_archstudio_app: a model, and where each fact came from
  n_archstudio_app-->>n_arch_web: the model, to look at before it is saved
  n_architect->>n_arch_web: names it and creates it
  n_arch_web->>n_archstudio_app: save
  n_archstudio_app->>n_archstudio_store: write a new file
```

### Two people save

Nobody's work is overwritten without a question.

```mermaid
sequenceDiagram
  autonumber
  participant n_arch_web as Web app
  participant n_archstudio_app as app
  participant n_archstudio_store as store
  actor n_architect as Architect or developer
  n_arch_web->>n_archstudio_app: save, based on revision 1
  n_archstudio_app->>n_archstudio_store: is the file still revision 1?
  n_archstudio_store-->>n_archstudio_app: no, it changed on disk
  n_archstudio_app-->>n_arch_web: 409, nothing written
  n_arch_web-->>n_architect: keep mine, or load theirs?
```

### The design stays true

A pull request that changes the structure has to change the model.

```mermaid
sequenceDiagram
  autonumber
  participant n_ci as CI
  participant n_archstudio_cli as cli
  participant n_archstudio_drift as drift
  participant n_archstudio_extract as extract
  n_ci->>n_archstudio_cli: drift model code
  n_archstudio_cli->>n_archstudio_drift: compare
  n_archstudio_drift->>n_archstudio_extract: read the code again
  n_archstudio_drift-->>n_archstudio_cli: what is undocumented, missing or changed
  n_archstudio_cli-->>n_ci: exit 1 when they differ
```

### A landscape and its designs stay true

Every system's design is compared with its code in one go, and nothing is written until somebody chooses to.

```mermaid
sequenceDiagram
  autonumber
  actor n_architect as Architect or developer
  participant n_arch_web as Web app
  participant n_archstudio_app as app
  participant n_archstudio_landscape as landscape
  participant n_archstudio_drift as drift
  participant n_archstudio_store as store
  n_architect->>n_arch_web: chooses the folder of repositories
  n_arch_web->>n_archstudio_app: compare every design, write nothing
  n_archstudio_app->>n_archstudio_landscape: the landscape and its folder
  n_archstudio_landscape->>n_archstudio_drift: each design against its repository
  n_archstudio_app-->>n_arch_web: what is current, different or missing
  n_architect->>n_arch_web: takes the code's side for one system
  n_archstudio_landscape->>n_archstudio_store: save the design, if nobody changed it since
```

### From a change to the public site

What a design changes is seen before the merge, and published with its reason after it.

```mermaid
sequenceDiagram
  autonumber
  actor n_architect as Architect or developer
  participant n_ci as CI
  participant n_archstudio_cli as cli
  participant n_archstudio_changes as changes
  participant n_archstudio_publish as publish
  participant n_github_pages as GitHub Pages
  actor n_reader as Reader
  n_architect->>n_ci: a pull request, with code and design
  n_ci->>n_archstudio_cli: changes base head --require-decisions
  n_archstudio_cli->>n_archstudio_changes: compare the two designs
  n_archstudio_changes-->>n_ci: what breaks, and what no decision explains
  n_architect->>n_ci: merges it
  n_ci->>n_archstudio_cli: site, with the design that is published now
  n_archstudio_cli->>n_archstudio_publish: design, documents, graph and history
  n_archstudio_publish-->>n_ci: a folder of static files
  n_ci->>n_github_pages: publish them
  n_reader->>n_github_pages: read, search, follow the graph
```

## 7. Deployment

_Set `runs_on` on the containers to show where they run._

## 8. Crosscutting concepts

### Threats

| Category | Threat | Mitigation | State |
| --- | --- | --- | --- |
| spoofing | CI → bamr87/bamr87: a caller pretends to be CI | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | CI → bamr87/bamr87: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | CI → bamr87/bamr87: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| spoofing | Architect or developer → Web app: a caller pretends to be Architect or developer | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | Architect or developer → Web app: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | Architect or developer → Web app: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| denial | Web app is flooded from outside | Limit the rate per caller, cap request size and set timeouts. | unknown |
| spoofing | Architect or developer → cli: a caller pretends to be Architect or developer | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | Architect or developer → cli: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | Architect or developer → cli: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| denial | cli is flooded from outside | Limit the rate per caller, cap request size and set timeouts. | unknown |
| spoofing | AI agent → mcp_server: a caller pretends to be AI agent | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | AI agent → mcp_server: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | AI agent → mcp_server: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| denial | mcp_server is flooded from outside | Limit the rate per caller, cap request size and set timeouts. | unknown |
| spoofing | extract → Code repositories: a caller pretends to be extract | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | extract → Code repositories: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | extract → Code repositories: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| spoofing | CI → cli: a caller pretends to be CI | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| tampering | CI → cli: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| disclosure | CI → cli: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | unknown |
| spoofing | Reader → GitHub Pages: a caller pretends to be Reader | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| denial | GitHub Pages is flooded from outside | Limit the rate per caller, cap request size and set timeouts. | unknown |
| spoofing | AI agent → GitHub Pages: a caller pretends to be AI agent | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | unknown |
| denial | GitHub Pages is flooded from outside | Limit the rate per caller, cap request size and set timeouts. | unknown |
| spoofing | CI → GitHub Pages: a caller pretends to be CI | Authenticate every request at the boundary (OIDC, mTLS or a signed token). | mitigated |
| tampering | CI → GitHub Pages: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |
| disclosure | CI → GitHub Pages: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |
| tampering | Reader → GitHub Pages: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |
| disclosure | Reader → GitHub Pages: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |
| tampering | AI agent → GitHub Pages: a message is changed on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |
| disclosure | AI agent → GitHub Pages: a message is read on the way | Encrypt the connection with TLS and verify the certificate. | mitigated |

## 9. Decisions

| Decision | Status | Date |
| --- | --- | --- |
| [Keep one typed model, and make every picture and file from it](adr/0001-one-typed-model.md) | accepted | 2026-12-23 |
| [Build the studio instead of adopting LikeC4 or Structurizr](adr/0002-build-the-studio.md) | accepted | 2026-12-23 |
| [Keep models as YAML files in git, with no database](adr/0003-files-in-git.md) | accepted | 2026-12-23 |
| [Compute the layout once, on the server](adr/0004-one-layout.md) | accepted | 2026-12-23 |
| [Read code, never run it](adr/0005-read-never-run.md) | accepted | 2026-12-23 |
| [Listen on this computer only, without a sign-in](adr/0006-loopback-no-login.md) | accepted | 2026-12-23 |
| [Draw the fleet from the hub's registry, and leave the fleet graph to the hub](adr/0007-beside-the-fleet-graph.md) | accepted | 2026-12-23 |
| [Let agents do everything a person can, under the same rules](adr/0008-agents-edit.md) | accepted | 2026-12-26 |
| [Keep a design of every fleet repository here, linked from the fleet model](adr/0009-designs-of-the-fleet.md) | accepted | 2026-12-26 |
| [Write the public site as static files from the core](adr/0010-static-public-site.md) | proposed | 2026-12-26 |
| [Ask for a decision when a change of the design is hard to undo](adr/0011-designs-under-change-control.md) | proposed | 2026-12-26 |
| [Make a repository's brief the first thing an agent reads](adr/0012-one-entry-for-agents.md) | proposed | 2026-12-26 |
| [Keep everything of another owner in one folder of a fork](adr/0013-a-fork-only-adds.md) | proposed | 2026-12-26 |

## 10. Quality

| Attribute | Scenario | Measure |
| --- | --- | --- |
| maintainability | A module, service or dependency is added without touching the model. | The pull request fails within one CI run. |
| reliability | The same model is generated twice, on two computers. | The files are identical, byte for byte. |
| performance | Somebody imports a repository of a thousand files. | The model is on the screen within 5 seconds. |
| reliability | Two people, or a person and git, change the same model. | No save overwrites a version its author has not seen. |
| interaction | A person uses the studio with a keyboard or a screen reader, in either theme. | No WCAG 2.2 AA violation that axe can find, on any page. |
| security | A repository with internal documents, accepted findings and a token in a file gets a public site. | None of them is in any file of the site, and the build says what it left out. |

## 11. Risks and technical debt

_The checks found nothing above information level._

## 12. Glossary

| Term | Meaning |
| --- | --- |
| Architect or developer | Designs a system, or needs to understand one. |
| AI agent | Does over MCP what a person does in the studio: reads, judges, draws, changes and generates designs. |
| arch | Keeps designs as text files next to the code they describe, and moves both ways between the two. |
| Web app | The studio in the browser: canvas, tables, checks and the YAML itself. |
| Studio server | One Python package behind three doors: the HTTP API, the command line and MCP. It also serves the web app. |
| bamr87/bamr87 | The fleet's hub. Owns the shared CI gate and the standards this repository follows. |
| CI | Runs the repository's checks, the browser tests and the image on every pull request. |
| Code repositories | The systems being designed. Read, never executed. |
| Model files | One *.arch.yml file per system, in git. |
| Library | Frameworks, patterns and templates as Markdown, reference designs as models. |
| GitHub Pages | Serves the public site: static files, for people and for agents. |
| Reader | Wants to understand a repository without installing or running anything. |
