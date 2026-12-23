# 0004. Compute the layout once, on the server

- **Status:** accepted
- **Date:** 2026-12-23
- **Affects:** views

## Context

The canvas, the SVG in a README and an agent's answer should show the same picture.

## Options

- One layout in Python, used by the studio, the SVG and the command line.
- A JavaScript layout library in the browser, and another tool for files.

## Decision

`views.py` decides what a view shows and where it goes. The browser draws what it is told. The two places that share a rule for lines, `diagrams.py` and `geometry.ts`, say so.

## Consequences

Pictures can be compared byte for byte in CI. The layout is simple, and a crowded view needs a narrower scope or some dragging.
