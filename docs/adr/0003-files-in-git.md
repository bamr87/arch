# 0003. Keep models as YAML files in git, with no database

- **Status:** accepted
- **Date:** 2026-12-23
- **Affects:** store, Model files

## Context

A design should change in the same pull request as the code, and be reviewed the same way.

## Options

- A folder of `*.arch.yml` files.
- A database behind the API, with export.

## Decision

The files are the store. A save keeps the comments, writes in one step, and is refused when the file has changed since it was read.

## Consequences

History, review, branches and backup come from git. There is no live editing by two people, and no query across models beyond reading the files.
