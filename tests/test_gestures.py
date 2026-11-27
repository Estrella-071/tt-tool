# SPDX-License-Identifier: GPL-3.0-only
"""Touch-path regressions for roster pickup, small variation, and screen bounds."""
import math
import random
import unittest
import numpy as np

from fisher.gestures import drag_path


class GesturePathTests(unittest.TestCase):
    def test_sideways_roster_drag_lifts_vertically_before_travelling(self):
        points = drag_path((121, 1970), (757, 1609), (1200, 2670),
                           roster=True, humanize=False, duration_ms=600)
        self.assertEqual((points[0], points[-1]), ((121., 1970.), (757., 1609.)))
        self.assertEqual(len(points), 31)
        before_pickup = [point for point in points if point[1] >= 1800]
        self.assertTrue(all(abs(point[0]-121) < 1 for point in before_pickup))
        first_lateral = next(index for index, point in enumerate(points)
                             if abs(point[0]-121) > 3)
        self.assertLess(points[first_lateral-1][1], 1800)
        self.assertTrue(any(point[0] > 500 for point in points[20:]))

    def test_pickup_join_has_no_mid_drag_stop_and_endpoints_slow_down(self):
        points = drag_path((121, 1970), (757, 1609), (1200, 2670),
                           roster=True, humanize=False, duration_ms=600)
        steps = [math.dist(a, b) for a, b in zip(points, points[1:])]
        self.assertGreater(min(steps[8:20]), 10.)
        self.assertLess(steps[0], max(steps)*.1)
        self.assertLess(steps[-1], max(steps)*.1)

    def test_human_variation_is_small_smooth_and_reproducible(self):
        kwargs = dict(roster=True, humanize=True, duration_ms=600)
        first = drag_path((121, 1970), (757, 1609), (1200, 2670), rng=random.Random(7), **kwargs)
        second = drag_path((121, 1970), (757, 1609), (1200, 2670), rng=random.Random(7), **kwargs)
        other = drag_path((121, 1970), (757, 1609), (1200, 2670), rng=random.Random(8), **kwargs)
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        for actual, expected in ((first[0], (121, 1970)), (first[-1], (757, 1609))):
            self.assertTrue(all(abs(a-b) <= 1.8 for a, b in zip(actual, expected)))
        # Compare routes at equal fractions of distance, not equal times: the
        # humanized speed profile intentionally differs from deterministic mode.
        routes = []
        for path in (first, other):
            array = np.asarray(path)
            length = np.r_[0., np.linalg.norm(np.diff(array, axis=0), axis=1).cumsum()]
            routes.append(np.column_stack([np.interp(np.linspace(0, length[-1], 101),
                                                     length, array[:, axis]) for axis in (0, 1)]))
        self.assertLess(float(np.linalg.norm(routes[0]-routes[1], axis=1).max()), 40.)

    def test_learned_timing_moves_early_and_keeps_a_smooth_tail(self):
        for seed in range(8):
            points = drag_path((121, 1970), (757, 1609), (1200, 2670),
                               roster=True, humanize=True, rng=random.Random(seed), duration_ms=600)
            steps = np.linalg.norm(np.diff(np.asarray(points), axis=0), axis=1)
            length = np.r_[0., steps.cumsum()]
            peak_fraction = (int(np.argmax(steps))+.5)/(len(points)-1)
            with self.subTest(seed=seed):
                self.assertGreaterEqual(peak_fraction, .23)
                self.assertLessEqual(peak_fraction, .34)
                self.assertGreater(length[15]/length[-1], .77)
                self.assertLess(length[15]/length[-1], .85)
                self.assertGreater(min(steps[6:20]), 2.)
                self.assertLess(steps[-1], max(steps)*.02)
                # Early horizontal drift stays tiny until the card leaves the roster.
                before_pickup = [point for point in points if point[1] >= 1800]
                self.assertTrue(all(abs(point[0]-points[0][0]) < 2 for point in before_pickup))

    def test_disabling_humanization_keeps_symmetric_timing(self):
        points = drag_path((121, 1970), (757, 1609), (1200, 2670),
                           roster=True, humanize=False, duration_ms=600)
        steps = np.linalg.norm(np.diff(np.asarray(points), axis=0), axis=1)
        self.assertAlmostEqual(float(steps[:15].sum()/steps.sum()), .5, delta=.01)

    def test_paths_never_leave_screen_even_at_corners(self):
        for start, end in (((0, 0), (719, 1599)), ((719, 1599), (0, 0))):
            points = drag_path(start, end, (720, 1600), rng=random.Random(3))
            self.assertTrue(all(0 <= x < 720 and 0 <= y < 1600 for x, y in points))

    def test_invalid_geometry_and_timing_are_rejected(self):
        for args, kwargs in (
            (((-1, 300), (50, 50), (720, 1600)), {}),
            (((10, 300), (50, 50), (0, 1600)), {}),
            (((10, 300), (50, 50), (720, 1600)), {'duration_ms': 50}),
            (((10, 300), (50, 50), (720, 1600)), {'sample_hz': 200}),
        ):
            with self.subTest(args=args, kwargs=kwargs), self.assertRaises(ValueError):
                drag_path(*args, **kwargs)


if __name__ == '__main__':
    unittest.main()
