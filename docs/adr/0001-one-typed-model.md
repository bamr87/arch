# 0001. Keep one typed model, and make every picture and file from it

- **Status:** accepted
- **Date:** 2026-12-23
- **Affects:** model

## Context

A drawing says little to a program, and code says little to somebody who wants the whole picture. Two hand-kept copies drift apart.

## Options

- One typed model: extractors write it, people edit it, checks judge it, generators read it.
- A drawing tool with an export per target.
- A folder of converters between existing formats.

## Decision

The model is `arch-model/v1`, defined once in `model.py`. The JSON Schema, the TypeScript types and the reference are generated from there. A picture is a view of the model and holds only what to show and where things were dragged to.

## Consequences

An extractor or a generator is written once and works with all the others. What the model has no word for cannot be drawn. Reading a diagram back gives what the diagram showed and no more.
