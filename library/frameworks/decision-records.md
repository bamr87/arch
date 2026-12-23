---
title: Architecture decision records
summary: One short page for each choice that is expensive to reverse, kept next to the code.
tags: [decisions, documentation]
related: [templates/adr, frameworks/trade-off-analysis, frameworks/arc42]
---
Code shows what was built. It cannot show what was considered and refused, so the next person proposes it again. A decision record keeps that answer, in the repository, in the order the decisions were made. The format goes back to Michael Nygard's 2011 article.

## What deserves a record

Write one when the choice is hard to undo, crosses a team boundary, or will surprise somebody. A database, a protocol, an identity provider and a repository split qualify. A formatting rule does not.

## What makes one good

- **Context** states facts and forces. A reader who dislikes the decision should still agree with the context.
- **Options** lists what was really possible, including doing nothing.
- **Decision** is one or two sentences in the active voice: "Orders are charged from the queue."
- **Consequences** names what gets worse. If nothing does, an option is missing.

## Life of a record

Proposed, accepted, and later perhaps superseded. An accepted record is not rewritten when the world changes. A new record supersedes it, and the old one stays, because it explains the code written in between.

## In the studio

The Decisions page edits them, and `elements` ties each one to what it affects. The **Decision records** generator writes one numbered Markdown file each. An element that no decision mentions and nobody can account for is a good place to start asking.
