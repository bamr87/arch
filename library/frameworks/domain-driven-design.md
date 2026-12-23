---
title: Domain-driven design
summary: Drawing boundaries where the language changes, and not where the tables happen to be.
tags: [boundaries, modelling, teams]
related: [patterns/modular-monolith, patterns/microservices, frameworks/team-topologies]
---
Eric Evans' idea in one sentence: the hard part of business software is the business, so the code should speak its language. For an architect the strategic half matters most.

## Bounded contexts

"Customer" means a lead to sales, an account to billing and an address to shipping. One shared Customer class serves none of them. A **bounded context** is the area in which a word has one meaning. Inside it, one model and one owner. Between contexts, a translation.

Good places to look for a boundary:

- the same word needs an explanation in the next room
- two groups change the same code for different reasons
- one part could be bought instead of built

## How contexts relate

| Relationship | Meaning | Watch for |
| --- | --- | --- |
| Partnership | They succeed or fail together | Coordinated releases |
| Customer and supplier | One asks, one delivers | The supplier's roadmap |
| Conformist | You take their model as it is | Their mess becomes yours |
| Anticorruption layer | You translate at the edge | One more thing to maintain |
| Separate ways | You do without | Duplicated effort, often cheap |

## In the studio

Model a context as a `system`, or as a `component` in a modular monolith. Give it an `owner`. Keep each entity in one store, and let the **shared database** check tell you where two contexts have quietly become one.

## Not everything is core

Spend the effort on the part that makes you different. For the rest, buy or keep it simple.
