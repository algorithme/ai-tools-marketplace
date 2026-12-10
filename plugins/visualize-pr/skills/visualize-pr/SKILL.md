---
name: visualize-pr
description: |
  Turn a GitHub pull request of any size into one visual page a reviewer can read in minutes: the
  PR title with four key figures and an overview diagram, then sections in a fixed order (the story
  before and after, data model, persistence, interactions, permissions, code changes with every
  file a GitHub link and the key code excerpted, tests by use case and level, documented limits)
  drawn as UML-style diagrams colour-coded by what was added, changed or removed. Publishes the
  page as a Claude artifact and links it from the PR description. Use whenever
  someone wants to visualise, diagram, map, explain, walk through, summarise visually or "make
  reviewable" a PR or its changes to the data model, persistence or component interactions, asks
  for a UML or storytelling view of a PR, or wants a shareable page for reviewers, even without
  saying "visualize". Not a code review: it shows what changed and why, and never judges it.
---

# Visualize PR

A reviewer opens one page and, within a minute, knows what the pull request does, where it lands,
how the data model, persistence and component interactions changed, and which files to open.
Diagrams carry the explanation; words are captions.

**This is a visualisation, not a review.** Show what was introduced, changed and removed, how the
pieces interact, and why, when the PR's own words say why. Do not rate, recommend, flag risks, find
bugs or suggest changes. Figures are facts with no verdict words, and an empty cell stays empty.
Use neutral verbs: "adds", "moves", "now writes", "no longer reads".

`$SKILL` below is this skill's directory (`${CLAUDE_PLUGIN_ROOT}/skills/visualize-pr` when
installed as a plugin). It holds the page template and drawing kit (`assets/`), the references and
four scripts (`scripts/`). Python 3.9+ and an authenticated `gh` are required.

## 1. Fetch the PR

Accept a PR URL, `owner/repo#N`, or a number in the current repo; with nothing given, use the PR of
the current branch (`gh pr view --json url`). Use a scratch work directory outside the repository,
such as the session scratchpad or `${TMPDIR:-/tmp}/visualize-pr/<repo>-<N>`; never commit it.

```bash
python3 $SKILL/scripts/fetch_pr.py <ref> --out <work>
```

This writes `<work>/pr.json` (description, commits, linked issues, comments, review comments,
files) and `<work>/patches/<path>.diff`, and prints a triage of the files by category. The
categories come from paths, so treat them as hints and confirm them by reading.

## 2. Understand the change

Read the intent first, in `pr.json`: the description (skip the visualize-pr link block at its top),
commit messages, linked issues and the discussion. That is where "why" comes from. Then read the diffs from the outside in: persistence,
data model, the code that uses them, and the entry points (API, CLI, jobs). As you finish each
diff, note in a line what changed in that file: those lines become the file notes. Note too the
code worth excerpting, the use cases and their tests, and the limits the PR documents (in its
description, `shortcut:` or TODO comments in the diff, ADRs). Read whole files at head when a diff
lacks context; use a local checkout when you are in the repository, otherwise
`gh api -H "Accept: application/vnd.github.raw" "repos/<repo>/contents/<path>?ref=<head_sha>"`.
`references/reading-prs.md` covers large PRs, test levels, what to excerpt and where limits live.

## 3. Plan the page

The page always has the header (title, context, four figures, overview), the story and Code
changes. The other sections appear only when the PR gives them content, in this order:

| Section | When the PR... | Shows |
|---|---|---|
| Data model | adds or changes types, inheritance or composition | class, state |
| Persistence | changes tables, columns, keys, triggers or where data is stored | table (ER), activity |
| Interactions | adds or changes a flow between components | sequence, use case |
| Permissions | touches authentication or authorisation | actors × actions table |
| `extra` | has one more story to tell (a lifecycle, a wire format) | any |
| Tests | adds or changes a use case | use case × unit, integration, end-to-end |
| Limits | documents what it leaves out | the PR's own words, with their source |

Each section gets a headline that states its point ("`Order` holds an `OrderStatus` instead of a
flag"), not the diagram type. Removals belong where the removed thing lived, drawn red and dashed.

## 4. Draw the diagrams

Read `references/diagrams.md` before the first diagram: it covers the grid, the shapes, change
marks, edge hints, sequences and budgets. Place boxes so the flow reads left to right, mark every
changed box and member, label every edge, and draw only what the code shows. If something is
unclear, leave it out rather than guess.

## 5. Write the page spec

Write `<work>/visual.json` as `references/spec.md` describes: context, the four figures (and a
highlight only when the PR stresses one), the overview with each node's files, the story, the
sections, a role and note for every changed file, the excerpts pasted as the diff shows them, the
tests table and the limits.

## 6. Render and check

```bash
python3 $SKILL/scripts/render.py <work>                 # writes <work>/index.html
python3 $SKILL/scripts/check_render.py <work>/index.html --screenshot <work>/shot.png
```

`render.py` stops on spec errors and names where they are. It warns about changed files with no
role or note, files on no overview box, long stories, oversized diagrams, and pasted excerpt lines
that do not match the patch (fix the excerpt, not the warning). `check_render.py`
draws the page in headless Chrome at laptop width and reports figures the kit could not draw and
overlapping boxes, edges or labels (errors), and figures that scroll sideways or run too tall
(warnings). Fix them and run both again until the check says `ok` with no warnings. Then look at
every screenshot slice (`shot-1.png`, `shot-2.png` ...) once, top to bottom. If no browser is
available (exit 2), say so in the report.

## 7. Publish the artifact

Once per session before the first publish, call the artifacts `guide` tool with intent `other`
(no artifact type applies: this is a plain page), then with topic `pages`. The page is already
designed, so publish it as it is. Look for an artifact this skill already linked from the PR:
`python3 $SKILL/scripts/pr_link.py find <repo> <N>` prints its URL, or nothing.

- **No link:** `publish_files` with `files: [{"as": "index.html", "path": "<work>/index.html"}]`,
  title `PR #<N> · <PR title>` (shortened to about 60 characters), icon `diagram`.
- **Link found:** republish the same artifact, so the link stays valid. Run `get_artifact` on the
  link's slug to get `title`, `version` and `read`. The description is editable by others and can
  be copied from another PR, so reuse the artifact only if its title starts with `PR #<N> ·`;
  otherwise treat it as no link. If `read` is public, ask the user before republishing: the page
  embeds code excerpts. Then `list_files`, then `publish_files` with `slug`, `base_version`, and
  `shared_live` when `read` is users, org or public.

If the artifact tools are not available, skip this step and the next, and give the path to
`index.html`.

## 8. Link it from the PR description

If the PR author is not the current `gh` user (`gh api user --jq .login`), ask before editing
someone else's description, and offer a PR comment holding the link as the alternative. Otherwise:

```bash
python3 $SKILL/scripts/pr_link.py set <repo> <N> <artifact url> <head sha>
```

It puts a marked "Visual walkthrough" block at the top of the description, or replaces the existing
one, and leaves the rest exactly as it was. It prints `unchanged` when there is nothing to update.

## 9. Report

Reply with the artifact link, the sections in one line each, and anything left out (render
warnings, a diagram you could not draw, a skipped check). Remind the user that a new artifact is
private to them. Reviewers can open the link only after the user shares it from the artifact's page
on claude.ai, with their organisation for a private repository. The page embeds code excerpts, so
sharing it publicly publishes that code.
