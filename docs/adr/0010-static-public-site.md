# 0010. Write the public site as static files from the core

- **Status:** proposed
- **Date:** 2026-12-26
- **Affects:** publish, generate, GitHub Pages

## Context

Everybody should be able to read how a repository is built, what it says about itself and why, without an account, an installation or a server. The studio needs a server, and it can write. The fleet's one place for public pages is GitHub Pages, which serves files.

## Options

- Plain HTML, CSS and JSON, written by one Python module.
- The React studio in a read-only mode, over a snapshot of the model.
- Markdown for a Jekyll theme to render.

## Decision

`archstudio site` writes a folder of files: drawings, parts, flows, data, API, documents, graph, decisions, governance, a site map, and the same as JSON and Markdown for agents. Every link is relative, so the folder works at the top of an address, inside another site and from disk. Every page can be read without JavaScript. Style, scripts and font come with it, and only a picture that a document links to is loaded from elsewhere. What only the owner needs stays out: findings about security, the reasons they were accepted, settings, internal documents, drafts, and any file with a secret in it.

## Consequences

Any pipeline can build the site with one Python package, and it is written in seconds. The drawings are the studio's own, from the one layout engine. The site has a style sheet of its own, which a test holds to the studio's colours. It cannot take a Jekyll theme's header, so inside another site it is a part with a link back. The fleet's constitution names one generator for GitHub Pages, and has to allow this one first.
