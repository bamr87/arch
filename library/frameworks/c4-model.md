---
title: C4 model
summary: Four levels of zoom for describing software, from the people around it to the code inside.
tags: [diagrams, notation, communication]
related: [frameworks/arc42, templates/design-doc, reference/web-app]
---
Simon Brown's C4 model draws a system at four levels. Each level answers one question for one audience, so a diagram never has to serve everybody.

| Level | Question | Who reads it | Kind in the studio |
| --- | --- | --- | --- |
| System context | Who uses it, and what does it talk to? | Everybody | `person`, `system` |
| Container | What runs, and what stores data? | Developers, operations | `container` |
| Component | What is inside one container? | Its developers | `component` |
| Code | How is one component built? | Nobody for long: read the code | not modelled |

A **container** here is something that has to run for the system to work: an app, a service, a database, a queue. It is not a Docker container, although it is often deployed as one.

## How the studio uses it

`kind` is the C4 level and `type` is the role, so a PostgreSQL database is a `container` of type `database`. Places where things run are `node` elements, and the deployment view draws containers inside them. A relation between two components shows on the container view as a line between their containers, so one relation is enough.

## Working rules

- Start with the context diagram. If the people and neighbouring systems are not agreed, nothing below it will be.
- Label every line with what happens, such as "places orders". "Uses" says nothing.
- Give every box a technology and one sentence.
- Stop at containers unless a container is big enough to confuse its own developers.
- Show five to fifteen boxes on a diagram. Above that, make a second view.

## What it does not cover

C4 has nothing to say about why a structure was chosen, how good it must be or what may go wrong. Use decision records, quality scenarios and a threat model for that.

Source: [c4model.com](https://c4model.com).
