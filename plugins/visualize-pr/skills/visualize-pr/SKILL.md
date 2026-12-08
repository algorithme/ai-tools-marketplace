---
name: visualize-pr
description: |
  Turn a GitHub pull request of any size into a visual guided tour that a human can review: a one-line
  context, then numbered stops with UML diagrams (component, use case, package map, class, ER, sequence,
  state, activity) colour-coded by what was added, changed or removed, with every changed file one click
  away as a diff pop-up. Publishes the page as a Claude artifact and links it from the PR description.
  Use whenever someone wants to visualise, diagram, map, explain, walk through, summarise visually or
  "make reviewable" a PR or its changes to the data model, persistence or component interactions, asks
  for a UML or storytelling view of a PR, or wants a shareable page for reviewers, even without saying
  "visualize". Not a code review: it shows what changed and why, and never judges it.
---

# Visualize PR

A reviewer opens one page and, within a minute, knows what the pull request does, where it lands, how
the data model, persistence and component interactions changed, and which files to open in what order.
Diagrams carry the explanation; words are captions. Think diagram over text.

**This is a visualisation, not a review.** Show what was introduced, changed and removed, how the pieces
interact, and why, when the PR's own words say why. Do not rate, recommend, flag risks, find bugs or
suggest changes: the reviewer forms their own opinion, and a page that pre-judges the PR makes that
harder. Neutral, descriptive verbs: "adds", "moves", "now writes", "no longer reads".

`$SKILL` below is this skill's directory (`${CLAUDE_PLUGIN_ROOT}/skills/visualize-pr` when installed as
a plugin). It holds the page templates (`assets/`), one Mermaid template per diagram kind
(`assets/diagrams/`) and three scripts (`scripts/`). Python 3 and an authenticated `gh` are required.

## 1. Fetch the PR

Accept a PR URL, `owner/repo#N`, or a number in the current repo; with nothing given, use the PR of the
current branch (`gh pr view --json url`). Use a scratch work directory outside the repository, such as
the session scratchpad or `${TMPDIR:-/tmp}/visualize-pr/<repo>-<N>`; never commit these files.

```bash
python3 $SKILL/scripts/fetch_pr.py <ref> --out <work>
```

This writes `<work>/pr.json` (description, commits, linked issues, comments, review comments, files) and
`<work>/patches/<path>.diff`, and prints a triage of the files by category: persistence, model, api, code,
config/ci, docs, test, noise. The categories come from paths, so treat them as hints and confirm them by reading.

## 2. Understand the change

