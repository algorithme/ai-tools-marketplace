#!/usr/bin/env python3
"""Render the visualize-pr page.

Usage: render.py <work dir> [--spec visual.json] [--out index.html]

Reads <work>/pr.json (from fetch_pr.py) and the tour spec Claude writes
(<work>/visual.json by default), fills assets/page.html and the section
templates, and writes <work>/index.html. Exits 1 on spec errors; prints
warnings (unknown files, files left off the tour, long text) to stderr.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
KINDS = {
    "component": ("Component diagram", ("flowchart", "graph")),
    "usecase": ("Use case diagram", ("flowchart", "graph")),
    "package": ("Package map", ()),
    "class": ("Class diagram", ("classDiagram",)),
    "er": ("Entity–relationship diagram", ("erDiagram",)),
    "sequence": ("Sequence diagram", ("sequenceDiagram",)),
    "state": ("State machine diagram", ("stateDiagram",)),
    "activity": ("Activity diagram", ("flowchart", "graph")),
}
MAX_PATCH_LINES = 400      # larger diffs link to GitHub instead of the pop-up
PATCH_BUDGET = 3_000_000   # total bytes of embedded diffs


def esc(value):
    return html.escape(str(value), quote=True)


def prose(text):
    """Escape text, then render `code` spans."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def sentence_count(text):
    """Rough count of sentences in prose; `code` spans are ignored."""
    plain = re.sub(r"`[^`]*`", "x", text or "").strip()
    return len(re.findall(r"[.!?](?=\s|$)", plain)) or (1 if plain else 0)


