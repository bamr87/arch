# 0013. Keep everything of another owner in one folder of a fork

- **Status:** proposed
- **Date:** 2026-12-26
- **Affects:** config, extract, CI

## Context

An organization wants its own landscape, designs, documents and site. A fork that replaces the models here would be in conflict with every update, and a copy without a common history could not be updated at all. The fleet prefers instances that hold data and take behaviour by reference (hub ADR 0011).

## Options

- A fork that adds one folder, `instance/`, and changes nothing else.
- A fork whose `models/` is replaced by the models of its owner.
- A folder in the owner's `.github` repository, with arch used by reference.

## Decision

`tools/instance.sh` writes the landscape, the designs and the documents of an owner into `instance/`, from the registry in their `.github` repository. Where that folder is, the studio opens it, `tools/check.sh` checks it, and the published site is about it. The workflow uses the arch it comes from, so a fork uses itself.

## Consequences

Updating is a sync without conflicts, as long as nobody changes other files in the fork. The fork also carries the models of this repository's own fleet, which it does not show. An owner who wants no copy of the code can still call the workflow here, without a landscape of their own.
