"""Offline tests for follow_card.py: every API call goes to a fake session."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import follow_card as fc  # noqa: E402
import ig_wrapped_fetch as f  # noqa: E402
from test_fetch import Resp, err, graph  # noqa: E402


def found(user, followers, pic="https://cdn.example/p.jpg"):
    return Resp(200, {"business_discovery": {"username": user, "name": user.title(),
                                             "followers_count": followers, "profile_picture_url": pic}})


class FetchAccountsTests(unittest.TestCase):
    def test_keeps_only_accounts_over_the_minimum(self):
        g, s = graph(found("big", 5000), found("edge", 1000), found("small", 20), err(110))
        kept = fc.fetch_accounts(g, "1", ["big", "edge", "small", "missing"], 1000, get_image=lambda u: "data:image/png;base64,AA")
        self.assertEqual([a["username"] for a in kept], ["big"])
        self.assertEqual(kept[0]["picture"], "data:image/png;base64,AA")
        self.assertIn("business_discovery.username(big)", s.calls[0][1]["fields"])

    def test_token_error_stops_the_run(self):
        g, _ = graph(err(190))
        with self.assertRaises(f.ApiError):
            fc.fetch_accounts(g, "1", ["big"], 1000)


class PageTests(unittest.TestCase):
    def test_short_counts(self):
        self.assertEqual([fc.short(n) for n in (999, 1000, 48200, 1_500_000)], ["999", "1K", "48.2K", "1.5M"])

    def test_names_are_escaped_and_bad_pictures_dropped(self):
        page = fc.page_html([{"username": "a", "name": "<script>x</script>", "followers": 2000,
                              "picture": "javascript:alert(1)"}], "me", 2026, "", "")
        self.assertNotIn("<script>x", page)
        self.assertNotIn("javascript:", page)


if __name__ == "__main__":
    unittest.main()
