import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1]))
import training_video_kit as kit


class KitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        Image.new("RGB", (200, 100)).save(self.folder / "a.png")

    def load(self, **changes):
        path = self.folder / "p.json"
        path.write_text(json.dumps({"steps": [{"image": "a.png", "say": "Hello", **changes}]}))
        return kit.load_project(path)

    def test_valid_project(self):
        self.assertEqual(len(self.load(highlight=[0, 0, 200, 100], zoom=2)["steps"]), 1)

    def test_bad_settings_are_rejected(self):
        for bad in ({"image": "missing.png"}, {"say": " "}, {"zoom": 9}, {"zoom": True},
                    {"highlight": [150, 0, 100, 10]}, {"highlight": [1, 2]}, {"typo": 1}):
            with self.subTest(bad), self.assertRaises(kit.ProjectError):
                self.load(**bad)

    def test_captions_keep_every_word_and_fill_the_time(self):
        words = "One short sentence here for testing. " * 5
        captions = kit.split_captions(words)
        self.assertEqual(" ".join(captions).split(), words.split())
        self.assertAlmostEqual(kit.time_captions(captions, 12)[-1][1], 12)

    def test_crop_stays_inside(self):
        self.assertEqual(kit.crop_box((200, 100), (200, 0), 2), (100, 0, 200, 50))

    def test_srt_time(self):
        self.assertEqual(kit.srt_time(3661.5), "01:01:01,500")

    def test_render(self):
        self.load(zoom=2)
        kit.render(self.folder / "p.json", self.folder / "out.mp4")
        self.assertGreater((self.folder / "out.mp4").stat().st_size, 1000)
        self.assertIn("Hello", (self.folder / "out.srt").read_text())


if __name__ == "__main__":
    unittest.main()
