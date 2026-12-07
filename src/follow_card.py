#!/usr/bin/env python3
"""
Make an "Accounts you should follow" card: each account's profile picture, name and
follower count, looked up through the official Graph API (Business Discovery).
Only Business or Creator accounts can be looked up, and only ones over --min-followers are kept.

Usage:
  python src/follow_card.py natgeo nasa
  python src/follow_card.py natgeo nasa --size square --avatar me.png
  python src/follow_card.py --no-fetch --size portrait     re-draw from the last lookup, no API calls

Sizes: story 1080x1920, portrait 1080x1350, square 1080x1080.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import ig_wrapped_fetch as f
from render_cards import ROOT, avatar_data_url, find_browser

SIZES = {"story": (1080, 1920), "portrait": (1080, 1350), "square": (1080, 1080)}
HANDLE_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
COLORS = ["--lilac", "--lime", "--gold", "--coral"]


def look_up(g, ig_id, handle):
    """One account's public profile, or None if Instagram can't find it as a Business/Creator account."""
    fields = f"business_discovery.username({handle}){{username,name,followers_count,profile_picture_url}}"
    try:
        return g.get(ig_id, {"fields": fields}).get("business_discovery")
    except f.ApiError as e:
        if not e.recoverable:
            raise
        return None


def fetch_accounts(g, ig_id, handles, min_followers, get_image=f.image_data_url):
    kept = []
    for h in handles:
        info = look_up(g, ig_id, h)
        if not info:
            print(f"  @{h}: not found (it must be a Business or Creator account, check the spelling) - skipped")
            continue
        count = info.get("followers_count") or 0
        if count <= min_followers:
            print(f"  @{h}: {count:,} followers, not over {min_followers:,} - skipped")
            continue
        pic = info.get("profile_picture_url")
        print(f"  @{h}: {count:,} followers - added")
        kept.append({"username": info.get("username", h), "name": info.get("name") or "",
                     "followers": count, "picture": get_image(pic) if pic else ""})
    return kept


def short(n):
    for div, suffix in ((1_000_000, "M"), (1_000, "K")):
        if n >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suffix
    return str(n)


def page_html(accounts, me, year, avatar, css):
    rows = []
    for i, a in enumerate(accounts):
        user = html.escape(a["username"])
        pic = a["picture"] if a["picture"].startswith("data:image/") else ""
        face = f'<img src="{pic}" alt="">' if pic else f"<i>{html.escape(user[:1].upper())}</i>"
        name = html.escape(a["name"]) if a["name"] and a["name"] != a["username"] else ""
        rows.append(f'<li style="--c:var({COLORS[i % len(COLORS)]})">{face}<div><b>@{user}</b>'
                    f'<span>{name}{" &middot; " if name else ""}{short(a["followers"])} followers</span></div></li>')
    me_img = f'<img class="avatar me" src="{avatar}" alt="">' if avatar else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
html, body {{ margin: 0; height: 100%; }}
.card {{ width: 100vw; height: 100vh; padding: 0 7.4cqw 4.4cqh; --row: min(14cqw, 8.4cqh); }}
.foot {{ margin-top: 3cqh; }}
.me {{ width: min(26cqw, 14cqh); margin: min(8cqh, 15cqw) auto 0; }}
.title {{ font-size: min(9.5cqw, 5.6cqh); margin-top: 2cqh; }}
.sub {{ font-size: min(5.6cqw, 3.2cqh); }}
.follow {{ list-style: none; display: grid; gap: calc(var(--row) * .14); margin: 3cqh 0 0; padding: 0; }}
.follow li {{ background: var(--c); color: var(--ink); display: flex; align-items: center; gap: 3.5cqw;
  padding: calc(var(--row) * .12) 4cqw; }}
.follow img, .follow i {{ width: var(--row); height: var(--row); border-radius: 50%; object-fit: cover; flex: none;
  border: .8cqw solid var(--paper); background: var(--ink); color: var(--paper); font: 400 calc(var(--row) * .5)/var(--row) var(--sans);
  text-align: center; font-style: normal; box-sizing: border-box; }}
.follow div {{ min-width: 0; }}
.follow b {{ display: block; font: 400 calc(var(--row) * .42)/1.1 var(--sans); letter-spacing: -.02em;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.follow span {{ display: block; font: 700 calc(var(--row) * .24)/1.3 var(--sans); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.foot {{ font-size: min(4.2cqw, 2.4cqh); }}
</style></head><body class="export"><article class="card paper">
  {me_img}
  <p class="title"{' style="margin-top:min(12cqh, 30cqw)"' if not avatar else ''}>Accounts you should follow</p>
  <p class="sub">If you liked our {year}, you'll love these</p>
  <ol class="follow">{"".join(rows)}</ol>
  <div class="grow"></div>
  <div class="foot"><span>@{html.escape(me)}</span><span class="mark"></span><span>{year} WRAPPED</span></div>
</article></body></html>"""


