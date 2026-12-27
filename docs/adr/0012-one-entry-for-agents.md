# 0012. Make a repository's brief the first thing an agent reads

- **Status:** proposed
- **Date:** 2026-12-26
- **Affects:** brief, mcp_server, AI agent

## Context

An agent that starts in a repository reads whatever it finds first. The design, the documents, the feature registry and the decisions each answer a part of what it needs, in different places and forms.

## Options

- Two MCP tools over everything a repository says, and the same as files on its public site.
- A hosted MCP server for all repositories.
- A longer AGENTS.md in each repository.

## Decision

`brief_repository` says what a repository is made of, what it does and for whom, what is written about it, and which rules and decisions hold. `look_up` answers one question, or gives one thing in full with what it is tied to. `archstudio mcp --repo .` serves both on the agent's own computer. The public site has the same as `agents.md`, `llms.txt` and `api/v1/*.json`, for an agent that only has the address.

## Consequences

Nothing is hosted, so there is nothing to sign in to and nothing to keep running. An agent works from its own checkout, and sees its own changes. AGENTS.md stays the place for how to work in a repository, and the brief leads to it.
