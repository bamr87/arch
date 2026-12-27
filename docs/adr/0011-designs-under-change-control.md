# 0011. Ask for a decision when a change of the design is hard to undo

- **Status:** proposed
- **Date:** 2026-12-26
- **Affects:** changes, CI

## Context

A design in git has a history of lines. It does not say what a change means for others, or why it was made, and a reader of the public site cannot see that anything changed at all.

## Options

- Compare two versions of the model by meaning, and ask for a decision where a change is hard to undo.
- Ask for a decision with every change.
- Leave it to the reviewer.

## Decision

`archstudio changes` sorts a change into what breaks others, what changes the structure, and detail. A new or removed container or outside system, another technology, data or an operation that goes away, a more open zone and a loosened rule need a new or changed decision about those parts. A proposed one is enough to merge, and a person accepts it. This repository's pull requests fail without one. For another repository that is a choice. The public site lists every published change with its decisions.

## Consequences

The reason for a change is written while somebody still knows it. The list is as old as the first published site, because it is kept there and not in git. Filling in what was never described counts as detail, so describing more costs nothing.