def render(page, png, size, browser):
    w, h = SIZES[size]
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "follow.html"
        src.write_text(page, encoding="utf-8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        "--force-device-scale-factor=1", f"--user-data-dir={Path(tmp) / 'profile'}",
                        "--virtual-time-budget=3000", f"--window-size={w},{h}", f"--screenshot={png.resolve()}",
                        src.as_uri()], capture_output=True, timeout=120)
    if not png.is_file():
        sys.exit(f"The browser didn't save {png.name}. Try again, or pass --browser.")


def main(argv=None):
    p = argparse.ArgumentParser(description="Make an 'Accounts you should follow' card.")
    p.add_argument("handles", nargs="*", help="Instagram usernames, with or without @")
    p.add_argument("--size", choices=SIZES, default="story", help="story (9:16), portrait (4:5) or square (1:1)")
    p.add_argument("--min-followers", type=int, default=1000, help="keep only accounts over this (default 1000)")
    p.add_argument("--avatar", help="your profile picture, shown at the top")
    p.add_argument("--year", type=int, help="year on the card (default: from ig_output/summary.json)")
    p.add_argument("--saved", default="ig_output/follow.json", help="where the lookup is saved (default ig_output/follow.json)")
    p.add_argument("--no-fetch", action="store_true", help="re-draw from the saved lookup without calling the API")
    p.add_argument("--out", help="PNG path (default ig_output/cards/accounts-to-follow-<size>.png)")
    p.add_argument("--env-file", default=".env")
    p.add_argument("--api-version", default=os.environ.get("API_VERSION", f.DEFAULT_VERSION))
    p.add_argument("--browser")
    args = p.parse_args(argv)

    saved = Path(args.saved)
    if args.no_fetch:
        if not saved.is_file():
            sys.exit(f"{saved} not found. Run once without --no-fetch first.")
        data = json.loads(saved.read_text(encoding="utf-8"))
    else:
        handles = [h.lstrip("@") for h in args.handles]
        bad = [h for h in handles if not HANDLE_RE.match(h)]
        if not handles or bad:
            sys.exit(f"Give Instagram usernames to look up{' (not valid: ' + ', '.join(bad) + ')' if bad else ''}.")
        f.load_env(args.env_file)
        if not os.environ.get("IG_TOKEN"):
            sys.exit("Set IG_TOKEN first (environment variable or .env file). See README step 8.")
        g = f.Graph(os.environ["IG_TOKEN"], args.api_version)
        try:
            ig_id, me = f.find_ig_account(g)
            print("Looking up accounts...")
            data = {"me": me, "accounts": fetch_accounts(g, ig_id, handles, args.min_followers)}
        except f.ApiError as e:
            sys.exit(str(e))
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(data), encoding="utf-8")

    if not data["accounts"]:
        sys.exit("No accounts passed the check, so there's nothing to draw.")
    year = args.year
    summary = ROOT / "ig_output" / "summary.json"
    if not year:
        year = json.loads(summary.read_text(encoding="utf-8")).get("year") if summary.is_file() else None
    css = re.search(r'<style id="css">(.*?)</style>', (ROOT / "wrapped" / "index.html").read_text(encoding="utf-8"), re.S).group(1)
    avatar = avatar_data_url(args.avatar) if args.avatar else ""
    png = Path(args.out) if args.out else Path("ig_output/cards") / f"accounts-to-follow-{args.size}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    render(page_html(data["accounts"], data["me"], year or datetime.now().year, avatar, css), png, args.size, find_browser(args.browser))
    print(f"saved {png}")


if __name__ == "__main__":
    main()
