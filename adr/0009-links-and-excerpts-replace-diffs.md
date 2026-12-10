# 0009 — Links and pasted excerpts replace embedded diffs in visualize-pr

**Status**: Accepted

## Context

visualize-pr 0.1.0 embedded every diff of up to 400 lines (3 MB in all) so each file could open as
a pop-up. The page review of 2026-12-09 found the pop-ups duplicated GitHub's diff view, made pages
heavy, and published whole changes whenever a page was shared. The hand-built reference instead
links every file and shows short listings of the code that matters, each linked to its exact lines.
This builds on [ADR 0008](./0008-svg-drawing-kit-replaces-mermaid.md), which removed the other
heavy dependency.

## Decision

The page embeds no diff. Every file is a link to `https://github.com/…`: its blob at the head commit,
or the PR's file anchor when the file was removed. Claude pastes excerpts only for code that carries
a rule, a signature or a write, as diff-marked segments with a head-side start line; each excerpt
links to `#L<first>-L<last>` at head. `render.py` refuses excerpts from sensitive or generated
files or from files outside the PR, and test links to sensitive or generated files; a test outside
the PR is linked at head and marked "existing". It warns when a pasted `+` line does not match the
patch at its position, or when GitHub sent no patch to check against.

Rejected: keeping the pop-ups (size, and code published by default); having the renderer cut
excerpts from the patch (the user chose pasted listings, which can skip lines and match the
reference).

## Consequences

### Positive

- Pages are smaller and publish far less code.
- Reviewers read the full change where they already review it, on GitHub.

### Negative / trade-offs

- Pasted code can drift from the PR; the patch comparison is a warning, not a guarantee.
- Excerpts are still code, so a public artifact still publishes some of it.

### Neutral

- Links point at the head commit, so they keep working after the branch moves on.

## Agent guidance

Do not embed patches or whole files in a visualize-pr page. Add code only as excerpts that
`render.py` validates, and keep asking before republishing a public artifact, because the page
embeds code excerpts.
