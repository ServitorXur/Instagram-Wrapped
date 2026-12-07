#!/usr/bin/env python3
"""
Fetch one year of data for an Instagram Professional account YOU own, via the
official Meta Graph API, and write the files the Wrapped page reads.

Outputs (in ./ig_output by default):
  posts.csv     one row per post/reel: likes, comments, saves, shares, reach, views
  comments.csv  every comment and reply (skipped with --no-comments)
  summary.json  totals and highlights; this is the file the Wrapped page loads

Usage:
  pip install -r requirements.txt
  set IG_TOKEN in your environment or in a .env file (see README)
  python src/ig_wrapped_fetch.py --year 2026 --tz Europe/London

Optional: python src/ig_wrapped_fetch.py --exchange-token
  swaps a short-lived token for a ~60-day one and saves it to .env
  (needs META_APP_ID and META_APP_SECRET).
"""
import argparse
import base64
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

DEFAULT_VERSION = "v23.0"
METRICS = ["reach", "saved", "shares", "views", "total_interactions"]
RATE_LIMIT_CODES = {4, 17, 32, 613}
POST_FIELDS = ["id", "date", "format", "type", "media_type", "permalink", "caption",
               "likes", "comments", "saves", "shares", "reach", "views", "total_interactions", "image_url", "items"]
COMMENT_FIELDS = ["post_id", "post_permalink", "comment_id", "parent_comment_id",
                  "username", "text", "timestamp", "likes"]

TOKEN_RE = re.compile(r"EAA[A-Za-z0-9]{10,}")
QS_SECRET_RE = re.compile(r"(access_token|client_secret|fb_exchange_token)=[^&\s'\"]+")


class ApiError(RuntimeError):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code

    @property
    def recoverable(self):
        """True for per-item errors (e.g. unsupported metric). Token, permission
        and rate-limit errors would hit every later call too, so they stop the run."""
        c = self.code
        return c is not None and c not in RATE_LIMIT_CODES and c not in (10, 190) and not 200 <= c <= 299


def hint(code):
    if code == 190:
        return " Your token is expired or invalid. Generate a new one (README step 6)."
    if code == 10 or (code is not None and 200 <= code <= 299):
        return " A permission is missing. Generate a new token with every permission from README step 5 ticked."
    if code in RATE_LIMIT_CODES:
        return " Meta's rate limit was hit. Wait about an hour and run again."
    return ""


class Graph:
    """Tiny Graph API client. The token travels in the Authorization header and is
    scrubbed from every error message."""

    def __init__(self, token, version=DEFAULT_VERSION, secrets=(), session=None, sleep=time.sleep):
        self.base = f"https://graph.facebook.com/{version}"
        self.token = token
        self.secrets = [s for s in (token, *secrets) if s]
        self.session = session or requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"
        self.sleep = sleep

    def scrub(self, text):
        text = str(text)
        for s in self.secrets:
            text = text.replace(s, "[REDACTED]")
        text = QS_SECRET_RE.sub(r"\1=[REDACTED]", text)
        return TOKEN_RE.sub("[REDACTED]", text)

    def get(self, path, params=None, retries=4):
        if path.startswith("http"):
            # Paging links embed access_token in the query string; drop it, the header carries it.
            u = urlsplit(path)
            query = [(k, v) for k, v in parse_qsl(u.query) if k != "access_token"]
            url = urlunsplit(u._replace(query=urlencode(query)))
        else:
            url = f"{self.base}/{path.lstrip('/')}"

        last = ApiError("Request failed")
        for attempt in range(retries):
            try:
                r = self.session.get(url, params=params, timeout=60)
            except requests.RequestException as e:
                # requests puts the full URL (maybe with secrets) in its message.
                last = ApiError(f"Network error: {self.scrub(e)}")
                self.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 200:
                return r.json()
            try:
                err = r.json().get("error", {})
            except ValueError:
                err = {}
            code = err.get("code")
            if code in RATE_LIMIT_CODES or r.status_code == 429:
                last = ApiError(f"Rate limited (code {code}).{hint(code or 4)}", code or 4)
                wait = 30 * (attempt + 1)
                print(f"  rate limited, waiting {wait}s...", file=sys.stderr)
                self.sleep(wait)
                continue
            msg = err.get("message") or r.text[:200]
            raise ApiError(self.scrub(f"API error {r.status_code} (code {code}): {msg}{hint(code)}"), code)
        raise last

    def paginate(self, path, params=None):
        data = self.get(path, params)
        while True:
            yield from data.get("data", [])
            nxt = data.get("paging", {}).get("next")
            if not nxt:
                return
            data = self.get(nxt)


