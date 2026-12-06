#!/usr/bin/env python3
"""Render index.html in headless Chrome and report diagrams Mermaid could not draw.

Usage: check_render.py <index.html> [--screenshot shot.png]
Exit 0: every diagram rendered. 1: some failed (messages printed). 2: no Chrome/Chromium found (check skipped).
Set CHROME=/path/to/browser to choose the browser.
"""
import argparse
import html
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

CANDIDATES = [
    os.environ.get("CHROME"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
    shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("microsoft-edge"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", type=Path)
    ap.add_argument("--screenshot", type=Path, help="also save a 1280px-wide screenshot of the first screens")
    args = ap.parse_args()
    chrome = next((c for c in CANDIDATES if c and Path(c).exists()), None)
    if not chrome:
        print("check skipped: no Chrome/Chromium found (set CHROME=...)", file=sys.stderr)
        sys.exit(2)
    url = args.page.resolve().as_uri()
    base = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=20000"]
    dom = subprocess.run(base + ["--dump-dom", url], capture_output=True, text=True, timeout=120).stdout
    if args.screenshot:
        subprocess.run(base + ["--window-size=1280,2400", f"--screenshot={args.screenshot.resolve()}", url],
                       capture_output=True, timeout=120)
    state = re.search(r'<html[^>]*data-rendered="([^"]+)"', dom)
    if not state:
        print("diagrams did not finish rendering (no network for the Mermaid CDN, or a script error)")
        sys.exit(1)
    failures = re.findall(r'class="mmd" id="(d\d+)"[^>]*data-render-error="([^"]*)"', dom)
    if state.group(1) == "ok" and not failures:
        print("ok: every diagram rendered")
        return
    print(f"render state: {state.group(1)}")
    for box, message in dict(failures).items():
        print(f"stop {box[1:]}: " + " | ".join(html.unescape(message).splitlines()[:3])[:400])
    sys.exit(1)


if __name__ == "__main__":
    main()
