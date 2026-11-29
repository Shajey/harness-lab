# ADR-0001: Stack and tooling

- Status: accepted
- Date: 2026-11-29
- Deciders: Shajey, with input from Claude and ChatGPT

## Decision

Python 3.12 or later, managed with `uv`. Tests with `pytest`, lint with `ruff`. No agent framework. The official provider SDK is the only model dependency, added in increment 5. Traces as JSON Lines files and state as plain JSON files with atomic writes. The terminal chat and the web page both call the same kernel; the web page is server-rendered with FastAPI and no JavaScript framework (added in increment 7).

## Why

- The point of the lab is to see the mechanisms. Frameworks hide the loop, the context and the state, which are exactly what we want to study.
- Plain files are readable with any editor, diffable in Git, and easy to explain. SQLite would add atomicity we can get from write-then-rename, at the cost of a tool Shajey would need to open.
- `uv` gives a reproducible environment from one lockfile with one command.

## Alternatives considered

- A framework (LangGraph, OpenAI Agents SDK, Claude Agent SDK): faster to a demo, but conceals the mechanisms. Kept as reading material.
- SQLite for traces: revisit if JSON Lines becomes slow or if we need queries across many runs.
- A JavaScript front end: unnecessary for one user and a chat page.

## What would make us revisit this

Trace files too large to read comfortably, or a need to query across runs that plain files make awkward.
