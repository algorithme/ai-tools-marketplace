# Changelog

All notable changes to this plugin will be documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/). Versions follow [semver](https://semver.org/).

## [Unreleased]

## [0.1.0] — 2026-12-06

### Added
- `visualize-pr` skill: guided-tour page of UML diagrams for a GitHub pull request, published as a
  Claude artifact and linked from the PR description.
- Page and section templates, one Mermaid template per diagram kind, and the fetch, render and
  headless render-check scripts.
- Render check flags diagrams too wide to read at laptop width, and slices the full-page screenshot
  into screens; render warns when a stop's story or reason runs past two sentences.
- File pop-ups open with a short "What changed" note for the file, above its diff.
- Change tags colour only their own line; package folders stay open for PRs of up to 80 files.
- File triage: style files get their own group, `*_tests.rs` count as tests, `resources/` is no
  longer API, and build info files are noise; long commit subjects are rejoined.
