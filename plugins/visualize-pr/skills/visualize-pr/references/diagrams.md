# Drawing with the kit

Every diagram on the page is drawn by `assets/kit.js` from a small JSON spec, so every page reads
the same way. You place the boxes; the kit sizes them from their text, routes the edges, and
reports anything that overlaps. `render.py` checks the spec first and names each mistake.

## Graphs: boxes on a grid

```json
{"kind": "graph",
 "zones": [{"id": "client", "label": "LLM client", "from": [0, 1], "to": [1, 2]}],
 "nodes": [{"id": "gate", "at": [0, 1], "shape": "decision", "label": "Capability\ngate", "change": "new"}],
 "edges": [{"from": "loop", "to": "gate", "label": "LLMRequest", "style": "call"}]}
```

- `at` is `[row, column]`, counted from 0. One node per cell. Columns take the width of their widest
  box, so keep labels short; `\n` breaks a label, and `sub` adds smaller lines (a path, a type).
- Lay the flow out left to right along one row, and put stores, files and side effects in the rows
  below or above. An empty cell between two boxes leaves room for a long edge label.
- `zones` shade a block of cells (`from` top-left, `to` bottom-right) with a label: a module, a
  service, a process, or Before and After in the story figure.

**Shapes:** `box` (a component), `store` (a database, queue or cache), `doc` (a file), `decision`,
`actor`, `usecase`, `state`, `start`, `end` (no label), `class` and `table`.

**Change:** `"change": "new"` fills the box slate, `changed` draws it pale and dashed, `removed`
red and dashed. No `change` means unchanged context. Show only the context a reader needs to place
the change. Name things exactly as the code spells them.

**Class and table boxes** take `stereotype` (`struct`, `enum`, `interface`; tables default to
`table`), `file` (shown in the stereotype line), `fields` and `methods`. End a member line with
`«new»`, `«changed»` or `«removed»`: only that row is tinted, with `+`, `~` or `−` in its margin.
Keep about 8 members per box and end with `…` when you cut.

**Where data lives:** on a class, table or store whose storage the PR changes, add
`"lives": {"disk": "...", "memory": "...", "wire": "...", "logs": "..."}`. Each value is a short
phrase ("orders table", "one request", "JSON in the response", "metadata only"); leave one empty
or leave it out for "not stored". The box opens a pop-over on hover, focus or tap.

## Edges

`style` is `call` (solid, arrow), `reads` (dashed, open arrow), `owns` (composition: diamond at the
owner), `inherits` (hollow triangle) or `error` (red). `change` colours a new or changed edge slate,
and a removed one red and dashed. Label every edge with a verb or the key it uses.

`ends` puts multiplicities at the two ends: `["1", "0..*"]`. Between two tables they are drawn as
crow's feet, and must each be `1`, `0..1`, `1..*` or `0..*`; the line has no arrowhead, so use `owns`
for a foreign key.

**Routing.** Boxes in one row or column are joined straight; diagonal ones with one bend, turning
where no box is in the way. Edges sharing a side of a box spread out, so parallel edges are offset.
When a route would still cross a box, steer it, in grid terms only:

- `"exit": "bottom"` and `"enter": "bottom"` pick the sides (top, bottom, left, right). Both on the
  same side draw a U around whatever lies between.
- `"via": [1, 2]` routes through the centre of an empty cell.

When both one-bend routes would cross a box, the check reports the crossing: move a box or add `via`.

An edge from a node to itself draws a small loop (a state's self-transition).

## Sequences: a list of steps

```json
{"kind": "sequence",
 "lanes": [{"id": "loop", "name": "AgentLoop", "sub": "run()"}, {"id": "gate", "name": "Capability gate", "sub": "require_model_support"}],
 "steps": [{"type": "call", "from": "loop", "to": "gate", "label": "require_model_support", "change": "new"},
           {"type": "alt", "label": "the gate rejects"},
           {"type": "return", "from": "gate", "to": "loop", "label": "Err(…)", "error": true},
           {"type": "else", "label": "accepted"},
           {"type": "self", "from": "loop", "label": "encode parts"},
           {"type": "end"}]}
```

Lane heads take two lines: the component and, in `sub`, the function or type. Steps are `call`,
`return` (dashed), `self`, `note` (over `from`, or `from` to `to`; `\n` breaks lines), and the frames
`alt`, `opt` and `loop`, each closed by `end`, with `else` inside `alt`. Mark only new or changed
messages with `change`, and failures with `"error": true` (red).

## Budgets

- About 15 boxes per diagram, about 7 lanes per sequence; split anything bigger into two figures.
- The overview: at most 3 rows × 6 columns, and 440 px tall at laptop width.
- The story figure: one row, under 220 px tall.

`check_render.py` reports overlaps, figures the kit could not draw, and figures too wide or too
tall. Fix an overlap at its cause: move a box, shorten a label, add an empty cell, or steer the edge
with `exit`, `enter` or `via`.

## Choosing between neighbouring kinds

- **class vs table:** class shows types and behaviour; table shows storage (columns, keys,
  cardinality). A migration-only PR draws tables; a new type with no table draws a class.
- **sequence vs activity:** sequence when several components talk; activity (a graph of `box`,
  `decision`, `start` and `end`) when one component decides.
- **component vs use case:** the overview is how the system is built; a use case graph (`actor`,
  `usecase`) is what someone can do with it. Draw both only when the PR changes both.
- **state:** only when a status or lifecycle changes; draw the whole machine so the change shows.
- Triggers, views, functions and grants have no table shape: show them where they act, as a box in
  the overview or a lane in the sequence of the flow they serve.
