# SPDX-License-Identifier: GPL-3.0-only
"""Main-stage input guards without controlling a device."""
import time
import unittest
from unittest.mock import Mock, patch
import numpy as np

from fisher.adb import PHONE_DEFAULTS, Frame, validate_phone_settings
from fisher.formations_controller import FormationAction
from fisher.formations_runtime import FormationsRunner


class RuntimeTests(unittest.TestCase):
    @patch("fisher.phone_runtime.Adb")
    def setUp(self, _):
        self.runner = FormationsRunner("adb", "test", dict(PHONE_DEFAULTS), (2670, 1200))
        self.runner.controller = Mock()
        self.runner.active.set()
        self.runner.observe_only = False
        self.runner.foreground_ok = True
        self.runner.foreground_at = time.perf_counter()
        self.frame = Frame(np.zeros((1602, 720, 3), np.uint8), time.perf_counter(),
                           time.perf_counter(), .02, 1)
        self.action = FormationAction("place", (.1, .74), (.5, .4), "fish", (1, 2))

    def test_roster_capture_uses_enough_detail_for_portraits_and_digits(self):
        self.assertEqual((self.runner.capture.width, self.runner.capture.height), (720, 1602))
        self.assertEqual(self.runner.capture.bitrate, 6000000)

    def test_drag_maps_crop_and_stream_coordinates_to_physical_screen(self):
        self.assertTrue(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.adb.swipe.assert_called_once()
        start, end, duration = self.runner.adb.swipe.call_args.args
        for actual, expected in zip((*start, *end), (120., 1975.8, 600., 1068.)):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(duration, 1400)
        self.runner.controller.commit.assert_called_once()

    def test_observation_stale_frame_focus_and_pending_pause_block_input(self):
        for guard in ("observe", "stale", "focus", "pause", "stop"):
            with self.subTest(guard=guard):
                self.runner.observe_only = guard == "observe"
                self.runner.foreground_ok = guard != "focus"
                self.runner.foreground_at = time.perf_counter()
                if guard == "pause":
                    self.runner.commands.put(("pause", "test"))
                if guard == "stop":
                    self.runner.stop.set()
                frame = self.frame
                if guard == "stale":
                    frame = Frame(frame.image, time.perf_counter() - 5, frame.received_at, .02, 2)
                self.assertFalse(self.runner._send_action(self.action, frame, (0, 0, 720, 1602)))
                if guard == "pause":
                    self.runner.commands.get()
        self.runner.adb.swipe.assert_not_called()
        self.runner.controller.commit.assert_not_called()

    def test_uncertain_drag_pauses_without_repeating_or_committing(self):
        self.runner.adb.swipe.side_effect = OSError("timeout")
        self.assertFalse(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.controller.commit.assert_not_called()
        self.runner.controller.invalidate.assert_called_once()
        self.assertFalse(self.runner.active.is_set())

    def test_settings_reject_nonfinite_or_unbounded_retry_values(self):
        for invalid in (-1, 11, .5, True, float("nan")):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                validate_phone_settings(dict(PHONE_DEFAULTS, formations_retry_limit=invalid))


if __name__ == "__main__":
    unittest.main()