def template(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def fill(tpl, **values):
    def sub(m):
        if m.group(1) not in values:
            raise KeyError(f"template placeholder {m.group(0)} has no value")
        return str(values[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", sub, tpl)


def short(path):
    parts = path.split("/")
    return "/".join(parts[-2:]) if len(parts) > 1 else path


def oversize(kind, source):
    """Return a warning when a diagram exceeds the size budget, else None. Comment lines don't count."""
    src = "\n".join(l for l in source.splitlines() if not l.strip().startswith("%%"))
    if kind == "class":
        boxes = set(re.findall(r"^\s*class\s+([A-Za-z_]\w*)", src, re.M))
        return f"{len(boxes)} classes; keep it to about 15" if len(boxes) > 15 else None
    if kind == "er":
        boxes = set(re.findall(r"^\s*([A-Za-z_][\w-]*)\s*\{", src, re.M))
        for a, b in re.findall(r"^\s*([\w-]+)\s+\S*--\S*\s+([\w-]+)\s*:", src, re.M):
            boxes |= {a, b}
        return f"{len(boxes)} tables; keep it to about 15" if len(boxes) > 15 else None
    if kind == "sequence":
        lanes = re.findall(r"^\s*(?:participant|actor)\s+", src, re.M)
        return f"{len(lanes)} participants; keep it to 6 or fewer" if len(lanes) > 6 else None
    lines = [l for l in src.splitlines() if l.strip()]
    return f"{len(lines)} lines; past about 15 boxes, split it" if len(lines) > 60 else None


def first_keyword(source):
    for line in source.splitlines():
        line = line.strip()
        if line and not line.startswith("%%") and line != "---":
            return line.split()[0]
    return ""


def chips(paths, files):
    if not paths:
        return ""
    out = []
    for path in paths:
        f = files.get(path)
        if f:
            out.append(f'<button type="button" class="chip st-{f["status"]}" data-path="{esc(path)}" title="{esc(path)}">'
                       f'{esc(short(path))}<small>+{f["additions"]} −{f["deletions"]}</small></button>')
        else:
            out.append(f'<span class="chip" title="{esc(path)} (unchanged, shown for context)">{esc(short(path))}</span>')
    return '<div class="files"><span>Files</span>' + "".join(out) + "</div>"


def package_map(pr, coverage):
    """Nested UML-package boxes of every changed file, single-child folders collapsed."""
    tree = {}
    for f in pr["files"]:
        node = tree
        *dirs, name = f["path"].split("/")
        for d in dirs:
            node = node.setdefault(d + "/", {})
        node[name] = f
    biggest = max((f["additions"] + f["deletions"] for f in pr["files"]), default=1) or 1

    def count(node):
        return sum(count(v) if k.endswith("/") else 1 for k, v in node.items())

    def row(f):
        total = f["additions"] + f["deletions"]
        width = max(4, round(100 * total / biggest)) if total else 0
        add = round(width * f["additions"] / total) if total else 0
        on = coverage.get(f["path"], [])
        stops = '<span class="on">' + ("stop " + "".join(f"<b>{n}</b>" for n in on) if on else "") + "</span>"
        noise = " noise" if f["category"] == "noise" else ""
        return (f'<button type="button" class="frow{noise}" data-path="{esc(f["path"])}">'
                f'<span class="st st-{f["status"]}">{f["status"]}</span><span class="fn">{esc(f["path"].rsplit("/", 1)[-1])}</span>'
                f'{stops}<span class="bar"><i class="a" style="width:{add}%"></i><i class="d" style="width:{width - add}%"></i></span>'
                f'<span class="num">+{f["additions"]} −{f["deletions"]}</span></button>')

    def render(node, label=None, depth=0):
        while label is not None and len(node) == 1:
            (key, child), = node.items()
            if not key.endswith("/"):
                break
            label, node = label + key, child
        dirs = sorted(((k, v) for k, v in node.items() if k.endswith("/")), key=lambda kv: kv[0])
        leaves = sorted((v for k, v in node.items() if not k.endswith("/")), key=lambda f: f["path"])
        inner = "".join(render(v, k, depth + 1) for k, v in dirs) + "".join(row(f) for f in leaves)
        if label is None:
            return inner
        n = count(node)
        is_open = " open" if len(pr["files"]) <= 80 or depth < 2 or n <= 12 else ""
        return (f'<details class="pkg"{is_open}><summary>{esc(label.rstrip("/"))}<small>{n} file{"s" if n != 1 else ""}</small>'
                f"</summary>{inner}</details>")

    root_files = "".join(row(v) for k, v in sorted(tree.items()) if not k.endswith("/"))
    dirs = "".join(render(v, k, 1) for k, v in sorted(tree.items()) if k.endswith("/"))
    root = f'<details class="pkg" open><summary>/ (repository root)</summary>{root_files}</details>' if root_files else ""
    return f'<div class="pkgmap">{dirs}{root}</div>'


def file_data(pr, notes):
    budget, out = PATCH_BUDGET, {}
    for f in pr["files"]:
        anchor = hashlib.sha256(f["path"].encode()).hexdigest()
        patch, note = f.get("patch"), ""
        if f.get("sensitive"):
            note = "Diff withheld: the file may hold secrets. Open it in the pull request."
        elif f["category"] == "noise":
            patch, note = None, "Generated, lock or binary file: open it in the pull request."
        elif not patch:
            note = "GitHub did not return a diff for this file. Open it in the pull request."
        elif patch.count("\n") + 1 > MAX_PATCH_LINES or len(patch) > budget:
            patch, note = None, "This diff is too large for the pop-up. Open it in the pull request."
        if patch:
            budget -= len(patch)
        out[f["path"]] = {
            "s": f["status"], "a": f["additions"], "d": f["deletions"], "p": patch, "note": note,
            "n": notes.get(f["path"]),
            "prev": f.get("previous_path"), "pr": f'{pr["url"]}/files#diff-{anchor}',
            "blob": None if f["status"] == "D" else f.get("blob_url"),
        }
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path, help="work directory holding pr.json")
    ap.add_argument("--spec", type=Path, help="tour spec (default: <work>/visual.json)")
    ap.add_argument("--out", type=Path, help="output page (default: <work>/index.html)")
    args = ap.parse_args()
    pr = json.loads((args.work / "pr.json").read_text(encoding="utf-8"))
    spec = json.loads((args.spec or args.work / "visual.json").read_text(encoding="utf-8"))
    files = {f["path"]: f for f in pr["files"]}
    errors, warnings = [], []

    context = (spec.get("context") or "").strip()
    if not context:
        errors.append("`context` is required: one or two lines on what the PR does and why.")
    elif len(context) > 320:
        warnings.append(f"`context` is {len(context)} characters; keep it to one or two lines.")
    notes = spec.get("file_notes") or {}
    for path, note in notes.items():
        lines = [note] if isinstance(note, str) else note
        if path not in files:
            warnings.append(f"file_notes: {path} is not changed by this PR.")
        elif not isinstance(lines, list) or not all(isinstance(x, str) and x.strip() for x in lines):
            errors.append(f"file_notes: {path} must be a string or a list of strings.")
        elif len(lines) > 3 or sum(sentence_count(x) for x in lines) > 3:
            warnings.append(f"file_notes: {path} is long; one line, or up to three short bullets.")
    unnoted = [f["path"] for f in pr["files"] if f["category"] != "noise" and f["path"] not in notes]
    if unnoted:
        warnings.append(f"file_notes: {len(unnoted)} changed files have no note (their pop-up shows only the diff): "
                        + ", ".join(unnoted[:20]) + (" …" if len(unnoted) > 20 else ""))
    steps = spec.get("steps") or []
    if not steps:
        errors.append("`steps` must list at least one tour stop.")
    if not any(s.get("kind") == "package" for s in steps):
        steps = steps + [{"kind": "package", "title": "Every changed file, by package",
                          "story": "Where the changes land. Badges name the stop that explains each file; select a file to see its diff."}]

    coverage = {}
    for n, step in enumerate(steps, 1):
        for path in step.get("files") or []:
            if path in files:
                coverage.setdefault(path, []).append(n)
            else:
                warnings.append(f"stop {n}: {path} is not changed by this PR (shown as an unchanged chip).")

    route, stops = [], []
    for n, step in enumerate(steps, 1):
        kind = step.get("kind")
        where = f"stop {n} ({step.get('title', 'untitled')})"
        if kind not in KINDS:
            errors.append(f"{where}: kind must be one of {', '.join(KINDS)}.")
            continue
        label, keywords = KINDS[kind]
        for key in ("title", "story"):
            if not (step.get(key) or "").strip():
                errors.append(f"{where}: `{key}` is required.")
        for key in ("story", "why"):
            if sentence_count(step.get(key)) > 2 or len(step.get(key) or "") > 420:
                warnings.append(f"{where}: {key} runs past two sentences; cut it to two and let the diagram carry the rest.")
        if kind == "package":
            body = package_map(pr, coverage)
        else:
            source = step.get("diagram") or ""
            if step.get("diagram_file"):
                path = args.work / step["diagram_file"]
                source = path.read_text(encoding="utf-8") if path.is_file() else ""
                if not source:
                    errors.append(f"{where}: diagram_file {step['diagram_file']} is missing or empty.")
            source = source.strip("\n")
            if not source.strip():
                errors.append(f"{where}: give `diagram_file` (a .mmd file in the work dir) or `diagram` (Mermaid source).")
            elif first_keyword(source) not in keywords and not any(first_keyword(source).startswith(k) for k in keywords):
                errors.append(f"{where}: a {kind} stop must start with {' or '.join(keywords)}, not {first_keyword(source)!r}.")
            elif oversize(kind, source):
                warnings.append(f"{where}: diagram has {oversize(kind, source)} (or split it into two stops).")
            body = fill(template("sections/figure.html"), n=n, title=esc(step.get("title", "")), kind_label=label, source=esc(source))
        why = ""
        if (step.get("why") or "").strip():
            source_note = f' <span>({esc(step["why_source"])})</span>' if step.get("why_source") else ""
            why = f'<p class="why"><b>Why</b> {prose(step["why"])}{source_note}</p>'
        stops.append(fill(template("sections/stop.html"), n=n, kind_label=label, title=prose(step.get("title", "")),
                          story=prose(step.get("story", "")), why=why, body=body, files=chips(step.get("files"), files)))
        route.append(fill(template("sections/route-item.html"), n=n, kind_label=label, title=prose(step.get("title", ""))))

    missing = [f["path"] for f in pr["files"] if f["path"] not in coverage and f["category"] not in ("noise",)]
    if missing:
        warnings.append("not on any diagram stop (still in the package map): " + ", ".join(missing[:40])
                        + (f" … and {len(missing) - 40} more" if len(missing) > 40 else ""))
    for w in warnings:
        print("warning:", w, file=sys.stderr)
    if errors:
        for e in errors:
            print("error:", e, file=sys.stderr)
        sys.exit(1)

    data = json.dumps(file_data(pr, notes), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = fill(
        template("page.html"),
        page_title=esc(f"PR #{pr['number']} · {pr['title']}"), repo=esc(pr["repo"]), number=pr["number"],
        pr_url=esc(pr["url"]), title=prose(pr["title"]), author=esc(pr.get("author") or "unknown"),
        base=esc(pr["base"]), head=esc(pr["head"]), state=esc(pr["state"].lower()), context=prose(context),
        changed_files=pr["changed_files"], file_word="file" if pr["changed_files"] == 1 else "files",
        additions=pr["additions"], deletions=pr["deletions"], commit_count=pr.get("commit_count", len(pr.get("commits") or [])),
        commit_word="commit" if pr.get("commit_count", len(pr.get("commits") or [])) == 1 else "commits", stop_count=len(stops), route="".join(route), stops="".join(stops),
        data_json=data, head_sha=esc(pr["head_sha"][:9]), generated=date.today().isoformat(),
    )
    out = args.out or args.work / "index.html"
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} ({len(page) // 1024} KB, {len(stops)} stops)")


if __name__ == "__main__":
    main()