Read the intent first, in `pr.json`: the description, commit messages, linked issues and the discussion.
That is where "why" comes from. Then read the diffs from the outside in: persistence, data model, the
code that uses them, and the entry points (API, CLI, jobs). Tests are useful to confirm behaviour, and
they are not themselves stops. As you finish each diff, jot down in a line what changed in that
file: those lines become the file notes in step 5. Read whole files at head when a diff lacks the
context (a class's other fields, the enum a status belongs to). Use a local checkout when you are in
the repository, otherwise
`gh api -H "Accept: application/vnd.github.raw" "repos/<repo>/contents/<path>?ref=<head_sha>"`.

For large PRs, follow `references/reading-prs.md` (budgets, clustering, parallel readers). It also
lists where data and persistence models live in common stacks.

## 3. Plan the tour

The page is a one- or two-line **context**, then a path of **stops**. Each stop makes one point with one
diagram. Order the stops as a path from the outside in, so each stop sets up the next:

| Stop kind | When the PR... | Template |
|---|---|---|
| `component` | touches more than one module, service or layer (usually the first stop) | `component.mmd` |
| `usecase` | adds, changes or removes something a user or external system can do | `usecase.mmd` |
| `package` | always: generated map of every changed file, nothing to draw | – |
| `class` | changes the data model, adds types, changes inheritance or composition | `class.mmd` |
| `er` | adds or alters tables, columns, keys or indexes (other schema objects: see `references/diagrams.md`) | `er.mmd` |
| `sequence` | adds or changes a flow between components (request, job, event) | `sequence.mmd` |
| `state` | changes a lifecycle: a status enum, a job or connection state | `state.mmd` |
| `activity` | adds or changes an algorithm, decision or pipeline inside one component | `activity.mmd` |

Typical path: component → package → class → er → sequence → state. Skip a kind the PR does not touch;
repeat a kind when the PR has two separate stories (two flows, two bounded contexts). Not counting the package
map, small PRs need 2 or 3 stops, medium ones 3 to 6 and large ones 5 to 9 (sizes in
`references/reading-prs.md`). Removals belong in the stop where the removed thing lived, drawn red and
dashed, so the reader sees what replaced it. If the domain model and the tables are the same thing (ORM
entities mapped one-to-one), one class diagram with `<<entity>>` and the table names can cover both;
use an ER stop when the schema itself changes or differs from the classes.

## 4. Draw the diagrams

Copy the template for each stop from `$SKILL/assets/diagrams/<kind>.mmd` to `<work>/diagrams/NN-<kind>.mmd`
and redraw it for this PR. Every template opens with its conventions as `%%` comments; keep to them so
every page reads the same way. Read `references/diagrams.md` before the first diagram: it covers the
change colours, the size budget and the Mermaid syntax traps.

The essentials:
- Mark every changed box `added`, `modified` or `removed`; unmarked boxes are unchanged context. Show
  only the context a reader needs to place the change (direct neighbours), not the whole system.
- Tag changed members, columns, messages and arrows at the end of their line: `«new»`, `«changed»`,
  `«removed»`. Only that line is coloured, so a box with one new line stays readable.
- Label every arrow with a verb or the key it uses. Draw names exactly as the code spells them.
- At most about 15 boxes or 6 sequence participants per diagram. Split anything bigger into several stops.
- Lay diagrams out top to bottom (`TB`) unless they are short chains. Wide diagrams shrink their text
  or scroll sideways, and the check in step 6 flags them.
- Draw only what the code shows. If something is unclear, leave it out rather than guess.

## 5. Write the tour spec

`<work>/visual.json`:

```json
{
  "context": "One or two lines: what the PR does, and why if the PR says so. `code` spans allowed.",
  "steps": [
    {
      "kind": "class",
      "title": "OCR results become their own entity",
      "story": "One or two sentences that move the story forward from the previous stop.",
      "why": "Optional: the reason, close to the author's own words.",
      "why_source": "Optional: where the reason comes from, e.g. PR description, commit 855f8f8, review comment by @ana",
      "diagram_file": "diagrams/03-class.mmd",
      "files": ["src/ocr/types.rs", "src/ocr/repository.rs"]
    },
    { "kind": "package", "title": "Where the changes land", "story": "..." }
  ],
  "file_notes": {
    "src/ocr/repository.rs": "New module: `upsert_result` inserts or replaces the OCR row of an image.",
    "src/queue/analyze_image.rs": [
      "On success, opens a transaction around `upsert_result` and `set_status_tx`.",
      "The old `set_status(pool)` call on that path is removed."
    ]
  }
}
```

- **title** states the point as a plain headline ("Images reach ready only once OCR is stored"), not the
  diagram type: the kind label is printed above it.
- **story** connects the stop to the previous one in two sentences at most. Do not restate what the
  diagram shows: if it takes a third sentence, the diagram is missing something.
- **why** only when the PR states the reason, in one or two sentences. Sources are the description,
  commits, issues, comments, and the ADRs, plans, docs or code comments the PR itself adds. Never infer
  a motive, even a plausible one. Leave `why` out when no source gives one.
- **files** lists the changed files a reader should open for this stop, in reading order. Each one becomes
  a chip that opens its diff. Exact paths from `pr.json`.
- A `package` stop needs no diagram: the renderer draws the package map. If you leave it out, it is
  appended as the last stop.
- **file_notes** gives every changed file, except generated and lock files, a lean summary of what
  changed in it: one line, or up to three short bullets. Use neutral verbs ("adds", "now calls",
  "removes") and name the types, functions, columns or keys involved. The file's pop-up shows the note
  above its diff, and on its own when the diff is too large to embed. Write each note from the diff
  you read, never from the file name.

## 6. Render and check

```bash
python3 $SKILL/scripts/render.py <work>                 # writes <work>/index.html
python3 $SKILL/scripts/check_render.py <work>/index.html --screenshot <work>/shot.png
```

`render.py` stops on spec errors. It warns about unknown file paths, stories or reasons longer than
two sentences, changed files without a note, and changed files that no stop covers. Use the last list to make sure no meaningful
change is missing from the tour: tests, styles, docs and tooling can stay map-only.

`check_render.py` renders the page in headless Chrome at laptop width. It names each diagram Mermaid
could not draw (error, with the parser's message) and each diagram too wide to read without scrolling
(warning). Fix both and run the two scripts again until the check reports `ok` with no warnings, unless
a diagram truly needs its width. Then look at every screenshot slice (`shot-1.png`, `shot-2.png` ...)
once, top to bottom: a stop you have not looked at is a stop you have not checked. If no browser is
available (exit 2), say so in the report.

## 7. Publish the artifact

Once per session before the first publish, call the artifacts `guide` tool with intent `other` (no
artifact type applies: this is a plain page), then with topic `pages`. The page is already designed,
so publish it as it is. Look for an artifact this skill already linked from the PR:
`python3 $SKILL/scripts/pr_link.py find <repo> <N>` prints its URL, or nothing.

- **No link:** `publish_files` with `files: [{"as": "index.html", "path": "<work>/index.html"}]`, title
  `PR #<N> · <PR title>` (shortened to about 60 characters), icon `diagram`.
- **Link found:** republish the same artifact, so the link stays valid. Run `get_artifact` on the
  link's slug to get `title`, `version` and `read`. The description is editable by others and can be
  copied from another PR, so reuse the artifact only if its title starts with `PR #<N> ·`; otherwise
  treat it as no link. If `read` is public, ask the user before republishing: the page embeds diffs.
  Then `list_files`, then `publish_files` with `slug`, `base_version`, and `shared_live` when `read`
  is users, org or public.

If the artifact tools are not available, skip this step and the next one, and give the user the path to `index.html`.

## 8. Link it from the PR description

If the PR author is not the current `gh` user (`gh api user --jq .login`), ask before editing someone
else's description, and offer a PR comment holding the link as the alternative. Otherwise run:

```bash
python3 $SKILL/scripts/pr_link.py set <repo> <N> <artifact url> <head sha>
```

It puts a marked "Visual walkthrough" block at the top of the description, or replaces the existing
one, and leaves the rest of the description exactly as it was. It prints `unchanged` when a re-run
at the same commit has nothing to update.

## 9. Report

Reply with the artifact link, the stops in one line each, and anything left out (render warnings, a
diagram you could not draw, a skipped check). Remind the user that a new artifact is private to them.
Reviewers can open the link only after the user shares it from the artifact's page on claude.ai, with
their organisation for a private repository. The page embeds diffs, so sharing it publicly publishes code.
