# SPDX-License-Identifier: GPL-3.0-only
"""Fishing localization learns offsets from confirmed controls, never guesses."""
import time
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from adb_app import PHONE_DEFAULTS
from fisher.adb import Frame
from fisher.config import ROOT
from fisher.controller import Decision
from fisher.phone_runtime import PhoneRunner
from fisher.phone_vision import PhoneDetector, RodRewards
from tests.fixtures import make_frame


def shifted(image, x, y):
    height, width = image.shape[:2]
    return cv2.warpAffine(image, np.float32([[1, 0, x], [0, 1, y]]),
                          (width, height), borderValue=(30, 30, 30))


class RodRewardTests(unittest.TestCase):
    def test_only_prompt_opens_rewards_and_claim_is_sent_once(self):
        rods = RodRewards()
        image = np.zeros((721, 324, 3), np.uint8)

        def place(name, x, y):
            template = cv2.imread(str(ROOT / 'assets/templates' / f'rod_{name}.png'))
            h, w = template.shape[:2]
            image[y:y+h, x:x+w] = template

        place('icon', 273, 623)
        self.assertIsNone(rods.observe(image, 'IDLE', 0))
        place('tag', 151, 584)
        self.assertIsNone(rods.observe(image, 'TIMING', 1))
        self.assertEqual(rods.observe(image, 'IDLE', 2), (None, None))
        action, point = rods.observe(image, 'IDLE', 2.2)
        self.assertEqual(action, 'ROD_OPEN')
        self.assertAlmostEqual(point[0], .89, places=2)
        rods.dispatched(action, 2.2)
        image.fill(0)
        place('fish', 126, 46)
        place('close', 149, 686)
        self.assertEqual(rods.observe(image, 'UNKNOWN', 4), (None, None))
        place('claim', 268, 576)
        rods.observe(image, 'UNKNOWN', 5)
        action, _ = rods.observe(image, 'UNKNOWN', 5.2)
        self.assertEqual(action, 'ROD_CLAIM')
        rods.dispatched(action, 5.2)
        self.assertEqual(rods.observe(image, 'UNKNOWN', 8), (None, None))
        image[576:612] = 0
        rods.observe(image, 'UNKNOWN', 9)
        self.assertEqual(rods.observe(image, 'UNKNOWN', 10), (None, None))
        self.assertEqual(rods.observe(image, 'UNKNOWN', 11)[0], 'ROD_EXIT')
        self.assertIsNone(rods.observe(image, 'IDLE', 12))

    def test_final_batch_confirmation_uses_detected_button_only_after_claim(self):
        image = np.zeros((800, 360, 3), np.uint8)
        rods = RodRewards()
        point = (.5, .937)
        self.assertIsNone(rods.observe(image, 'RESULT', 0, claim_point=point))
        rods.dispatched('ROD_OPEN', 1)
        self.assertEqual(rods.observe(image, 'RESULT', 2, claim_point=point), (None, None))
        rods.dispatched('ROD_CLAIM', 3)
        rods.resume(60)
        self.assertGreater(rods.deadline, 60)
        self.assertEqual(rods.observe(image, 'RESULT', 61, claim_point=(.25, .94)), (None, None))
        self.assertEqual(rods.observe(image, 'RESULT', 62, claim_point=point), (None, None))
        action, target = rods.observe(image, 'RESULT', 62.2, claim_point=point)
        self.assertEqual(action, 'ROD_NEXT')
        np.testing.assert_allclose(target, point)
        rods.dispatched(action, 63)
        deadline = rods.deadline
        rods.dispatched(action, 66)
        self.assertEqual(rods.deadline, deadline)

    def test_four_card_summary_requires_all_four_frames(self):
        image = np.zeros((800, 360, 3), np.uint8)
        for top in (226, 403):
            for left in (62, 196):
                color = (0, 210, 255) if left == 62 else (255, 255, 255)
                cv2.rectangle(image, (left+3, top+3), (left+100, top+146), color, 6)
        cv2.rectangle(image, (18, 709), (342, 751), (42, 200, 120), -1)
        rods = RodRewards()
        rods.dispatched('ROD_OPEN', 0)
        rods.dispatched('ROD_CLAIM', 1)
        rods.observe(image, 'RESULT', 4)
        action, point = rods.observe(image, 'RESULT', 4.2)
        self.assertEqual(action, 'ROD_NEXT')
        np.testing.assert_allclose(point, (.5, .9125), atol=.005)
        image[400:560, 190:310] = 0
        self.assertEqual(rods.observe(image, 'RESULT', 5), (None, None))

    def test_multiple_reward_layouts_require_prior_claim(self):
        for name in ('card_reward', 'card_reward_three', 'chest_split'):
            with self.subTest(name=name):
                image = cv2.imread(str(ROOT / 'tests/assets/ruins' / f'{name}.png'))
                rods = RodRewards()
                self.assertIsNone(rods.observe(image, 'UNKNOWN', 0))
                rods.dispatched('ROD_OPEN', 1)
                rods.dispatched('ROD_CLAIM', 2)
                rods.observe(image, 'UNKNOWN', 4)
                self.assertEqual(rods.observe(image, 'UNKNOWN', 4.2)[0], 'ROD_NEXT')


