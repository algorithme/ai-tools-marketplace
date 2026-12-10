# Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) for the `ai-tools-marketplace` project. An ADR captures a significant architectural choice, the context that motivated it, and the trade-offs accepted.

## Index

| # | Title | Status |
|---|-------|--------|
| [0001](./0001-monorepo-with-relative-paths.md) | Monorepo layout with relative-path plugin sources | Accepted |
| [0002](./0002-versioning-and-releases.md) | Versioning strategy — semver in `plugin.json` | Accepted |
| [0003](./0003-validation-and-ci.md) | Validation authority — `scripts/validate.sh` + best-effort CI | Accepted |
| [0004](./0004-documentation-structure.md) | Documentation structure — modular files over monolithic guides | Accepted |
| [0005](./0005-dual-runtime-grumpy.md) | Shared Grumpy package with separate runtime hooks | Accepted |
| [0006](./0006-ponytail-mode-hooks.md) | Focused Ponytail adapter with conversation-isolated state | Accepted |
| [0007](./0007-grumpy-ponytail-integration.md) | Grumpy coordinates optional Ponytail workflows | Accepted |
| [0008](./0008-svg-drawing-kit-replaces-mermaid.md) | An SVG drawing kit replaces Mermaid in visualize-pr | Accepted |
| [0009](./0009-links-and-excerpts-replace-diffs.md) | Links and pasted excerpts replace embedded diffs in visualize-pr | Accepted |

## When to write an ADR

Write an ADR for any decision that is:
- Hard to reverse (directory layout, naming conventions, schema shape).
- Non-obvious to a future contributor reading the repo cold.
- A trade-off between two reasonable approaches.

You do **not** need an ADR for style preferences, obvious choices, or decisions fully captured in a PR description.

## Template

Copy this into a new file named `NNNN-short-title.md`:

```markdown
# NNNN — Title

**Status**: Proposed | Accepted | Deprecated | Superseded by [XXXX](./XXXX-title.md)

## Context

What is the problem or situation that motivated this decision?

## Decision

What did we decide to do?

## Consequences

### Positive
- …

### Negative / trade-offs
- …

### Neutral
- …
```
