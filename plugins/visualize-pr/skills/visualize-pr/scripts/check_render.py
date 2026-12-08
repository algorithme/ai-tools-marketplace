#!/usr/bin/env python3
"""Render index.html in headless Chrome: report diagrams that failed or are too wide.

Usage: check_render.py <index.html> [--screenshot shot.png]
Errors (exit 1): a diagram Mermaid could not draw. Warnings (exit 0): a diagram drawn
below 60% of its size on a 1280px screen, which the page scrolls sideways.
--screenshot saves the whole page 1280px wide, plus shot-1.png, shot-2.png ... one per
screen when Pillow is installed. Exit 2: no Chrome/Chromium found (check skipped).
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
SCREEN = 1600  # slice height in px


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
        # the page records its own height once drawn; the fixed fallback can cut a long tour short
        measured = re.search(r'<html[^>]*data-height="(\d+)"', dom)
        height = int(measured.group(1)) + 200 if measured else 20000
        print("screenshots: " + ", ".join(str(s) for s in screenshot(base, url, args.screenshot, height)))
    state = re.search(r'<html[^>]*data-rendered="([^"]+)"', dom)
    if not state:
        print("error: diagrams did not finish rendering (no network for the Mermaid CDN, or a script error)")
        sys.exit(1)
    for stop, scale in re.findall(r'<div class="mmd wide" id="d(\d+)"[^>]*data-fit="([\d.]+)"', dom):
        print(f"warning: stop {stop} is drawn at {float(scale):.0%} of its size on a laptop screen and scrolls "
              "sideways: redraw it top-to-bottom, shorten labels or split it")
    failures = re.findall(r'class="mmd[^"]*" id="d(\d+)"[^>]*data-render-error="([^"]*)"', dom)
    for stop, message in failures:
        print(f"error: stop {stop}: " + " | ".join(html.unescape(message).splitlines()[:3])[:400])
    if state.group(1) != "ok" or failures:
        sys.exit(1)
    print("ok: every diagram rendered")


if __name__ == "__main__":
    main()