class PhoneAdaptationTests(unittest.TestCase):
    def test_idle_alignment_converges_and_follows_later_timing_screen(self):
        detector = PhoneDetector(ROOT/'assets/templates')
        idle = shifted(make_frame('IDLE'), 20, 35)
        for _ in range(16):
            obs, _ = detector.detect(idle)
        self.assertEqual(obs.state, 'IDLE')
        self.assertTrue(detector.alignment_ready)
        self.assertAlmostEqual(detector.alignment[0], 20/336, places=3)
        self.assertAlmostEqual(detector.alignment[1], 35/598, places=3)
        obs, _ = detector.detect(shifted(make_frame('TIMING'), 20, 35))
        self.assertEqual(obs.state, 'TIMING')

    def test_unrecognized_image_cannot_create_a_calibration(self):
        detector = PhoneDetector(ROOT/'assets/templates')
        for _ in range(24):
            obs, _ = detector.detect(np.full((598, 336, 3), 80, np.uint8))
        self.assertEqual(obs.state, 'UNKNOWN')
        self.assertFalse(detector.alignment_ready)
        self.assertEqual(detector.alignment, (0., 0.))

    def test_manual_mode_never_learns_or_applies_a_saved_offset(self):
        detector = PhoneDetector(ROOT/'assets/templates')
        detector.set_alignment((.06, .06));detector.adaptive = False
        image = make_frame('IDLE')
        for _ in range(20):obs, _ = detector.detect(image)
        self.assertEqual(obs.state, 'IDLE')
        self.assertEqual(detector._alignment_count, 0)

    def test_wrong_saved_offset_converges_to_new_confirmed_geometry(self):
        detector = PhoneDetector(ROOT/'assets/templates')
        detector.set_alignment((.09, .08))
        idle = make_frame('IDLE')
        for _ in range(80):
            obs, _ = detector.detect(idle)
        self.assertEqual(obs.state, 'IDLE')
        self.assertLess(abs(detector.alignment[0]), .025)
        self.assertLess(abs(detector.alignment[1]), .025)

    @patch('fisher.phone_runtime.Adb')
    def test_detected_translation_adjusts_default_tap_but_not_detected_hook(self, _):
        runner = PhoneRunner('adb', 'serial', dict(PHONE_DEFAULTS), (1000, 500), 'com.game')
        runner.settings['humanize'] = False
        runner.observe_only = False;runner.active.set()
        runner.foreground_ok = True;runner.foreground_at = time.perf_counter()
        runner.controller = Mock();runner.alignment = (.04, -.03)
        now = time.perf_counter();frame = Frame(np.zeros((800, 360, 3), np.uint8), now, now, .02)
        self.assertTrue(runner._send(Decision(action='CAST'), frame, (0, 0, 360, 800)))
        x, y = runner.adb.tap.call_args.args
        self.assertAlmostEqual(x, 270);self.assertAlmostEqual(y, 825)
        runner.hook_point = (.52, .70)
        self.assertTrue(runner._send(Decision(action='HOOK'), frame, (0, 0, 360, 800)))
        x, y = runner.adb.tap.call_args.args
        self.assertAlmostEqual(x, 260);self.assertAlmostEqual(y, 700)

    @patch('fisher.phone_runtime.Adb')
    def test_live_reconfiguration_is_copied_and_does_not_end_the_session(self, _):
        runner = PhoneRunner('adb', 'serial', dict(PHONE_DEFAULTS), (1000, 500), 'com.game')
        runner.active.set();runner.session_started.set()
        requested = dict(PHONE_DEFAULTS, layout_mode='manual', crop=[.05, 0, .95, 1])
        self.assertTrue(runner.reconfigure(requested))
        requested['crop'][0] = .2
        command, settings = runner.commands.get_nowait()
        self.assertEqual((command, settings['layout_mode'], settings['crop'][0]), ('reconfigure','manual',.05))
        self.assertTrue(runner.active.is_set());self.assertTrue(runner.session_started.is_set())


if __name__ == '__main__':
    unittest.main()
