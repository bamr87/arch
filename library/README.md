# Library

> Architecture frameworks, patterns, templates and reference designs, as files that people read in the studio and agents read over MCP.

| Folder | What a page answers |
| --- | --- |
| `frameworks/` | Which way of thinking helps here, and how to use it in an hour |
| `patterns/` | What problem it solves, when to use it, when not, and what it costs |
| `templates/` | A document to fill in: decision, design, threat model, review |
| `reference/` | A whole design to start from, as a model that passes the checks |

## Add a page

The file name is the page's id. It starts with this front matter:

```yaml
---
title: Transactional outbox
summary: Store the event in the same transaction as the change, and publish it afterwards.
tags: [messaging, consistency]
related: [patterns/event-driven, patterns/saga]
---
```

- `summary` is one sentence that says what it does, not what the page is about.
- A pattern has the same sections as its neighbours: Problem, Shape, Use it when, Avoid it when, What it costs, In a model.
- Say what it costs. A page that only praises helps nobody choose.
- Headings start at `##`. Diagrams are Mermaid. One paragraph per line.
- Write it in your own words and link to the source.

A reference design is a `*.arch.yml` file that passes `archstudio check --strict`. The tests load every page, follow every `related` link and generate from every reference design.

`reference/arch.arch.yml` is a link to [`models/arch.arch.yml`](../models/arch.arch.yml), the studio's own design. The library goes wherever the studio goes, so a fork and the image can show it too.
