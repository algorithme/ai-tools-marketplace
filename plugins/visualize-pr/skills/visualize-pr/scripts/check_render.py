#!/usr/bin/env python3
"""Render index.html in headless Chrome and report what the drawing kit found.

Usage: check_render.py <index.html> [--screenshot shot.png]

Errors (exit 1): a figure the kit could not draw, overlapping boxes, edges or labels, a pop-over
box that the keyboard cannot reach, or a page that never finished drawing. Warnings (exit 0): a
figure drawn below 60% of its size at 1280px, which scrolls sideways; an overview taller than
440px; a story figure taller than 220px; web fonts that arrived after the text was measured. --screenshot saves the whole page 1280px wide, plus
shot-1.png, shot-2.png ... one per screen when Pillow is installed. Exit 2: no Chrome/Chromium
found (check skipped). Set CHROME=/path/to/browser to choose the browser.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

CANDIDATES = [
    os.environ.get("CHROME"),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
    shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("microsoft-edge"),
]
SCREEN = 1600  # slice height in px
LIMITS = {"fig-overview": 440, "fig-story": 220}  # tallest drawn height, in px at 1280px


class Dom(HTMLParser):
    """Collects the attributes the kit reports on <html>, figures and pop-over boxes."""

    def __init__(self):
        super().__init__()
        self.root, self.figures, self.lives, self.pop = {}, [], [], {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.root = a
        elif a.get("id") == "kit-pop":
            self.pop = a
        elif tag == "figure" and "data-kit" in a:
            self.figures.append(a)
        elif "data-lives" in a:
            self.lives.append(a)


def report(dom):
    """Return (errors, warnings) for a page DOM dumped after the kit ran."""
    page = Dom()
    page.feed(dom)
    errors, warnings = [], []
    if "data-rendered" not in page.root:
        errors.append("the page never finished drawing (a script error, or the fonts never settled)")
    if page.root.get("data-fonts") == "late":
        warnings.append("the web fonts were still loading after 3s: text was measured with fallback fonts, "
                        "so labels may not fit their boxes once the fonts arrive; run the check again")
    for fig in page.figures:
        name = fig.get("data-label") or fig.get("id") or "a figure"
        where = f"{fig.get('id', '?')} ({name})"
        if fig.get("data-render-error"):
            errors.append(f"{where}: could not be drawn: {fig['data-render-error'][:400]}")
        for problem in filter(None, (fig.get("data-overlaps") or "").split(" | ")):
            errors.append(f"{where}: {problem}")
        fit, height = fig.get("data-fit"), fig.get("data-h")
        if fit and float(fit) < 0.6:
            warnings.append(f"{where}: drawn at {float(fit):.0%} of its size at 1280px and scrolls sideways; "
                            "use fewer columns, shorter labels, or split it")
        limit = LIMITS.get(fig.get("id"))
        if limit and height and int(height) > limit:
            warnings.append(f"{where}: {height}px tall; keep it under {limit}px")
    if page.lives and page.pop.get("data-ready") != "true":
        errors.append("the \"where data lives\" pop-over is not attached: its boxes would not open")
    for box in page.lives:
        if box.get("tabindex") != "0":
            errors.append(f"pop-over box {box.get('aria-label', '?')}: not reachable with the keyboard (no tabindex)")
    return errors, warnings


def screenshot(base, url, target, height):
    subprocess.run(base + [f"--window-size=1280,{height}", f"--screenshot={target.resolve()}", url],
                   capture_output=True, timeout=180)
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return [target]
    page = Image.open(target).convert("RGB")
    ground = Image.new("RGB", page.size, page.getpixel((page.width - 1, page.height - 1)))
    box = ImageChops.difference(page, ground).getbbox()
    page = page.crop((0, 0, page.width, min(page.height, (box[3] if box else page.height) + 40)))
    page.save(target)
    slices = []
    for i, top in enumerate(range(0, page.height, SCREEN), 1):
        part = target.with_name(f"{target.stem}-{i}{target.suffix}")
        page.crop((0, top, page.width, min(page.height, top + SCREEN))).save(part)
        slices.append(part)
    return slices


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", type=Path)
    ap.add_argument("--screenshot", type=Path, help="save the whole page, and one slice per screen")
    args = ap.parse_args()
    chrome = next((c for c in CANDIDATES if c and Path(c).exists()), None)
    if not chrome:
        print("check skipped: no Chrome/Chromium found (set CHROME=...)", file=sys.stderr)
        sys.exit(2)
    url = args.page.resolve().as_uri()
    base = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=20000"]
    dom = subprocess.run(base + ["--window-size=1280,1000", "--dump-dom", url],
                         capture_output=True, text=True, timeout=180).stdout
    if args.screenshot:
        # the page records its own height once drawn; the fixed fallback can cut a long page short
        measured = re.search(r'<html[^>]*data-height="(\d+)"', dom)
        height = int(measured.group(1)) + 200 if measured else 20000
        print("screenshots: " + ", ".join(str(s) for s in screenshot(base, url, args.screenshot, height)))
    errors, warnings = report(dom)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("error:", e)
    if errors:
        sys.exit(1)
    print("ok: every figure drawn, no overlaps")


if __name__ == "__main__":
    main()
