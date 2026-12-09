import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plan import frames_for_seconds, parse_timeline, validate_frames


class FrameGridTest(unittest.TestCase):
    def test_five_seconds_matches_the_director(self):
        self.assertEqual(frames_for_seconds(5), 124)

    def test_fifteen_seconds_is_362_not_a_shorter_grid_point(self):
        self.assertEqual(frames_for_seconds(15), 362)

    def test_explicit_grid_frames_pass_through(self):
        self.assertEqual(validate_frames(22), 22)
        self.assertEqual(validate_frames(362), 362)

    def test_off_grid_frames_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_frames(360)


class TimelineTest(unittest.TestCase):
    def test_version_one_and_shared_reference_files(self):
        raw = json.dumps({"version": 1, "segments": [
            {"prompt": "walks in", "seconds": 5, "continuityFromPrev": False},
            {"prompt": "turns", "frames": 22, "continuityFromPrev": True, "imageFile": "portrait.jpg"},
        ]})
        shots = parse_timeline(raw, global_prompt="same person", reference_files="portrait.jpg, extra.png")
        self.assertEqual([shot.frames for shot in shots], [124, 22])
        self.assertEqual(shots[0].prompt, "same person\nwalks in")
        self.assertFalse(shots[0].continuity)
        self.assertTrue(shots[1].continuity)
        self.assertEqual(shots[1].image_files, ("portrait.jpg", "extra.png"))

    def test_duration_without_frame_count_uses_the_nearest_grid_point(self):
        raw = json.dumps({"segments": [{"prompt": "shot", "durationSec": 15}]})
        self.assertEqual(parse_timeline(raw)[0].frames, 362)

    def test_minimax_director_timeline(self):
        raw = json.dumps({
            "version": 5,
            "frameRate": 24,
            "global": {"prompt": ""},
            "segments": [
                {"prompt": "shot one", "frameCount": 362, "durationSec": 15,
                 "continuityFromPrev": False, "refs": [{"imageFile": "portrait.jpg"}]},
                {"prompt": "shot two", "length": 362, "continuityFromPrev": True,
                 "refs": [{"imageFile": "portrait.jpg"}], "refVideos": [], "refAudios": []},
            ],
        })
        shots = parse_timeline(raw)
        self.assertEqual(len(shots), 2)
        self.assertEqual(shots[0].frames, 362)
        self.assertEqual(shots[0].image_files, ("portrait.jpg",))
        self.assertTrue(shots[1].continuity)
        self.assertFalse(shots[0].continuity)

    def test_widget_prompt_overrides_embedded_global_prompt(self):
        raw = json.dumps({
            "global": {"prompt": "from timeline"},
            "segments": [{"prompt": "shot", "frames": 22}],
        })
        self.assertTrue(parse_timeline(raw)[0].prompt.startswith("from timeline"))
        self.assertTrue(parse_timeline(raw, global_prompt="from widget")[0].prompt.startswith("from widget"))

    def test_reference_video_in_the_timeline_is_rejected(self):
        raw = json.dumps({"segments": [{
            "prompt": "shot", "frames": 22,
            "referenceVideo": {"videoFile": "guide.mp4"},
        }]})
        with self.assertRaises(ValueError):
            parse_timeline(raw)

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_timeline(json.dumps({"segments": [{"prompt": "  ", "frames": 22}]}))


if __name__ == "__main__":
    unittest.main()
