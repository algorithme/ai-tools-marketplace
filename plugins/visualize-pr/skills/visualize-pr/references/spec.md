# Page spec (`visual.json`)

Claude writes `<work>/visual.json`; `render.py` is its only reader and validator. Errors stop the
render and name where they are (`overview: edge api→db: ...`); warnings go to stderr. Prose fields
take `code` spans. Diagrams use the kit syntax in `diagrams.md`.

| Key | Required | Shape |
|---|---|---|
| `context` | yes | One or two lines under the title: what the PR does, and why if the PR says so. |
| `figures` | yes | `contracts`, `load`, `tests`, `deps`, each `{value, detail}`. |
| `highlight` | no | `{figure, source}`: the one figure the PR's own words stress. |
| `overview` | yes | A graph, at most 3 rows × 6 columns. Nodes list their changed `files`. |
| `story` | yes | `{headline?, caption?, figure, points}`. |
| `data_model`, `persistence`, `interactions` | no | `{headline, figures: [{diagram, caption}]}`. |
| `permissions` | no | `{headline?, actors, actions, cells}`. |
| `extra` | no | The same, plus `name` for the menu: one PR-specific section. |
| `files` | yes | `[{path, role, note}]`. |
| `excerpts` | no | `[{file, title, why, reason, segments, new_file?}]`. |
| `tests` | yes | `[{use_case, change, unit, integration, e2e}]`; may be empty. |
| `limits` | no | `[{text, source, file?, line?}]`. |

## Header figures

Four facts a reviewer weighs, written by Claude from the PR and never computed or rated:

- `contracts`: public interfaces, schemas, APIs or events added, changed or removed.
- `load`: the amount of real code to review (the triage's persistence, model, api, code and ui
  groups), set against everything the PR changes.
- `tests`: how many use cases have tests, and at which levels.
- `deps`: new dependencies and new external calls.

`value` is short (`2`, `~40 lines`, `0`); `detail` says what it counts. Use `highlight` only when
the PR itself stresses a figure, and cite where in `source` (`the PR description`, `commit a1b2c3d`).
Without a source, nothing is highlighted.

## Overview and story

The `overview` shows the components the PR touches and their direct neighbours. It is drawn in the
header and, again, as the architecture map under Code changes: one card per node, listing the
node's `files`. Every changed file except tests, docs and generated files belongs to some node.
These follow the triage's categories: a test module it counts as code (a Rust `tests.rs`) goes on
the box it tests.

`story.figure` is a small graph with two zones labelled `Before` and `After`, one row high.
`story.points` holds up to four one-sentence points `{text, why?, why_source?}`. Give `why` only
when the PR states the reason, and say where in `why_source`.

## Sections

Sections appear in a fixed order, and a section without content is left out: Story, Data model,
Persistence, Interactions, Permissions, the `extra` section, Code changes, Tests, Limits. Each
figure's `caption` says what the figure shows; the reader sees it under the figure.

- `data_model`: class diagrams, plus state diagrams for a changed lifecycle.
- `persistence`: ER diagrams when the schema changes, plus activity diagrams for a changed write path.
- `interactions`: sequence diagrams, plus use case diagrams when what a user can do changes.

Give class and table nodes a `lives` entry when the PR changes where their data is kept.

## Permissions

Only when the PR touches authentication or authorisation. `actors` are `[{name, auth, change?}]`:
who acts and how they prove it ("session cookie", "API key"). `actions` are what they may try.
`cells` hold exactly one `{actor, action, access, change?, was?}` per actor × action, with
`access` and `was` (the access before the PR) each `allowed` or `denied`. For an action the PR
adds, leave `was` out and mark the cell `"change": "new"`.

## Files and excerpts

`files` gives every changed file a `role` (its group in the table, in first-seen order) and a lean
`note`: one line, neutral verbs, the names involved. Generated and lock files are appended on
their own; any other file left out is listed under "Not described", with a warning.

`excerpts` show only code that carries a rule, a signature or a write (`reason`; see
`reading-prs.md`), in no fixed number. Paste each `segment` as the diff shows it, every line
starting with `+`, `-` or a space; `start` is the head-side number of its first line, and `-`
lines don't count. For a new file set `"new_file": true` and paste plain lines. Excerpts come only
from files the PR changes, never from secrets or generated files, and link to their lines at head.
`render.py` compares every `+` line with the patch at that line and warns on a mismatch, or when
GitHub sent no patch to compare with.

## Tests and limits

`tests` has one row per use case the PR adds or changes: `{use_case, change: new|changed, unit,
integration, e2e}`, each level a list of `{name, file, line?}`. Include existing tests that cover the
use case; a file outside the PR is marked "existing" (a test in a file the PR changes reads as part
of the PR, even when the test itself is older). A test in a file the PR removes covers nothing at
head and is an error. Leave a level empty when you found no test:
it reads "none found". The levels are defined in `reading-prs.md`.

`limits` lists only what the PR itself documents as left out or limited, each with its `source`
(the description, a `shortcut:`, TODO or similar marker in the diff, an ADR) and, optionally, the `file`
and `line` it points at.

## Example

```json
{
  "context": "Orders get a `status` instead of a `paid` flag; every change is audited.",
  "figures": {
    "contracts": {"value": "2", "detail": "`OrderStatus` replaces `paid`; one new route"},
    "load": {"value": "~40 lines", "detail": "of code to review, out of 526 changed"},
    "tests": {"value": "3 use cases", "detail": "2 with unit tests, 1 with an integration test"},
    "deps": {"value": "0", "detail": "new dependencies or external calls"}
  },
  "highlight": {"figure": "contracts", "source": "the PR description"},
  "overview": {"kind": "graph", "nodes": [
    {"id": "api", "at": [0, 0], "shape": "box", "label": "Order routes", "change": "changed", "files": ["src/api/routes.py"]},
    {"id": "db", "at": [0, 1], "shape": "store", "label": "orders", "change": "changed", "files": ["migrations/0002.sql"]}],
    "edges": [{"from": "api", "to": "db", "label": "UPDATE + INSERT", "style": "call", "change": "new"}]},
  "story": {"headline": "A paid flag becomes a status with a history",
    "figure": {"kind": "graph", "zones": [
      {"id": "b", "label": "Before", "from": [0, 0], "to": [0, 0]}, {"id": "a", "label": "After", "from": [0, 1], "to": [0, 1]}],
      "nodes": [{"id": "old", "at": [0, 0], "shape": "box", "label": "paid: bool"},
                {"id": "new", "at": [0, 1], "shape": "box", "label": "status: OrderStatus", "change": "new"}]},
    "points": [{"text": "Every status change writes an audit row.", "why": "So the audit never lags.", "why_source": "commit f5e6d7c"}]},
  "files": [{"path": "src/api/routes.py", "role": "API", "note": "New `PATCH /orders/{id}/status` route."}]
}
```
