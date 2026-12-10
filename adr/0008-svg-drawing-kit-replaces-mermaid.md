# 0008 — An SVG drawing kit replaces Mermaid in visualize-pr

**Status**: Accepted

## Context

visualize-pr 0.1.0 drew its diagrams with Mermaid and sanitised them with DOMPurify, both loaded
from CDNs. The page review of 2026-12-09 compared its output with a hand-drawn reference: Mermaid's
automatic layout produced diagrams too wide to read, and it cannot give a class box a filled header,
tint one member row, or attach a keyboard-reachable pop-over to a box. Those need geometry the page
controls.

## Decision

Ship a small drawing kit, `assets/kit.js`, which `render.py` inlines into every page. Claude places
boxes on grid cells (`at: [row, col]`); edges may add `exit`/`enter` sides and one `via` cell, in grid
units, never pixels. The kit measures text in the browser after the fonts load, sizes the grid,
routes orthogonal edges with at most one bend, and draws sequence diagrams from a step list. It
builds SVG with `createElementNS` and `textContent` only, which replaces DOMPurify. It reports
render errors and overlaps as data attributes that `check_render.py` reads; `render.py` validates
every diagram spec first.

There is no Mermaid fallback. Rejected: Mermaid with restyled CSS (layout stays out of reach);
Mermaid as a fallback (two engines to keep in step); pixel coordinates from Claude (text widths are
unknown when the spec is written); a plain grid without edge hints (crossings with no way out).

## Consequences

### Positive

- Pages load no third-party script; only fonts are fetched.
- Layout is predictable, and overlaps are detected in the page and in Node tests.
- Pop-overs on boxes can meet WCAG 1.4.13.

### Negative / trade-offs

- The repository now owns a layout engine and its bugs.
- Claude places every box; dense graphs need hints or a split.
- Only the shapes the kit draws are available.

### Neutral

- Dark mode recolours the SVG through CSS classes instead of re-rendering.

## Agent guidance

Do not add Mermaid, another diagram library, or any CDN script to visualize-pr pages. Change
`kit.js` and its validation in `render.py` together, with a kit test, and never build kit SVG with
`innerHTML`.
