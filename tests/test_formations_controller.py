# SPDX-License-Identifier: GPL-3.0-only
"""Offline input acknowledgements and bounded main-stage progression."""
from types import SimpleNamespace
import unittest

from fisher.adb import PHONE_DEFAULTS, validate_phone_settings
from fisher.formations_controller import FormationsController, FormationAction


GRID = tuple(tuple((.24 + col * .13, .368 + row * .0585) for col in range(5)) for row in range(5))
TARGETS = {name: (.5, .95) for name in (
    "clear", "water", "fire", "grass", "rock", "lightning", "start",
    "auto_toggle", "retry", "continue", "map_start", "home_battle", "close")}


def observation(state="PREP", count=0, stage=(26, 45), cards=(), auto=True, placement=None):
    return SimpleNamespace(state=state, stage=stage, unit_count=count, roster=cards,
                           auto_battle=auto, targets=TARGETS, grid=GRID, placement=placement)


def card(family="fish", equipped=False, confidence=.95, form=None):
    return SimpleNamespace(family=family, equipped=equipped, confidence=confidence,
                           center=(.15, .74), form=form)


class Guide:
    catalog = ({"family": "fish", "element": "Water"},)
    formation = SimpleNamespace(cells=((1, 2, "fish"),))

    def get(self, chapter, stage):
        return self.formation if chapter == 26 and 45 <= stage <= 49 else None


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.settings = validate_phone_settings(dict(PHONE_DEFAULTS))
        self.controller = FormationsController(Guide(), self.settings)
        self.now = 10.

    def stable(self, obs):
        self.controller.observe(obs, self.now)
        self.now += .4
        self.controller.observe(obs, self.now)
        self.now += .4
        return self.controller.observe(obs, self.now)

    def commit(self, action):
        self.controller.commit(action, self.now)
        self.now += 1.

    def test_manual_selection_rebuilds_without_starting_battle(self):
        self.controller.stage = self.controller.confirmed_stage = (26, 45)
        self.controller.manual_stage = (26, 45)
        self.controller.manual_intervention = self.controller.manual_board_seen = True
        self.assertTrue(self.controller.select_manual_formation((26, 45), 0, True))
        self.assertTrue(self.controller.manual_intervention)
        self.assertFalse(self.controller.manual_rebuild)
        self.assertFalse(self.controller.select_manual_formation((26, 46), 0))
        self.assertTrue(self.controller.select_manual_formation((26, 45), 0))
        self.assertTrue(self.controller.manual_rebuild)
        self.controller.clear_required = False
        self.controller.placed = {'fish': (1, 2)}
        self.controller._placed_forms = {'fish': None}
        self.assertIsNone(self.stable(observation(count=1)))
        self.assertTrue(self.controller.manual_intervention)
        self.assertFalse(self.controller.manual_rebuild)

    def test_failed_primary_tries_alternative_once_then_waits_for_manual(self):
        class AlternateGuide(Guide):
            alternative = SimpleNamespace(cells=((3, 1, 'fish'),))

            def get_alternative(self, chapter, stage):
                return self.alternative if (chapter, stage) == (26, 45) else None

        self.controller = FormationsController(AlternateGuide(), self.settings)
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        retry = self.stable(observation(state='LOSS'))
        self.assertEqual(retry.name, 'retry')
        self.assertFalse(self.controller.manual_intervention)
        self.assertEqual(self.controller.alternative_pending_stage, (26, 45))
        self.commit(retry)
        clear = self.stable(observation(count=1))
        self.assertEqual(clear.name, 'clear')
        self.assertIs(self.controller.formation, self.controller.guide.alternative)
        self.assertTrue(self.controller.using_alternative)
        self.commit(clear)
        choose = self.controller.observe(observation(count=0), self.now)
        self.assertEqual(choose.name, 'water')
        self.commit(choose)
        place = self.controller.observe(observation(count=0, cards=(card(),)), self.now)
        while place.name == 'reset_scroll':
            self.commit(place)
            place = self.controller.observe(observation(count=0, cards=(card(),)), self.now)
        self.assertEqual((place.name, place.cell), ('place', (3, 1)))
        self.commit(place)
        self.assertIsNone(self.controller.observe(observation(count=1), self.now))
        self.now += .4
        start = self.controller.observe(observation(count=1, placement=('fish', 3, 1)), self.now)
        self.assertEqual(start.name, 'start')
        self.commit(start)
        self.assertEqual(self.controller.alternative_attempted_stage, (26, 45))
        self.stable(observation(state='BATTLE'))
        retry = self.stable(observation(state='LOSS'))
        self.assertEqual(retry.name, 'retry')
        self.assertTrue(self.controller.manual_intervention)
        self.assertIsNone(self.controller.alternative_pending_stage)

    def test_manual_attempt_does_not_launch_alternative(self):
        class AlternateGuide(Guide):
            def get_alternative(self, chapter, stage):
                return SimpleNamespace(cells=((3, 1, 'fish'),))

        self.controller = FormationsController(AlternateGuide(), self.settings)
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        self.controller.manual_attempt_stage = (26, 45)
        retry = self.stable(observation(state='LOSS'))
        self.assertEqual(retry.name, 'retry')
        self.assertTrue(self.controller.manual_intervention)
        self.assertIsNone(self.controller.alternative_pending_stage)

    def test_failed_second_board_selects_third_then_waits_after_third_fails(self):
        class ThreeBoardGuide(Guide):
            alternative = SimpleNamespace(cells=((3, 1, 'fish'),))
            third = SimpleNamespace(cells=((4, 1, 'fish'),))

            def get_alternative(self, chapter, stage):
                return self.alternative

            def get_third(self, chapter, stage):
                return self.third

        self.controller = FormationsController(ThreeBoardGuide(), self.settings)
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        self.controller.alternative_attempted_stage = (26, 45)
        retry = self.stable(observation(state='LOSS'))
        self.assertFalse(self.controller.manual_intervention)
        self.commit(retry)
        self.stable(observation(count=1))
        self.assertIs(self.controller.formation, self.controller.guide.third)
        self.assertTrue(self.controller.using_third)
        self.controller.third_attempted_stage = (26, 45)
        self.assertIsNone(self.controller._next_alternative((26, 45)))

    def test_alternative_waits_for_stage_confirmation_after_unreadable_loss(self):
        class AlternateGuide(Guide):
            alternative = SimpleNamespace(cells=((3, 1, 'fish'),))

            def get_alternative(self, chapter, stage):
                return self.alternative if (chapter, stage) == (26, 45) else None

        self.controller = FormationsController(AlternateGuide(), self.settings)
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state='LOSS', stage=None))
        self.assertEqual(retry.name, 'retry')
        self.assertIsNone(self.controller.alternative_pending_stage)
        self.commit(retry)
        clear = self.stable(observation(count=1))
        self.assertEqual(clear.name, 'clear')
        self.assertIs(self.controller.formation, self.controller.guide.alternative)
        self.assertTrue(self.controller.using_alternative)

    def test_retry_ignores_buffered_battle_until_preparation(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state='LOSS', stage=(26, 46)))
        self.assertTrue(self.controller.failure_recovery)
        self.commit(retry)
        self.stable(observation(state='BATTLE', stage=(26, 46)))
        self.assertTrue(self.controller.failure_recovery)
        self.assertEqual(self.controller.pending.name, 'retry')
        self.assertIsNone(self.controller.manual_attempt_stage)
        action = self.stable(observation(stage=(26, 46), count=15))
        self.assertEqual(action.name, 'clear')

    def test_failure_marker_requires_verified_started_board_and_confirmed_stage(self):
        self.controller.stage = self.controller.verified_stage = (26, 45)
        self.controller.formation = self.controller.guide.formation
        self.controller.verification_current = True
        self.commit(FormationAction('start'))
        self.stable(observation(state='BATTLE', stage=(26, 45)))
        retry = self.stable(observation(state='LOSS', stage=None))
        self.assertFalse(self.controller.formation_failed((26, 45), self.controller.formation))
        self.commit(retry)
        self.stable(observation(stage=(26, 45), count=1))
        self.assertTrue(self.controller.formation_failed((26, 45), self.controller.formation))
        self.assertFalse(self.controller.formation_failed((26, 46), self.controller.formation))

    def test_unverified_or_manual_battle_does_not_mark_guide_failed(self):
        self.controller.stage = (26, 45)
        self.controller.formation = self.controller.guide.formation
        self.controller.manual_attempt_stage = (26, 45)
        self.stable(observation(state='LOSS', stage=(26, 45)))
        self.assertFalse(self.controller.formation_failed((26, 45), self.controller.formation))

    def test_incomplete_guide_confirmation_follows_start_without_counting_again(self):
        self.controller.stage = self.controller.verified_stage = (26, 45)
        self.controller.verification_current = True
        self.commit(FormationAction('start'))
        prompt = observation(state='UNDERFILLED', stage=None)
        prompt.targets = {'confirm_underfilled': (.735, .59)}
        confirm = self.stable(prompt)
        self.assertEqual(confirm.name, 'confirm_underfilled')
        self.commit(confirm)
        self.assertIsNone(self.controller.observe(prompt, self.now))
        self.assertEqual(self.controller.started, 1)
        self.assertEqual(self.controller.guide_attempted_stage, (26, 45))
        self.assertIsNone(self.stable(observation(state='BATTLE')))
        self.assertEqual(self.controller.battle_stage, (26, 45))

    def test_incomplete_prompt_requires_a_start_or_manual_recovery(self):
        prompt = observation(state='UNDERFILLED', stage=None)
        prompt.targets = {'confirm_underfilled': (.735, .59)}
        self.assertIsNone(self.stable(prompt))
        self.controller.manual_intervention = True
        self.assertEqual(self.controller.observe(prompt, self.now).name, 'confirm_underfilled')

    def prepared(self):
        action = self.stable(observation())
        self.assertEqual(action.name, "water")
        self.commit(action)
        for _ in range(2):
            action = self.controller.observe(observation(cards=(card(),)), self.now)
            if action.name != "reset_scroll":
                return action
            self.commit(action)
        return self.controller.observe(observation(cards=(card(),)), self.now)

    def test_whole_board_requires_count_and_correct_cell_before_start(self):
        action = self.prepared()
        self.assertEqual((action.name, action.family, action.cell), ("place", "fish", (1, 2)))
        self.commit(action)
        self.assertIsNone(self.controller.observe(observation(count=1), self.now))
        self.assertNotIn("fish", self.controller.placed)
        self.assertFalse(self.controller.verified_placements)
        self.now += .4
        start = self.controller.observe(observation(count=1, placement=("fish", 1, 2)), self.now)
        self.assertEqual(start.name, "start")
        self.assertTrue(self.controller.verification_current)
        self.commit(start)
        self.assertEqual(self.controller.started, 1)
        self.assertIsNone(self.controller.observe(observation(count=1), self.now))
        self.assertEqual(self.controller.pending.name, "start")
        self.now += 9.
        self.assertIsNone(self.controller.observe(observation(count=1), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.started, 1)

    def test_clear_must_be_acknowledged_before_drag(self):
        clear = self.stable(observation(count=15))
        self.assertEqual(clear.name, "clear")
        self.commit(clear)
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        action = self.controller.observe(observation(), self.now + .4)
        self.assertEqual(action.name, "water")

    def test_ignored_clear_reacquires_button_and_still_requires_empty_board(self):
        clear = self.stable(observation(count=15))
        self.commit(clear)
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        self.now += .6
        obs = observation(count=15)
        obs.targets = dict(TARGETS, clear=(.92, .57))
        retry = self.controller.observe(obs, self.now)
        self.assertEqual((retry.name, retry.point), ('clear', (.92, .57)))
        self.commit(retry)
        self.assertIsNone(self.controller.observe(obs, self.now))
        next_action = self.controller.observe(observation(count=0), self.now+.2)
        self.assertEqual(next_action.name, 'water')
        self.assertEqual(self.controller.clear_retries, 0)

    def test_clear_retries_are_bounded_and_never_drag_an_uncleared_board(self):
        self.commit(self.stable(observation(count=15)))
        for expected_retry in (1, 2):
            self.now += 1.
            retry = self.controller.observe(observation(count=15), self.now)
            self.assertEqual(retry.name, 'clear')
            self.commit(retry)
            self.assertEqual(self.controller.clear_retries, expected_retry)
        self.now += 5.
        action = self.controller.observe(observation(count=15), self.now)
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertFalse(self.controller.placed)

    def test_rejected_clear_input_does_not_use_the_retry_budget(self):
        self.commit(self.stable(observation(count=15)))
        self.now += 2.
        for _ in range(4):
            retry = self.controller.observe(observation(count=15), self.now)
            self.assertEqual(retry.name, 'clear')
            self.assertEqual(self.controller.clear_retries, 0)
        self.commit(retry)
        self.assertEqual(self.controller.clear_retries, 1)

    def test_clear_retry_requires_fresh_confirmed_preparation_and_button(self):
        for change in ('button', 'stage', 'count'):
            with self.subTest(change=change):
                self.controller = FormationsController(Guide(), self.settings)
                self.commit(self.stable(observation(count=15)))
                obs = observation(count=15)
                if change == 'button':
                    obs.targets = {key: value for key, value in TARGETS.items() if key != 'clear'}
                elif change == 'stage':
                    obs.stage = None
                else:
                    obs.unit_count = None
                self.now += 2.
                self.assertIsNone(self.stable(obs))
                self.assertEqual(self.controller.clear_retries, 0)

    def test_pause_resets_the_clear_retry_budget(self):
        self.controller.clear_retries = 2
        self.controller.invalidate()
        self.assertEqual(self.controller.clear_retries, 0)

    def test_rejected_drag_relocalizes_card_and_retries_with_a_bound(self):
        action = self.prepared()
        self.commit(action)
        moved = card()
        moved.center = (.42, .74)
        obs = observation(cards=(moved,))
        for _ in range(2):
            self.now += 3.
            retry = self.controller.observe(obs, self.now)
            self.assertEqual(retry.point, moved.center)
            self.assertEqual(retry.cell, (1, 2))
            self.commit(retry)
        self.now += 6.
        self.assertIsNone(self.controller.observe(obs, self.now))
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_visible_target_is_placed_before_resetting_to_find_hidden_targets(self):
        guide = Guide()
        guide.catalog = ({'family': 'fish', 'element': 'Water'},
                         {'family': 'eel', 'element': 'Water'})
        guide.formation = SimpleNamespace(cells=((1, 2, 'fish'), (2, 2, 'eel')))
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        self.controller.roster_right_swipes = 1
        self.commit(self.stable(observation()))
        place = self.controller.observe(observation(cards=(card(),)), self.now)
        self.assertEqual((place.name, place.family), ('place', 'fish'))
        self.assertEqual(self.controller.reset_swipes, 1)
        self.commit(place)
        reset = self.controller.observe(observation(count=1, placement=('fish', 1, 2)), self.now)
        self.assertEqual(reset.name, 'reset_scroll')

    def test_accepted_drag_in_wrong_cell_is_not_retried(self):
        action = self.prepared()
        self.commit(action)
        self.now += 6.
        result = self.controller.observe(observation(count=1, cards=(card(),)), self.now)
        self.assertIsNone(result)
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_direct_wide_drag_still_requires_count_and_final_cell_acknowledgement(self):
        guide = Guide()
        guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        place = self.prepared()
        self.assertEqual((place.name, place.cell, place.destination),
                         ("place", (4, 4), None))
        self.assertEqual(place.end, GRID[4][4])
        self.controller.commit(place, self.now)
        self.assertIsNone(self.controller.observe(
            observation(count=1, placement=("fish", 4, 4)), self.now + .17))
        self.assertFalse(self.controller.placed)
        self.assertIsNone(self.controller.observe(observation(count=0), self.now + .19))
        self.assertIsNone(self.controller.observe(observation(count=1), self.now + .20))
        self.assertFalse(self.controller.placed)
        start = self.controller.observe(
            observation(count=1, placement=("fish", 4, 4)), self.now + .25)
        self.assertEqual(start.name, "start")
        self.assertEqual(self.controller.placed, {"fish": (4, 4)})

    def test_direct_profile_resets_once_when_no_required_family_is_visible(self):
        guide = Guide()
        guide.catalog = ({"family": "fish", "element": "Water"},
                         {"family": "eel", "element": "Water"})
        guide.formation = SimpleNamespace(cells=((1, 2, "fish"), (4, 4, "eel")))
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        self.controller.roster_right_swipes = 1
        element = self.stable(observation())
        self.commit(element)
        self.assertEqual(self.controller.reset_swipes, 1)
        reset = self.controller.observe(observation(), self.now)
        self.assertEqual(reset.name, "reset_scroll")
        self.commit(reset)
        place = self.controller.observe(observation(cards=(card(),)), self.now)
        self.assertEqual(place.name, "place")
        self.assertEqual(self.controller.reset_swipes, 0)

    def test_direct_profile_skips_reset_when_all_required_cards_are_visible(self):
        guide = Guide()
        guide.catalog = ({"family": "fish", "element": "Water"},
                         {"family": "eel", "element": "Water"})
        guide.formation = SimpleNamespace(cells=((1, 2, "fish"), (4, 4, "eel")))
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        element = self.stable(observation())
        self.commit(element)
        cards = (card(), card("eel"))
        place = self.controller.observe(observation(cards=cards), self.now)
        self.assertEqual((place.name, place.family), ("place", "fish"))
        self.assertEqual(self.controller.reset_swipes, 0)
        self.commit(place)
        self.assertIsNone(self.controller.observe(observation(count=1, cards=cards), self.now))
        self.assertFalse(self.controller.placed)
        next_place = self.controller.observe(
            observation(count=1, cards=cards, placement=("fish", 1, 2)), self.now + .3)
        self.assertEqual((next_place.name, next_place.family), ("place", "eel"))

    def test_direct_profile_keeps_reset_for_untrusted_or_equipped_cards(self):
        for cards in ((), (card(confidence=.69),), (card(equipped=True),),
                      (card(family=None),)):
            with self.subTest(cards=cards):
                self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
                self.controller.roster_right_swipes = 1
                element = self.stable(observation())
                self.commit(element)
                action = self.controller.observe(observation(cards=cards), self.now)
                self.assertEqual(action.name, "reset_scroll")
                self.assertEqual(self.controller.reset_swipes, 1)

    def test_untouched_roster_searches_right_without_an_initial_rewind(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        self.assertEqual(self.controller.reset_swipes, 0)
        action = self.controller.observe(observation(), self.now)
        self.assertEqual(action.name, 'search_scroll')
        self.assertEqual(self.controller.roster_right_swipes, 0)

    def test_tabs_preserve_committed_scroll_history_and_rewind_only_that_distance(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(FormationAction('search_scroll'))
        self.commit(FormationAction('search_scroll'))
        self.commit(FormationAction('fire'))
        self.assertEqual(self.controller.reset_swipes, 2)
        self.commit(FormationAction('reset_scroll'))
        self.commit(FormationAction('water'))
        self.assertEqual(self.controller.reset_swipes, 1)
        self.commit(FormationAction('reset_scroll'))
        self.commit(FormationAction('grass'))
        self.assertEqual(self.controller.reset_swipes, 0)
        self.assertEqual(self.controller.roster_right_swipes, 0)
        self.controller.invalidate()
        self.assertEqual(self.controller.roster_right_swipes, 0)

    def test_right_search_can_find_a_missed_target_while_returning_left(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        for _ in range(5):
            action = self.controller.observe(observation(), self.now)
            self.assertEqual(action.name, 'search_scroll')
            self.commit(action)
        for _ in range(2):
            action = self.controller.observe(observation(), self.now)
            self.assertEqual(action.name, 'reset_scroll')
            self.commit(action)
        action = self.controller.observe(observation(cards=(card(),)), self.now)
        self.assertEqual((action.name, action.family), ('place', 'fish'))

    def test_missing_target_waits_after_searching_right_and_back_left_once(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        for expected in ['search_scroll'] * 5 + ['reset_scroll'] * 5:
            action = self.controller.observe(observation(), self.now)
            self.assertEqual(action.name, expected)
            self.commit(action)
        self.assertIsNone(self.controller.observe(observation(), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.roster_right_swipes, 0)

    def test_scroll_inertia_must_settle_before_a_visible_card_can_be_dragged(self):
        for direction in ('search_scroll', 'reset_scroll'):
            with self.subTest(direction=direction):
                self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
                self.commit(self.stable(observation()))
                self.commit(FormationAction(direction))
                moving = card()
                moving.bounds = (.1, .69, .25, .77)
                obs = observation(cards=(moving,))
                self.assertIsNone(self.controller.observe(obs, self.now))
                moving.bounds = (.12, .69, .27, .77)
                self.now += .2
                self.assertIsNone(self.controller.observe(obs, self.now))
                self.now += .1
                self.assertIsNone(self.controller.observe(obs, self.now))
                self.now += .1
                self.assertEqual(self.controller.observe(obs, self.now).name, 'place')

    def test_roster_that_keeps_moving_cannot_hold_the_scroll_wait_forever(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        self.commit(FormationAction('search_scroll'))
        moving = card()
        moving.bounds = (.1, .69, .25, .77)
        self.assertIsNone(self.controller.observe(observation(cards=(moving,)), self.now))
        self.now += 5.
        moving.bounds = (.12, .69, .27, .77)
        self.assertIsNone(self.controller.observe(observation(cards=(moving,)), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_filter_waits_for_selected_tab_matching_cards_and_stable_content(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        fish = card()
        fish.element = 'water'
        fish.bounds = (.1, .69, .25, .77)
        other = card('other')
        other.element = 'water'
        other.bounds = (.27, .69, .42, .77)
        obs = observation(cards=(fish, other))
        obs.selected_element = None
        self.assertIsNone(self.controller.observe(obs, self.now))
        obs.selected_element = 'water'
        fish.element = 'fire'
        self.assertIsNone(self.controller.observe(obs, self.now))
        fish.element = 'water'
        self.assertIsNone(self.controller.observe(obs, self.now))
        self.now += .2
        other.family = 'different card in the same bounds'
        self.assertIsNone(self.controller.observe(obs, self.now))
        self.now += .2
        self.assertEqual(self.controller.observe(obs, self.now).name, 'place')

    def test_ignored_filter_tap_is_retried_with_a_bound(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.commit(self.stable(observation()))
        obs = observation()
        obs.selected_element = 'fire'
        for _ in range(2):
            self.now += 1.
            retry = self.controller.observe(obs, self.now)
            self.assertEqual(retry.name, 'water')
            self.commit(retry)
        self.now += 5.
        self.assertIsNone(self.controller.observe(obs, self.now))
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_unconfirmed_landing_rebuilds_twice_without_accepting_wrong_family(self):
        self.controller = FormationsController(Guide(), self.settings, direct_drag=True)
        self.stable(observation())
        for attempt in range(3):
            self.commit(FormationAction('place', family='fish', cell=(1, 2)))
            self.now += 5.
            action = self.controller.observe(observation(count=1), self.now)
            if attempt < 2:
                self.assertEqual(action.name, 'clear')
                self.assertFalse(action.pause)
                self.assertFalse(self.controller.placed)
                self.commit(action)
            else:
                self.assertIsNone(action)
                self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.rebuild_attempts[(26, 45)], 2)
        self.assertIsNone(self.controller.guide_attempted_stage)

    def test_direct_profile_cooldowns_preserve_legacy_defaults(self):
        fast = FormationsController(Guide(), self.settings, direct_drag=True)
        for name, expected in (("place", .18), ("stage", .18), ("relocate", .18),
                               ("reset_scroll", .22), ("search_scroll", .22),
                               ("clear", .35), ("water", .35)):
            with self.subTest(action=name):
                fast.commit(FormationAction(name), 10.)
                self.assertAlmostEqual(fast.next_action_at, 10. + expected)
                self.controller.commit(FormationAction(name), 10.)
                self.assertAlmostEqual(self.controller.next_action_at, 10.65)

    def test_sideways_roster_drag_uses_buffer_then_verifies_final_cell(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.assertEqual((stage.name, stage.cell, stage.destination),
                         ("stage", (0, 2), (4, 4)))
        self.assertEqual(stage.end, GRID[0][2])
        self.commit(stage)
        self.assertIsNone(self.controller.observe(observation(count=0), self.now))
        self.assertIsNone(self.controller.observe(observation(count=1), self.now + .2))
        self.assertFalse(self.controller.placed)
        relocate = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now + .4)
        self.assertEqual((relocate.name, relocate.point, relocate.end, relocate.cell),
                         ("relocate", GRID[0][2], GRID[4][4], (4, 4)))
        self.assertFalse(self.controller.placed)
        # A late frame or focus guard may reject sending this proposed move.
        # Keep the confirmed buffer placement until relocation is dispatched.
        again = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now + .5)
        self.assertEqual(again, relocate)
        self.commit(relocate)
        self.assertIsNone(self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now))
        self.assertFalse(self.controller.placed)
        start = self.controller.observe(
            observation(count=1, placement=("fish", 4, 4)), self.now + .4)
        self.assertEqual(start.name, "start")
        self.assertEqual(self.controller.placed, {"fish": (4, 4)})

    def test_buffer_cell_is_placed_last_even_when_its_element_is_selected(self):
        guide = self.controller.guide
        guide.catalog = ({"family": "fish", "element": "Water"},
                         {"family": "flame", "element": "Fire"})
        guide.formation = SimpleNamespace(cells=((0, 2, "fish"), (4, 4, "flame")))
        self.controller = FormationsController(guide, self.settings)
        self.controller.filter = "water"
        first = self.stable(observation(cards=(card(), card("flame"))))
        self.assertEqual(first.name, "fire")
        self.controller.placed = {"flame": (4, 4)}
        last = self.controller.observe(observation(count=1, cards=(card(),)), self.now + 1.)
        self.assertEqual(last.name, "water")
        self.commit(last)
        for _ in range(2):
            reset = self.controller.observe(observation(count=1, cards=(card(),)), self.now)
            self.commit(reset)
        place = self.controller.observe(observation(count=1, cards=(card(),)), self.now)
        self.assertEqual((place.name, place.family, place.cell), ("place", "fish", (0, 2)))

    def test_rejected_staging_drag_preserves_buffer_and_final_destination(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.commit(stage)
        moved = card()
        moved.center = (.42, .74)
        self.now += 3.
        retry = self.controller.observe(observation(cards=(moved,)), self.now)
        self.assertEqual((retry.name, retry.point, retry.cell, retry.destination),
                         ("stage", moved.center, (0, 2), (4, 4)))

    def test_fifteenth_guide_unit_fills_reserved_buffer_without_staging(self):
        cells = tuple((row, column, f"unit{row}{column}")
                      for row in range(3) for column in range(5))
        guide = self.controller.guide
        guide.catalog = tuple({"family": family, "element": "Water"}
                              for _, _, family in cells)
        guide.formation = SimpleNamespace(cells=cells)
        self.controller = FormationsController(guide, self.settings)
        self.controller.stage = (26, 45)
        self.controller.formation = guide.formation
        self.controller.clear_required = False
        self.controller.filter = "water"
        self.controller.placed = {family: (row, column) for row, column, family in cells
                                  if (row, column) != (0, 2)}
        last = self.stable(observation(count=14, cards=(card("unit02"),)))
        self.assertEqual((last.name, last.cell), ("place", (0, 2)))
        self.commit(last)
        start = self.controller.observe(
            observation(count=15, placement=("unit02", 0, 2)), self.now)
        self.assertEqual(start.name, "start")
        self.assertEqual(len(self.controller.placed), 15)

    def test_unconfirmed_relocation_waits_without_another_roster_drag(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.commit(stage)
        relocate = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now)
        self.commit(relocate)
        self.now += 6.
        result = self.controller.observe(
            observation(count=1, cards=(card(),), placement=("fish", 0, 2)), self.now)
        self.assertIsNone(result)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertFalse(self.controller.placed)

    def test_relocation_requires_the_extra_unit_to_remain_on_board(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.commit(stage)
        relocate = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now)
        self.commit(relocate)
        result = self.controller.observe(observation(count=0, cards=(card(),)), self.now)
        self.assertIsNone(result)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertFalse(self.controller.placed)

    def test_missing_guide_never_clears_board(self):
        action = self.stable(observation(count=15, stage=(1, 1)))
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertIn("1-1", self.controller.reason)

    def test_missing_guide_retains_confirmed_stage_for_coverage_forecast(self):
        action = self.stable(observation(count=15, stage=(76, 5)))
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.confirmed_stage, (76, 5))
        self.assertIsNone(self.controller.stage)
        self.assertIsNone(self.controller.battle_stage)
        self.assertIsNone(self.controller.formation)

    def test_confirmed_battle_stage_advances_without_changing_arranged_stage(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(26, 46))))
        self.assertEqual(self.controller.confirmed_stage, (26, 46))
        self.assertEqual(self.controller.stage, (26, 45))
        self.assertEqual(self.controller.battle_stage, (26, 46))
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(25, 4))))
        self.assertEqual(self.controller.confirmed_stage, (26, 46))

    def test_preparation_flash_before_victory_waits_without_input(self):
        self.stable(observation(state='BATTLE'))
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertIsNotNone(self.controller.result_pending_at)
        action = self.stable(observation(state='WIN'))
        self.assertEqual(action.name, 'continue')
        self.assertEqual(self.controller.completed, 1)
        self.assertIsNone(self.controller.result_pending_at)

    def test_unresolved_preparation_keeps_observing_until_the_result_is_known(self):
        self.stable(observation(state='BATTLE'))
        self.assertIsNone(self.stable(observation(count=15)))
        self.now += 8.
        action = self.controller.observe(observation(count=15), self.now)
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertIn('戰鬥結果尚未確認', self.controller.reason)

    def test_long_result_wait_recovers_to_the_next_boss_without_manual_resume(self):
        from fisher.formations_data import FormationGuide
        self.controller = FormationsController(FormationGuide(), self.settings, direct_drag=True)
        self.controller.stage = (28, 61)
        self.controller.battle_stage = self.controller.confirmed_stage = (28, 69)
        self.controller.session_start_stage = (28, 39)
        self.controller.completed = 24
        self.controller.battle_seen = True
        self.controller.placed = {'untouched': (0, 0)}
        self.assertIsNone(self.stable(observation(count=15, stage=(28, 69))))
        self.now += 120.
        self.assertIsNone(self.controller.observe(observation(count=15, stage=(28, 69)), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.placed, {'untouched': (0, 0)})
        enter = self.stable(observation(state='MAP', stage=None))
        self.assertEqual(enter.name, 'map_start')
        self.commit(enter)
        clear = self.stable(observation(count=15, stage=(28, 70)))
        self.assertEqual(clear.name, 'clear')
        self.assertEqual(self.controller.completed, 25)
        self.assertEqual(self.controller.stage, (28, 70))
        self.assertEqual(self.controller.session_start_stage, (28, 39))
        self.assertFalse(self.controller.waiting_for_recovery)

    def test_returned_map_allows_same_stage_recovery_without_claiming_a_win(self):
        self.stable(observation(state='BATTLE'))
        self.assertIsNone(self.stable(observation(count=15)))
        self.now += 10.
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        enter = self.stable(observation(state='MAP', stage=None))
        self.commit(enter)
        action = self.stable(observation(count=15))
        self.assertEqual(action.name, 'clear')
        self.assertEqual(self.controller.completed, 0)
        self.assertFalse(self.controller.waiting_for_recovery)
        self.assertFalse(self.controller.manual_intervention)

    def test_late_clear_receipt_continues_placement_after_waiting(self):
        self.commit(self.stable(observation(count=15)))
        for _ in range(2):
            self.now += 1.5
            self.commit(self.controller.observe(observation(count=15), self.now))
        self.now += 6.
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        action = self.controller.observe(observation(count=0), self.now + 1.)
        self.assertEqual(action.name, 'water')
        self.assertFalse(self.controller.waiting_for_recovery)

    def test_unknown_screen_keeps_waiting_and_resumes_on_confirmed_battle(self):
        self.assertIsNone(self.stable(observation(state='UNKNOWN', stage=None)))
        self.now += 300.
        self.assertIsNone(self.controller.observe(observation(state='UNKNOWN', stage=None), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertIsNone(self.stable(observation(state='BATTLE')))
        self.assertFalse(self.controller.waiting_for_recovery)

    def test_missed_map_entry_retries_the_current_confirmed_button(self):
        enter = self.stable(observation(state='MAP', stage=None))
        self.commit(enter)
        self.assertIsNone(self.controller.observe(observation(state='MAP', stage=None), self.now))
        self.now += 10.
        retry = self.controller.observe(observation(state='MAP', stage=None), self.now)
        self.assertEqual(retry.name, 'map_start')
        self.assertFalse(retry.pause)

    def test_unknown_input_rebuilds_from_fresh_preparation_without_replaying(self):
        self.controller.input_recovery_at = self.now
        self.assertIsNone(self.stable(observation(count=1)))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.now += 1.
        action = self.controller.observe(observation(count=1), self.now)
        self.assertEqual(action.name, 'clear')
        self.assertIsNone(self.controller.input_recovery_at)
        self.assertFalse(self.controller.waiting_for_recovery)

    def test_unknown_input_waits_for_controls_then_automatically_recovers(self):
        self.controller.input_recovery_at = self.now
        unconfirmed = observation(count=None)
        self.assertIsNone(self.stable(unconfirmed))
        self.now += 60.
        self.assertIsNone(self.controller.observe(unconfirmed, self.now))
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertIsNone(self.stable(observation(state='BATTLE')))
        self.assertIsNone(self.controller.input_recovery_at)
        self.assertFalse(self.controller.waiting_for_recovery)

    def test_configured_limits_still_pause_the_session(self):
        for by_time in (False, True):
            with self.subTest(by_time=by_time):
                settings = dict(self.settings, continuous=False, max_casts=1, max_session_minutes=1)
                controller = FormationsController(Guide(), settings)
                controller.session_at = 0. if by_time else None
                controller.started = 0 if by_time else 1
                action = controller.observe(observation(), 120.)
                self.assertTrue(action.pause)

    def test_brief_preparation_interruption_can_return_to_the_same_battle(self):
        self.stable(observation(state='BATTLE'))
        self.assertIsNone(self.stable(observation(count=15)))
        self.now += 5.
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        self.assertIsNone(self.stable(observation(state='BATTLE')))
        self.assertIsNone(self.controller.result_pending_at)
        self.assertEqual(self.controller.battle_stage, (26, 45))
        self.assertEqual(self.controller.completed, 0)

    def test_new_session_clears_confirmed_stage_but_pause_retains_last_confirmation(self):
        self.controller.confirmed_stage = (27, 1)
        self.controller.invalidate()
        self.assertEqual(self.controller.confirmed_stage, (27, 1))
        self.controller.reset()
        self.assertIsNone(self.controller.confirmed_stage)

    def test_read_only_stage_confirmation_waits_without_changing_session_or_actions(self):
        self.controller.pending = FormationAction("place", (.15, .74), (.5, .4), "fish", (1, 2))
        self.controller.placed = {"fish": (1, 2)}
        self.controller.next_action_at = 100.
        unchanged = {key: value for key, value in vars(self.controller).items()
                     if key not in ('stable_key', 'stable_at', 'stable_frames', 'confirmed_stage')}
        obs = observation(stage=(76, 5), count=15)
        self.assertFalse(self.controller.observe_stage(obs, 10., read_only=True))
        self.assertFalse(self.controller.observe_stage(obs, 10.4, read_only=True))
        self.assertIsNone(self.controller.confirmed_stage)
        self.assertTrue(self.controller.observe_stage(obs, 10.8, read_only=True))
        self.assertEqual(self.controller.confirmed_stage, (76, 5))
        self.assertEqual({key: vars(self.controller)[key] for key in unchanged}, unchanged)

    def test_read_only_progress_can_jump_without_bypassing_active_progress_checks(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        obs = observation(stage=(27, 30), count=15)
        for now in (10., 10.4, 10.8):
            self.controller.observe_stage(obs, now, read_only=True)
        self.assertEqual(self.controller.confirmed_stage, (27, 30))
        self.assertEqual(self.controller.stage, (26, 45))
        self.assertEqual(self.controller.battle_stage, (26, 45))
        self.assertIsNone(self.controller.observe(obs, 11.))
        self.assertIsNone(self.controller.formation)
        self.assertEqual(self.controller.completed, 0)

    def test_read_only_battle_confirmation_uses_stable_valid_stage_labels(self):
        obs = observation(state="BATTLE", stage=(80, 1))
        self.assertFalse(self.controller.observe_stage(obs, 10., read_only=True))
        self.assertFalse(self.controller.observe_stage(obs, 10.2, read_only=True))
        self.assertTrue(self.controller.observe_stage(obs, 10.3, read_only=True))
        self.assertEqual(self.controller.confirmed_stage, (80, 1))
        self.assertFalse(self.controller.battle_seen)
        self.assertIsNone(self.controller.battle_stage)
        for stage in ((0, 1), (1, 0), (1, 81), (True, 1), (1, False), (1, 2.5)):
            with self.subTest(stage=stage):
                self.controller.reset()
                invalid = observation(state="BATTLE", stage=stage)
                self.controller.observe_stage(invalid, 10., read_only=True)
                self.controller.observe_stage(invalid, 10.4, read_only=True)
                self.assertIsNone(self.controller.confirmed_stage)

    def test_missing_stage_keeps_waiting_without_input(self):
        obs = observation(count=15, stage=None)
        self.assertIsNone(self.stable(obs))
        self.assertIsNone(self.controller.observe(obs, self.now + 7))
        self.assertIsNone(self.controller.observe(obs, self.now + 9))
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_locked_boss_auto_button_starts_manual_battle(self):
        self.prepared()
        self.controller.placed = {"fish": (1, 2)}
        obs = observation(count=1, auto=None)
        obs.auto_locked = True
        self.assertEqual(self.controller.observe(obs, self.now).name, "start")

    def test_unknown_or_partial_roster_never_drags(self):
        self.prepared()
        for current in (card(confidence=.6), card(equipped=True), card(family=None)):
            action = self.controller.observe(observation(cards=(current,)), self.now)
            self.assertEqual(action.name, "search_scroll")
            self.commit(action)

    def test_missing_family_search_is_bounded(self):
        self.prepared()
        for _ in range(5):
            action = self.controller.observe(observation(), self.now)
            self.assertEqual(action.name, "search_scroll")
            self.commit(action)
        self.assertIsNone(self.controller.observe(observation(), self.now))
        self.assertTrue(self.controller.waiting_for_recovery)

    def test_native_auto_battle_is_enabled_before_start(self):
        self.prepared()
        self.controller.placed = {"fish": (1, 2)}
        toggle = self.controller.observe(observation(count=1, auto=False), self.now)
        self.assertEqual(toggle.name, "auto_toggle")
        self.commit(toggle)
        self.assertIsNone(self.controller.observe(observation(count=1, auto=False), self.now))
        action = self.controller.observe(observation(count=1, auto=True), self.now + .4)
        self.assertEqual(action.name, "start")

    def test_failed_guided_attempt_enters_manual_wait_and_navigates_only_once(self):
        for budget in (0, 1, 5):
            with self.subTest(legacy_retry_budget=budget):
                self.settings['formations_retry_limit'] = budget
                self.controller = FormationsController(Guide(), self.settings)
                self.controller.stage = (26, 45)
                self.controller.guide_attempted_stage = (26, 45)
                obs = observation(state='LOSS')
                retry = self.stable(obs)
                self.assertEqual(retry.name, 'retry')
                self.assertFalse(retry.pause)
                self.assertTrue(self.controller.manual_intervention)
                self.assertEqual(self.controller.manual_stage, (26, 45))
                self.commit(retry)
                self.assertIsNone(self.controller.observe(obs, self.now + 1))
                self.assertIsNone(self.controller.observe(obs, self.now + 100))
                self.assertEqual(self.controller.failures[(26, 45)], 1)

    def test_native_loss_beyond_arranged_stage_requests_current_guide(self):
        self.controller.stage = (26, 45)
        self.controller.battle_stage = (26, 47)
        action = self.stable(observation(state="LOSS", stage=None))
        self.assertEqual(action.name, "retry")
        self.assertNotIn((26, 47), self.controller.failures)
        self.assertFalse(self.controller.manual_intervention)
        self.assertTrue(self.controller.failure_recovery)
        self.assertEqual(self.controller.manual_stage, (26, 47))

        self.commit(action)
        clear = self.stable(observation(count=15, stage=(26, 47)))
        self.assertEqual(clear.name, "clear")
        self.assertEqual(self.controller.stage, (26, 47))
        self.assertFalse(self.controller.manual_intervention)

    def test_native_failure_gets_verified_current_guide_attempt_before_manual_wait(self):
        guide = Guide()
        previous = SimpleNamespace(cells=((0, 2, 'fish'),))
        guide.get = lambda chapter, stage: previous if stage == 45 else guide.formation
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.guide_attempted_stage = (26, 45)
        retry = self.stable(observation(state='LOSS', stage=(26, 47)))
        self.assertFalse(self.controller.manual_intervention)
        self.commit(retry)
        clear = self.stable(observation(count=15, stage=(26, 47)))
        self.assertEqual(clear.name, 'clear')
        self.commit(clear)
        empty = observation(count=0, stage=(26, 47), cards=(card(),))
        element = self.controller.observe(empty, self.now)
        self.assertEqual(element.name, 'water')
        self.commit(element)
        place = self.controller.observe(empty, self.now)
        self.assertEqual((place.name, place.cell), ('place', (1, 2)))
        self.commit(place)
        start = self.controller.observe(
            observation(count=1, stage=(26, 47), placement=('fish', 1, 2)), self.now)
        self.assertEqual(start.name, 'start')
        self.assertTrue(self.controller.verification_current)
        self.assertEqual(self.controller.guide_attempted_stage, (26, 45))
        self.commit(start)
        self.assertEqual(self.controller.guide_attempted_stage, (26, 47))
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 47))))
        retry = self.stable(observation(state='LOSS', stage=(26, 47)))
        self.assertTrue(self.controller.manual_intervention)
        self.commit(retry)
        self.assertIsNone(self.stable(observation(count=1, stage=(26, 47))))
        self.assertIsNone(self.controller.observe(observation(count=1, stage=(26, 47)), self.now+60))

    def test_only_a_fully_verified_start_marks_the_guide_attempt(self):
        self.controller.stage = (26, 45)
        self.controller.verified_stage = (26, 45)
        self.controller.commit(FormationAction('start'), self.now)
        self.assertIsNone(self.controller.guide_attempted_stage)
        self.controller.verification_current = True
        self.controller.commit(FormationAction('start'), self.now+1)
        self.assertEqual(self.controller.guide_attempted_stage, (26, 45))
        self.controller.invalidate()
        self.assertEqual(self.controller.guide_attempted_stage, (26, 45))
        self.controller.reset()
        self.assertIsNone(self.controller.guide_attempted_stage)

    def test_same_real_guide_across_stages_never_rebuilds_or_restarts_after_loss(self):
        from fisher.formations_data import FormationGuide
        guide = FormationGuide()
        self.assertEqual(guide.get(29, 1).cells, guide.get(29, 2).cells)
        for readable_loss in (True, False):
            with self.subTest(readable_loss=readable_loss):
                self.controller = FormationsController(guide, self.settings, direct_drag=True)
                self.controller.stage = self.controller.verified_stage = (29, 1)
                self.controller.formation = guide.get(29, 1)
                self.controller.verification_current = True
                self.commit(FormationAction('start'))
                self.assertIsNone(self.stable(observation(state='BATTLE', stage=(29, 2))))
                retry = self.stable(observation(state='LOSS',
                                                stage=(29, 2) if readable_loss else None))
                self.assertEqual(retry.name, 'retry')
                if readable_loss:
                    self.assertTrue(self.controller.manual_intervention)
                self.commit(retry)
                self.assertIsNone(self.stable(observation(count=15, stage=(29, 2))))
                self.assertTrue(self.controller.manual_intervention)
                self.assertFalse(self.controller.failure_recovery)
                self.assertIsNone(self.controller.observe(
                    observation(count=15, stage=(29, 2)), self.now + 60.))
                self.assertEqual(self.controller.started, 1)
                self.assertEqual(self.controller.guide_attempted_stage, (29, 1))
                self.assertEqual(self.controller.completed, 1)

    def test_equivalent_guide_ignores_cell_order_forms_and_source_metadata(self):
        first = SimpleNamespace(cells=((1, 2, 'fish'), (2, 3, 'eel')),
                                forms=((1, 2, 'fish_t1'), (2, 3, 'eel_t1')), source_id='first')
        second = SimpleNamespace(cells=tuple(reversed(first.cells)),
                                 forms=((1, 2, 'fish_t4'), (2, 3, 'eel_t4')), source_id='second')
        self.controller.guide.get = lambda chapter, stage: first if stage == 45 else second
        self.controller.stage = self.controller.verified_stage = (26, 45)
        self.controller.formation = first
        self.controller.verification_current = True
        self.commit(FormationAction('start'))
        self.stable(observation(state='BATTLE', stage=(26, 46)))
        retry = self.stable(observation(state='LOSS', stage=(26, 46)))
        self.assertTrue(self.controller.manual_intervention)
        self.commit(retry)
        self.assertIsNone(self.stable(observation(count=2, stage=(26, 46))))

    def test_failed_native_stage_uses_its_own_real_guide_not_the_previous_board(self):
        from fisher.formations_data import FormationGuide
        guide = FormationGuide()
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        self.controller.stage = self.controller.guide_attempted_stage = (27, 41)
        self.controller.formation = guide.get(27, 41)
        self.controller.battle_stage = (27, 45)
        retry = self.stable(observation(state='LOSS', stage=(27, 45)))
        self.commit(retry)
        clear = self.stable(observation(count=15, stage=(27, 45)))
        self.assertEqual(clear.name, 'clear')
        self.assertIs(self.controller.formation, guide.get(27, 45))
        self.assertNotEqual(self.controller.formation.cells, guide.get(27, 41).cells)
        self.assertFalse(self.controller.manual_intervention)

    def test_automatic_guide_recovery_can_navigate_back_through_map(self):
        retry = self.stable(observation(state='LOSS', stage=None))
        self.commit(retry)
        enter = self.stable(observation(state='MAP', stage=None))
        self.assertEqual(enter.name, 'map_start')
        self.commit(enter)
        self.assertIsNone(self.controller.observe(observation(state='MAP', stage=None), self.now))
        clear = self.stable(observation(count=15))
        self.assertEqual(clear.name, 'clear')
        self.assertFalse(self.controller.failure_recovery)

    def test_automatic_recovery_never_clears_without_a_confirmed_stage(self):
        retry = self.stable(observation(state='LOSS', stage=None))
        self.commit(retry)
        self.assertIsNone(self.stable(observation(count=15, stage=None)))
        self.now += 8.
        action = self.controller.observe(observation(count=15, stage=None), self.now)
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertFalse(self.controller.manual_intervention)
        self.assertIsNone(self.controller.formation)

    def test_loss_screen_stage_takes_precedence_over_previous_battle(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        action = self.stable(observation(state="LOSS", stage=(26, 46)))
        self.assertEqual(action.name, "retry")
        self.assertNotIn((26, 45), self.controller.failures)
        self.assertEqual(self.controller.manual_stage, (26, 46))

    def test_unreadable_loss_stage_is_checked_in_preparation_before_counting(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state="LOSS", stage=None))
        self.assertEqual(retry.name, "retry")
        self.assertFalse(self.controller.failures)
        self.commit(retry)
        action = self.stable(observation(count=15, stage=(26, 46)))
        self.assertEqual(action.name, "clear")
        self.assertIsNone(self.controller.manual_stage)
        self.assertEqual(self.controller.failures, {(26, 46): 1})
        self.assertEqual(self.controller.stage, (26, 46))

    def test_unreadable_same_guide_loss_waits_without_stopping_session(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state="LOSS", stage=None))
        self.commit(retry)
        action = self.stable(observation(count=15))
        self.assertIsNone(action)
        self.assertTrue(self.controller.manual_intervention)
        self.assertEqual(self.controller.failures[(26, 45)], 1)
        self.assertIsNone(self.controller.observe(observation(count=15), self.now + 100))

    def test_native_advancement_waits_until_boss_preparation_screen(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(26, 46))))
        self.assertEqual(self.controller.completed, 1)
        self.assertEqual(self.controller.stage, (26, 45))
        action = self.stable(observation(count=15, stage=(26, 49)))
        self.assertEqual(action.name, "clear")
        self.assertEqual(self.controller.completed, 4)

    def test_compressed_missing_stage_digits_cannot_rewind_native_progress(self):
        self.controller.stage = self.controller.battle_stage = (26, 53)
        for stage in ((25, 4), (26, 4), (26, 5)):
            self.assertIsNone(self.stable(observation(state="BATTLE", stage=stage)))
            self.assertEqual(self.controller.battle_stage, (26, 53))
            self.assertEqual(self.controller.completed, 0)
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(26, 54))))
        self.assertEqual(self.controller.completed, 1)

    def test_bad_preparation_stage_never_selects_a_wrong_guide_or_clears(self):
        self.controller.battle_stage = (26, 53)
        self.assertIsNone(self.stable(observation(count=15, stage=(26, 4))))
        self.assertIsNone(self.controller.formation)

    def test_manual_wait_never_navigates_map_home_or_quiet_preparation(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.settings["formations_retry_limit"] = 1
        action = self.stable(observation(state="LOSS"))
        self.assertEqual(action.name, "retry")
        self.commit(action)
        self.assertIsNone(self.stable(observation(state='PREP', count=15)))
        for state in ('MAP', 'HOME', 'PREP'):
            with self.subTest(state=state):
                self.assertIsNone(self.stable(observation(state=state, count=15)))
                self.assertIsNone(self.controller.observe(
                    observation(state=state, count=15), self.now + 60))
                self.assertTrue(self.controller.manual_intervention)

    def test_retry_map_rechecks_stage_before_selecting_different_guide(self):
        guide = Guide()
        old_board = SimpleNamespace(cells=((0, 0, 'fish'),))
        guide.get = lambda chapter, stage: old_board if stage == 45 else guide.formation
        self.controller = FormationsController(guide, self.settings)
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        self.commit(self.stable(observation(state='LOSS', stage=(26, 45))))
        self.assertTrue(self.controller.manual_intervention)
        enter = self.stable(observation(state='MAP', stage=None))
        self.assertEqual(enter.name, 'map_start')
        self.commit(enter)
        self.assertIsNone(self.stable(observation(state='MAP', stage=None)))
        self.assertEqual(self.controller.pending.name, 'map_start')
        action = self.stable(observation(stage=(26, 46), count=15))
        self.assertEqual(action.name, 'clear')
        self.assertFalse(self.controller.manual_intervention)

    def test_retry_map_same_guide_still_waits_for_manual_adjustment(self):
        self.controller.stage = self.controller.guide_attempted_stage = (26, 45)
        self.commit(self.stable(observation(state='LOSS', stage=(26, 45))))
        enter = self.stable(observation(state='MAP', stage=None))
        self.assertEqual(enter.name, 'map_start')
        self.commit(enter)
        self.assertIsNone(self.stable(observation(stage=(26, 45), count=15)))
        self.assertTrue(self.controller.manual_intervention)

    def test_win_counts_once_and_next_stage_rebuilds(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.battle_seen = True
        action = self.stable(observation(state="WIN"))
        self.assertEqual(self.controller.completed, 1)
        self.commit(action)
        self.assertIsNone(self.controller.observe(observation(state="WIN"), self.now))
        action = self.stable(observation(count=1, stage=(26, 46)))
        self.assertEqual(action.name, "clear")
        self.assertEqual(self.controller.completed, 1)

    def test_native_progress_after_boss_victory_counts_new_clears(self):
        self.controller.stage = self.controller.battle_stage = (26, 50)
        action = self.stable(observation(state="WIN", stage=(26, 50)))
        self.commit(action)
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(26, 51))))
        self.assertEqual(self.controller.completed, 1)
        self.assertIsNone(self.stable(observation(state="BATTLE", stage=(26, 52))))
        self.assertEqual(self.controller.completed, 2)

    def test_unlock_overlay_interrupts_navigation_then_returns_to_map(self):
        self.controller.pending = FormationAction("map_start", (.5, .9))
        close = self.stable(observation(state="PROGRESS", stage=None))
        self.assertEqual(close.name, "close")
        self.commit(close)
        self.assertIsNone(self.controller.observe(observation(state="PROGRESS", stage=None), self.now))
        enter = self.stable(observation(state="MAP", stage=None))
        self.assertEqual(enter.name, "map_start")

    def test_pause_invalidates_partial_formation(self):
        self.prepared()
        self.controller.placed = {"fish": (1, 2)}
        self.controller.invalidate()
        action = self.stable(observation(count=1))
        self.assertEqual(action.name, "clear")

    def test_manual_wait_preserves_history_but_discards_input_placement_state(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.placed = {'fish': (1, 2)}
        self.controller.verified_placements = {'fish': {'row': 1, 'column': 2, 'form': None}}
        self.controller.verified_stage = (26, 45)
        self.controller.verification_current = True
        self.controller.pending = FormationAction('start')
        retry = self.stable(observation(state='LOSS'))
        self.assertEqual(retry.name, 'retry')
        self.assertFalse(self.controller.placed)
        self.assertFalse(self.controller.verification_current)
        self.assertEqual(self.controller.verified_placements['fish']['row'], 1)
        self.commit(retry)
        self.controller.invalidate()
        self.assertTrue(self.controller.manual_intervention)
        self.assertEqual(self.controller.manual_stage, (26, 45))
        self.assertIsNone(self.stable(observation(state='LOSS')))
        self.assertIsNone(self.stable(observation(count=15)))
        self.controller.reset()
        self.assertFalse(self.controller.manual_intervention)
        self.assertIsNone(self.controller.manual_stage)

    def test_manual_battle_resumes_without_clearing_and_counts_attempt_once(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.started = 1
        self.commit(self.stable(observation(state='LOSS')))
        self.assertIsNone(self.stable(observation(count=15)))
        # A settled board is not evidence that the user has finished arranging it.
        self.assertTrue(self.controller.manual_intervention)
        self.assertEqual(self.controller.started, 1)
        battle = observation(state='BATTLE', stage=(26, 45))
        self.controller.observe(battle, self.now)
        self.now += .2
        self.assertIsNone(self.controller.observe(battle, self.now))
        self.assertTrue(self.controller.manual_intervention)
        self.now += .1
        self.assertIsNone(self.controller.observe(battle, self.now))
        self.assertFalse(self.controller.manual_intervention)
        self.assertIsNone(self.controller.manual_stage)
        self.assertEqual(self.controller.started, 2)
        self.assertEqual(self.controller.battle_stage, (26, 45))
        self.assertFalse(self.controller.placed)
        self.assertFalse(self.controller.verification_current)
        self.assertIsNone(self.controller.observe(battle, self.now + .3))
        self.assertEqual(self.controller.started, 2)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 46))))
        self.assertEqual(self.controller.completed, 1)

    def test_manual_wait_rejects_implausible_battle_and_can_repeat_after_new_defeat(self):
        self.controller.guide_attempted_stage = (26, 53)
        self.controller.stage = self.controller.battle_stage = (26, 53)
        self.commit(self.stable(observation(state='LOSS', stage=(26, 53))))
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 5))))
        self.assertTrue(self.controller.manual_intervention)
        self.assertEqual(self.controller.started, 0)
        self.assertIsNone(self.stable(observation(count=15, stage=(26, 53))))
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 53))))
        self.assertEqual(self.controller.started, 1)
        retry = self.stable(observation(state='LOSS', stage=(26, 53)))
        self.assertEqual(retry.name, 'retry')
        self.assertTrue(self.controller.manual_intervention)
        self.assertEqual(self.controller.failures[(26, 53)], 2)

    def test_manual_wait_survives_navigation_and_unrelated_battle(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.commit(self.stable(observation(state='LOSS')))
        self.assertIsNone(self.stable(observation(count=15)))
        for state in ('HOME', 'MAP', 'UNKNOWN'):
            self.assertIsNone(self.stable(observation(state=state, stage=None)))
        self.controller.invalidate()
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 46))))
        self.assertTrue(self.controller.manual_intervention)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 45))))
        self.assertTrue(self.controller.manual_intervention)
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 45))))
        self.assertFalse(self.controller.manual_intervention)

    def test_resume_after_manual_stage_advanced_rebuilds_current_guide(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.manual_stage = (26, 45)
        self.controller.manual_intervention = self.controller.manual_board_seen = True
        self.controller.manual_resume_stage_check = True
        action = self.stable(observation(stage=(26, 46), count=15))
        self.assertEqual(action.name, 'clear')
        self.assertFalse(self.controller.manual_intervention)
        self.assertEqual(self.controller.stage, (26, 46))
        self.assertEqual(self.controller.completed, 1)

    def test_resume_on_same_manual_stage_does_not_rebuild(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.manual_stage = (26, 45)
        self.controller.manual_intervention = self.controller.manual_board_seen = True
        self.controller.manual_resume_stage_check = True
        self.assertIsNone(self.stable(observation(stage=(26, 45), count=15)))
        self.assertTrue(self.controller.manual_intervention)
        self.assertFalse(self.controller.manual_resume_stage_check)
        self.assertIsNone(self.stable(observation(stage=(26, 46), count=15)))
        self.assertTrue(self.controller.manual_intervention)

    def test_manual_battle_with_unreadable_stage_resumes_only_after_victory(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.commit(self.stable(observation(state='LOSS')))
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertTrue(self.controller.manual_intervention)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=None)))
        self.assertTrue(self.controller.manual_intervention)
        action = self.stable(observation(state='WIN', stage=None))
        self.assertEqual(action.name, 'continue')
        self.assertFalse(self.controller.manual_intervention)
        self.assertEqual(self.controller.completed, 1)

    def test_unreadable_manual_battle_cannot_resume_after_leaving_board(self):
        self.controller.guide_attempted_stage = (26, 45)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.commit(self.stable(observation(state='LOSS')))
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=None)))
        self.assertIsNone(self.stable(observation(state='MAP', stage=None)))
        self.assertIsNone(self.stable(observation(state='WIN', stage=None)))
        self.assertTrue(self.controller.manual_intervention)

    def test_failed_manual_attempt_does_not_auto_replace_it_with_another_guide(self):
        self.controller.guide_attempted_stage = (26, 44)
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.manual_intervention = True
        self.controller.manual_stage = (26, 45)
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertIsNone(self.stable(observation(state='BATTLE')))
        self.assertEqual(self.controller.manual_attempt_stage, (26, 45))
        retry = self.stable(observation(state='LOSS', stage=None))
        self.commit(retry)
        self.assertIsNone(self.stable(observation(count=15)))
        self.assertTrue(self.controller.manual_intervention)
        self.assertFalse(self.controller.failure_recovery)

    def test_manual_wait_survives_unknown_screen_and_missing_retry_target(self):
        self.controller.guide_attempted_stage = (26, 45)
        obs = observation(state='LOSS')
        obs.targets = {}
        self.assertIsNone(self.stable(obs))
        self.assertTrue(self.controller.manual_intervention)
        unknown = observation(state='UNKNOWN', stage=None)
        self.assertIsNone(self.stable(unknown))
        self.assertIsNone(self.controller.observe(unknown, self.now + 60))
        self.assertTrue(self.controller.manual_intervention)

    def test_known_failure_stage_counts_skipped_clear_only_once(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.completed = 2
        retry = self.stable(observation(state='LOSS', stage=(26, 46)))
        self.assertEqual(retry.name, 'retry')
        self.assertEqual(self.controller.completed, 3)
        self.commit(retry)
        for _ in range(2):
            self.assertEqual(self.stable(observation(count=15, stage=(26, 46))).name, "clear")
            self.assertEqual(self.controller.completed, 3)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 46))))
        self.assertEqual(self.controller.started, 0)
        self.assertEqual(self.controller.completed, 3)

    def test_unreadable_failure_counts_skipped_clear_after_preparation_confirms_stage(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.controller.completed = 2
        retry = self.stable(observation(state='LOSS', stage=None))
        self.assertEqual(self.controller.completed, 2)
        self.commit(retry)
        for _ in range(2):
            self.assertEqual(self.stable(observation(count=15, stage=(26, 46))).name, "clear")
            self.assertEqual(self.controller.completed, 3)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 46))))
        self.assertEqual(self.controller.started, 0)
        self.assertEqual(self.controller.completed, 3)

    def test_manual_failure_resolution_does_not_recount_previous_win(self):
        for known_loss in (True, False):
            with self.subTest(known_loss=known_loss):
                self.controller = FormationsController(Guide(), self.settings)
                self.controller.stage = self.controller.battle_stage = (26, 45)
                self.controller.completed = 1
                self.controller.result_seen = True
                retry = self.stable(observation(state='LOSS',
                                                stage=(26, 47) if known_loss else None))
                self.commit(retry)
                self.assertEqual(self.stable(observation(count=15, stage=(26, 47))).name, "clear")
                # Stage45 was already counted by WIN; only46 is newly proven clear.
                self.assertEqual(self.controller.completed, 2)
                self.assertIsNone(self.stable(observation(state='BATTLE', stage=(26, 47))))
                self.assertEqual(self.controller.completed, 2)

    def test_native_cross_chapter_progress_counts_every_skipped_clear(self):
        self.controller.stage = self.controller.battle_stage = (27, 79)
        self.assertIsNone(self.stable(observation(state='BATTLE', stage=(28, 2))))
        self.assertEqual(self.controller.completed, 3)
        self.assertIsNone(self.controller.observe(observation(state='BATTLE', stage=(28, 2)),
                                                  self.now + 1.))
        self.assertEqual(self.controller.completed, 3)

    def test_cross_chapter_manual_failure_resolution_excludes_failed_stage(self):
        for known_loss in (True, False):
            with self.subTest(known_loss=known_loss):
                self.controller = FormationsController(Guide(), self.settings)
                self.controller.stage = self.controller.battle_stage = (27, 79)
                retry = self.stable(observation(state='LOSS',
                                                stage=(28, 2) if known_loss else None))
                self.commit(retry)
                self.assertIsNone(self.stable(observation(count=15, stage=(28, 2))))
                self.assertTrue(self.controller.waiting_for_recovery)
                # Clears27-79,27-80,28-1;28-2 itself failed.
                self.assertEqual(self.controller.completed, 3)
                self.assertIsNone(self.stable(observation(state='BATTLE', stage=(28, 2))))
                self.assertEqual(self.controller.completed, 3)

    def test_cross_chapter_failure_does_not_recount_already_seen_boss_win(self):
        for known_loss in (True, False):
            with self.subTest(known_loss=known_loss):
                self.controller = FormationsController(Guide(), self.settings)
                self.controller.stage = self.controller.battle_stage = (27, 80)
                self.controller.completed = 1
                self.controller.result_seen = True
                retry = self.stable(observation(state='LOSS',
                                                stage=(28, 2) if known_loss else None))
                self.commit(retry)
                self.assertIsNone(self.stable(observation(count=15, stage=(28, 2))))
                self.assertTrue(self.controller.waiting_for_recovery)
                # WIN already counted27-80; only28-1 is newly proven clear.
                self.assertEqual(self.controller.completed, 2)
                self.assertIsNone(self.stable(observation(state='BATTLE', stage=(28, 2))))
                self.assertEqual(self.controller.completed, 2)

    def test_session_start_uses_first_stable_active_stage_and_survives_pause(self):
        passive = observation(stage=(76, 5), count=15)
        for now in (10., 10.4, 10.8):
            self.controller.observe_stage(passive, now, read_only=True)
        self.assertIsNone(self.controller.session_start_stage)
        self.controller.invalidate()
        self.assertEqual(self.stable(observation()).name, 'water')
        self.assertEqual(self.controller.session_start_stage, (26, 45))
        self.controller.invalidate()
        self.stable(observation(state='BATTLE', stage=(26, 46)))
        self.assertEqual(self.controller.session_start_stage, (26, 45))
        self.controller.reset()
        self.assertIsNone(self.controller.session_start_stage)

    def test_session_start_captures_battle_and_missing_guide_before_return(self):
        self.stable(observation(state='BATTLE', stage=(27, 1)))
        self.assertEqual(self.controller.session_start_stage, (27, 1))
        self.controller.reset()
        action = self.stable(observation(stage=(76, 5), count=15))
        self.assertIsNone(action)
        self.assertTrue(self.controller.waiting_for_recovery)
        self.assertEqual(self.controller.session_start_stage, (76, 5))
        self.controller.reset()
        self.controller.battle_stage = (26, 53)
        self.stable(observation(state='BATTLE', stage=(26, 4)))
        self.assertIsNone(self.controller.session_start_stage)

    def test_confident_forms_are_remembered_before_stage_stability_without_starting(self):
        guide = Guide()
        guide.catalog = (
            {'family': 'fish', 'element': 'Water', 'form': 'fish_t1'},
            {'family': 'fish', 'element': 'Water', 'form': 'fish_t2'},
            {'family': 'fish', 'element': 'Water', 'form': 'fish_t2', 'glitter': True},
            {'family': 'eel', 'element': 'Water', 'form': 'eel_t1'},
        )
        self.controller = FormationsController(guide, self.settings)
        cards = (card(form='fish_t2', confidence=.90),
                 card(form='fish_t1', confidence=.75),
                 card('eel', form='eel_t1', confidence=.69),
                 card(None, form='unknown', confidence=.99))
        self.assertFalse(self.controller.observe_stage(
            observation(stage=None, cards=cards), 10., read_only=True))
        self.assertEqual(self.controller.observed_forms, {'fish': 'fish_t2'})
        self.assertIsNone(self.controller.session_start_stage)
        self.assertIsNone(self.controller.session_at)
        self.assertEqual((self.controller.started, self.controller.completed), (0, 0))
        self.assertIsNone(self.controller.pending)
        self.controller.observe_stage(observation(cards=(card(form='eel_t1'), card())),
                                      10.1, read_only=True)
        self.assertEqual(self.controller.observed_forms, {'fish': 'fish_t2'})
        self.controller.observe_stage(observation(cards=(card(form='fish_t2:glitter'),)),
                                      10.2, read_only=True)
        self.assertEqual(self.controller.observed_forms['fish'], 'fish_t2:glitter')
        self.controller.observe_stage(observation(cards=(card('eel', equipped=True,
                                                               form='eel_t1'),)),
                                      10.3, read_only=True)
        self.assertEqual(self.controller.observed_forms['eel'], 'eel_t1')

    def test_form_field_keeps_existing_positional_action_destination(self):
        action = FormationAction('stage', (.1, .74), (.5, .36), 'fish', (0, 2),
                                 'drag', False, (4, 4))
        self.assertEqual(action.destination, (4, 4))
        self.assertIsNone(action.form)

    def test_selected_form_survives_staging_and_relocation_acknowledgement(self):
        guide = Guide()
        guide.catalog = ({'family': 'fish', 'element': 'Water', 'form': 'fish_t2'},)
        guide.formation = SimpleNamespace(cells=((4, 4, 'fish'),),
                                          source_id='fixture', url='https://example.test/guide')
        self.controller = FormationsController(guide, self.settings)
        element = self.stable(observation())
        self.commit(element)
        for _ in range(2):
            reset = self.controller.observe(observation(cards=(card(form='fish_t2'),)), self.now)
            self.commit(reset)
        staged = self.controller.observe(observation(cards=(card(form='fish_t2'),)), self.now)
        self.assertEqual((staged.name, staged.form), ('stage', 'fish_t2'))
        self.assertEqual(self.controller.observed_forms, {'fish': 'fish_t2'})
        self.assertFalse(self.controller.verified_placements)
        self.commit(staged)
        relocated = self.controller.observe(
            observation(count=1, placement=('fish', 0, 2)), self.now)
        self.assertEqual((relocated.name, relocated.form), ('relocate', 'fish_t2'))
        self.assertFalse(self.controller.verified_placements)
        self.commit(relocated)
        start = self.controller.observe(observation(count=1, placement=('fish', 4, 4)), self.now)
        self.assertEqual(start.name, 'start')
        self.assertEqual(self.controller.verified_placements,
                         {'fish': {'row': 4, 'column': 4, 'form': 'fish_t2'}})
        self.assertEqual(self.controller.verified_stage, (26, 45))
        self.assertEqual(self.controller.verified_source_id, 'fixture')
        self.assertEqual(self.controller.verified_source_url, 'https://example.test/guide')
        self.assertTrue(self.controller.verification_current)
        self.controller.invalidate()
        self.assertFalse(self.controller.verification_current)
        self.assertFalse(self.controller.placed)
        self.assertEqual(self.controller.verified_placements['fish']['form'], 'fish_t2')
        self.assertEqual(self.controller.observed_forms['fish'], 'fish_t2')
        self.controller.reset()
        self.assertFalse(self.controller.verified_placements)
        self.assertFalse(self.controller.observed_forms)
        self.assertIsNone(self.controller.verified_stage)

    def test_complete_snapshot_requires_every_acknowledged_guide_cell(self):
        for size in (14, 15):
            with self.subTest(size=size):
                cells = tuple((index//5, index%5, f'unit{index}') for index in range(size))
                guide = Guide()
                guide.catalog = tuple({'family': family, 'element': 'Water', 'form': family+'_t2'}
                                      for _, _, family in cells)
                guide.formation = SimpleNamespace(cells=cells, source_id='full-board',
                                                  url='https://example.test/full')
                self.controller = FormationsController(guide, self.settings, direct_drag=True)
                cards = tuple(card(family, form=family+'_t2') for _, _, family in cells)
                self.commit(self.stable(observation(cards=cards)))
                action = self.controller.observe(observation(cards=cards), self.now)
                for index, (row, column, family) in enumerate(cells):
                    self.assertEqual((action.name, action.family, action.form),
                                     ('place', family, family+'_t2'))
                    self.assertFalse(self.controller.verified_placements)
                    self.commit(action)
                    action = self.controller.observe(
                        observation(count=index+1, cards=cards,
                                    placement=(family, row, column)), self.now)
                self.assertEqual(action.name, 'start')
                self.assertEqual(len(self.controller.verified_placements), size)
                self.assertTrue(self.controller.verification_current)
                snapshot = {key: value.copy() for key, value in self.controller.verified_placements.items()}
                self.controller.placed.clear()
                self.assertEqual(self.controller.verified_placements, snapshot)
                self.controller.invalidate()
                self.assertFalse(self.controller.verification_current)
                self.assertEqual(self.controller.verified_placements, snapshot)

    def test_new_confirmed_stage_marks_verified_history_as_previous(self):
        self.controller.verified_stage = (26, 45)
        self.controller.verified_placements = {'fish': {'row': 1, 'column': 2, 'form': None}}
        self.controller.verification_current = True
        self.controller.stage = self.controller.battle_stage = (26, 45)
        self.stable(observation(state='BATTLE', stage=(26, 46)))
        self.assertFalse(self.controller.verification_current)
        self.assertEqual(self.controller.verified_stage, (26, 45))
        self.assertEqual(self.controller.completed, 1)


if __name__ == "__main__":
    unittest.main()
