# visualize-pr

Turn a GitHub pull request of any size into one page a reviewer can follow: a one-line context, then a
guided tour of numbered stops, each with a UML diagram colour-coded by what the PR added, changed or
removed. Every changed file opens as a pop-up: a short note on what changed in it, then its diff. The page is published as a Claude artifact and
linked at the top of the PR description.

It is a visualisation, not a review: it shows what changed and, when the PR says so, why. It never
rates the change.

## Install

```bash
claude plugin marketplace add algorithme/ai-tools-marketplace
claude plugin install visualize-pr@olivier-vault
```

Then ask "visualize PR 123" or run `/visualize-pr:visualize-pr <PR URL | owner/repo#N | N>`.

## What the page contains

| Stop | Diagram | Shown when the PR... |
|---|---|---|
| Big picture | UML component diagram | touches several modules, services or layers |
| Capabilities | UML use case diagram | changes what users or external systems can do |
| Where | package map of every changed file (generated) | always |
| Data model | UML class diagram | changes entities, types, inheritance or composition |
| Persistence | ER diagram (crow's foot) | changes tables, columns, keys or migrations |
| Interactions | UML sequence diagram | changes a flow between components |
| Lifecycle | UML state machine | changes a status or lifecycle |
| Logic | UML activity diagram | changes an algorithm or decision flow |

Colours: green added, blue modified, red dashed removed, neutral unchanged context. Members, columns,
messages and arrows carry `«new»`, `«changed»` or `«removed»`.

## How it works

1. `scripts/fetch_pr.py` pulls the PR, its discussion and per-file patches with `gh`, and triages the files.
2. Claude reads the change, plans the tour and draws each diagram from the Mermaid templates in
   `skills/visualize-pr/assets/diagrams/`.
3. `scripts/render.py` fills the page template (`assets/page.html`, `assets/sections/`) from the
   tour spec, generates the package map and embeds diffs of up to 400 lines for the pop-ups.
4. `scripts/check_render.py` renders the page in headless Chrome and reports any diagram that failed
   or is too wide to read at laptop width.
5. Claude publishes the artifact, and `scripts/pr_link.py` adds or refreshes a marked link block in
   the PR description.
   Running it again on the same PR republishes the same artifact, so the link stays valid.

## Requirements

- Claude Code with the claude.ai artifacts connector, for publishing. Without it, you get a local `index.html`.
- `gh`, authenticated with access to the repository.
- Python 3.9 or newer.
- Optional: Chrome, Chromium or Edge for the render check (`CHROME=/path` to choose), and Pillow to
  slice its screenshot into screens.
- Viewers' browsers load Mermaid 12.3.0 from jsDelivr and DOMPurify 3.4.18 from cdnjs, each pinned with a
  subresource-integrity hash. Every rendered diagram passes through DOMPurify before it enters the page.

## Privacy and sharing

A new artifact is private to you. Reviewers can open the PR's link only after you share the artifact
from its page on claude.ai. Share it with your organisation for a private repository: the page embeds
diffs, so a public link publishes that code. Files that look like secrets (`.env`, keys, credentials)
never have their diff embedded.

## Compatibility

Claude Code only, because publishing relies on claude.ai artifacts. The scripts and templates work
anywhere Python and `gh` run.

## License

MIT
