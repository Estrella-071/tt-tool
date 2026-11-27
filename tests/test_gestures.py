# SPDX-License-Identifier: GPL-3.0-only
"""Touch-path regressions for roster pickup, small variation, and screen bounds."""
import math
import random
import unittest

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
        plain = drag_path((121, 1970), (757, 1609), (1200, 2670), humanize=False, roster=True)
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        for actual, expected in ((first[0], (121, 1970)), (first[-1], (757, 1609))):
            self.assertTrue(all(abs(a-b) <= 1.8 for a, b in zip(actual, expected)))
        deviations = [(a[0]-b[0], a[1]-b[1]) for a, b in zip(first, plain)]
        self.assertLess(max(math.hypot(*point) for point in deviations), 8.)
        self.assertLess(max(math.dist(a, b) for a, b in zip(deviations, deviations[1:])), 2.5)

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