# ---------- .env helpers (no python-dotenv dependency) ----------

def load_env(path):
    """Read KEY=VALUE lines into os.environ without overriding variables already set."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def save_env_value(path, key, value):
    p = Path(path)
    lines = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
    lines = [l for l in lines if not l.strip().startswith(f"{key}=")] + [f"{key}={value}"]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def exchange_token(g, app_id, app_secret):
    """Swap a short-lived user token for a long-lived (~60 day) one.
    This endpoint only takes query parameters; get() scrubs them from errors."""
    d = g.get("oauth/access_token", {
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": g.token,
    })
    return d["access_token"], d.get("expires_in")


# ---------- fetching ----------

def parse_ts(s):
    # Graph API returns e.g. 2026-01-05T18:30:00+0000, which fromisoformat rejects on Python 3.10.
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


def find_ig_account(g):
    # me/accounts can carry Page access tokens: only read id/username/name, never log the response.
    for page in g.paginate("me/accounts", {"fields": "name,instagram_business_account{id,username}"}):
        ig = page.get("instagram_business_account")
        if ig:
            print(f"Using Instagram account @{ig.get('username')} (Page: {page.get('name')})")
            return ig["id"], ig.get("username")
    sys.exit("No Instagram account found on your Pages. See README troubleshooting: "
             "'The Instagram block is missing'.")


def get_media(g, ig_id, start, end):
    fields = ("id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count,"
              "media_url,thumbnail_url,children{media_type,media_url,thumbnail_url}")
    posts, old_streak = [], 0
    for m in g.paginate(f"{ig_id}/media", {"fields": fields, "limit": 50}):
        ts = parse_ts(m["timestamp"])
        if ts >= end:
            continue
        if ts < start:
            # Newest-first, but up to 3 pinned older posts may come first: stop after 4 old in a row.
            old_streak += 1
            if old_streak > 3:
                break
            continue
        old_streak = 0
        posts.append(m)
    return posts


def _metric_value(item):
    if item.get("values"):
        return item["values"][0].get("value")
    return item.get("total_value", {}).get("value")


def get_insights(g, media_id):
    """One call for all metrics; if that fails (one unsupported metric fails the
    whole call), fall back to one call per metric so we keep the rest."""
    try:
        d = g.get(f"{media_id}/insights", {"metric": ",".join(METRICS)})
        return {x["name"]: _metric_value(x) for x in d.get("data", [])}
    except ApiError as e:
        if not e.recoverable:
            raise
    out = {}
    for metric in METRICS:
        try:
            d = g.get(f"{media_id}/insights", {"metric": metric})
        except ApiError as e:
            if not e.recoverable:
                raise
            continue  # not available for this media type, or post too old
        for x in d.get("data", []):
            out[x["name"]] = _metric_value(x)
    return out


def get_comments(g, media_id):
    """Returns [(comment, parent_id or None)].
    shortcut: only the first page of replies per comment; paginate replies if threads get huge."""
    rows = []
    fields = "id,text,username,timestamp,like_count,replies{id,text,username,timestamp,like_count}"
    try:
        for c in g.paginate(f"{media_id}/comments", {"fields": fields, "limit": 100}):
            rows.append((c, None))
            for rep in c.get("replies", {}).get("data", []):
                rows.append((rep, c["id"]))
    except ApiError as e:
        if not e.recoverable:
            raise
        print(f"  could not read comments for {media_id}: {e}", file=sys.stderr)
    return rows


def post_format(m):
    if m.get("media_product_type") == "REELS":
        return "Reel"
    return {"CAROUSEL_ALBUM": "Carousel", "IMAGE": "Photo", "VIDEO": "Video"}.get(m.get("media_type"), "Other")


def post_image_url(m):
    """The picture to show for a post: the photo, a video's cover, or a carousel's first item.
    Instagram's links expire after a few days; embed_images() saves the ones the cards use."""
    if m.get("media_type") == "CAROUSEL_ALBUM":
        kids = m.get("children", {}).get("data", [])
        m = kids[0] if kids else m
    if m.get("media_type") == "VIDEO":
        return m.get("thumbnail_url") or ""
    return m.get("media_url") or m.get("thumbnail_url") or ""


IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024


def image_data_url(url, get=requests.get):
    """Download a post picture as a data: URL, or "" if that fails.
    Plain requests.get on purpose: the Graph session would send the token to the image server."""
    try:
        r = get(url, timeout=30)
    except requests.RequestException:
        return ""
    ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if r.status_code != 200 or ctype not in IMAGE_TYPES or len(r.content) > MAX_IMAGE_BYTES:
        return ""
    return f"data:{ctype};base64," + base64.b64encode(r.content).decode("ascii")


