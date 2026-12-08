#!/usr/bin/env python3
"""Fetch a GitHub pull request for visualize-pr.

Writes <out>/pr.json (metadata, discussion, files with patches) and
<out>/patches/<path>.diff, then prints a triage summary to stdout.

Usage: fetch_pr.py <PR URL | owner/repo#N | N> [--out DIR]
Requires an authenticated `gh` CLI.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

NOISE = re.compile(
    r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|Cargo\.lock|"
    r"poetry\.lock|uv\.lock|Pipfile\.lock|Gemfile\.lock|composer\.lock|go\.sum|gradle\.lockfile|"
    r"packages\.lock\.json|Package\.resolved)$"
    r"|(^|/)(dist|build|vendor|node_modules|generated|__generated__|\.next|target)/"
    r"|\.min\.(js|css)$|\.snap$|\.map$|\.tsbuildinfo$|\.pyc$|(^|/)__snapshots__/"
    r"|\.(png|jpe?g|gif|webp|ico|svg|pdf|woff2?|ttf|otf|eot|zip|gz|jar|so|dylib|dll|exe|bin)$",
    re.I,
)
SENSITIVE = re.compile(
    r"(^|/)(\.env(\.[^/]*)?|[^/]*\.(pem|key|p12|pfx|jks|keystore)|id_(rsa|ed25519|ecdsa)[^/]*|"
    r"[^/]*credentials[^/]*|[^/]*secrets?\.(ya?ml|json|toml|env))$",
    re.I,
)
# Triage hints only: first match wins, so tests are claimed before models.
CATEGORIES = [
    ("test", r"(^|/)(tests?|__tests__|specs?|testdata|fixtures)/|_tests?\.(go|py|rs|exs?)$|(^|/)test_[^/]+\.py$"
             r"|\.(test|spec)\.[cm]?[jt]sx?$|Tests?\.(java|kt|cs|swift|scala)$|IT\.(java|kt)$|_spec\.rb$"),
    ("style", r"\.(css|scss|sass|less|styl|pcss)$"),
    ("persistence", r"migrat|(^|/)db/|alembic|flyway|liquibase|changelog|\.sql$|(^|/)prisma/|schema\.prisma$"
                    r"|(^|/)schema\.rb$|repositor(y|ies)|(^|/)(dao|daos|store|stores|persistence)/|_repo\.|Repository\."),
    ("model", r"(^|/)(models?|entit(y|ies)|domain|schemas?|dtos?|types|valueobjects?)/|models?\.(py|rs|go|ts)$"
              r"|\.proto$|\.graphqls?$|\.avsc$|Entity\.|Model\."),
    ("ui", r"\.(tsx|jsx|vue|svelte)$"),
    ("api", r"(^|/)(api|routes?|routers?|controllers?|handlers?|endpoints?|views?|grpc)/"
            r"|(^|/)(routes?|router|urls|controllers?|handlers?|endpoints?)\.(rs|py|go|rb|java|kt|ts|js|php|cs)$"
            r"|openapi|swagger|Controller\.|Handler\.|Resource\."),
    ("docs", r"\.(md|mdx|rst|adoc)$|(^|/)docs?/|(^|/)adr/"),
    ("config/ci", r"(^|/)\.github/|\.(ya?ml|toml|ini|cfg|json|properties|tf|hcl)$|Dockerfile|docker-compose"
                  r"|Makefile$|\.gitignore$|\.editorconfig$|(^|/)requirements[^/]*\.txt$"),
]
CATEGORIES = [(name, re.compile(rx, re.I)) for name, rx in CATEGORIES]
STATUS = {"added": "A", "removed": "D", "modified": "M", "renamed": "R", "copied": "C", "changed": "M", "unchanged": "M"}


def gh(*args, fatal=True):
    """Run gh and return stdout; on failure exit, or warn and return None when not fatal."""
    try:
        return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        sys.exit("visualize-pr: the GitHub CLI `gh` is not installed.")
    except subprocess.CalledProcessError as err:
        message = f"gh {' '.join(args[:3])} failed:\n{err.stderr.strip()}"
        if fatal:
            sys.exit(f"visualize-pr: {message}")
        print(f"visualize-pr: warning: {message}", file=sys.stderr)
        return None


def gh_lines(*args):
    """Run a paginated `gh api ... --jq '.[]'` call and parse one JSON value per line."""
    return [json.loads(line) for line in gh(*args).splitlines() if line.strip()]


def resolve(ref):
    """Return the `gh pr view` arguments for a URL, owner/repo#N or bare number."""
    m = re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d+)", ref.strip())
    return [m.group(2), "-R", m.group(1)] if m else [ref.strip()]


