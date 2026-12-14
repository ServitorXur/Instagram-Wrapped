"""Offline tests: every API call goes to a fake session. The 'token' below is fake."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ig_wrapped_fetch as f  # noqa: E402

FAKE_TOKEN = "EAAfake" + "x" * 40
NEW_TOKEN = "EAAnew" + "y" * 20  # built up so secret scanners do not flag a fake token


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = str(body)

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    """Answers each get() with the next queued item (Resp or exception) and records calls."""

    def __init__(self, *queue):
        self.headers, self.queue, self.calls = {}, list(queue), []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def err(code, status=400, msg="boom"):
    return Resp(status, {"error": {"code": code, "message": msg}})


def graph(*queue, secrets=()):
    s = FakeSession(*queue)
    return f.Graph(FAKE_TOKEN, secrets=secrets, session=s, sleep=lambda _: None), s


class GraphClientTests(unittest.TestCase):
    def test_token_goes_in_header_not_query(self):
        g, s = graph(Resp(200, {"ok": 1}))
        g.get("me", {"fields": "id"})
        url, params = s.calls[0]
        self.assertEqual(s.headers["Authorization"], f"Bearer {FAKE_TOKEN}")
        self.assertNotIn("access_token", url)
        self.assertNotIn("access_token", params)

    def test_paging_link_has_access_token_stripped(self):
        nxt = f"https://graph.facebook.com/v23.0/1/media?limit=50&access_token={FAKE_TOKEN}&after=abc"
        g, s = graph(Resp(200, {"data": [1], "paging": {"next": nxt}}), Resp(200, {"data": [2]}))
        self.assertEqual(list(g.paginate("1/media")), [1, 2])
        self.assertNotIn(FAKE_TOKEN, s.calls[1][0])
        self.assertIn("after=abc", s.calls[1][0])

    def test_expired_token_error_is_clear_and_scrubbed(self):
        g, _ = graph(err(190, msg=f"bad token {FAKE_TOKEN}"))
        with self.assertRaises(f.ApiError) as cm:
            g.get("me")
        self.assertEqual(cm.exception.code, 190)
        self.assertIn("expired", str(cm.exception))
        self.assertNotIn(FAKE_TOKEN, str(cm.exception))
        self.assertFalse(cm.exception.recoverable)

    def test_permission_error_hint(self):
        g, _ = graph(err(200))
        with self.assertRaises(f.ApiError) as cm:
            g.get("me")
        self.assertIn("permission", str(cm.exception))

    def test_network_error_url_is_scrubbed(self):
        boom = requests.ConnectionError(f"failed: https://x/?access_token={FAKE_TOKEN}&client_secret=shh")
        g, _ = graph(boom, boom, boom, boom)
        with self.assertRaises(f.ApiError) as cm:
            g.get("me")
        self.assertNotIn(FAKE_TOKEN, str(cm.exception))
        self.assertNotIn("shh", str(cm.exception))

    def test_rate_limit_retries_then_succeeds(self):
        g, s = graph(err(4), Resp(429, ValueError()), Resp(200, {"ok": 1}))
        self.assertEqual(g.get("me"), {"ok": 1})
        self.assertEqual(len(s.calls), 3)

    def test_scrub_catches_app_secret_and_any_meta_token(self):
        g, _ = graph(secrets=["topsecret"])
        out = g.scrub("topsecret EAAotherTOKEN123456 access_token=abc")
        self.assertNotIn("topsecret", out)
        self.assertNotIn("EAAotherTOKEN123456", out)
        self.assertNotIn("abc", out)


class FetchTests(unittest.TestCase):
    def test_insights_single_call(self):
        data = [{"name": m, "values": [{"value": i}]} for i, m in enumerate(f.METRICS)]
        g, s = graph(Resp(200, {"data": data}))
        self.assertEqual(f.get_insights(g, "1")["saved"], 1)
        self.assertEqual(len(s.calls), 1)

    def test_insights_falls_back_per_metric(self):
        one = lambda name, v: Resp(200, {"data": [{"name": name, "values": [{"value": v}]}]})
        g, _ = graph(err(100), one("reach", 10), err(100), one("shares", 3), one("views", 99),
                     Resp(200, {"data": [{"name": "total_interactions", "total_value": {"value": 7}}]}))
        self.assertEqual(f.get_insights(g, "1"), {"reach": 10, "shares": 3, "views": 99, "total_interactions": 7})

    def test_insights_expired_token_is_not_swallowed(self):
        g, _ = graph(err(190))
        with self.assertRaises(f.ApiError):
            f.get_insights(g, "1")

    def test_get_media_filters_year_in_local_tz_and_skips_pinned(self):
        # Fixed UTC-6: real zones' future rules differ between tzdata versions (Linux CI vs the tzdata package).
        tz = ZoneInfo("Etc/GMT+6")
        start, end = datetime(2026, 1, 1, tzinfo=tz), datetime(2027, 1, 1, tzinfo=tz)
        media = [
            {"id": "pinned", "timestamp": "2024-05-01T00:00:00+0000"},
            {"id": "next-year", "timestamp": "2027-01-01T07:00:00+0000"},   # 2027-01-01 01:00 local
            {"id": "nye", "timestamp": "2027-01-01T05:00:00+0000"},         # 2026-12-31 23:00 local
            {"id": "jan", "timestamp": "2026-01-01T07:00:00+0000"},
            {"id": "utc-only", "timestamp": "2026-01-01T03:00:00+0000"},    # 2025-12-31 local
        ] + [{"id": f"old{i}", "timestamp": "2025-06-01T00:00:00+0000"} for i in range(5)]
        g, _ = graph(Resp(200, {"data": media}))
        self.assertEqual([m["id"] for m in f.get_media(g, "ig", start, end)], ["nye", "jan"])

    def test_comments_with_replies(self):
        body = {"data": [{"id": "c1", "username": "a", "replies": {"data": [{"id": "r1", "username": "b"}]}}]}
        g, _ = graph(Resp(200, body))
        self.assertEqual([(c["id"], p) for c, p in f.get_comments(g, "1")], [("c1", None), ("r1", "c1")])

    def test_post_format(self):
        self.assertEqual(f.post_format({"media_product_type": "REELS", "media_type": "VIDEO"}), "Reel")
        self.assertEqual(f.post_format({"media_product_type": "FEED", "media_type": "CAROUSEL_ALBUM"}), "Carousel")
        self.assertEqual(f.post_format({"media_product_type": "FEED", "media_type": "IMAGE"}), "Photo")


def row(date, fmt, likes, saves=0, shares=0, comments=0, reach="", views=""):
    return {"id": date, "date": date, "format": fmt, "type": "", "media_type": "", "permalink": f"p/{date}",
            "caption": "c", "likes": likes, "comments": comments, "saves": saves, "shares": shares,
            "reach": reach, "views": views, "total_interactions": ""}


class SummaryTests(unittest.TestCase):
    def test_summary(self):
        posts = [
            row("2026-03-02T23:00:00+0000", "Reel", 100, saves=10, shares=5, reach=1000, views=5000),  # Mon 17:00 CST
            row("2026-03-09T23:00:00+0000", "Reel", 80, saves=2, reach=800),                             # Mon 18:00 CDT
            row("2026-07-04T15:00:00+0000", "Photo", 10, saves=30, shares=1),                            # Sat
            row("2026-07-05T15:00:00+0000", "Photo", 5, saves=""),                                       # missing metric
        ]
        comments = [{"username": u} for u in ["fan1", "fan1", "fan2", "Owner", ""]]
        now = datetime(2027, 2, 1, tzinfo=timezone.utc)
        s = f.build_summary("owner", posts, comments, 2026, "America/Winnipeg", now=now)

        self.assertEqual(s["posts"], 4)
        self.assertEqual(s["totals"]["likes"], 195)
        self.assertEqual(s["totals"]["saves"], 42)
        self.assertEqual(s["totals"]["reach"], 1800)
        self.assertEqual(s["top_by_likes"][0]["likes"], 100)
        self.assertEqual(s["top_by_saves"][0]["saves"], 30)
        self.assertEqual(s["best_format"], "Reel")
        self.assertEqual(s["best_weekday"], "Monday")
        self.assertEqual(s["best_month"], "2026-03")
        self.assertIn("17", s["avg_interactions_by_hour"])
        self.assertEqual(s["top_commenters"], [{"username": "fan1", "comments": 2}, {"username": "fan2", "comments": 1}])
        self.assertAlmostEqual(s["saves_every_minutes"], round(525600 / 42, 1))
        self.assertEqual(s["likes_per_day"], round(195 / 365, 1))

    def test_empty_year(self):
        s = f.build_summary("owner", [], [], 2026, "UTC", now=datetime(2026, 6, 1, tzinfo=timezone.utc))
        self.assertEqual(s["posts"], 0)
        self.assertIsNone(s["saves_every_minutes"])
        self.assertIsNone(s["best_format"])


class EnvAndExchangeTests(unittest.TestCase):
    def test_exchange_and_save_env(self):
        g, s = graph(Resp(200, {"access_token": NEW_TOKEN, "expires_in": 5184000}),
                     secrets=["appsecret"])
        token, exp = f.exchange_token(g, "123", "appsecret")
        self.assertEqual((token, exp), (NEW_TOKEN, 5184000))
        self.assertTrue(s.calls[0][0].endswith("/oauth/access_token"))

        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / ".env"
            env.write_text("IG_TOKEN=old\nMETA_APP_ID=123\n", encoding="utf-8")
            f.save_env_value(env, "IG_TOKEN", token)
            text = env.read_text(encoding="utf-8")
            self.assertIn("META_APP_ID=123", text)
            self.assertIn(f"IG_TOKEN={NEW_TOKEN}", text)
            self.assertNotIn("IG_TOKEN=old", text)

            os.environ.pop("ZZ_TEST_KEY", None)
            env.write_text("# comment\nZZ_TEST_KEY='v'\n", encoding="utf-8")
            f.load_env(env)
            self.assertEqual(os.environ.pop("ZZ_TEST_KEY"), "v")


class ImageTests(unittest.TestCase):
    def test_carousel_slides_count_as_items(self):
        carousel = {"id": "1", "timestamp": "2026-01-01T00:00:00+0000", "media_type": "CAROUSEL_ALBUM",
                    "children": {"data": [{}, {}, {}]}}
        single = {"id": "2", "timestamp": "2026-01-01T00:00:00+0000", "media_type": "IMAGE"}
        self.assertEqual(f.post_row(carousel, {})["items"], 3)
        self.assertEqual(f.post_row(single, {})["items"], 1)

    def test_which_picture_a_post_uses(self):
        self.assertEqual(f.post_image_url({"media_type": "IMAGE", "media_url": "photo"}), "photo")
        self.assertEqual(f.post_image_url({"media_type": "VIDEO", "media_url": "clip.mp4", "thumbnail_url": "cover"}), "cover")
        album = {"media_type": "CAROUSEL_ALBUM", "children": {"data": [
            {"media_type": "VIDEO", "thumbnail_url": "first-cover"}, {"media_type": "IMAGE", "media_url": "second"}]}}
        self.assertEqual(f.post_image_url(album), "first-cover")
        self.assertEqual(f.post_image_url({"media_type": "IMAGE"}), "")

    def test_download_sends_no_token_and_checks_type(self):
        calls = []

        def get(url, **kw):
            calls.append(kw)
            r = Resp(200, None)
            r.headers, r.content = {"Content-Type": "image/jpeg"}, b"jpg"
            return r

        self.assertEqual(f.image_data_url("https://cdn/x.jpg", get), "data:image/jpeg;base64,anBn")
        self.assertNotIn("headers", calls[0])  # nothing that could carry the Authorization header

        def html(url, **kw):
            r = Resp(200, None)
            r.headers, r.content = {"Content-Type": "text/html"}, b"<html>"
            return r

        self.assertEqual(f.image_data_url("https://cdn/x.jpg", html), "")

        def boom(url, **kw):
            raise requests.ConnectionError("down")

        self.assertEqual(f.image_data_url("https://cdn/x.jpg", boom), "")

    def test_embed_images_downloads_each_link_once(self):
        fetched = []

        def get(url, **kw):
            fetched.append(url)
            r = Resp(200, None)
            r.headers, r.content = {"Content-Type": "image/png"}, b"png"
            return r

        s = {"top_by_likes": [{"image_url": "a"}, {"image_url": ""}], "top_reels": [{"image_url": "a"}],
             "top_by_views": [{"image_url": "b"}], "top_by_comments": [{"image_url": "a"}]}
        f.embed_images(s, get)
        self.assertEqual(fetched, ["a", "b"])
        self.assertTrue(s["top_by_views"][0]["image"].startswith("data:image/png;base64,"))
        self.assertTrue(s["top_by_likes"][0]["image"].startswith("data:image/png;base64,"))
        self.assertNotIn("image", s["top_by_likes"][1])
        self.assertEqual(s["top_reels"][0]["image"], s["top_by_likes"][0]["image"])

    def test_top_reels_rank_by_views(self):
        posts = [row("2026-03-02T23:00:00+0000", "Reel", 500, views=100),
                 row("2026-03-03T23:00:00+0000", "Reel", 10, views=9000),
                 row("2026-03-04T23:00:00+0000", "Photo", 999)]
        s = f.build_summary("owner", posts, [], 2026, "UTC", now=datetime(2027, 1, 2, tzinfo=timezone.utc))
        self.assertEqual([p["views"] for p in s["top_reels"]], [9000, 100])

if __name__ == "__main__":
    unittest.main()
