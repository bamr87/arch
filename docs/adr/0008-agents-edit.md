# 0008. Let agents do everything a person can, under the same rules

- **Status:** accepted
- **Date:** 2026-12-26
- **Affects:** mcp_server, edit, AI agent

## Context

Agents got read-only tools, and handed YAML to a person who saved it. That made every change a copy and paste, and part of the studio, such as renaming with all references, existed only in the browser.

## Options

- Tools that also create, edit, save and delete models.
- Read-only tools, and a person who saves.
- A separate switch for agents, off by default.

## Decision

MCP has a tool for every route of the API, and a test fails when a new route has none. An agent's save follows the rules of a person's: into the models folder only, only a valid model, and only over the revision it has read. `ARCH_READ_ONLY`, or `archstudio mcp --read-only`, turns writing off. This replaces the read-only tools of the decision on loopback.

## Consequences

A design can be made and kept true in one conversation. Text in code that an agent reads could talk it into a bad save, so saves stay in one folder that git reviews, the open studio shows them at once, and undo takes them back. A deleted file that was never committed is gone.
