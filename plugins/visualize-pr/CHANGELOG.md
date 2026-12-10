# Changelog

All notable changes to this plugin will be documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/). Versions follow [semver](https://semver.org/).

## [Unreleased]

## [0.2.0] — 2026-12-10

### Changed
- The page follows the reviewed design: the PR title with four figures (interface changes, code to
  review, tests, dependencies) and the overview in the header, a menu that marks the section in
  view, and full-width sections answering one question each, in a fixed order.
- An SVG drawing kit inlined in the page draws every diagram from a JSON spec: boxes on grid
  cells with optional `exit`, `enter` and `via` hints, sequence diagrams from a step list, class
  and table boxes with tinted member rows, and a "where data lives" pop-over that opens on hover,
  focus or tap (ADR 0008).
- No diff is embedded: every file is a GitHub link, grouped by role, and the overview's components
  reappear as cards listing their files; short pasted excerpts link to their exact lines (ADR 0009).
- The page spec is v2 (`references/spec.md`); `steps`, `diagram_file` and `file_notes` are gone.
- `check_render.py` reports the kit's errors, overlaps, unreachable pop-over boxes, figures that
  scroll and figures that run too tall.

### Added
- Permissions, tests (use case × unit, integration, end-to-end) and limits sections, the latter
  only as the PR documents them; a source line names the diff and commit the page was built from.
- Tests for the kit (Node) and for `render.py` and `check_render.py` (Python), run by `validate.sh`.

### Removed
- Mermaid and DOMPurify, and the diagram templates: the page loads no third-party script, only fonts.
- The diff pop-ups, the package map and the zoom dialog.

## [0.1.0] — 2026-12-06

### Added
- `visualize-pr` skill: guided-tour page of UML diagrams for a GitHub pull request, published as a
  Claude artifact and linked from the PR description.
- Page and section templates, one Mermaid template per diagram kind, and the fetch, render and
  headless render-check scripts.
- Render check flags diagrams too wide to read at laptop width, and slices the full-page screenshot
  into screens; render warns when a stop's story or reason runs past two sentences.
- `pr_link.py` finds and sets the PR description's link block, keeps the rest of the description
  byte for byte, and skips the edit when nothing changed.
- Size warnings count classes, tables or sequence participants (6 at most) instead of raw lines;
  state machines default to top-to-bottom; frontend components get their own triage group.
- Review fixes: renamed secret files are withheld by their old name too; linked issues in other
  repositories are fetched from the right one; stale diffs are cleared on re-fetch; commits come
  from the REST API (more than 100, full subjects); "Full size" keeps change colours; rendered
  diagrams pass through DOMPurify and pop-up links accept only GitHub URLs; a diagram with no
  labels counts as a render error.
- Fetch: a linked issue that cannot be read is skipped with a warning instead of aborting; a file
  moved out of a generated folder keeps its diff (only secrets are judged by their old name).
- A rerun reuses the linked artifact only when its title names this PR, and asks before republishing
  a public one; the render check screenshots the page's measured height instead of a fixed 20,000px.
- File pop-ups open with a short "What changed" note for the file, above its diff.
- Change tags colour only their own line; package folders stay open for PRs of up to 80 files.
- File triage: style files get their own group, `*_tests.rs` count as tests, `resources/` is no
  longer API, and build info files are noise; long commit subjects are rejoined.
