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
        shots, _ = parse_timeline(raw, global_prompt="same person")
        self.assertEqual([shot.frames for shot in shots], [124, 22])
        self.assertEqual(shots[0].prompt, "same person\n\nwalks in")
        self.assertFalse(shots[0].continuity)
        self.assertTrue(shots[1].continuity)
        self.assertEqual(shots[1].image_files, ("portrait.jpg",))

    def test_duration_without_frame_count_uses_the_nearest_grid_point(self):
        raw = json.dumps({"segments": [{"prompt": "shot", "durationSec": 15}]})
        shots, _ = parse_timeline(raw)
        self.assertEqual(shots[0].frames, 362)

    def test_minimax_director_timeline(self):
        raw = json.dumps({
            "version": 5,
            "frameRate": 24,
            "output": {"width": 480, "height": 864, "continuityEnabled": True},
            "global": {"prompt": ""},
            "segments": [
                {"prompt": "shot one", "frameCount": 362, "durationSec": 15,
                 "continuityFromPrev": False, "refs": [{"imageFile": "portrait.jpg"}]},
                {"prompt": "shot two", "length": 362, "continuityFromPrev": True,
                 "refs": [{"imageFile": "portrait.jpg"}], "refVideos": [], "refAudios": []},
            ],
        })
        shots, layout = parse_timeline(raw)
        self.assertEqual(len(shots), 2)
        self.assertEqual(shots[0].frames, 362)
        self.assertEqual(shots[0].image_files, ("portrait.jpg",))
        self.assertTrue(shots[1].continuity)
        self.assertFalse(shots[0].continuity)
        self.assertEqual(layout.width, 480)
        self.assertTrue(layout.continuity_enabled)

    def test_widget_prompt_overrides_embedded_global_prompt(self):
        raw = json.dumps({
            "global": {"commonEnabled": True, "prompt": "from timeline"},
            "batchWorkspaces": {"r2v": {"globalCommon": {"commonEnabled": True, "prompt": "from timeline"}}},
            "segments": [{"prompt": "shot", "frames": 22}],
        })
        shots, _ = parse_timeline(raw)
        self.assertIn("from timeline", shots[0].prompt)
        shots2, _ = parse_timeline(raw, global_prompt="from widget")
        self.assertTrue(shots2[0].prompt.startswith("from widget"))

    def test_global_prompt_is_used_when_the_group_prompt_is_empty(self):
        raw = json.dumps({
            "global": {"prompt": "same person, indoor light", "commonEnabled": False},
            "segments": [{"prompt": "", "frames": 22, "refs": [{"imageFile": "001.jpg"}]}],
        })
        shots, _ = parse_timeline(raw)
        self.assertEqual(shots[0].prompt, "same person, indoor light")
        self.assertEqual(shots[0].image_files, ("001.jpg",))

    def test_reference_video_in_the_timeline_is_accepted(self):
        raw = json.dumps({"segments": [{
            "prompt": "shot", "frames": 22,
            "referenceVideo": {"videoFile": "guide.mp4"},
        }]})
        shots, _ = parse_timeline(raw)
        self.assertEqual(shots[0].video_files, ("guide.mp4",))

    def test_ref_videos_list(self):
        raw = json.dumps({"segments": [{
            "prompt": "shot", "frames": 22,
            "refVideos": [{"videoFile": "a.mp4"}, {"fileName": "b.mp4"}],
        }]})
        shots, _ = parse_timeline(raw)
        self.assertEqual(shots[0].video_files, ("a.mp4", "b.mp4"))

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_timeline(json.dumps({"segments": [{"prompt": "  ", "frames": 22}]}))

    def test_timeline_output_resolution_overrides_stale_node_dims(self):
        raw = json.dumps({
            "version": 5,
            "output": {"width": 768, "height": 1376},
            "segments": [{"prompt": "shot", "frames": 22}],
        })
        _, layout = parse_timeline(raw, width=320, height=576)
        self.assertEqual(layout.width, 768)
        self.assertEqual(layout.height, 1376)


if __name__ == "__main__":
    unittest.main()