def category(path):
    for name, rx in CATEGORIES:
        if rx.search(path):
            return name
    return "code"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", help="PR URL, owner/repo#N, or a number (current repo)")
    ap.add_argument("--out", default="visualize-pr-work", help="work directory (default: %(default)s)")
    args = ap.parse_args()

    fields = ("number,title,body,url,state,isDraft,author,baseRefName,headRefName,headRefOid,additions,deletions,"
              "changedFiles,createdAt,labels,closingIssuesReferences,comments,reviews")
    pr = json.loads(gh("pr", "view", *resolve(args.ref), "--json", fields))
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)", pr["url"])
    repo, number = m.group(1), int(m.group(2))
    api = f"repos/{repo}/pulls/{number}"

    files = gh_lines("api", f"{api}/files", "--paginate", "--jq", ".[]")
    # REST, not `gh pr view`: that stops at 100 commits and cuts subjects at 72 characters.
    commits = gh_lines("api", f"{api}/commits", "--paginate", "--jq", ".[]")
    commit_count = json.loads(gh("api", api)).get("commits", len(commits))
    review_comments = gh_lines("api", f"{api}/comments", "--paginate", "--jq", ".[]")
    issues = []
    for ref in (pr.get("closingIssuesReferences") or [])[:5]:
        owner = ((ref.get("repository") or {}).get("owner") or {}).get("login")
        name = (ref.get("repository") or {}).get("name")
        target = ref.get("url") or (f"https://github.com/{owner}/{name}/issues/{ref['number']}" if owner and name
                                    else f"https://github.com/{repo}/issues/{ref['number']}")
        issue = gh("issue", "view", target, "--json", "number,title,body,url", fatal=False)  # may be private
        if issue is not None:
            issues.append(json.loads(issue))

    out = Path(args.out)
    shutil.rmtree(out / "patches", ignore_errors=True)  # no stale diffs from an earlier fetch
    (out / "patches").mkdir(parents=True, exist_ok=True)
    rows = []
    for f in files:
        path, previous = f["filename"], f.get("previous_filename") or ""
        # a rename keeps the old content in its patch, so a secret's old name counts too;
        # noise goes by the new name, so a file moved out of vendor/ or dist/ keeps its diff
        noise = bool(NOISE.search(path))
        sensitive = bool(SENSITIVE.search(path) or (previous and SENSITIVE.search(previous)))
        patch = None if (noise or sensitive) else f.get("patch")
        if patch:
            target = out / "patches" / f"{path}.diff"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(patch + "\n", encoding="utf-8")
        rows.append({
            "path": path,
            "previous_path": f.get("previous_filename"),
            "status": STATUS.get(f["status"], "M"),
            "additions": f["additions"],
            "deletions": f["deletions"],
            "category": "noise" if noise else category(path),
            "sensitive": sensitive,
            "patch": patch,
            "patch_missing": not f.get("patch") and not (noise or sensitive) and f["additions"] + f["deletions"] > 0,
            "blob_url": f.get("blob_url"),
        })

    data = {
        "repo": repo,
        "number": number,
        "title": pr["title"],
        "url": pr["url"],
        "state": "DRAFT" if pr.get("isDraft") else pr["state"],
        "author": (pr.get("author") or {}).get("login"),
        "base": pr["baseRefName"],
        "head": pr["headRefName"],
        "head_sha": pr["headRefOid"],
        "created_at": pr["createdAt"],
        "additions": pr["additions"],
        "deletions": pr["deletions"],
        "changed_files": pr["changedFiles"],
        "labels": [label["name"] for label in pr.get("labels") or []],
        "body": pr.get("body") or "",
        "commit_count": commit_count,
        "commits": [{"oid": c["sha"][:9], "headline": c["commit"]["message"].partition("\n")[0],
                     "body": c["commit"]["message"].partition("\n")[2].strip()} for c in commits],
        "issues": issues,
        "comments": [{"author": (c.get("author") or {}).get("login"), "body": c.get("body", "")}
                     for c in pr.get("comments") or []],
        "reviews": [{"author": (r.get("author") or {}).get("login"), "state": r.get("state"), "body": r.get("body", "")}
                    for r in pr.get("reviews") or [] if r.get("body")],
        "review_comments": [{"author": (c.get("user") or {}).get("login"), "path": c.get("path"),
                             "line": c.get("line") or c.get("original_line"), "body": c.get("body", "")}
                            for c in review_comments],
        "files": rows,
    }
    (out / "pr.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    summarize(data, out)


def summarize(d, out):
    files = d["files"]
    print(f"{d['repo']}#{d['number']}  {d['title']}")
    print(f"{d['state']} · {d['author']} · {d['base']} <- {d['head']} @ {d['head_sha'][:9]}")
    print(f"{d['changed_files']} files · +{d['additions']} -{d['deletions']} · {d['commit_count']} commit{'s' if d['commit_count'] != 1 else ''} · "
          f"{len(d['issues'])} linked issues · {len(d['comments']) + len(d['reviews']) + len(d['review_comments'])} comments")
    if len(files) < d["changed_files"]:
        print(f"! GitHub returned {len(files)} of {d['changed_files']} files (API limit is 3000).")
    print(f"\nWork dir: {out.resolve()}  (pr.json, patches/<path>.diff)\n")
    counts = Counter(f["category"] for f in files)
    lines = Counter()
    for f in files:
        lines[f["category"]] += f["additions"] + f["deletions"]
    print("Triage (path heuristics, verify by reading):")
    for cat, n in counts.most_common():
        print(f"  {cat:<12} {n:>4} files {lines[cat]:>7} lines")
    order = ["persistence", "model", "api", "code", "ui", "style", "config/ci", "docs", "test", "noise"]
    shown = 0
    for cat in order:
        group = sorted((f for f in files if f["category"] == cat), key=lambda f: -(f["additions"] + f["deletions"]))
        if not group:
            continue
        print(f"\n[{cat}]")
        for f in group:
            if shown >= 250:
                break
            shown += 1
            flags = " (sensitive: patch withheld)" if f["sensitive"] else " (patch too large: read the file)" if f["patch_missing"] else ""
            moved = f"  <- {f['previous_path']}" if f["previous_path"] else ""
            print(f"  {f['status']} {f['path']}  +{f['additions']} -{f['deletions']}{moved}{flags}")
    if shown < len(files):
        print(f"\n… {len(files) - shown} more files in pr.json")


if __name__ == "__main__":
    main()
