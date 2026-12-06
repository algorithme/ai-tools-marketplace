#!/usr/bin/env python3
"""Find or set the visualize-pr link block in a PR description.

Usage:
  pr_link.py find <owner/repo> <N>                 print the artifact URL already linked, or nothing
  pr_link.py set  <owner/repo> <N> <url> <sha>     put the block at the top, or replace the existing one

`set` leaves the rest of the description byte for byte as it was, and does not edit the PR when
the block is already current. It prints "unchanged" or "updated". Requires an authenticated `gh`.
"""
import json
import re
import subprocess
import sys
import tempfile

BLOCK = re.compile(r"<!-- visualize-pr:start -->.*?<!-- visualize-pr:end -->", re.S)


def gh(*args):
    try:
        return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    except subprocess.CalledProcessError as err:
        sys.exit(f"pr_link: gh {' '.join(args[:3])} failed:\n{err.stderr.strip()}")


def body(repo, number):
    return json.loads(gh("api", f"repos/{repo}/pulls/{number}")).get("body") or ""


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("find", "set") or (sys.argv[1] == "set" and len(sys.argv) != 6):
        sys.exit(__doc__)
    command, repo, number = sys.argv[1:4]
    current = body(repo, number)
    block = BLOCK.search(current)
    if command == "find":
        link = re.search(r"https://claude\.ai/artifact/[\w-]+", block.group(0)) if block else None
        if link:
            print(link.group(0))
        return
    url, sha = sys.argv[4], sys.argv[5][:7]
    new_block = ("<!-- visualize-pr:start -->\n"
                 f"**Visual walkthrough:** [PR #{number} as diagrams and a guided tour]({url}) "
                 f"(generated with visualize-pr from {sha})\n"
                 "<!-- visualize-pr:end -->")
    if block:
        updated = current[:block.start()] + new_block + current[block.end():]
    else:
        updated = new_block + ("\n\n" + current if current else "")
    if updated == current:
        print("unchanged")
        return
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8", newline="") as tmp:
        tmp.write(updated)
    gh("pr", "edit", number, "-R", repo, "--body-file", tmp.name)
    print("updated")


if __name__ == "__main__":
    main()