def embed_images(summary, get=requests.get):
    """Store the pictures the cards show (top 5 by likes, views and comments, top reel) inside summary.json,
    so the Wrapped works offline and after Instagram's links expire."""
    cache = {}
    posts = [p for k in ("top_by_likes", "top_by_views", "top_by_comments") for p in summary.get(k, [])[:5]]
    for post in posts + summary.get("top_reels", [])[:1]:
        url = post.get("image_url")
        if not url:
            continue
        if url not in cache:
            cache[url] = image_data_url(url, get)
        if cache[url]:
            post["image"] = cache[url]


def post_row(m, ins):
    return {
        "id": m["id"],
        "date": m["timestamp"],
        "format": post_format(m),
        "type": m.get("media_product_type", ""),
        "media_type": m.get("media_type", ""),
        "permalink": m.get("permalink", ""),
        "caption": (m.get("caption") or "").replace("\n", " ")[:300],
        "likes": m.get("like_count", ""),
        "comments": m.get("comments_count", ""),
        "saves": ins.get("saved", ""),
        "shares": ins.get("shares", ""),
        "reach": ins.get("reach", ""),
        "views": ins.get("views", ""),
        "total_interactions": ins.get("total_interactions", ""),
        "image_url": post_image_url(m),
        # photos/videos in the post: each carousel slide counts
        "items": len((m.get("children") or {}).get("data") or []) or 1,
    }


def comment_row(m, c, parent):
    return {
        "post_id": m["id"],
        "post_permalink": m.get("permalink", ""),
        "comment_id": c["id"],
        "parent_comment_id": parent or "",
        "username": c.get("username", ""),
        "text": (c.get("text") or "").replace("\n", " "),
        "timestamp": c.get("timestamp", ""),
        "likes": c.get("like_count", 0),
    }


# ---------- summary ----------

def num(v):
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v) if "." in str(v) else int(v)
    except (TypeError, ValueError):
        return 0


def interactions(p):
    return num(p["likes"]) + num(p["comments"]) + num(p["saves"]) + num(p["shares"])


def _avg(xs):
    return round(sum(xs) / len(xs), 1) if xs else 0


def _best(buckets):
    """Key with the highest average; ignore one-post buckets when others exist (one lucky post isn't a pattern)."""
    pool = {k: v for k, v in buckets.items() if len(v) >= 2} or buckets
    return max(pool, key=lambda k: _avg(pool[k])) if pool else None


def build_summary(username, posts, comments, year, tz_name, now=None):
    tz = ZoneInfo(tz_name)
    now = now or datetime.now(timezone.utc)
    start = datetime(year, 1, 1, tzinfo=tz)
    period_end = min(datetime(year + 1, 1, 1, tzinfo=tz), now)
    minutes = max((period_end - start).total_seconds() / 60, 1)
    days = max(minutes / 1440, 1)

    totals = {k: sum(num(p.get(k)) for p in posts) for k in ["likes", "comments", "saves", "shares", "reach", "views", "items"]}

    def brief(p):
        return {f: (num(p.get(f)) if f in totals else p.get(f, "")) for f in POST_FIELDS if f != "id"}

    def top(k, n=5):
        ranked = sorted((p for p in posts if num(p[k]) > 0), key=lambda p: num(p[k]), reverse=True)[:n]
        return [brief(p) for p in ranked]

    reels = [p for p in posts if p["format"] == "Reel"]
    # Reels rank by views (likes break ties, and stand in where views are missing).
    top_reels = [brief(p) for p in sorted(reels, key=lambda p: (num(p["views"]), num(p["likes"])), reverse=True)[:5]]

    by_month, by_weekday, by_hour = defaultdict(int), defaultdict(list), defaultdict(list)
    by_format = defaultdict(list)
    for p in posts:
        d = parse_ts(p["date"]).astimezone(tz)
        i = interactions(p)
        by_month[d.strftime("%Y-%m")] += i
        by_weekday[d.strftime("%A")].append(i)
        by_hour[d.hour].append(i)
        by_format[p["format"]].append(i)

    owner = (username or "").lower()
    commenters = Counter(c["username"] for c in comments if c["username"] and c["username"].lower() != owner)

    return {
        "account": username,
        "year": year,
        "timezone": tz_name,
        "generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "posts": len(posts),
        "totals": totals,
        "saves_every_minutes": round(minutes / totals["saves"], 1) if totals["saves"] else None,
        "likes_per_day": round(totals["likes"] / days, 1),
        "comment_rows_collected": len(comments),
        "top_by_likes": top("likes"),
        "top_by_saves": top("saves"),
        "top_by_shares": top("shares"),
        "top_by_comments": top("comments"),
        "top_by_views": top("views"),
        "top_reels": top_reels,
        "interactions_by_month": dict(sorted(by_month.items())),
        "best_month": max(by_month, key=by_month.get) if by_month else None,
        "avg_interactions_by_weekday": {k: _avg(v) for k, v in by_weekday.items()},
        "best_weekday": _best(by_weekday),
        "avg_interactions_by_hour": {str(k): _avg(v) for k, v in sorted(by_hour.items())},
        "best_hour": _best(by_hour),
        "by_format": {k: {"posts": len(v), "interactions": sum(v), "avg_interactions": _avg(v)}
                      for k, v in by_format.items()},
        "best_format": _best(by_format),
        "top_commenters": [{"username": u, "comments": n} for u, n in commenters.most_common(10)],
    }


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


