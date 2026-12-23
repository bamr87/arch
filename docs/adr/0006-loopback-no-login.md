# 0006. Listen on this computer only, without a sign-in

- **Status:** accepted
- **Date:** 2026-12-23
- **Affects:** app, mcp_server

## Context

The studio writes files in a repository. It is a developer's tool, like an editor.

## Options

- Loopback only, no sign-in.
- Accounts, sessions and roles.

## Decision

It listens on 127.0.0.1, refuses other host names and origins, and reads code only below folders that were named. Agents get read-only tools.

## Consequences

There is no account to manage. Hosting it for others needs a sign-in in front of it first, and `ARCH_READ_ONLY=true` for a public window.
