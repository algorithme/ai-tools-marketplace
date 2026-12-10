# visualize-pr

Turn a GitHub pull request of any size into one page a reviewer can read in minutes: the PR title
with four key figures and an overview diagram, then sections in a fixed order, each answering one
question with diagrams colour-coded by what the PR added, changed or removed. Every changed file is
a GitHub link. The page is published as a Claude artifact and linked at the top of the PR
description.

It is a visualisation, not a review: it shows what changed and, when the PR says so, why. It never
rates the change.

## Install

```bash
claude plugin marketplace add algorithme/ai-tools-marketplace
claude plugin install visualize-pr@olivier-vault
```

Then ask "visualize PR 123" or run `/visualize-pr:visualize-pr <PR URL | owner/repo#N | N>`.

## What the page contains

| Section | Shows | When |
|---|---|---|
| Header | PR title, context, four figures (interface changes, code to review, tests, dependencies), overview diagram | always |
| Story | a before/after figure and up to four one-sentence points, with the PR's own reasons | always |
| Data model | class diagrams; a box can show where its data lives (disk, memory, wire, logs) | types change |
| Persistence | ER diagrams with crow's feet, and the same "where data lives" pop-over | the schema or storage changes |
| Interactions | sequence diagrams drawn from a list of steps | a flow changes |
| Permissions | actors × actions, allowed or denied, with what changed | authentication or authorisation changes |
| PR-specific | one more section the PR needs (a lifecycle, a wire format) | when useful |
| Code changes | the overview's components as cards listing their files, every file by role, and short excerpts of the code that carries a rule, a signature or a write | always |
| Tests | use cases × unit, integration and end-to-end tests, existing ones marked; an empty cell reads "none found" | use cases change |
| Limits | what the PR itself documents as left out, with its source | the PR documents some |

Colours: slate for new, pale dashed slate for changed, red dashed for removed, white for unchanged
context. A changed member or column is tinted on its own row. Error paths are red. One header
figure is highlighted in yellow only when the PR's own words stress it.

## How it works

1. `scripts/fetch_pr.py` pulls the PR, its discussion and per-file patches with `gh`, and triages
   the files.
2. Claude reads the change and writes the page spec (`references/spec.md`), placing each diagram's
   boxes on a grid (`references/diagrams.md`).
3. `scripts/render.py` validates the spec and fills the page template (`assets/page.html`,
   `assets/sections/`). It inlines the drawing kit, `assets/kit.js`, which lays out and draws every
   diagram as SVG in the reader's browser.
4. `scripts/check_render.py` renders the page in headless Chrome and reports figures that failed,
   overlap, scroll sideways or run too tall.
5. Claude publishes the artifact, and `scripts/pr_link.py` adds or refreshes a marked link block in
   the PR description. Running it again on the same PR republishes the same artifact, so the link
   stays valid.

## Requirements

- Claude Code with the claude.ai artifacts connector, for publishing. Without it, you get a local
  `index.html`.
- `gh`, authenticated with access to the repository.
- Python 3.9 or newer.
- Optional: Chrome, Chromium or Edge for the render check (`CHROME=/path` to choose), and Pillow to
  slice its screenshot into screens.
- Viewers' browsers fetch only the Manrope and JetBrains Mono fonts from Google Fonts. The page
  loads no third-party script: the drawing kit is inlined, and builds its diagrams with DOM text
  APIs, so labels are never parsed as markup.

## Privacy and sharing

A new artifact is private to you. Reviewers can open the PR's link only after you share the
artifact from its page on claude.ai. Share it with your organisation for a private repository. The
page embeds no diffs, but it does embed code excerpts and file names, so a public link publishes
them. Files that look like secrets (`.env`, keys, credentials) are never excerpted.

## Compatibility

Claude Code only, because publishing relies on claude.ai artifacts. The scripts and templates work
anywhere Python and `gh` run.

## License

MIT
