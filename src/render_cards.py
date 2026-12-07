#!/usr/bin/env python3
"""
Save every Wrapped card as a 1080x1920 PNG (story size) or 1080x1350 (--size portrait), using the Chrome or Edge
you already have, run invisibly. No extra Python packages.

Usage:
  python src/render_cards.py                         reads ig_output/summary.json
  python src/render_cards.py ig_output/summary.json --out my_cards
  python src/render_cards.py --commenters            include the Top commenters card (names hidden)
  python src/render_cards.py --commenters --show-names   ...with real usernames
  python src/render_cards.py --size portrait         1080x1350 feed-post size
  python src/render_cards.py --avatar me.jpg         add your profile picture

PNGs go to <summary folder>/cards/ unless you pass --out.
"""
import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "wrapped" / "index.html"
SIZES = {"story": (1080, 1920), "portrait": (1080, 1350)}

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge",
]


def find_browser(explicit=None):
    for c in ([explicit] if explicit else BROWSERS):
        found = shutil.which(c) or (c if Path(c).is_file() else None)
        if found:
            return found
    sys.exit("Couldn't find Chrome or Edge. Install one, or pass --browser with the path to it.")


AVATAR_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}


def avatar_data_url(path):
    """The picture as a data: URL the page can show, or exit with a clear message."""
    p = Path(path)
    mime = AVATAR_TYPES.get(p.suffix.lower())
    if not mime:
        sys.exit(f"{p.name}: use a PNG, JPG, WebP or GIF picture.")
    if not p.is_file():
        sys.exit(f"{p} not found.")
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def parse_title(dom):
    """Read what the page put in <title>: 'cards:N' on success, 'error:...' on failure."""
    m = re.search(r"<title>(.*?)</title>", dom, re.S)
    title = m.group(1).strip() if m else ""
    if title.startswith("cards:"):
        return int(title[6:])
    if title.startswith("error:"):
        sys.exit(f"The Wrapped page couldn't load the data: {title[6:]}")
    sys.exit("The Wrapped page didn't load in the browser. Try again, or pass --browser.")


def main(argv=None):
    p = argparse.ArgumentParser(description="Save each Wrapped card as a 1080x1920 PNG.")
    p.add_argument("summary", nargs="?", default="ig_output/summary.json")
    p.add_argument("--out", help="folder for the PNGs (default: a 'cards' folder next to the summary)")
    p.add_argument("--commenters", "--fans", dest="fans", action="store_true",
                   help="include the Top commenters card (other people's usernames)")
    p.add_argument("--show-names", action="store_true", help="show commenter usernames instead of hiding them")
    p.add_argument("--avatar", help="your profile picture (PNG, JPG, WebP or GIF), shown on the intro and share cards")
    p.add_argument("--size", choices=SIZES, default="story", help="story (1080x1920) or portrait (1080x1350, for feed posts)")
    p.add_argument("--browser", help="path to Chrome or Edge, if it isn't found on its own")
    args = p.parse_args(argv)

    summary = Path(args.summary)
    if not summary.is_file():
        sys.exit(f"{summary} not found. Run src/ig_wrapped_fetch.py first.")
    data = json.loads(summary.read_text(encoding="utf-8"))  # fail here, clearly, on a broken file
    out = Path(args.out) if args.out else summary.parent / "cards"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("card-*.png"):
        old.unlink()  # a card left from an earlier run (e.g. Top commenters) must not linger
    browser = find_browser(args.browser)
    width, height = SIZES[args.size]

    with tempfile.TemporaryDirectory() as tmp:
        # The page reads the data from a local script file: browsers block fetch() on file:// pages.
        data_js = Path(tmp) / "wrapped-data.js"
        avatar = avatar_data_url(args.avatar) if args.avatar else ""
        data_js.write_text(f"window.WRAPPED_DATA = {json.dumps(data)};\nwindow.WRAPPED_AVATAR = {json.dumps(avatar)};",
                           encoding="utf-8")
        base = {"script": data_js.as_uri(), "fans": "1" if args.fans else "0", "mask": "0" if args.show_names else "1",
                "size": args.size}

        def chrome(export, *extra):
            url = PAGE.as_uri() + "?" + urlencode({**base, "export": export})
            cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                   "--force-device-scale-factor=1", f"--user-data-dir={Path(tmp) / 'profile'}",
                   "--virtual-time-budget=5000", *extra, url]
            return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)

        count = parse_title(chrome("count", "--dump-dom").stdout)
        for i in range(count):
            png = out / f"card-{i + 1:02d}.png"
            chrome(str(i), f"--screenshot={png.resolve()}", f"--window-size={width},{height}")
            if not png.is_file():
                sys.exit(f"The browser didn't save {png.name}. Try again, or pass --browser.")
            print(f"saved {png}")

    print(f"\nDone: {count} cards in {out}")
    if args.fans and args.show_names:
        print("These show other people's usernames. Ask before posting them.")


if __name__ == "__main__":
    main()
