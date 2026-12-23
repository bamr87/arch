# 0002. Build the studio instead of adopting LikeC4 or Structurizr

- **Status:** accepted
- **Date:** 2026-12-23

## Context

The request is for tools that are generated from code and that generate code. LikeC4 and Structurizr draw a hand-written model well. Their documentation describes finding components in Java code (Structurizr), and exports to other diagram formats (both). It describes neither reading a mixed codebase nor writing schemas, services or infrastructure.

## Options

- Build a small studio around a model of our own.
- Adopt LikeC4 and write the code side around its language.
- Adopt Structurizr and write the code side around its workspace.

## Decision

Build it, and export to Structurizr DSL, PlantUML C4, D2 and Mermaid, so a model can leave at any time.

## Consequences

The fleet maintains a canvas and a layout. In return the design, the schema, the API and the infrastructure come from the same file. Look again if one of those tools starts to read and write code.
