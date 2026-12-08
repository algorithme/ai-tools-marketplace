# Diagram conventions

Every page uses the same visual language, so a reviewer who has read one visualize-pr page can read
any other. The templates in `assets/diagrams/` show each convention in place; this file explains them
and lists the Mermaid traps that break a render.

## Change colours (one legend for the whole page)

| Mark in the source | Meaning | Drawn as |
|---|---|---|
| `:::added` / `class X added` | introduced by this PR | green box |
| `:::modified` / `class X modified` | exists and this PR changes it | blue box |
| `:::removed` / `class X removed` | deleted by this PR | red dashed box |
| nothing | unchanged, shown for context | neutral box |
| `«new»` `«changed»` `«removed»` at the end of a member, column, message or arrow label | that line changed | green / blue / red (struck through) text |

The page's CSS supplies the colours for light and dark themes, so diagrams never set colours themselves.
`classDef` lines are not needed and `style` lines would break dark mode. The exceptions are sequence
diagrams: they have no box classes, so they wrap new, changed or removed messages in the
semi-transparent `rect rgba(...)` blocks the template gives.

How to apply the marks: on flowcharts (component, use case, activity), put `:::added` right after the
node. On class diagrams, add `class Name:::added` lines at the end. ER and state diagrams take
`class NAME added` lines at the end.

A box is `modified` when its members, columns, states or responsibilities changed, even if only one
line did. Tag that line as well. A box that only moved files is unchanged; say "moved" in the story,
or tag it `«changed»` with "moved from x" if the move matters.

## Size budget

A diagram must be readable on a laptop at a glance: about 15 boxes, 6 sequence participants, 12 states,
and 6 to 8 members per class box at most. When a PR is bigger, zoom rather than cram:

1. The `component` stop shows clusters (modules, services, bounded contexts), not classes.
2. One `class` / `er` / `sequence` stop per cluster or per flow, each within budget.
3. Members: keep the changed ones and those that explain a relation, and end the box with `…`.

Direction: start every diagram `TB` (top to bottom), state machines included: their transition
labels make left-to-right layouts wide. Use `LR` only for a chain of four boxes or fewer. The stop
panel is about 900px wide on a laptop.
A diagram that would shrink below 60% of its size scrolls sideways instead, and `check_render.py`
warns about it. Fix it by switching to `TB`, shortening labels (alias long names in sequence
diagrams), or splitting the diagram into two stops.

Tags colour only their own line. Put `«new»` at the end of the line it marks, such as one member, one
column, one message or one line of a multi-line label. Then the rest of the box stays neutral.

## Schema changes that are not tables or columns

ER diagrams show tables, columns, keys and relations. Triggers, functions, views, indexes on their own,
grants and notification channels have no shape there:

- If the PR also changes tables, add the object as a comment on the table it belongs to, for example
  `uuid id PK "«new» trigger images_after_insert"`.
- If it is the only schema change, show it where it acts. A trigger or `NOTIFY` becomes a participant
  or message in the sequence stop of the flow it serves, and a view or function becomes a box in the
  component stop. Put the migration file in that stop's `files`.

## Choosing between neighbouring kinds

- **class vs er**: class shows types and behaviour (entities, value objects, interfaces, services);
  er shows storage (tables, keys, cardinality, indexes). A migration-only PR is an er stop; a new
  domain type with no table is a class stop.
- **sequence vs activity**: sequence when several components talk (who calls whom, in what order, and
  inside which transaction); activity when one component decides (branches, loops, retries).
- **component vs usecase**: component is how the system is built; usecase is what someone can do with
  it. Use both only when the PR changes both, such as a new endpoint backed by a new worker.
- **state**: only when a status or lifecycle actually changes: a new state, transition or guard, or a
  removed one. Draw the whole machine so the change is visible in context.

## Mermaid traps (each one breaks the render)

- Never use `end`, `call`, `click`, `style`, `class`, `subgraph`, `default`, `graph` or `flowchart` as a
  flowchart node id. Prefer short lowercase ids (`svc`, `db`, `job`) and put the readable name in the label.
- In flowcharts, quote a label that contains `( ) [ ] { } | " : ;` or starts with a digit:
  `svc["IngestService (v2)"]`. Use `<br>` for a line break.
- In class diagrams, generics use tildes (`List~Line~`, `Map~K,V~`), never `< >`. Write stereotypes
  as `<<interface>>` on their own line inside the body. Class names are single words: write
  `class Order_Item["Order.Item"]` for nested or dotted names. Use `~` only for generics, because a
  stray `~` in member text opens a generic.
- In ER diagrams, entity names use letters, digits, `_` and `-`. The attribute type comes first and is one word
  (`varchar`, not `varchar(255)`). Keys are `PK`, `FK`, `UK`, comma-separated. Comments and relation
  labels go in double quotes, and a relation label is required.
- In sequence diagrams, avoid `;` and `#` in message text (write `#35;` for `#`). Every `rect`, `alt`,
  `opt`, `loop` and `par` needs its own `end`.
- In state diagrams, state ids have no spaces: write `state "Waiting for OCR" as waiting`. `[*]` is start and end.
  A transition label starts after the first `:` and must not contain another one: write
  `Session.prepare()`, not `Session::prepare()`.
- Inside a diagram file, put `%%` comments on their own line.
- If `check_render.py` reports a parse error, it names the stop and the line. Fix the source there.
  Don't wrap or simplify the whole diagram to make the error go away.
