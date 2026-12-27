# 0009. Keep a design of every fleet repository here, linked from the fleet model

- **Status:** accepted
- **Date:** 2026-12-26
- **Affects:** landscape, Model files

## Context

The fleet model says which repositories there are and what they take from each other. What is inside each one was written down nowhere in a form that can be checked, and forty repositories would each have had to add a tool, a file and a CI step first.

## Options

- One folder here with a design per repository, made and compared from a hub checkout.
- A design in each repository, checked by its own CI.
- Designs read from code on demand, and never saved.

## Decision

`models/` holds one design per repository. `archstudio populate models/fleet.arch.yml ~/bamr87` makes the missing ones, links them from the fleet model, and says which no longer match their code. What code cannot say, such as people, trust zones and proposals, is added here by a person or an agent. A repository that wants its design checked on every change takes the file over, and is then compared there.

## Consequences

Every system can be opened from the fleet, and a proposal for a repository is a proposed decision in its design. A design here can be older than the code until somebody runs the command. Only public repositories belong here, because this repository is public.
