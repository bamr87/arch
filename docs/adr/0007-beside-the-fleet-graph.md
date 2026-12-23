# 0007. Draw the fleet from the hub's registry, and leave the fleet graph to the hub

- **Status:** accepted
- **Date:** 2026-12-23

## Context

The hub already keeps a graph of repositories, workflows, agents and decisions for its own loops.

## Options

- Read the registry and each repository, and keep a design of the fleet here.
- Copy the hub's graph into this repository.

## Decision

`models/fleet.arch.yml` holds repositories and what they take from each other: shared CI, themes, packages, submodules. Workflows, agents and spend stay in the hub.

## Consequences

The two do not compete. Drift names a registered repository that the fleet model lacks.
