"""Offline tests for render_cards.py's handling of what the page reports back."""
import base64
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import render_cards as r  # noqa: E402


class ParseTitleTests(unittest.TestCase):
    def test_count(self):
        self.assertEqual(r.parse_title("<html><head><title>cards:9</title></head></html>"), 9)

    def test_page_error_is_reported(self):
        with self.assertRaises(SystemExit) as cm:
            r.parse_title("<title>error:That file isn't a summary.json from the fetcher.</title>")
        self.assertIn("summary.json", str(cm.exception.code))

    def test_page_never_loaded(self):
        with self.assertRaises(SystemExit):
            r.parse_title("<title>Instagram Wrapped</title>")


class AvatarTests(unittest.TestCase):
    def test_png_becomes_data_url(self):
        with tempfile.TemporaryDirectory() as d:
            pic = Path(d) / "me.PNG"
            pic.write_bytes(b"fake png bytes")
            self.assertEqual(r.avatar_data_url(pic), "data:image/png;base64," + base64.b64encode(b"fake png bytes").decode())

    def test_other_files_are_refused(self):
        with self.assertRaises(SystemExit):
            r.avatar_data_url("notes.txt")
        with self.assertRaises(SystemExit):
            r.avatar_data_url("missing.jpg")


if __name__ == "__main__":
    unittest.main()
