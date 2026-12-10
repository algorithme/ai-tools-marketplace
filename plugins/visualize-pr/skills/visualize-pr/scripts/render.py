#!/usr/bin/env python3
"""Render the visualize-pr page.

Usage: render.py <work dir> [--spec visual.json] [--out index.html]

Reads <work>/pr.json (from fetch_pr.py) and the page spec Claude writes (<work>/visual.json by
default; see references/spec.md), validates it, fills assets/page.html and writes
<work>/index.html. Exits 1 on spec errors; prints warnings to stderr. The page embeds no diffs:
every file is a GitHub link, and assets/kit.js is inlined to draw the diagrams.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True  # no __pycache__ inside the installed skill
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_pr import NOISE, SENSITIVE  # noqa: E402  (one definition of noise and secrets)

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SHAPES = {"box", "store", "decision", "doc", "actor", "usecase", "state", "start", "end", "class", "table"}
STYLES = {"call", "reads", "owns", "inherits", "error"}
CHANGES = {"new", "changed", "removed"}
SIDES = {"top", "bottom", "left", "right"}
MULT = {"1", "0..1", "1..*", "0..*"}
LIVES = ("disk", "memory", "wire", "logs")
STEPS = {"call", "return", "self", "note", "alt", "else", "opt", "loop", "end"}
FIGURES = (("contracts", "Interface changes"), ("load", "Code to review"), ("tests", "Tests"),
           ("deps", "Dependencies and calls"))
# Page order: (spec key, element id, menu name, the question the section answers)
SECTIONS = (
    ("story", "story", "Story", "What does this pull request do?"),
    ("data_model", "data-model", "Data model", "Which types does it add or change?"),
    ("persistence", "persistence", "Persistence", "What does it store, and where?"),
    ("interactions", "interactions", "Interactions", "Who calls whom, and in what order?"),
    ("permissions", "permissions", "Permissions", "Who may do what?"),
    ("extra", "specific", None, None),
    ("code", "code", "Code changes", "Where did the code change?"),
    ("tests", "tests", "Tests", "Which use cases are tested, and at what level?"),
    ("limits", "limits", "Limits", "What does the pull request say it leaves out?"),
)
STATUS = {"A": "new", "M": "changed", "D": "removed", "R": "renamed", "C": "copied"}
REASONS = {"rule", "signature", "write"}
LEVELS = (("unit", "Unit"), ("integration", "Integration"), ("e2e", "End-to-end"))


def esc(value):
    return html.escape(str(value), quote=True)


def prose(text):
    """Escape text, then render `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def breakable(text):
    """Escape a path or identifier and let it wrap after / _ . or - rather than mid-word."""
    return re.sub(r"([/_.-])", r"\1<wbr>", esc(text))


def plain(text):
    return re.sub(r"`([^`]*)`", r"\1", str(text or ""))


def sentence_count(text):
    """Rough count of sentences in prose; `code` spans are ignored."""
    stripped = re.sub(r"`[^`]*`", "x", text or "").strip()
    return len(re.findall(r"[.!?](?=\s|$)", stripped)) or (1 if stripped else 0)


def template(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def fill(tpl, **values):
    def sub(m):
        if m.group(1) not in values:
            raise KeyError(f"template placeholder {m.group(0)} has no value")
        return str(values[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", sub, tpl)


def text_ok(value):
    return isinstance(value, str) and bool(value.strip())


def one_of(value, options, optional=False):
    """Spec membership: a value of the wrong type (a list, say) is simply not one of the options."""
    return (optional and value is None) or (isinstance(value, str) and value in options)


def as_list(obj, key, where, err):
    """The optional list obj[key], or [] after reporting it when it is set to anything but a list."""
    value = obj.get(key)
    if value is None or isinstance(value, list):
        return value or []
    err(f"{where + ': ' if where else ''}`{key}` must be a list.")
    return []


def is_github(url):
    return isinstance(url, str) and url.startswith("https://github.com/")


def blob(pr, path, line=None):
    return f"https://github.com/{pr['repo']}/blob/{pr['head_sha']}/{quote(path)}" + (f"#L{line}" if line else "")


def file_link(pr, f):
    """A removed file opens in the pull request; any other file at the head commit."""
    if f["status"] == "D":
        return f"{pr['url']}/files#diff-{hashlib.sha256(f['path'].encode()).hexdigest()}"
    return f.get("blob_url") or blob(pr, f["path"])


# ── validation ────────────────────────────────────────────────────────────────

def validate_graph(g, where, err, warn):
    """Check a kit graph; return {(row, col): node id} for the cells it uses."""
    if not isinstance(g, dict) or g.get("kind", "graph") != "graph":
        err(f'{where}: must be a graph ("kind": "graph").')
        return {}
    nodes, cells, ids = g.get("nodes"), {}, set()
    if not isinstance(nodes, list) or not nodes:
        err(f"{where}: `nodes` must list at least one node.")
        return {}
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or not text_ok(n.get("id")):
            err(f"{where}: node {i + 1} needs an `id`.")
            continue
        at = f"{where}: node {n['id']}"
        if n["id"] in ids:
            err(f"{at}: the id is used twice.")
        ids.add(n["id"])
        pos = n.get("at")
        if not (isinstance(pos, list) and len(pos) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in pos)):
            err(f"{at}: `at` must be [row, column], two whole numbers from 0.")
        elif tuple(pos) in cells:
            err(f"{at}: cell {pos} already holds {cells[tuple(pos)]}.")
        else:
            cells[tuple(pos)] = n["id"]
        if not one_of(n.get("shape"), SHAPES):
            err(f"{at}: `shape` must be one of {', '.join(sorted(SHAPES))}.")
        if n.get("shape") not in ("start", "end") and not text_ok(n.get("label")):
            err(f"{at}: `label` is required.")
        if not one_of(n.get("change"), CHANGES, optional=True):
            err(f"{at}: `change` must be new, changed or removed (leave it out for context).")
        for key in ("fields", "methods", "files"):
            if key in n and not (isinstance(n[key], list) and all(isinstance(v, str) for v in n[key])):
                err(f"{at}: `{key}` must be a list of strings.")
        if "sub" in n and not (isinstance(n["sub"], str) or (isinstance(n["sub"], list) and all(isinstance(v, str) for v in n["sub"]))):
            err(f"{at}: `sub` must be a string or a list of strings.")
        lives = n.get("lives")
        if lives is not None and not (isinstance(lives, dict) and set(lives) <= set(LIVES)
                                      and all(isinstance(v, str) for v in lives.values())):
            err(f"{at}: `lives` takes short strings for {', '.join(LIVES)}.")
    if len(nodes) > 15:
        warn(f"{where}: {len(nodes)} boxes; keep a diagram to about 15, or split it.")
    zoned, clashes = {}, set()  # cell -> zone label: zones may not share a cell
    for z in as_list(g, "zones", where, err):
        ok = isinstance(z, dict) and text_ok(z.get("label")) and all(
            isinstance(z.get(k), list) and len(z[k]) == 2 and all(isinstance(v, int) and v >= 0 for v in z[k])
            for k in ("from", "to"))
        if not ok or z["from"][0] > z["to"][0] or z["from"][1] > z["to"][1]:
            err(f"{where}: zone {z.get('id') if isinstance(z, dict) else z}: needs a `label` and `from`/`to` "
                "cells with `from` above and left of `to`.")
            continue
        for r in range(z["from"][0], z["to"][0] + 1):
            for c in range(z["from"][1], z["to"][1] + 1):
                if (r, c) in zoned and (zoned[(r, c)], z["label"]) not in clashes:
                    clashes.add((zoned[(r, c)], z["label"]))
                    err(f"{where}: zones {zoned[(r, c)]} and {z['label']} both cover cell [{r}, {c}]; zones may not overlap.")
                zoned[(r, c)] = z["label"]
    shapes = {n["id"]: n.get("shape") for n in nodes if isinstance(n, dict) and text_ok(n.get("id"))}
    for e in as_list(g, "edges", where, err):
        if not isinstance(e, dict):
            err(f"{where}: every edge must be an object.")
            continue
        at = f"{where}: edge {e.get('from')}→{e.get('to')}"
        for key in ("from", "to"):
            if not one_of(e.get(key), ids):
                err(f"{at}: `{key}` names no node of this diagram.")
        if not one_of(e.get("style"), STYLES):
            err(f"{at}: `style` must be one of {', '.join(sorted(STYLES))}.")
        for key in ("exit", "enter"):
            if key in e and not one_of(e[key], SIDES):
                err(f"{at}: `{key}` must be top, bottom, left or right.")
        if not one_of(e.get("change"), CHANGES, optional=True):
            err(f"{at}: `change` must be new, changed or removed.")
        if "via" in e:
            via = e["via"]
            if not (isinstance(via, list) and len(via) == 2 and all(isinstance(v, int) and v >= 0 for v in via)):
                err(f"{at}: `via` must be one [row, column] cell.")
            elif tuple(via) in cells:
                err(f"{at}: `via` cell {via} holds {cells[tuple(via)]}; it must be empty.")
        ends = e.get("ends")
        if ends is not None:
            if not (isinstance(ends, list) and len(ends) <= 2 and all(isinstance(v, str) for v in ends)):
                err(f"{at}: `ends` takes up to two strings, one per end.")
            elif all(one_of(e.get(k), shapes) and shapes[e[k]] == "table" for k in ("from", "to")) and not set(ends) <= MULT | {""}:
                err(f"{at}: between tables, `ends` are one of {', '.join(sorted(MULT))}.")
    return cells


def validate_sequence(s, where, err, warn):
    lanes = s.get("lanes")
    if not isinstance(lanes, list) or not lanes or not all(isinstance(l, dict) and text_ok(l.get("id")) and text_ok(l.get("name")) for l in lanes):
        err(f"{where}: `lanes` must list lanes with an `id` and a `name`.")
        return
    ids = [l["id"] for l in lanes]
    if len(set(ids)) != len(ids):
        err(f"{where}: a lane id is used twice.")
    if len(lanes) > 7:
        warn(f"{where}: {len(lanes)} lanes; keep a sequence to about 7, or split it.")
    frames = []  # open frames: [type, steps inside]
    steps = s.get("steps")
    if not isinstance(steps, list) or not steps:
        err(f"{where}: `steps` must list at least one step.")
        return
    for i, st in enumerate(steps, 1):
        kind = st.get("type") if isinstance(st, dict) else None
        at = f"{where}: step {i} ({kind})"
        if not one_of(kind, STEPS):
            err(f"{where}: step {i}: `type` must be one of {', '.join(sorted(STEPS))}.")
            continue
        if kind in ("call", "return", "self", "note"):
            if st.get("from") not in ids:
                err(f"{at}: `from` names no lane.")
            if kind in ("call", "return") and st.get("to") not in ids:
                err(f"{at}: `to` names no lane.")
            if kind in ("call", "return") and st.get("from") == st.get("to"):
                err(f"{at}: a message to its own lane is a `self` step.")
            if kind == "note" and "to" in st and st["to"] not in ids:
                err(f"{at}: `to` names no lane.")
            if not text_ok(st.get("label")):
                err(f"{at}: `label` is required.")
            if frames:
                frames[-1][1] += 1
        elif kind in ("alt", "opt", "loop"):
            frames.append([kind, 0])
        elif kind == "else":
            if not frames or frames[-1][0] != "alt":
                err(f"{at}: `else` belongs inside an alt frame.")
            if not text_ok(st.get("label")):
                err(f"{at}: `label` is required: the condition of the other branch.")
        elif kind == "end":
            if not frames:
                err(f"{at}: `end` closes no frame.")
                continue
            if not frames.pop()[1]:
                err(f"{at}: the frame it closes holds no step.")
            elif frames:
                frames[-1][1] += 1
    if frames:
        err(f"{where}: {len(frames)} frame(s) are not closed with `end`.")


def validate_diagram(d, where, err, warn):
    if isinstance(d, dict) and d.get("kind") == "sequence":
        validate_sequence(d, where, err, warn)
    else:
        validate_graph(d, where, err, warn)


def head_lines(patch):
    """Map each head-side line number of a patch to its line ('+' added or ' ' context)."""
    out, n = {}, 0
    for line in patch.split("\n") if patch else ():
        hunk = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
        if hunk:
            n = int(hunk.group(1))
        elif not line.startswith(("-", "\\")):
            out[n] = line or " "
            n += 1
    return out


def segment_lines(seg):
    """A segment's pasted lines; a trailing newline adds no line."""
    lines = seg["code"].split("\n")
    return lines[:-1] if len(lines) > 1 and lines[-1] == "" else lines


def excerpt_lines(x):
    """[(head line number or None for a removed line, marker, code)] over all segments, in order."""
    out = []
    for seg in x["segments"]:
        n = seg["start"]
        for line in segment_lines(seg):
            mark, code = ("+", line) if x.get("new_file") else (line[:1] or " ", line[1:])
            out.append((None if mark == "-" else n, mark, code))
            n += mark != "-"
    return out


def private(path, f=None):
    """Sensitive or generated: never excerpted, never a test link."""
    if SENSITIVE.search(path) or (f and f.get("sensitive")):
        return "may hold secrets"
    if NOISE.search(path) or (f and f.get("category") == "noise"):
        return "is generated or a lock file"
    return None


def validate_extras(spec, pr, err, warn):
    """Permissions, excerpts, tests and limits."""
    files = {f["path"]: f for f in pr["files"]}
    perm = spec.get("permissions")
    if perm is not None:
        raw = perm.get("actors") if isinstance(perm, dict) else None
        actors = [a.get("name") for a in raw] if isinstance(raw, list) and all(isinstance(a, dict) for a in raw) else []
        actions = perm.get("actions") if isinstance(perm, dict) else None
        if not actors or not all(text_ok(a.get("name")) and text_ok(a.get("auth")) and one_of(a.get("change"), CHANGES, optional=True)
                                 for a in raw) or not isinstance(actions, list) or not actions \
                or not all(text_ok(a) for a in actions):
            err("permissions: needs `actors` (each with a `name`, an `auth` and an optional `change`) and `actions`.")
        else:
            seen = {}
            for c in as_list(perm, "cells", "permissions", err):
                key = (c.get("actor"), c.get("action")) if isinstance(c, dict) else (None, None)
                if not (one_of(key[0], actors) and one_of(key[1], actions)):
                    err(f"permissions: cell {key[0]} × {key[1]} names an unknown actor or action.")
                    continue
                elif c.get("access") not in ("allowed", "denied") or c.get("was") not in ("allowed", "denied", None) \
                        or not one_of(c.get("change"), CHANGES, optional=True):
                    err(f"permissions: cell {key[0]} × {key[1]}: `access` and `was` are allowed or denied; "
                        "`change` is new, changed or removed.")
                seen[key] = seen.get(key, 0) + 1
            for actor in actors:
                for action in actions:
                    if seen.get((actor, action)) != 1:
                        err(f"permissions: {actor} × {action} needs exactly one cell.")

    for i, x in enumerate(as_list(spec, "excerpts", None, err), 1):
        where = f"excerpts: {x.get('title') or i}" if isinstance(x, dict) else f"excerpts: {i}"
        if not isinstance(x, dict) or not all(text_ok(x.get(k)) for k in ("file", "title", "why")):
            err(f"{where}: needs a `file`, a `title` and a `why`.")
            continue
        f = files.get(x["file"])
        if not f:
            err(f"{where}: {x['file']} is not changed by this PR; excerpt only changed files.")
            continue
        if private(x["file"], f):
            err(f"{where}: {x['file']} {private(x['file'], f)}; it is never excerpted.")
            continue
        if f["status"] == "D":
            err(f"{where}: {x['file']} is removed; excerpt the code that replaces it.")
            continue
        if not one_of(x.get("reason"), REASONS):
            err(f"{where}: `reason` must be rule, signature or write.")
        segs = x.get("segments")
        if not isinstance(segs, list) or not segs or not all(
                isinstance(s, dict) and isinstance(s.get("start"), int) and s["start"] >= 1 and text_ok(s.get("code"))
                for s in segs):
            err(f"{where}: `segments` must list {{start, code}} with a head line number from 1.")
            continue
        if not x.get("new_file") and any(line[:1] not in ("+", "-", " ", "") for s in segs for line in segment_lines(s)):
            err(f"{where}: each line starts with +, - or a space (or set `new_file`).")
            continue
        if all(n is None for n, _, _ in excerpt_lines(x)):
            err(f"{where}: needs at least one line that exists at head, to link to.")
            continue
        patch = head_lines(f.get("patch"))
        if not patch:
            warn(f"{where}: unverified: GitHub sent no patch for {x['file']} to compare the excerpt with.")
            continue
        wrong = [(n, code) for n, mark, code in excerpt_lines(x) if mark == "+" and patch.get(n) != "+" + code]
        if wrong:
            n, code = wrong[0]
            found = [m for m, line in patch.items() if line == "+" + code]
            hint = f" The patch has that line at {found[0]}: check `start`." if len(found) == 1 else ""
            warn(f"{where}: {len(wrong)} added line(s) differ from the patch, the first at line {n}.{hint}")

    tests = spec.get("tests")
    if not isinstance(tests, list):
        err("`tests` is required: a list of use cases with their unit, integration and e2e tests (it may be empty).")
        tests = []
    for i, t in enumerate(tests, 1):
        if not isinstance(t, dict) or not text_ok(t.get("use_case")):
            err(f"tests: row {i} needs a `use_case`.")
            continue
        where = f"tests: {t['use_case']}"
        if t.get("change") not in ("new", "changed"):
            err(f"{where}: `change` must be new or changed.")
        for level, _ in LEVELS:
            for item in as_list(t, level, where, err):
                if not isinstance(item, dict) or not text_ok(item.get("name")) or not text_ok(item.get("file")):
                    err(f"{where}: each {level} test needs a `name` and a `file`.")
                elif private(item["file"], files.get(item["file"])):
                    err(f"{where}: {item['file']} {private(item['file'], files.get(item['file']))}; no test link points at it.")
                elif files.get(item["file"], {}).get("status") == "D":
                    err(f"{where}: {item['file']} is removed by this PR; list the test that replaces it.")
                elif "line" in item and not (isinstance(item["line"], int) and item["line"] >= 1):
                    err(f"{where}: `line` of {item['name']} must be a line number from 1.")

    for i, lim in enumerate(as_list(spec, "limits", None, err), 1):
        if not isinstance(lim, dict) or not text_ok(lim.get("text")) or not text_ok(lim.get("source")):
            err(f"limits: entry {i} needs a `text` and the `source` in the PR that documents it.")
        elif ("file" in lim and not text_ok(lim["file"])) or ("line" in lim and not (
                "file" in lim and isinstance(lim["line"], int) and not isinstance(lim["line"], bool) and lim["line"] >= 1)):
            err(f"limits: entry {i}: `file` is a path, and `line` a line number from 1 in that file.")


def validate(spec, pr):
    """Return (errors, warnings) for a page spec against pr.json. Errors stop the render."""
    errors, warnings = [], []
    err, warn = errors.append, warnings.append
    files = {f["path"]: f for f in pr["files"]}

    context = spec.get("context")
    if not text_ok(context):
        err("`context` is required: one or two lines on what the PR does and why.")
    elif len(context) > 320:
        warn(f"`context` is {len(context)} characters; keep it to one or two lines.")

    overview_files = set()
    if "overview" not in spec:
        err("`overview` is required: the graph of components this PR touches.")
    else:
        cells = validate_graph(spec["overview"], "overview", err, warn)
        if cells and (max(r for r, _ in cells) > 2 or max(c for _, c in cells) > 5):
            warn("overview: keep it to 3 rows and 6 columns so it fits the header.")
        nodes = spec["overview"].get("nodes") if isinstance(spec["overview"], dict) else None
        for n in nodes if isinstance(nodes, list) else []:  # validate_graph reported any wrong type
            for path in (n.get("files") or []) if isinstance(n, dict) and isinstance(n.get("files"), list) else []:
                if not isinstance(path, str):
                    continue
                if path in files:
                    overview_files.add(path)
                else:
                    warn(f"overview: node {n.get('id')} lists {path}, which this PR does not change (left out).")

    figures = spec.get("figures")
    if not isinstance(figures, dict):
        err("`figures` is required: contracts, load, tests and deps, each {value, detail}.")
    else:
        for key, _ in FIGURES:
            f = figures.get(key)
            if not (isinstance(f, dict) and text_ok(f.get("value")) and text_ok(f.get("detail"))):
                err(f"figures.{key}: needs a `value` and a `detail`.")
    hl = spec.get("highlight")
    if hl is not None:
        if not isinstance(hl, dict) or not one_of(hl.get("figure"), dict(FIGURES)):
            err("highlight: `figure` must be contracts, load, tests or deps.")
        elif not text_ok(hl.get("source")):
            warn("highlight: no `source` from the PR, so no figure is highlighted.")

    story = spec.get("story")
    if not isinstance(story, dict) or "figure" not in story:
        err("`story` is required: a before/after `figure` and up to four `points`.")
    else:
        validate_graph(story["figure"], "story.figure", err, warn)
        figure_zones = story["figure"].get("zones") if isinstance(story["figure"], dict) else None
        zones = ({z["label"] for z in figure_zones if isinstance(z, dict) and text_ok(z.get("label"))}
                 if isinstance(figure_zones, list) else set())
        if not {"Before", "After"} <= zones:
            warn("story.figure: draw it as two zones labelled Before and After.")
        points = as_list(story, "points", "story", err)
        if len(points) > 4:
            warn(f"story: {len(points)} points; keep it to four.")
        for i, p in enumerate(points, 1):
            if not isinstance(p, dict) or not text_ok(p.get("text")):
                err(f"story: point {i} needs a `text`.")
                continue
            if sentence_count(p["text"]) > 1:
                warn(f"story: point {i} runs past one sentence.")
            if text_ok(p.get("why")) and not text_ok(p.get("why_source")):
                warn(f"story: point {i} gives a `why` with no `why_source`; quote where the PR says it.")

    validate_extras(spec, pr, err, warn)
    for key, _, _, _ in SECTIONS:
        if key in ("story", "code", "permissions", "tests", "limits") or spec.get(key) is None:
            continue
        sec, where = spec[key], key
        if not isinstance(sec, dict) or not text_ok(sec.get("headline")):
            err(f"{where}: needs a `headline` and `figures`.")
            continue
        if key == "extra" and not text_ok(sec.get("name")):
            err("extra: needs a `name` for the menu.")
        figs = sec.get("figures")
        if not isinstance(figs, list) or not figs:
            err(f"{where}: `figures` must list at least one {{diagram, caption}}.")
            continue
        for i, f in enumerate(figs, 1):
            if not isinstance(f, dict) or "diagram" not in f:
                err(f"{where}: figure {i} needs a `diagram`.")
            else:
                validate_diagram(f["diagram"], f"{where} figure {i}", err, warn)

    listed = set()
    for i, entry in enumerate(as_list(spec, "files", None, err), 1):
        if not isinstance(entry, dict) or not all(text_ok(entry.get(k)) for k in ("path", "role", "note")):
            err(f"files: entry {i} needs a `path`, a `role` and a `note`.")
        elif entry["path"] not in files:
            warn(f"files: {entry['path']} is not changed by this PR (left out).")
        else:
            listed.add(entry["path"])
    unlisted = [f["path"] for f in pr["files"] if f["path"] not in listed and f["category"] != "noise"]
    if unlisted:
        warn(f"files: {len(unlisted)} changed files have no role or note (listed under \"Not described\"): "
             + ", ".join(unlisted[:20]) + (" …" if len(unlisted) > 20 else ""))
    off_map = [f["path"] for f in pr["files"]
               if f["path"] not in overview_files and f["category"] not in ("noise", "test", "docs")]
    if off_map:
        warn("overview: changed files on no overview box (add them to a node's `files`): " + ", ".join(off_map[:20])
             + (" …" if len(off_map) > 20 else ""))

    if not is_github(pr.get("url")):
        err("pr.json: `url` is not a https://github.com/ link.")
    for f in pr["files"]:
        if f.get("blob_url") and not is_github(f["blob_url"]):
            err(f"pr.json: {f['path']}: `blob_url` is not a https://github.com/ link.")
    return errors, warnings


# ── page builders ─────────────────────────────────────────────────────────────

def kit_figure(diagram, caption, fig_id, label=None):
    """A figure the kit draws: its spec travels as JSON, with < escaped so it cannot end the script."""
    data = json.dumps(diagram, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    name = label or plain(caption) or "Diagram"
    return (f'<figure class="kit-fig" id="{fig_id}" data-kit data-label="{esc(name)}">'
            f'<div class="kit-canvas"></div><script type="application/json" class="kit-spec">{data}</script>'
            + (f"<figcaption>{prose(caption)}</figcaption>" if text_ok(caption) else "") + "</figure>")


def header_figures(spec):
    hl = spec.get("highlight") or {}
    top = hl.get("figure") if text_ok(hl.get("source")) else None
    out = []
    for key, name in FIGURES:
        f = spec["figures"][key]
        source = f'<small>Stressed in {prose(hl["source"])}</small>' if key == top else ""
        out.append(f'<div class="kf{" top" if key == top else ""}"><p class="kn">{name}</p>'
                   f'<b>{esc(f["value"])}</b><span>{prose(f["detail"])}</span>{source}</div>')
    return "".join(out)


def story(spec):
    s = spec["story"]
    beats = []
    for p in s.get("points") or []:
        why = ""
        if text_ok(p.get("why")):
            source = f' <span class="src">({prose(p["why_source"])})</span>' if text_ok(p.get("why_source")) else ""
            why = f'<p class="why"><b>Why</b> {prose(p["why"])}{source}</p>'
        beats.append(f'<div class="beat"><p>{prose(p["text"])}</p>{why}</div>')
    return (kit_figure(s["figure"], s.get("caption"), "fig-story", "Before and after this pull request")
            + (f'<div class="beats">{"".join(beats)}</div>' if beats else ""))


def diagram_section(sec, sid):
    return "".join(kit_figure(f["diagram"], f.get("caption"), f"fig-{sid}-{i}") for i, f in enumerate(sec["figures"], 1))


def short_names(paths):
    """Each path's shortest tail of folders that no other path in the list shares."""
    out = []
    for path in paths:
        parts, k = path.split("/"), 1
        while k < len(parts) and sum(("/" + p).endswith("/" + "/".join(parts[-k:])) for p in paths) > 1:
            k += 1
        out.append("/".join(parts[-k:]))
    return out


def code_changes(spec, pr):
    files = {f["path"]: f for f in pr["files"]}
    nodes = spec["overview"]["nodes"]
    # the cards keep the overview's layout without its empty rows and columns
    row = {r: i + 1 for i, r in enumerate(sorted({n["at"][0] for n in nodes}))}
    col = {c: i + 1 for i, c in enumerate(sorted({n["at"][1] for n in nodes}))}
    cards = []
    for n in nodes:
        mine = [files[p] for p in n.get("files") or [] if p in files]
        names = short_names([f["path"] for f in mine])
        rows = "".join(f'<li><a href="{esc(file_link(pr, f))}">{breakable(name)}</a>'
                       f'<span class="num"><span class="p">+{f["additions"]}</span> <span class="m">−{f["deletions"]}</span></span></li>'
                       for f, name in zip(mine, names))
        tag = f'<span class="tag {n["change"]}">{n["change"]}</span>' if n.get("change") else ""
        name = plain(n.get("label") or "").replace("\n", " ")
        cards.append(f'<div class="card c-{n.get("change") or "ctx"}" style="grid-row:{row[n["at"][0]]};grid-column:{col[n["at"][1]]}">'
                     f'<p class="cn">{esc(name)}{tag}</p>' + (f"<ul>{rows}</ul>" if rows else '<p class="none">no changed files</p>') + "</div>")
    amap = f'<div class="amap" style="--cols:{len(col)}">{"".join(cards)}</div>'

    groups, seen = {}, set()
    for entry in spec.get("files") or []:
        if entry["path"] in files and entry["path"] not in seen:
            seen.add(entry["path"])
            groups.setdefault(entry["role"], []).append((files[entry["path"]], entry["note"]))
    for f in pr["files"]:
        if f["path"] not in seen:
            groups.setdefault("Generated and lock files" if f["category"] == "noise" else "Not described", []).append((f, ""))
    biggest = max((f["additions"] + f["deletions"] for f in pr["files"]), default=1) or 1
    rows = []
    for role, entries in groups.items():
        rows.append(f'<p class="grp">{esc(role)}</p>')
        for f, note in entries:
            word = STATUS.get(f["status"], "changed")
            was = f' <span class="was">was {esc(f["previous_path"])}</span>' if f.get("previous_path") else ""
            add, dele = 100 * f["additions"] / biggest, 100 * f["deletions"] / biggest
            rows.append(f'<div class="fr"><span class="tag {word}">{word}</span><a href="{esc(file_link(pr, f))}">{esc(f["path"])}</a>'
                        f'<span class="what">{prose(note)}{was}</span>'
                        f'<span class="num"><span class="p">+{f["additions"]}</span> <span class="m">−{f["deletions"]}</span></span>'
                        f'<span class="bar" aria-hidden="true"><i class="p" style="width:{add:.1f}%"></i><i class="m" style="width:{dele:.1f}%"></i></span></div>')
    sub = (f'<p class="sub">{len(pr["files"])} files. Each path opens on GitHub at the head commit, '
           f'<code>{esc(pr["head_sha"][:7])}</code>; a removed file opens in the pull request.</p>')
    return (f'<h3>Where each component changed</h3>{amap}<h3>Every file, by role</h3>{sub}'
            f'<div class="files">{"".join(rows)}</div>' + excerpts(spec, pr))


def excerpts(spec, pr):
    """Code worth reading, as pasted: each listing links to its exact lines at head."""
    if not spec.get("excerpts"):
        return ""
    files = {f["path"]: f for f in pr["files"]}
    items = []
    for x in spec["excerpts"]:
        lines, rows, last_seg = excerpt_lines(x), [], 0
        numbers = [n for n, _, _ in lines if n is not None]
        first, last = min(numbers), max(numbers)
        anchor = f"#L{first}" if first == last else f"#L{first}-L{last}"
        for i, seg in enumerate(x["segments"]):
            if i:
                rows.append('<div class="gap" aria-hidden="true">⋯</div>')
            for n, mark, code in lines[last_seg:last_seg + len(segment_lines(seg))]:
                cls = "" if x.get("new_file") else {"+": " a", "-": " d"}.get(mark, "")
                sign = "" if x.get("new_file") else {"+": "+", "-": "−"}.get(mark, "")
                rows.append(f'<div class="ln{cls}"><i>{n or ""}</i><b>{sign}</b><span>{esc(code) or " "}</span></div>')
            last_seg += len(segment_lines(seg))
        span = f"{first}" if first == last else f"{first}–{last}"
        items.append(f'<article class="hot"><div><h4>{prose(x["title"])}</h4><p>{prose(x["why"])}</p>'
                     f'<span class="tag reason">{esc(x["reason"])}</span></div><div class="lst">'
                     f'<p class="lsth"><a href="{esc(file_link(pr, files[x["file"]]) + anchor)}">{esc(x["file"])}:{span} ↗</a></p>'
                     f'<div class="code"><div class="in">{"".join(rows)}</div></div></div></article>')
    return ('<h3>Code worth reading</h3><p class="sub">As pasted from the pull request: slate lines are added, red '
            'lines removed, plain lines unchanged context; a new file\'s listing has no marks. Each header links to '
            'the exact lines.</p>'
            f'<div class="hots">{"".join(items)}</div>')


def permissions_table(perm):
    actions = perm["actions"]
    cells = {(c["actor"], c["action"]): c for c in perm["cells"]}
    head = "".join(f'<th scope="col">{prose(a)}</th>' for a in actions)
    rows = []
    for actor in perm["actors"]:
        tag = f' <span class="tag {actor["change"]}">{actor["change"]}</span>' if actor.get("change") else ""
        tds = []
        for action in actions:
            c = cells[(actor["name"], action)]
            was = f'<small>was {esc(c["was"])}</small>' if text_ok(c.get("was")) else ""
            mark = "✓" if c["access"] == "allowed" else "✕"
            tds.append(f'<td class="{c["access"]} c-{c.get("change") or "ctx"}">'
                       f'<span aria-hidden="true">{mark}</span> {c["access"]}{was}</td>')
        rows.append(f'<tr><th scope="row">{prose(actor["name"])}{tag}<small>{prose(actor.get("auth") or "")}</small></th>{"".join(tds)}</tr>')
    return (f'<div class="scroll"><table class="perm"><thead><tr><th scope="col">Actor</th>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def tests_table(spec, pr):
    files = {f["path"]: f for f in pr["files"]}
    rows = []
    for t in spec["tests"]:
        tds = []
        for level, label in LEVELS:
            links = []
            for item in t.get(level) or []:
                f, line = files.get(item["file"]), item.get("line")
                if f:
                    href = file_link(pr, f) + (f"#L{line}" if line else "")
                    existing = ""
                else:
                    href, existing = blob(pr, item["file"], line), ' <span class="tag existing">existing</span>'
                links.append(f'<li><a href="{esc(href)}">{breakable(item["name"])}</a>{existing}</li>')
            tds.append(f'<td data-l="{label}"><ul>{"".join(links)}</ul></td>' if links else f'<td data-l="{label}" class="none">none found</td>')
        rows.append(f'<tr><th scope="row">{prose(t["use_case"])} <span class="tag {t["change"]}">{t["change"]}</span></th>{"".join(tds)}</tr>')
    head = "".join(f'<th scope="col">{label}</th>' for _, label in LEVELS)
    return ('<p class="sub">Tests this pull request adds or changes, and existing tests that cover the same use '
            'cases. A test outside the pull request is marked existing.</p>'
            f'<div class="scroll"><table class="stack tests"><thead><tr><th scope="col">Use case</th>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def limits(spec, pr):
    items = []
    for lim in spec["limits"]:
        where = ""
        if text_ok(lim.get("file")):
            f = next((f for f in pr["files"] if f["path"] == lim["file"]), None)
            href = (file_link(pr, f) if f else blob(pr, lim["file"])) + (f"#L{lim['line']}" if lim.get("line") else "")
            where = f' <a href="{esc(href)}">{esc(lim["file"])}</a>'
        items.append(f'<li>{prose(lim["text"])} <span class="src">({prose(lim["source"])})</span>{where}</li>')
    return f'<ul class="lim">{"".join(items)}</ul>'


def render(spec, pr):
    """Build the page from a spec that validate() accepted."""
    bands, menu = [], []
    tint = True
    for key, sid, name, question in SECTIONS:
        if key == "code":
            body = code_changes(spec, pr)
            headline = "Files, grouped by role"
        elif key == "tests" and spec.get("tests"):
            body, headline = tests_table(spec, pr), "Use cases and the tests that cover them"
        elif key == "limits" and spec.get("limits"):
            body, headline = limits(spec, pr), "Known limits, as the pull request documents them"
        elif key == "permissions" and spec.get(key) is not None:
            body, headline = permissions_table(spec[key]), spec[key].get("headline") or "Who may do what"
        elif key in ("tests", "limits", "permissions"):
            continue
        elif key == "story":
            body, headline = story(spec), spec["story"].get("headline") or "Story"
        elif spec.get(key) is not None:
            body, headline = diagram_section(spec[key], sid), spec[key]["headline"]
            if key == "extra":
                name, question = spec[key]["name"], None
        else:
            continue
        menu.append(f'<a href="#{sid}">{esc(name)}</a>')
        bands.append(fill(template("sections/section.html"), id=sid, tint=" tint" if tint else "",
                          question=f'<p class="q">{esc(question)}</p>' if question else "",
                          headline=prose(headline), body=body))
        tint = not tint
    kit = template("kit.js")
    if "</script" in kit.lower():
        raise ValueError("assets/kit.js must not contain </script")
    commits = pr.get("commit_count", len(pr.get("commits") or []))
    return fill(
        template("page.html"),
        page_title=esc(f"PR #{pr['number']} · {pr['title']}"), pr_url=esc(pr["url"]), repo=esc(pr["repo"]),
        number=pr["number"], author=esc(pr.get("author") or "unknown"), base=esc(pr["base"]), head=esc(pr["head"]),
        state=esc(pr["state"].lower()), files=pr["changed_files"], additions=pr["additions"], deletions=pr["deletions"],
        commits=f'{commits} commit{"" if commits == 1 else "s"}', title=prose(pr["title"]), context=prose(spec["context"]),
        figures=header_figures(spec),
        overview=kit_figure(spec["overview"], None, "fig-overview", "Overview: the components this pull request touches"),
        menu="".join(menu), sections="".join(bands), kit=kit,
        source=(f'Built from <code>git diff {esc(pr["base"])}...{esc(pr["head"])}</code> at <code>{esc(pr["head_sha"][:9])}</code>'
                f' · generated by visualize-pr on {date.today().isoformat()} · it shows what the pull request changes; '
                "it is not a review."),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path, help="work directory holding pr.json")
    ap.add_argument("--spec", type=Path, help="page spec (default: <work>/visual.json)")
    ap.add_argument("--out", type=Path, help="output page (default: <work>/index.html)")
    args = ap.parse_args()
    pr = json.loads((args.work / "pr.json").read_text(encoding="utf-8"))
    spec = json.loads((args.spec or args.work / "visual.json").read_text(encoding="utf-8"))
    errors, warnings = validate(spec, pr)
    for w in warnings:
        print("warning:", w, file=sys.stderr)
    if errors:
        for e in errors:
            print("error:", e, file=sys.stderr)
        sys.exit(1)
    page = render(spec, pr)
    out = args.out or args.work / "index.html"
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} ({len(page) // 1024} KB)")


if __name__ == "__main__":
    main()
