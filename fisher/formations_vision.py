# SPDX-License-Identifier: GPL-3.0-only
"""Recognise main-stage controls and roster families from local game frames.

Coordinates are fractions of the supplied game area. The guide's row zero is
the front row, nearest the enemy; forms and glitter variants share a family.
"""
from dataclasses import dataclass, field
from pathlib import Path
import re

import cv2
import numpy as np

from .config import ROOT
from .vision import read_image


@dataclass(frozen=True)
class RosterCard:
    family: str | None
    center: tuple[float, float]
    confidence: float
    equipped: bool
    bounds: tuple[float, float, float, float]
    form: str | None = None
    element: str | None = None


@dataclass(frozen=True)
class FormationObservation:
    state: str = 'UNKNOWN'
    stage: tuple[int, int] | None = None
    roster: tuple[RosterCard, ...] = ()
    targets: dict = field(default_factory=dict)
    grid: tuple = ()
    unit_count: int | None = None
    confidence: float = 0.
    auto_battle: bool | None = None
    auto_locked: bool = False
    selected_element: str | None = None


def _glyph(mask):
    """Keep a digit's aspect ratio when normalising its white silhouette."""
    points = cv2.findNonZero(mask)
    if points is None:
        return np.zeros((40, 28), np.uint8)
    x, y, w, h = cv2.boundingRect(points)
    scale = min(24 / w, 36 / h)
    resized = cv2.resize(mask[y:y+h, x:x+w],
                         (max(1, round(w*scale)), max(1, round(h*scale))),
                         interpolation=cv2.INTER_AREA)
    out = np.zeros((40, 28), np.uint8)
    yy, xx = (40-resized.shape[0])//2, (28-resized.shape[1])//2
    out[yy:yy+resized.shape[0], xx:xx+resized.shape[1]] = resized
    return out > 100


