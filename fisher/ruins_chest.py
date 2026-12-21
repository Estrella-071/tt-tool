# SPDX-License-Identifier: GPL-3.0-only
"""Locate the chest reward action without reading language-dependent text."""
import cv2
import numpy as np


def lobby_reward_target(image):
    """Locate the reward confirmation over the dimmed expedition entrance."""
    if image is None or image.shape != (800, 360, 3) or image.dtype != np.uint8:
        return None
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    if np.mean(hsv[80:200, :80, 2] < 100) < .75:
        return None
    helmet = hsv[650:710, 90:165]
    blue = cv2.inRange(helmet, (85, 45, 15), (130, 255, 150))
    orange = cv2.inRange(hsv[660:710, 165:265], (5, 70, 40), (35, 255, 150))
    glow = cv2.inRange(hsv[130:550, 50:310], (85, 50, 100), (135, 255, 255))
    if (np.mean(blue > 0) < .16 or np.mean(orange > 0) < .28
            or np.mean(glow > 0) < .03):
        return None
    green = cv2.inRange(hsv[700:765], (35, 100, 120), (90, 255, 255))
    green = cv2.morphologyEx(green, cv2.MORPH_CLOSE, np.ones((3, 7), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(green)
    matches = []
    for x, y, width, height, area in stats[1:]:
        if (width >= 300 and 25 <= height <= 60 and 170 <= x+width/2 <= 190
                and area >= .65*width*height):
            matches.append(((x+width/2)/360., (700+y+height/2)/800.))
    return matches[0] if len(matches) == 1 else None


def card_reward_target(image):
    """Recognize two, three or four reward cards and their wide collect button."""
    if image is None or image.shape != (800, 360, 3) or image.dtype != np.uint8:
        return None
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    if np.mean(hsv[80:200, :80, 2] < 100) < .75:
        return None
    white = cv2.inRange(hsv, (0, 0, 185), (180, 80, 255)) > 0
    # Require every card's vertical sides and lower frame. The three-card
    # layout uses different positions from the two-card layout.
    layouts = (
        ((46, 140, 205, 300), (45, 205), 105),
        ((14, 106, 129, 221, 244, 336), (14, 129, 244), 100),
    )
    single_row = any(
        all(white[303:450, x:x+9].mean() >= .45 for x in sides)
        and all(white[443:453, x:x+width].mean() >= .35 for x in bottoms)
        for sides, bottoms, width in layouts
    )
    if not single_row:
        # The two-by-two summary can mix white and gold rarity frames.
        gold = cv2.inRange(hsv, (12, 80, 180), (38, 255, 255))
        border = white | (gold > 0)
        for top in (226, 403):
            for left in (62, 196):
                card = border[top:top+150, left:left+104]
                if (card[8:-8, :9].mean() < .38 or card[8:-8, -9:].mean() < .38
                        or card[-10:, 8:-8].mean() < .32):
                    return None
    region = hsv[700:765, :]
    green = cv2.inRange(region, (35, 100, 120), (90, 255, 255))
    green = cv2.morphologyEx(green, cv2.MORPH_CLOSE, np.ones((3, 7), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(green)
    matches = []
    for x, y, width, height, area in stats[1:]:
        if (width >= 300 and 25 <= height <= 60 and 170 <= x+width/2 <= 190
                and area >= .65*width*height):
            matches.append(((x+width/2)/360., (700+y+height/2)/800.))
    return matches[0] if len(matches) == 1 else None


def chest_button_target(image):
    """Return the normalized action center in a 360x800 reference frame.

    The reward pages use either one wide green control or a matched pair of
    green and yellow controls with a dark progress badge. In the latter case,
    return the yellow control to open the remaining batch. Text is never read;
    ambiguous images yield None.
    """
    if image is None or image.shape != (800, 360, 3) or image.dtype != np.uint8:
        return None
    # Most frames have no bright-green action. A small subsample rejects them
    # before allocating and analyzing the full bottom-region mask.
    samples = cv2.cvtColor(image[670:760:3, ::4], cv2.COLOR_BGR2HSV)
    sample_mask = cv2.inRange(samples, (30, 95, 110), (90, 255, 255))
    green_peak = np.count_nonzero(sample_mask, axis=1).max(initial=0)
    if green_peak < 24:
        return None
    yellow_sample = cv2.inRange(samples, (15, 100, 150), (35, 255, 255))
    # Both halves must occur on the same row. This cheaply rejects boss panel
    # borders, whose unrelated green and orange areas occur on different rows.
    green_left = np.count_nonzero(sample_mask[:, :45], axis=1)
    yellow_right = np.count_nonzero(yellow_sample[:, 45:], axis=1)
    split_candidate = bool(np.any((green_left >= 24) & (yellow_right >= 24)))
    if green_peak < 54 and not split_candidate:
        return None
    # A dimmed background distinguishes this overlay from bright game screens.
    if np.mean(np.max(image[80:200, :80], axis=2) < 100) < .60:
        return None
    top = 620
    hsv = cv2.cvtColor(image[top:780], cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (30, 95, 110), (90, 255, 255))
    green = cv2.morphologyEx(green, cv2.MORPH_CLOSE, np.ones((3, 7), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(green)
    if split_candidate:
        yellow = cv2.inRange(hsv, (15, 100, 150), (35, 255, 255))
        yellow = cv2.morphologyEx(yellow, cv2.MORPH_CLOSE, np.ones((3, 7), np.uint8))
        _, _, yellow_stats, _ = cv2.connectedComponentsWithStats(yellow)
        pairs = []
        for row in stats[1:]:
            lx, ly, lw, lh, la = map(int, row)
            lc = lx + lw/2
            if not (100 <= lw <= 195 and 23 <= lh <= 65 and 670 <= ly+top <= 750
                    and 55 <= lc <= 145 and la >= .58*lw*lh):
                continue
            # The progress capsule overlaps the top of the green button. Its
            # dark purple body remains even when its characters are obscured.
            x1 = max(0, round(lc - .15*lw)); x2 = min(360, round(lc + .15*lw))
            y1 = ly + 2; y2 = min(hsv.shape[0], ly + 8)
            badge = hsv[y1:y2, x1:x2]
            if not badge.size:
                continue
            dark_purple = cv2.inRange(badge, (100, 45, 0), (170, 255, 100))
            if cv2.countNonZero(dark_purple) < dark_purple.size * .33:
                continue
            for other in yellow_stats[1:]:
                rx, ry, rw, rh, ra = map(int, other)
                rc = rx + rw/2
                gap = rx - (lx + lw)
                if not (100 <= rw <= 195 and 23 <= rh <= 65 and 215 <= rc <= 305
                        and -1 <= gap <= 40 and abs(ly-ry) <= 8 and abs(lh-rh) <= 10
                        and abs(lw-rw) <= .25*max(lw,rw) and abs(lc+rc-360) <= 28
                        and ra >= .58*rw*rh):
                    continue
                pairs.append((rc/360., (ry+top+rh/2)/800.))
        if len(pairs) == 1:
            return pairs[0]
        if len(pairs) > 1:
            return None
    matching = []
    for row in stats[1:]:
        x, y, w, h, area = map(int, row)
        y += top
        cx = x + w / 2
        if not (w >= 260 and 22 <= h <= 65 and 670 <= y <= 750
                and 144 <= cx <= 216 and y+h <= 780 and area >= .60*w*h):
            continue
        # Behind the overlay is the dimmed round teal advance control. This
        # is a separate signal from the green rectangle and is checked relative
        # to its position, rather than assuming a fixed pixel location.
        x1 = max(0, round(cx - 40)); x2 = min(360, round(cx + 40))
        y1 = max(0, y-top-74); y2 = max(y1, y-top-3)
        backdrop = hsv[y1:y2, x1:x2]
        if not backdrop.size:
            continue
        teal = cv2.inRange(backdrop, (65, 70, 25), (100, 255, 150))
        if cv2.countNonZero(teal) < teal.size * .20:
            continue
        matching.append((cx / 360., (y + h/2) / 800.))
    return matching[0] if len(matching) == 1 else None