# ---------- CLI ----------

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Fetch a year of your own Instagram data for the Wrapped page.")
    p.add_argument("--year", type=int, default=int(os.environ.get("YEAR", datetime.now().year)))
    p.add_argument("--out", default="ig_output", help="output folder (default: ig_output)")
    p.add_argument("--tz", default=os.environ.get("TIMEZONE", "UTC"),
                   help="IANA timezone for months, weekdays and hours, e.g. America/New_York (default: UTC)")
    p.add_argument("--no-comments", action="store_true", help="skip fetching comments (faster, no Top Fans card)")
    p.add_argument("--api-version", default=os.environ.get("API_VERSION", DEFAULT_VERSION))
    p.add_argument("--env-file", default=".env", help="local env file to read (default: .env)")
    p.add_argument("--exchange-token", action="store_true",
                   help="swap IG_TOKEN for a ~60-day token and save it to the env file, then exit")
    return p.parse_args(argv)


def run_exchange(args):
    app_id, app_secret = os.environ.get("META_APP_ID"), os.environ.get("META_APP_SECRET")
    if not (app_id and app_secret):
        sys.exit("Set META_APP_ID and META_APP_SECRET (in .env or your environment) first.")
    g = Graph(os.environ["IG_TOKEN"], args.api_version, secrets=[app_secret])
    token, expires_in = exchange_token(g, app_id, app_secret)
    save_env_value(args.env_file, "IG_TOKEN", token)
    days = f" (expires in about {round(expires_in / 86400)} days)" if expires_in else ""
    print(f"Saved a long-lived token to {args.env_file}{days}. It was not printed on purpose.")


def run_fetch(args):
    tz = ZoneInfo(args.tz)
    start, end = datetime(args.year, 1, 1, tzinfo=tz), datetime(args.year + 1, 1, 1, tzinfo=tz)
    g = Graph(os.environ["IG_TOKEN"], args.api_version)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ig_id, username = find_ig_account(g)
    posts = get_media(g, ig_id, start, end)
    print(f"Found {len(posts)} posts in {args.year}")

    post_rows, comment_rows = [], []
    for i, m in enumerate(posts, 1):
        print(f"[{i}/{len(posts)}] {m.get('permalink', m['id'])}")
        post_rows.append(post_row(m, get_insights(g, m["id"])))
        if not args.no_comments:
            comment_rows += [comment_row(m, c, parent) for c, parent in get_comments(g, m["id"])]
        time.sleep(0.2)

    write_csv(out / "posts.csv", POST_FIELDS, post_rows)
    if not args.no_comments:
        write_csv(out / "comments.csv", COMMENT_FIELDS, comment_rows)
    summary = build_summary(username, post_rows, comment_rows, args.year, args.tz)
    print("Saving the pictures for your top posts...")
    embed_images(summary)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nDone. Open wrapped/index.html and load {out / 'summary.json'}.")
    print("These files contain real data (including other people's comments). Do not commit or share them.")


def main(argv=None):
    args = parse_args(argv)
    load_env(args.env_file)
    if not os.environ.get("IG_TOKEN"):
        sys.exit("Set IG_TOKEN first (environment variable or .env file). See README step 8.")
    try:
        ZoneInfo(args.tz)
    except (ZoneInfoNotFoundError, ValueError):
        sys.exit(f"Unknown timezone {args.tz!r}. Use an IANA name like America/New_York or Europe/London.")
    try:
        run_exchange(args) if args.exchange_token else run_fetch(args)
    except ApiError as e:
        sys.exit(f"Error: {e}")  # already scrubbed


if __name__ == "__main__":
    main()
