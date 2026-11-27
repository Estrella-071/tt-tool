# SPDX-License-Identifier: GPL-3.0-only
"""Smooth, bounded touch paths; all geometry stays in physical screen pixels."""
import math
import random
from bisect import bisect_left


def _ease(value):
    return value**3 * (10 + value * (-15 + 6*value))


def _curve_point(controls, progress):
    """Evaluate a short Bezier curve with de Casteljau interpolation."""
    points = tuple(controls)
    while len(points) > 1:
        points = tuple(((1-progress)*a[0]+progress*b[0],
                        (1-progress)*a[1]+progress*b[1])
                       for a, b in zip(points, points[1:]))
    return points[0]


def drag_path(start, end, screen_size, *, roster=False, humanize=True,
              rng=None, duration_ms=600, sample_hz=50):
    """Generate one gesture, lifting vertically out of a horizontally scrolling roster.

    ``screen_size`` is (width, height). Endpoint variation is at most 0.15% of
    screen width, capped at 2.5 px. Two slow sine components vary the curve;
    independent per-frame noise is deliberately absent.
    """
    width, height = screen_size
    values = (*start, *end, width, height)
    if (len(values) != 6 or any(isinstance(value, bool)
            or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in values) or width <= 0 or height <= 0
            or any(not 0 <= point[0] < width or not 0 <= point[1] < height
                   for point in (start, end))):
        raise ValueError('手勢座標或螢幕尺寸無效')
    if (isinstance(duration_ms, bool) or not isinstance(duration_ms, int)
            or not 100 <= duration_ms <= 1500 or not 40 <= sample_hz <= 60):
        raise ValueError('手勢時間或取樣頻率無效')
    rng = rng or random.Random()
    jitter = min(2.5, width*.0015) if humanize else 0.

    def endpoint(point):
        return (min(width-1., max(0., point[0]+rng.uniform(-jitter, jitter))),
                min(height-1., max(0., point[1]+rng.uniform(-jitter, jitter))))

    origin, destination = endpoint(start), endpoint(end)
    drift = min(4., width*.0025) if humanize else 0.
    phase = rng.uniform(-math.pi, math.pi) if humanize else 0.
    second_phase = rng.uniform(-math.pi, math.pi) if humanize else 0.
    intro = roster and destination[1] < origin[1]
    lift = (origin[0], min(origin[1]-max(96., height*.055), height*.665))
    if intro:
        # The first two curve controls share x, so the straight pickup joins
        # with both a vertical tangent and zero initial curvature.
        bend = min(65., max(20., (lift[1]-destination[1])*.25))
        controls = (lift, (lift[0], lift[1]-bend), (lift[0], lift[1]-2*bend),
                    (destination[0], destination[1]+2*bend),
                    (destination[0], destination[1]+bend), destination)
        geometry = [(origin[0], origin[1]+(lift[1]-origin[1])*index/40)
                    for index in range(40)]
        geometry.extend(_curve_point(controls, index/240) for index in range(241))
        pickup_length = origin[1]-lift[1]
    else:
        geometry = [origin, destination]
        pickup_length = 0.
    lengths = [0.]
    for a, b in zip(geometry, geometry[1:]):
        lengths.append(lengths[-1]+math.dist(a, b))
    total_length = lengths[-1]
    count = max(2, math.ceil(duration_ms*sample_hz/1000)+1)
    points = []
    for index in range(count):
        progress = index/(count-1)
        # One acceleration/deceleration profile spans the whole gesture. Easing
        # the pickup and curve separately creates an artificial stop at their join.
        distance = _ease(progress)*total_length
        right = min(len(geometry)-1, max(1, bisect_left(lengths, distance)))
        segment_length = lengths[right]-lengths[right-1]
        fraction = (distance-lengths[right-1])/segment_length if segment_length else 0.
        a, b = geometry[right-1], geometry[right]
        x, y = a[0]+(b[0]-a[0])*fraction, a[1]+(b[1]-a[1])*fraction
        ramp = min(1., max(0., (distance-pickup_length)/max(1., total_length*.18)))
        amplitude = drift*(.25+.75*_ease(ramp)) if intro else drift
        envelope = math.sin(math.pi*progress)**2
        x += amplitude*envelope*(.7*math.sin(2*math.pi*progress+phase)
                                 + .3*math.sin(math.pi*progress+second_phase))
        y += amplitude*.55*envelope*math.sin(2*math.pi*progress+second_phase)
        points.append((min(width-1., max(0., x)), min(height-1., max(0., y))))
    points[0], points[-1] = origin, destination
    return tuple(points)
