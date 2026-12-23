---
title: Design document
summary: Enough writing to find the disagreement before the code exists.
tags: [documentation, design]
related: [frameworks/c4-model, templates/adr, templates/quality-scenarios, templates/architecture-review]
---
# Title

- **Author:** name
- **Reviewers:** names, and what each is asked to look at
- **Status:** draft
- **Model:** `models/name.arch.yml`

## The problem

What cannot be done today, who notices, and how often? Two paragraphs, no solution.

## Goals and non-goals

- **Goal:** something you can check afterwards
- **Not a goal:** something a reader might expect and will not get

## The design

One paragraph that a new colleague understands, then the context view and the container view. Explain only what the pictures cannot show.

### How it works

The one or two flows that matter most, the failure included.

### Data

What is stored, where, for how long, and how sensitive it is.

### Interfaces

New and changed operations. What breaks for existing callers?

## Alternatives

What else would have worked, and the reason it lost.

## Quality

| Scenario | Measure | How we check |
| --- | --- | --- |
|  |  |  |

## Security and privacy

What crosses a trust boundary? Which threats are open?

## Rollout

Steps that can each be undone. How do we know it works, and what makes us go back?

## Open questions

Each with a name and a date.
