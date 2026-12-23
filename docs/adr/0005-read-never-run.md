# 0005. Read code, never run it

- **Status:** accepted
- **Date:** 2026-12-23
- **Affects:** extract

## Context

Extracting a model means pointing the tool at a repository, and possibly at somebody else's.

## Options

- Parse files as text and syntax trees.
- Import the application and inspect its routes and models.

## Decision

Extractors parse. Nothing in the code being read is imported, built or executed, and links that leave the folder are not followed.

## Consequences

It is safe on code nobody has reviewed, and needs none of its dependencies. Routes and tables that exist only at run time are not found.