class FormationDetector:
    GRID_X = tuple(x / 1200 for x in (289.5, 445., 601., 757., 912.5))
    GRID_Y = tuple(y / 2670 for y in (984., 1140.5, 1297., 1453., 1609.))
    # A local search tolerates small shifts; no broad full-screen click matching.
    ANCHORS = {
        'clear': (.84, .53, .99, .61),
        'loss': (.25, .12, .77, .38),
        'home_battle': (.00, .90, .22, .99),
        'map_close': (.42, .94, .59, .995),
        'map_reward': (.33, .025, .67, .19),
        'auto_battle': (.27, .86, .76, .94),
        'battle_speed': (.86, .81, .99, .89),
        'begin_banner': (.31, .37, .70, .55),
        'prep_back': (.00, .91, .17, .99),
        'auto_lock': (.86, .596, .99, .65),
        'win_art': (.12, .13, .88, .35),
        'win_continue': (.59, .91, .99, .98),
        'progress_unlock': (.17, .18, .98, .92),
        'progress_star': (.00, .40, .19, .70),
        'underfilled_warning': (.00, .25, .28, .42),
    }

    def __init__(self, catalog=None, assets=None):
        self.assets = Path(assets or ROOT / 'assets' / 'formations' / 'ui')
        self.anchors = {name: read_image(self.assets / (name+'.png'))
                        for name in self.ANCHORS}
        self.digits = [_glyph(read_image(self.assets / f'digit{n}.png',
                                        cv2.IMREAD_GRAYSCALE)) for n in range(10)]
        self.digit_variants = [
            [base] + [_glyph(read_image(path, cv2.IMREAD_GRAYSCALE))
                      for path in sorted(self.assets.glob(f'digit{n}_*.png'))]
            for n, base in enumerate(self.digits)]
        self.auto_templates = {flag: read_image(self.assets / name)
                               for flag, name in ((True, 'auto_on.png'),
                                                  (False, 'auto_off.png'))}
        self.check_template = read_image(self.assets / 'equipped_check.png',
                                         cv2.IMREAD_GRAYSCALE) > 0
        roster_portrait = self.assets / 'rizzler_roster.png'
        self.rizzler_roster = read_image(roster_portrait) if roster_portrait.exists() else None
        self.sift = cv2.SIFT_create(nfeatures=350, contrastThreshold=.025,
                                    edgeThreshold=12)
        self.placement_sift = cv2.SIFT_create(nfeatures=700, contrastThreshold=.025,
                                              edgeThreshold=12)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self.references = []
        self.element_icons = {element: read_image(self.assets / f'element_{element}.png')
                              for element in ('water', 'fire', 'grass', 'rock', 'lightning')}
        self.references_by_element = {}
        self.card_cache = []
        if catalog is None:
            from .formations_data import FormationGuide
            catalog = FormationGuide().catalog
        for unit in catalog:
            source = read_image(unit['path'], cv2.IMREAD_UNCHANGED)
            gray = cv2.cvtColor(source[:, :, :3], cv2.COLOR_BGR2GRAY)
            mask = source[:, :, 3] if source.shape[2] == 4 else None
            keypoints, descriptors = self.sift.detectAndCompute(gray, mask)
            if descriptors is not None and len(keypoints) >= 4:
                reference = (unit, keypoints, descriptors)
                self.references.append(reference)
                self.references_by_element.setdefault(unit.get('element', '').lower(), []).append(reference)
        rizzler = next((unit for unit in catalog
                        if unit.get('form') == 'rizzler' and not unit.get('glitter')), None)
        if rizzler is not None:
            for name in ('paper', 'striped', 'glasses-orange', 'glasses-blue'):
                path = self.assets / f'rizzler-{name}.png'
                if not path.exists():
                    continue
                image = read_image(path, cv2.IMREAD_UNCHANGED)
                gray = cv2.cvtColor(image[:, :, :3], cv2.COLOR_BGR2GRAY)
                points, descriptors = self.sift.detectAndCompute(gray, image[:, :, 3])
                if descriptors is not None and len(points) >= 4:
                    reference = (rizzler, points, descriptors)
                    self.references.append(reference)
                    self.references_by_element.setdefault('rock', []).append(reference)

    def _anchor(self, image, name, threshold=.78):
        x1, y1, x2, y2 = self.ANCHORS[name]
        x, y = round(x1*360), round(y1*800)
        region = image[y:round(y2*800), x:round(x2*360)]
        template = self.anchors[name]
        best = (0., None)
        for scale in (.94, 1., 1.06):
            w, h = round(template.shape[1]*scale), round(template.shape[0]*scale)
            if w > region.shape[1] or h > region.shape[0]:
                continue
            resized = cv2.resize(template, (w, h), interpolation=cv2.INTER_AREA)
            scores = cv2.matchTemplate(region, resized, cv2.TM_CCOEFF_NORMED)
            _, score, _, point = cv2.minMaxLoc(scores)
            if score > best[0]:
                best = (score, ((x+point[0]+w/2)/360,
                                (y+point[1]+h/2)/800))
        return best if best[0] >= threshold else (best[0], None)

    def _digit(self, mask):
        candidate = _glyph(mask)
        scores = []
        for variants in self.digit_variants:
            score = 0.
            for template in variants:
                intersection = np.count_nonzero(candidate & template)
                union = np.count_nonzero(candidate | template)
                score = max(score, intersection / max(1, union))
            scores.append(score)
        order = np.argsort(scores)
        top, second = int(order[-1]), int(order[-2])
        if scores[top] < .57 or scores[top]-scores[second] < .055:
            return None
        return str(top)

    def _read_text(self, image, bounds, minimum_height=.33, white_minimum=200):
        height, width = image.shape[:2]
        x1, y1, x2, y2 = bounds
        crop = image[round(y1*height):round(y2*height),
                     round(x1*width):round(x2*width)]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        white = cv2.inRange(hsv, (0, 0, white_minimum), (180, 65, 255))
        _, labels, stats, _ = cv2.connectedComponentsWithStats(white)
        components = []
        for index, (x, y, w, h, area) in enumerate(stats[1:], 1):
            if area < 3 or h < crop.shape[0]*minimum_height or w > h*1.1:
                continue
            components.append((int(x), int(y), int(w), int(h), index))
        if not components:
            return None
        max_height = max(c[3] for c in components)
        components = [c for c in components if c[3] >= max_height*.72]
        components.sort()
        text = ''
        previous_end = None
        for x, y, w, h, index in components:
            if previous_end is not None:
                gap = x-previous_end
                # The stage hyphen occupies <one digit height. A larger gap
                # means compression erased a whole glyph; do not shorten 55
                # to 5 or 54 to 4 by silently discarding that missing digit.
                if gap > max_height*1.15:
                    return None
                if gap > max_height*.35:
                    text += '-'
            digit = self._digit((labels[y:y+h, x:x+w] == index).astype(np.uint8)*255)
            if digit is None:
                return None
            text += digit
            previous_end = x+w
        return text

    def _stage(self, image, white_minimum=200):
        # Locate the dark-blue stage header instead of assuming a fixed top
        # inset. Phones and emulators can use different safe-area offsets.
        scaled = cv2.resize(image, (360, 800), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(scaled, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (96, 30, 0), (134, 190, 130))
        mask[135:, :] = 0
        mask[:, :100] = 0
        mask[:, 245:] = 0
        _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        candidates = []
        for x, y, width, height, area in stats[1:]:
            if 55 <= width <= 115 and 15 <= height <= 45 and area >= 500:
                candidates.append((int(area), int(x), int(y)))
        for _, x, y in sorted(candidates, reverse=True):
            bounds = ((x-8)/360, (y+3)/800, (x+64)/360, (y+25)/800)
            text = self._read_text(image, bounds, .3, min(white_minimum, 185))
            match = re.fullmatch(r'(\d{1,2})-(\d{1,2})', text or '')
            if match:
                chapter, stage = map(int, match.groups())
                if 1 <= chapter <= 99 and 1 <= stage <= 80:
                    return chapter, stage
        # Preserve the dimmed result-screen reader when the panel itself is
        # too dark to localize confidently.
        text = self._read_text(image, (.31, .061, .525, .087), .3, white_minimum)
        match = re.fullmatch(r'(\d{1,2})-(\d{1,2})', text or '')
        if not match:
            return None
        chapter, stage = map(int, match.groups())
        return (chapter, stage) if 1 <= chapter <= 99 and 1 <= stage <= 80 else None

    def _count(self, image):
        height, width = image.shape[:2]
        crop = image[round(.665*height):round(.687*height),
                     round(.267*width):round(.39*width)]
        mask = cv2.inRange(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV),
                           (0, 0, 200), (180, 65, 255))
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        components = [(int(x), int(y), int(w), int(h), index)
                      for index, (x, y, w, h, area) in enumerate(stats[1:], 1)
                      if area >= 8 and h >= crop.shape[0]*.4
                      and y < crop.shape[0]*.4]
        components.sort()
        text = ''
        for x, y, w, h, index in components:
            digit_mask = (labels[y:y+h, x:x+w] == index).astype(np.uint8)*255
            digit = self._digit(digit_mask)
            if digit is None:
                points = np.argwhere(digit_mask > 0)
                if len(points) < 5:
                    return None
                covariance = np.corrcoef(points[:, 0], points[:, 1])[0, 1]
                if covariance < -.8 and .3 < w/h < .8:
                    digit = '/'
                else:
                    return None
            text += digit
        match = re.fullmatch(r'(\d{1,2})/15', text)
        if not match:
            return None
        value = int(match.group(1))
        return value if 0 <= value <= 15 else None

    def _card_element(self, crop):
        # Read the card's own icon; a filter tap may have been ignored.
        corner = cv2.resize(crop, (108, 129), interpolation=cv2.INTER_AREA)[:30, :30]
        scores = []
        for element, icon in self.element_icons.items():
            matches = cv2.matchTemplate(corner, icon, cv2.TM_CCOEFF_NORMED)
            scores.append((float(cv2.minMaxLoc(matches)[1]), element))
        scores.sort(reverse=True)
        if scores[0][0] >= .94 and scores[0][0] - scores[1][0] >= .06:
            return scores[0][1]
        return None

    def _recognise_card(self, crop):
        signature = cv2.resize(crop, (40, 48), interpolation=cv2.INTER_AREA)
        for old, result in self.card_cache:
            if float(np.mean(cv2.absdiff(old, signature))) < 4.:
                return result
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        keypoints, descriptors = self.sift.detectAndCompute(gray, None)
        if descriptors is None or len(keypoints) < 4:
            return None, None, 0.
        candidates = {}
        element = self._card_element(crop)
        if element == 'rock' and self.rizzler_roster is not None:
            # The in-game roster uses a paper-bag portrait that differs from
            # the character's normal catalog art. Ignore level and star areas.
            card = cv2.resize(crop, (108, 129), interpolation=cv2.INTER_AREA)
            portrait = card[28:96, 17:100]
            score = float(cv2.matchTemplate(portrait, self.rizzler_roster,
                                            cv2.TM_CCOEFF_NORMED)[0, 0])
            if score >= .94:
                result = 'ringtail', 'rizzler', min(.99, score)
                self.card_cache.append((signature, result))
                self.card_cache = self.card_cache[-100:]
                return result
        references = self.references_by_element.get(element, self.references)
        for unit, reference_points, reference in references:
            pairs = self.matcher.knnMatch(reference, descriptors, k=2)
            good = [m for pair in pairs if len(pair) == 2
                    for m, n in [pair] if m.distance < .73*n.distance]
            if len(good) < 4:
                continue
            source = np.float32([reference_points[m.queryIdx].pt for m in good])
            target = np.float32([keypoints[m.trainIdx].pt for m in good])
            transform, inliers = cv2.estimateAffinePartial2D(
                source, target, method=cv2.RANSAC, ransacReprojThreshold=3.)
            if transform is None or inliers is None:
                continue
            count = int(inliers.sum())
            if count < 4 or count/len(good) < .45:
                continue
            scale = float(np.hypot(transform[0, 0], transform[0, 1]))
            angle = abs(float(np.degrees(np.arctan2(transform[1, 0], transform[0, 0]))))
            if not .25 <= scale <= 2.5 or angle > 12:
                continue
            score = count + min(1., count/len(good))
            previous = candidates.get(unit['family'])
            if previous is None or score > previous[0]:
                form = unit['form'] + (':glitter' if unit['glitter'] else '')
                candidates[unit['family']] = (score, form, count)
        ranked = sorted(candidates.items(), key=lambda v: v[1][0], reverse=True)
        if not ranked:
            return None, None, 0.
        family, (score, form, count) = ranked[0]
        runner_up = ranked[1][1][0] if len(ranked) > 1 else 0.
        if count < 5 or score < runner_up*1.2:
            return None, None, min(.6, count/15)
        result = family, form, min(.99, .65 + count*.018)
        self.card_cache.append((signature, result))
        self.card_cache = self.card_cache[-100:]
        return result

    def placement_present(self, image, family, row, column):
        """Confirm the last dragged family within its requested board cell.

        A similarity transform verifies the artwork, its scale and its cell.
        Nearby sprites can overlap the crop but cannot satisfy the cell center.
        This deliberately returns False when too little artwork is visible.
        """
        if not 0 <= row < 5 or not 0 <= column < 5:
            raise ValueError('推關網格位置無效')
        scaled = cv2.resize(image[:, :, :3], (720, 1600), interpolation=cv2.INTER_AREA)
        center_x, center_y = self.GRID_X[column]*720, self.GRID_Y[row]*1600
        x1, x2 = max(0, round(center_x-95)), min(720, round(center_x+95))
        y1, y2 = max(0, round(center_y-120)), min(1600, round(center_y+70))
        gray = cv2.cvtColor(scaled[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)

        def matches(sift):
            keypoints, descriptors = sift.detectAndCompute(gray, None)
            if descriptors is None or len(keypoints) < 6:
                return False
            for unit, source_points, source_descriptors in self.references:
                if unit['family'] != family:
                    continue
                pairs = self.matcher.knnMatch(source_descriptors, descriptors, k=2)
                good = [m for pair in pairs if len(pair) == 2
                        for m, n in [pair] if m.distance < .73*n.distance]
                if len(good) < 6:
                    continue
                source = np.float32([source_points[m.queryIdx].pt for m in good])
                target = np.float32([keypoints[m.trainIdx].pt for m in good])
                transform, inliers = cv2.estimateAffinePartial2D(
                    source, target, method=cv2.RANSAC, ransacReprojThreshold=3.)
                if transform is None or inliers is None or int(inliers.sum()) < 6:
                    continue
                scale = float(np.hypot(transform[0, 0], transform[0, 1]))
                angle = abs(float(np.degrees(np.arctan2(transform[1, 0], transform[0, 0]))))
                reference_center = transform @ np.array((100., 120., 1.))
                observed_x, observed_y = reference_center + (x1, y1)
                # First-tier critters can occupy less than half the sprite area of
                # evolved forms (Shellshy is ~0.28 px per catalog px at 720 width).
                if (.18 <= scale <= 1.1 and angle <= 20
                        and abs(observed_x-center_x) < 39
                        and abs(observed_y-center_y) < 42):
                    return True
            return False

        if matches(self.sift):
            return True
        # Neighbours can consume the first 350 features and hide a small unit's
        # matches after stream compression. Retry this ROI with a larger budget;
        # the correspondence, transform and grid-cell requirements stay intact.
        return matches(self.placement_sift)

    def _roster(self, image, *, recognize_equipped=True):
        # Closed black card outlines survive both a light and a dim equipped face.
        height, width = image.shape[:2]
        top, bottom = round(height*.691), round(height*.866)
        hsv = cv2.cvtColor(image[top:bottom], cv2.COLOR_BGR2HSV)
        dark = (hsv[:, :, 2] < 70).astype(np.uint8)*255
        contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        bounds = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if not .125*width <= w <= .175*width:
                continue
            # Edge fades cover clipped cards: do not drag from them.
            if x <= 2 or x+w >= width*.97:
                continue
            if .065*height <= h <= .09*height:
                bounds.append((x, y+top, w, h))
            elif .14*height <= h <= .18*height:
                # Purple rarity ornaments can join the top and bottom card
                # outlines into one component. They remain two selectable cards.
                first_height = h//2
                bounds.append((x, y+top, w, first_height))
                bounds.append((x, y+top+first_height, w, h-first_height))
        bounds.sort(key=lambda b: (round(b[1]/(height*.04)), b[0]))
        cards = []
        for x, y, w, h in bounds:
            crop = image[y:y+h, x:x+w]
            equipped = self._equipped(crop)
            if equipped and not recognize_equipped:
                family, form, confidence = None, None, 0.
            else:
                family, form, confidence = self._recognise_card(crop)
            cards.append(RosterCard(family, ((x+w*.5)/width, (y+h*.53)/height),
                                    confidence, equipped,
                                    (x/width, y/height, (x+w)/width, (y+h)/height), form,
                                    self._card_element(crop)))
        return tuple(cards)

    @staticmethod
    def _selected_element(image):
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        white = cv2.inRange(hsv, (0, 0, 210), (180, 60, 255)) > 0
        yy, xx = np.ogrid[-21:22, -21:22]
        ring = (xx*xx + yy*yy >= 16*16) & (xx*xx + yy*yy <= 20*20)
        scores = []
        for element, x in zip(('water', 'fire', 'grass', 'rock', 'lightning'),
                              (.22, .33, .44, .55, .665)):
            cx, cy = round(x*360), round(.895*800)
            region = white[cy-21:cy+22, cx-21:cx+22]
            scores.append((float(region[ring].mean()), element))
        scores.sort(reverse=True)
        if scores[0][0] >= .25 and scores[0][0] - scores[1][0] >= .15:
            return scores[0][1]
        return None

    def _equipped(self, crop):
        colored = cv2.cvtColor(cv2.resize(crop, (108, 129)), cv2.COLOR_BGR2HSV)
        green = cv2.inRange(colored, (35, 140, 115), (85, 255, 255)) > 0
        template = self.check_template
        th, tw = template.shape
        for y in range(39, 50, 2):
            for x in range(24, 36, 2):
                candidate = green[y:y+th, x:x+tw]
                intersection = np.count_nonzero(candidate & template)
                union = np.count_nonzero(candidate | template)
                if intersection / max(1, union) >= .53:
                    return True
        return False

    @staticmethod
    def _map_button(image):
        """Find the wide yellow start/retry/boss control during map stops."""
        x1, y1, x2, y2 = 14, 699, 347, 747
        region = image[y1:y2, x1:x2]
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        yellow = cv2.inRange(hsv, (15, 130, 160), (43, 255, 255))
        contours, _ = cv2.findContours(yellow, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            # A boss ornament can join the button's yellow body and reach both
            # edges of this 48-pixel search band. Its full-height contour is valid.
            if width < 280 or not 27 <= height <= region.shape[0]:
                continue
            if height == region.shape[0]:
                # The left body must still have visible vertical bounds. A
                # full yellow map background is not a button with a boss badge.
                core = yellow[y:y+height, x:x+min(width, 250)]
                body_rows = np.count_nonzero(np.count_nonzero(core, axis=1) >= core.shape[1]*.65)
                if not 27 <= body_rows < region.shape[0]:
                    continue
            fill = np.count_nonzero(yellow[y:y+height, x:x+width]) / (width*height)
            if fill >= .62:
                return ((x1+x+width/2)/360, (y1+y+height/2)/800)
        return None

    @staticmethod
    def _continue_button(image):
        """A victory label alone must never expose an absent continue control."""
        x1, y1, x2, y2 = 209, 728, 356, 781
        region = image[y1:y2, x1:x2]
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        green = cv2.inRange(hsv, (35, 110, 120), (85, 255, 255))
        contours, _ = cv2.findContours(green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            if width < 125 or not 29 <= height <= 49:
                continue
            fill = np.count_nonzero(green[y:y+height, x:x+width]) / (width*height)
            if fill >= .62:
                return ((x1+x+width/2)/360, (y1+y+height/2)/800)
        return None

    @staticmethod
    def _progress_lane(image):
        """Confirm the narrow vertical reward-progress bar beside the cards."""
        hsv = cv2.cvtColor(image[480:755, 20:52], cv2.COLOR_BGR2HSV)
        yellow = cv2.inRange(hsv, (15, 120, 140), (43, 255, 255))
        contours, _ = cv2.findContours(yellow, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, width, height = cv2.boundingRect(contour)
            if not 8 <= width <= 25 or height < 150:
                continue
            fill = np.count_nonzero(yellow[y:y+height, x:x+width]) / (width*height)
            if fill >= .75:
                return True
        return False

    def detect(self, image, *, recognize_equipped=True, recognize_roster=True, expected_element=None):
        """Recognise this frame, optionally omitting unneeded roster identities.

        Equipped flags, geometry and board checks remain fresh in the opt-out
        mode. Only identities that cannot be dragged from the roster are omitted.
        Disabling the roster entirely still reads the stage, count and controls.
        An expected filter keeps old portraits unread until its selection appears.
        """
        if image is None or image.ndim != 3 or min(image.shape[:2]) < 100:
            raise ValueError('推關畫面尺寸無效')
        scaled = cv2.resize(image[:, :, :3], (360, 800), interpolation=cv2.INTER_AREA)
        larger = cv2.resize(image[:, :, :3], (720, 1600), interpolation=cv2.INTER_AREA)
        matches = {}

        def match(name):
            # Cache only within this frame. Required controls reject unrelated
            # states before their larger artwork templates are searched.
            if name not in matches:
                matches[name] = self._anchor(scaled, name)
            return matches[name]

        stage = self._stage(larger)
        state, confidence, targets = 'UNKNOWN', 0., {}
        continue_button = self._continue_button(scaled)
        # The underfilled-team prompt uses the same illustration in all game
        # languages. Require its illustration, white panel and both colored
        # buttons together so unrelated green confirmation dialogs cannot match.
        hsv = cv2.cvtColor(scaled, cv2.COLOR_BGR2HSV)
        panel = scaled[365:440, 115:350]
        green = hsv[455:490, 210:320]
        purple = hsv[455:490, 40:150]
        underfilled = (match('underfilled_warning')[1] is not None
                       and np.mean(np.min(panel, axis=2) > 225) > .55
                       and np.mean((green[:, :, 0] >= 35) & (green[:, :, 0] <= 90)
                                   & (green[:, :, 1] > 110)) > .35
                       and np.mean((purple[:, :, 0] >= 95) & (purple[:, :, 0] <= 145)
                                   & (purple[:, :, 1] > 35)) > .35)
        if underfilled:
            state, confidence = 'UNDERFILLED', match('underfilled_warning')[0]
            targets = {'confirm_underfilled': (.735, .59)}
            stage = None
        elif (match('progress_star')[1] is not None and match('map_close')[1] is not None
                and self._progress_lane(scaled) and match('progress_unlock')[1] is not None):
            state = 'PROGRESS'
            confidence = min(match('progress_unlock')[0], match('progress_star')[0],
                             match('map_close')[0])
            targets = {'close': match('map_close')[1]}
            stage = None
        elif (continue_button is not None and match('win_continue')[1] is not None
                and match('win_art')[1] is not None):
            state = 'WIN'
            confidence = min(match('win_art')[0], match('win_continue')[0])
            targets = {'continue': continue_button}
        elif match('loss')[1] is not None:
            state, confidence = 'LOSS', match('loss')[0]
            targets = {'retry': (.365, .895), 'close': (.5, .97)}
            stage = self._stage(larger, white_minimum=75)
        elif match('clear')[1] is not None and match('prep_back')[1] is not None:
            state, confidence = 'PREP', min(match('clear')[0], match('prep_back')[0])
            targets = {'clear': match('clear')[1], 'start': (.78, .953),
                       'auto_toggle': (.926, .623), 'all': (.083, .895),
                       'water': (.22, .895), 'fire': (.33, .895),
                       'grass': (.44, .895), 'rock': (.55, .895),
                       'lightning': (.665, .895)}
        elif match('map_close')[1] is not None and match('map_reward')[1] is not None:
            button = self._map_button(scaled)
            state = 'MAP' if button is not None else 'TRANSITION'
            confidence = min(match('map_close')[0], match('map_reward')[0])
            targets = {'map_start': button} if button is not None else {}
            stage = None
        elif match('home_battle')[1] is not None:
            state, confidence = 'HOME', match('home_battle')[0]
            targets = {'home_battle': match('home_battle')[1]}
            stage = None
        elif match('begin_banner')[1] is not None:
            state, confidence = 'TRANSITION', match('begin_banner')[0]
        elif match('auto_battle')[1] is not None or match('battle_speed')[1] is not None:
            state = 'BATTLE'
            confidence = max(match('auto_battle')[0], match('battle_speed')[0])
        auto_battle = None
        auto_locked = state == 'PREP' and match('auto_lock')[1] is not None
        if state == 'PREP' and not auto_locked:
            region = scaled[486:510, 317:332]
            scores = {value: float(cv2.matchTemplate(region, template,
                                    cv2.TM_CCOEFF_NORMED)[0, 0])
                      for value, template in self.auto_templates.items()}
            top = max(scores, key=scores.get)
            if scores[top] >= .8 and scores[top]-scores[not top] > .035:
                auto_battle = top
        grid = tuple(tuple((x, y) for x in self.GRID_X) for y in self.GRID_Y)
        selected_element = self._selected_element(scaled) if state == 'PREP' else None
        read_roster = recognize_roster and (expected_element is None or selected_element == expected_element)
        return FormationObservation(state, stage,
                                    self._roster(larger, recognize_equipped=recognize_equipped)
                                    if state == 'PREP' and read_roster else (),
                                    targets, grid,
                                    self._count(larger) if state == 'PREP' else None,
                                    confidence, auto_battle, auto_locked,
                                    selected_element)


# Keep a descriptive import and a short alias available to runners and tools.
Detector = FormationDetector
