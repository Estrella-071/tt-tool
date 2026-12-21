# SPDX-License-Identifier: GPL-3.0-only
"""Main-stage recognition against anonymous phone captures and all tier forms."""
from pathlib import Path
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from fisher.formations_data import FormationGuide
from fisher.formations_vision import FormationDetector
from fisher.vision import read_image


FIXTURES = Path(__file__).parent / 'assets' / 'formations'


class FormationVisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide = FormationGuide()
        cls.detector = FormationDetector(cls.guide.catalog)

    def image(self, name):
        return read_image(FIXTURES / (name+'.jpg'))

    def test_paper_bag_rizzler_roster_portrait_is_recognized(self):
        card = read_image(FIXTURES / 'rizzler-card.png')
        family, form, confidence = self.detector._recognise_card(card)
        self.assertEqual((family, form), ('ringtail', 'rizzler'))
        self.assertGreaterEqual(confidence, .94)

        # The other card portraits from a separate capture must not turn into
        # this character merely because the rock element icon matches.
        self.detector.card_cache.clear()
        cards = self.detector._roster(self.image('prep'))
        self.assertFalse(any(card.family == 'ringtail' for card in cards))

    def test_underfilled_prompt_requires_illustration_and_both_buttons(self):
        image = self.image('underfilled')
        for width, height in ((360, 800), (720, 1600), (1200, 2670)):
            with self.subTest(size=(width, height)):
                sample = cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)
                obs = self.detector.detect(sample, recognize_roster=False)
                self.assertEqual(obs.state, 'UNDERFILLED')
                self.assertEqual(obs.targets['confirm_underfilled'], (.735, .59))
        for region in ((slice(240, 310), slice(15, 78)),
                       (slice(455, 490), slice(210, 320)),
                       (slice(455, 490), slice(40, 150))):
            damaged = image.copy()
            damaged[region] = 0
            self.assertNotEqual(self.detector.detect(damaged, recognize_roster=False).state,
                                'UNDERFILLED')

    def test_real_phone_screens_have_distinct_controls(self):
        for name, state in (('prep', 'PREP'), ('map', 'MAP'),
                            ('map_retry', 'MAP'), ('begin', 'TRANSITION'),
                            ('battle', 'BATTLE'), ('loss', 'LOSS'), ('home', 'HOME'),
                            ('win', 'WIN')):
            with self.subTest(name=name):
                obs = self.detector.detect(self.image(name))
                self.assertEqual(obs.state, state)
                if state in ('PREP', 'BATTLE', 'TRANSITION'):
                    self.assertEqual(obs.stage, (26, 45))

    def test_blank_or_obscured_frame_has_no_actionable_controls(self):
        for image in (np.zeros((1600, 720, 3), np.uint8),
                      np.full((1600, 720, 3), 255, np.uint8)):
            obs = self.detector.detect(image)
            self.assertEqual(obs.state, 'UNKNOWN')
            self.assertIsNone(obs.stage)
            self.assertFalse(obs.targets)
            self.assertFalse(obs.roster)
        image = self.image('prep')
        image[85:150, 200:400] = 0
        self.assertIsNone(self.detector.detect(image).stage)

    def test_control_only_preparation_keeps_count_and_controls_without_portrait_matching(self):
        image = self.image('prep')
        full = self.detector.detect(image)
        with patch.object(self.detector, '_roster', side_effect=AssertionError('unneeded portraits')):
            controls = self.detector.detect(image, recognize_roster=False)
        self.assertEqual((controls.state, controls.stage, controls.unit_count),
                         (full.state, full.stage, full.unit_count))
        self.assertEqual(controls.targets, full.targets)
        self.assertEqual(controls.auto_battle, full.auto_battle)
        self.assertFalse(controls.roster)

    def test_filter_selection_rejects_old_mixed_roster_before_matching_portraits(self):
        self.assertIsNone(self.detector.detect(self.image('clear'), recognize_roster=False).selected_element)
        with patch.object(self.detector, '_roster', side_effect=AssertionError('old tab content')):
            obs = self.detector.detect(self.image('clear'), expected_element='lightning')
        self.assertFalse(obs.roster)
        self.assertEqual(obs.unit_count, 0)
        water = self.detector.detect(self.image('water'), expected_element='water')
        self.assertEqual(water.selected_element, 'water')
        self.assertTrue(water.roster)
        self.assertTrue(all(card.element == 'water' for card in water.roster))

    def test_real_filter_race_keeps_wrong_deployed_family_unverified(self):
        image = self.image('filter_race')
        obs = self.detector.detect(image)
        self.assertEqual((obs.stage, obs.unit_count, obs.selected_element), ((28, 30), 1, 'lightning'))
        self.assertTrue(next(card for card in obs.roster if card.family == 'zaplet').equipped)
        self.assertFalse(next(card for card in obs.roster if card.family == 'cheerling').equipped)
        self.assertFalse(self.detector.placement_present(image, 'cheerling', 2, 1))
        self.assertTrue(self.detector.placement_present(image, 'zaplet', 2, 1))

    def test_chapter_40_high_stage_header_requires_blue_backing(self):
        image = self.image('prep_chapter40')
        for width, height in ((360, 800), (720, 1600), (1200, 2670)):
            with self.subTest(size=(width, height)):
                sample = cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)
                obs = self.detector.detect(sample, recognize_roster=False)
                self.assertEqual((obs.state, obs.stage), ('PREP', (40, 55)))
        no_header = image.copy()
        no_header[8:72, 240:380] = 0
        self.assertIsNone(self.detector.detect(no_header, recognize_roster=False).stage)

    def test_stage_header_ignores_animated_icon_next_to_number(self):
        image = read_image(FIXTURES / 'prep_chapter40_animation.png')
        self.assertEqual(self.detector._stage(image), (40, 55))

    def test_chapter_40_map_recognizes_high_reward_panel_only_with_controls(self):
        image = self.image('map_chapter40')
        for width, height in ((360, 800), (720, 1600), (1200, 2670)):
            with self.subTest(size=(width, height)):
                sample = cv2.resize(image, (width, height), interpolation=cv2.INTER_LINEAR)
                obs = self.detector.detect(sample, recognize_roster=False)
                self.assertEqual(obs.state, 'MAP')
                self.assertAlmostEqual(obs.targets['map_start'][1], .904, delta=.02)
        no_reward = image.copy()
        no_reward[60:135, 240:480] = 0
        self.assertNotEqual(self.detector.detect(no_reward, recognize_roster=False).state, 'MAP')
        no_start = image.copy()
        no_start[1398:1494] = 0
        self.assertNotIn('map_start', self.detector.detect(no_start, recognize_roster=False).targets)
        no_close = image.copy()
        no_close[1500:1595, 300:420] = 0
        self.assertNotEqual(self.detector.detect(no_close, recognize_roster=False).state, 'MAP')

    def test_stage_header_tracks_safe_area_offsets(self):
        original = cv2.resize(self.image('prep_chapter40'), (360, 800), interpolation=cv2.INTER_AREA)
        for shift in (0, 8, 16, 24, 32, 42, 55, 65, 80):
            with self.subTest(shift=shift):
                image = original.copy()
                image[:150] = 0
                image[3+shift:36+shift, 100:220] = original[3:36, 100:220]
                obs = self.detector.detect(image, recognize_roster=False)
                self.assertEqual((obs.state, obs.stage), ('PREP', (40, 55)))

    def test_map_reward_anchor_tracks_safe_area_offsets(self):
        original = cv2.resize(self.image('map_chapter40'), (360, 800), interpolation=cv2.INTER_AREA)
        for shift in (0, 8, 16, 24, 32, 40, 55, 65):
            with self.subTest(shift=shift):
                image = original.copy()
                image[:200, 110:250] = 0
                image[25+shift:115+shift, 110:250] = original[25:115, 110:250]
                obs = self.detector.detect(image, recognize_roster=False)
                self.assertEqual(obs.state, 'MAP')
                self.assertIn('map_start', obs.targets)

    def test_native_map_travel_has_no_start_action_without_button(self):
        obs = self.detector.detect(self.image('native_map'))
        self.assertEqual(obs.state, 'TRANSITION')
        self.assertNotIn('map_start', obs.targets)
        for name in ('map', 'map_retry'):
            image = self.image(name)
            self.assertIn('map_start', self.detector.detect(image).targets)
            height = image.shape[0]
            image[round(height*.87):round(height*.94)] = 0
            obscured = self.detector.detect(image)
            self.assertEqual(obscured.state, 'TRANSITION')
            self.assertFalse(obscured.targets)

    def test_victory_requires_art_and_actual_continue_button(self):
        image = self.image('win')
        obs = self.detector.detect(image)
        self.assertEqual(obs.state, 'WIN')
        self.assertAlmostEqual(obs.targets['continue'][0], .78, delta=.02)
        self.assertAlmostEqual(obs.targets['continue'][1], .945, delta=.02)
        height, width = image.shape[:2]
        no_button = image.copy()
        no_button[round(height*.91):round(height*.98), round(width*.58):] = 0
        obs = self.detector.detect(no_button)
        self.assertNotEqual(obs.state, 'WIN')
        self.assertNotIn('continue', obs.targets)
        no_art = image.copy()
        no_art[round(height*.13):round(height*.35), round(width*.12):round(width*.88)] = 0
        obs = self.detector.detect(no_art)
        self.assertNotEqual(obs.state, 'WIN')
        self.assertNotIn('continue', obs.targets)

    def test_boss_button_ornament_may_fill_the_entire_search_band(self):
        image = cv2.resize(self.image('map'), (360, 800), interpolation=cv2.INTER_AREA)
        # A yellow boss badge connects to the body and protrudes above/below it.
        cv2.circle(image, (323, 723), 28, (0, 215, 255), -1)
        mask = cv2.inRange(cv2.cvtColor(image[699:747, 14:347], cv2.COLOR_BGR2HSV),
                           (15, 130, 160), (43, 255, 255))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        self.assertTrue(any(cv2.boundingRect(contour)[2] >= 280
                            and cv2.boundingRect(contour)[3] == 48 for contour in contours))
        observation = self.detector.detect(image)
        self.assertEqual(observation.state, 'MAP')
        self.assertIn('map_start', observation.targets)
        self.assertAlmostEqual(observation.targets['map_start'][1], .904, delta=.015)

    def test_yellow_map_background_is_not_an_actionable_boss_button(self):
        image = cv2.resize(self.image('map'), (360, 800), interpolation=cv2.INTER_AREA)
        image[699:747, 14:347] = (0, 215, 255)
        observation = self.detector.detect(image)
        self.assertEqual(observation.state, 'TRANSITION')
        self.assertNotIn('map_start', observation.targets)

    def test_progress_unlock_overlay_exposes_only_verified_close(self):
        image = self.image('progress_reward')
        obs = self.detector.detect(image)
        self.assertEqual(obs.state, 'PROGRESS')
        self.assertEqual(set(obs.targets), {'close'})
        self.assertAlmostEqual(obs.targets['close'][0], .5, delta=.02)
        self.assertAlmostEqual(obs.targets['close'][1], .97, delta=.02)
        no_lane = cv2.resize(image, (360, 800), interpolation=cv2.INTER_AREA)
        no_lane[480:755, 20:52] = 0
        self.assertNotEqual(self.detector.detect(no_lane).state, 'PROGRESS')

    def test_clear_single_and_full_roster_counts(self):
        for name, expected in (('clear', 0), ('one', 1), ('prep', 15)):
            with self.subTest(name=name):
                self.assertEqual(self.detector.detect(self.image(name)).unit_count, expected)

    def test_native_auto_battle_toggle_is_read_before_start(self):
        self.assertIs(self.detector.detect(self.image('prep')).auto_battle, True)
        off = self.detector.detect(self.image('auto_off'))
        self.assertIs(off.auto_battle, False)
        self.assertIn('auto_toggle', off.targets)
        self.assertFalse(off.auto_locked)

    def test_boss_stage_and_locked_native_auto_are_confirmed(self):
        obs = self.detector.detect(self.image('boss_prep'))
        self.assertEqual((obs.state, obs.stage, obs.unit_count), ('PREP', (26, 50), 15))
        self.assertTrue(obs.auto_locked)
        self.assertIsNone(obs.auto_battle)
        self.assertIn('start', obs.targets)
        self.assertFalse(self.detector.detect(self.image('prep')).auto_locked)

    def test_actual_chapter_transition_preparation_screens(self):
        for name, stage, locked, auto in (
                ('chapter26_final', (26, 80), True, None),
                ('chapter27_prep', (27, 1), False, True)):
            with self.subTest(name=name):
                obs = self.detector.detect(self.image(name))
                self.assertEqual((obs.state, obs.stage, obs.unit_count), ('PREP', stage, 15))
                self.assertEqual(obs.auto_locked, locked)
                self.assertIs(obs.auto_battle, auto)
                self.assertIn('start', obs.targets)

    def test_stage_reader_rejects_gap_left_by_missing_leading_digit(self):
        image = cv2.resize(self.image('stage55'), (720, 1600), interpolation=cv2.INTER_AREA)
        self.assertEqual(self.detector._stage(image), (26, 55))
        # Simulate the first stage glyph disappearing in a compressed frame.
        # The previous reader silently changed this real label to 26-5.
        image[111:133, 319:334] = 0
        self.assertIsNone(self.detector._stage(image))

    def test_real_stage_seventy_one_header_reads_stream_and_fresh_capture(self):
        for name in ('stage71_stream', 'stage71_fresh'):
            with self.subTest(name=name):
                image = cv2.resize(self.image(name), (720, 1600),
                                   interpolation=cv2.INTER_AREA)
                self.assertEqual(self.detector._stage(image), (26, 71))
                # Losing the leading 7 must not turn this stage into 26-1.
                image[109:135, 320:337] = 0
                self.assertIsNone(self.detector._stage(image))

    def test_real_roster_cards_resolve_forms_to_family(self):
        obs = self.detector.detect(self.image('clear'))
        self.assertEqual([c.family for c in obs.roster], [
            'dewgrub', 'punchimp', 'poakie', 'sealing', 'cheerling',
            'manteeny', 'ashlarva', 'dolphie', 'zapuni', 'frugling'])
        self.assertTrue(all(c.confidence >= .7 for c in obs.roster))
        self.assertTrue(all(c.bounds[2] < .97 for c in obs.roster))
        self.assertFalse(any(c.equipped for c in obs.roster))
        self.assertEqual(obs.roster[0].form, 'waveflutter')

    def test_equipped_tick_does_not_confuse_natural_green_artwork(self):
        cards = self.detector.detect(self.image('prep')).roster
        self.assertEqual([c.equipped for c in cards], [
            True, True, False, True, True, False, True, False, True, False])
        cards = self.detector.detect(self.image('scroll')).roster
        self.assertEqual(cards[0].family, 'buddi')
        self.assertFalse(cards[0].equipped)
        cards = self.detector.detect(self.image('one')).roster
        self.assertEqual([c.family for c in cards if c.equipped], ['dewgrub'])

    def test_optional_equipped_skip_keeps_selectable_cards_and_fresh_geometry(self):
        image = self.image('prep')
        full = self.detector.detect(image)
        with patch.object(self.detector, '_recognise_card',
                          wraps=self.detector._recognise_card) as recognise:
            selectable = self.detector.detect(image, recognize_equipped=False)
        self.assertEqual(recognise.call_count, sum(not card.equipped for card in full.roster))
        self.assertEqual((selectable.state, selectable.stage, selectable.unit_count),
                         (full.state, full.stage, full.unit_count))
        self.assertEqual(selectable.targets, full.targets)
        self.assertEqual(selectable.grid, full.grid)
        self.assertEqual(len(selectable.roster), len(full.roster))
        for original, current in zip(full.roster, selectable.roster):
            with self.subTest(bounds=original.bounds):
                self.assertEqual((current.bounds, current.center, current.equipped),
                                 (original.bounds, original.center, original.equipped))
                if current.equipped:
                    self.assertEqual((current.family, current.form, current.confidence),
                                     (None, None, 0.))
                else:
                    self.assertEqual(current, original)

    def test_element_filter_and_scrolled_cards_are_recognised(self):
        water = self.detector.detect(self.image('water')).roster
        self.assertEqual([c.family for c in water], [
            'frostnip', 'skinklet', 'dumbopus', 'cribbler', 'shellshy',
            'maskfry', 'lullelly', 'waddledo', 'snowcub', 'capywata'])
        scroll = self.detector.detect(self.image('scroll')).roster
        self.assertEqual([c.family for c in scroll], [
            'buddi', 'blueflick', 'hootlet', 'budboo', 'voltfawn',
            'frostnip', 'tindercub', 'maskfry', 'pyropup', 'goonbug'])

    def test_card_element_shortlist_agrees_with_full_search_on_real_rosters(self):
        for name in ('clear', 'prep', 'one', 'water', 'scroll', 'rarity_cards'):
            with self.subTest(screen=name):
                self.detector.card_cache.clear()
                fast = self.detector.detect(self.image(name)).roster
                self.detector.card_cache.clear()
                with patch.object(self.detector, 'references_by_element', {}):
                    full = self.detector.detect(self.image(name)).roster
                self.assertEqual(fast, full)

    def test_obscured_element_icon_uses_full_search_instead_of_guessing(self):
        image = cv2.resize(self.image('clear'), (720, 1600), interpolation=cv2.INTER_AREA)
        card = self.detector.detect(image).roster[0]
        x1, y1, x2, y2 = card.bounds
        crop = image[round(y1*1600):round(y2*1600), round(x1*720):round(x2*720)].copy()
        self.assertEqual(self.detector._card_element(crop), 'water')
        crop[:32, :32] = 0
        self.assertIsNone(self.detector._card_element(crop))
        self.detector.card_cache.clear()
        family, form, confidence = self.detector._recognise_card(crop)
        self.assertEqual((family, form), (card.family, card.form))
        self.assertGreaterEqual(confidence, .7)

    def test_connected_rarity_frames_are_two_selectable_cards(self):
        obs = self.detector.detect(self.image('rarity_cards'))
        self.assertEqual(obs.unit_count, 4)
        self.assertEqual([card.family for card in obs.roster], [
            'frostnip', 'skinklet', 'dumbopus', 'cribbler', 'shellshy',
            'maskfry', 'lullelly', 'waddledo', 'snowcub', 'capywata'])
        shellshy = next(card for card in obs.roster if card.family == 'shellshy')
        self.assertGreaterEqual(shellshy.confidence, .7)
        self.assertFalse(shellshy.equipped)

    def test_four_tiers_and_glitter_match_the_same_family(self):
        variants = [unit for unit in self.guide.catalog if unit['family'] == 'dewgrub']
        self.assertEqual({unit['tier'] for unit in variants}, {1, 2, 3, 4})
        self.assertTrue(any(unit['glitter'] for unit in variants))
        for unit in variants:
            with self.subTest(form=unit['form'], glitter=unit['glitter']):
                source = read_image(unit['path'], cv2.IMREAD_UNCHANGED)
                alpha = source[:, :, 3:] / 255.
                background = np.full(source[:, :, :3].shape, (67, 140, 195), np.uint8)
                image = (source[:, :, :3]*alpha + background*(1-alpha)).astype(np.uint8)
                family, form, score = self.detector._recognise_card(image)
                self.assertEqual(family, 'dewgrub')
                self.assertEqual(form, unit['form'] + (':glitter' if unit['glitter'] else ''))
                self.assertGreaterEqual(score, .7)

    def test_last_placement_is_checked_in_requested_cell(self):
        image = self.image('one')
        self.assertTrue(self.detector.placement_present(image, 'dewgrub', 0, 0))
        self.assertFalse(self.detector.placement_present(image, 'dewgrub', 1, 0))
        self.assertFalse(self.detector.placement_present(image, 'punchimp', 0, 0))
        self.assertFalse(self.detector.placement_present(self.image('clear'), 'dewgrub', 0, 0))

    def test_small_first_tier_placement_retains_family_and_cell_checks(self):
        image = self.image('shellshy_placed')
        self.assertEqual(self.detector.detect(image).unit_count, 5)
        self.assertTrue(self.detector.placement_present(image, 'shellshy', 1, 4))
        for row, column in ((0, 4), (2, 4), (1, 3), (1, 2)):
            with self.subTest(row=row, column=column):
                self.assertFalse(self.detector.placement_present(image, 'shellshy', row, column))
        self.assertFalse(self.detector.placement_present(image, 'maskfry', 1, 4))

    def test_compressed_zapooch_placement_retries_features_without_relaxing_cell_checks(self):
        # Real 27-25 placement at 720x1602; unrelated pixels outside the board
        # region are removed while the original coordinates remain unchanged.
        image = read_image(FIXTURES / 'zapooch_placed.png')
        for quality in (95, 85):
            with self.subTest(quality=quality):
                encoded_ok, encoded = cv2.imencode(
                    '.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, quality])
                self.assertTrue(encoded_ok)
                compressed = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
                with patch.object(self.detector, 'placement_sift',
                                  wraps=self.detector.placement_sift) as fallback:
                    self.assertTrue(self.detector.placement_present(compressed, 'zapup', 3, 0))
                    fallback.detectAndCompute.assert_called_once()
                for row, column in ((2, 0), (4, 0), (3, 1), (2, 1), (4, 1)):
                    with self.subTest(row=row, column=column):
                        self.assertFalse(self.detector.placement_present(
                            compressed, 'zapup', row, column))
                for family in ('zappur', 'voltfawn', 'funglet', 'shellshy'):
                    with self.subTest(family=family):
                        self.assertFalse(self.detector.placement_present(compressed, family, 3, 0))

    def test_confirmed_placement_does_not_run_feature_fallback(self):
        with patch.object(self.detector, 'placement_sift',
                          wraps=self.detector.placement_sift) as fallback:
            self.assertTrue(self.detector.placement_present(self.image('one'), 'dewgrub', 0, 0))
            fallback.detectAndCompute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
