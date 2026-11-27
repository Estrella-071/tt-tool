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


def card(family="fish", equipped=False, confidence=.95):
    return SimpleNamespace(family=family, equipped=equipped, confidence=confidence, center=(.15, .74))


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
        self.now += .4
        start = self.controller.observe(observation(count=1, placement=("fish", 1, 2)), self.now)
        self.assertEqual(start.name, "start")
        self.commit(start)
        self.assertEqual(self.controller.started, 1)
        self.assertIsNone(self.controller.observe(observation(count=1), self.now))
        self.assertEqual(self.controller.pending.name, "start")
        self.now += 9.
        self.assertTrue(self.controller.observe(observation(count=1), self.now).pause)
        self.assertEqual(self.controller.started, 1)

    def test_clear_must_be_acknowledged_before_drag(self):
        clear = self.stable(observation(count=15))
        self.assertEqual(clear.name, "clear")
        self.commit(clear)
        self.assertIsNone(self.controller.observe(observation(count=15), self.now))
        action = self.controller.observe(observation(), self.now + .4)
        self.assertEqual(action.name, "water")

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
        self.assertTrue(self.controller.observe(obs, self.now).pause)

    def test_accepted_drag_in_wrong_cell_is_not_retried(self):
        action = self.prepared()
        self.commit(action)
        self.now += 6.
        result = self.controller.observe(observation(count=1, cards=(card(),)), self.now)
        self.assertTrue(result.pause)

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

    def test_direct_profile_resets_once_when_a_required_family_is_not_visible(self):
        guide = Guide()
        guide.catalog = ({"family": "fish", "element": "Water"},
                         {"family": "eel", "element": "Water"})
        guide.formation = SimpleNamespace(cells=((1, 2, "fish"), (4, 4, "eel")))
        self.controller = FormationsController(guide, self.settings, direct_drag=True)
        element = self.stable(observation())
        self.commit(element)
        self.assertEqual(self.controller.reset_swipes, 1)
        reset = self.controller.observe(observation(cards=(card(),)), self.now)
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
                element = self.stable(observation())
                self.commit(element)
                action = self.controller.observe(observation(cards=cards), self.now)
                self.assertEqual(action.name, "reset_scroll")
                self.assertEqual(self.controller.reset_swipes, 1)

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

    def test_unconfirmed_relocation_pauses_without_another_roster_drag(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.commit(stage)
        relocate = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now)
        self.commit(relocate)
        self.now += 6.
        result = self.controller.observe(
            observation(count=1, cards=(card(),), placement=("fish", 0, 2)), self.now)
        self.assertTrue(result.pause)
        self.assertFalse(self.controller.placed)

    def test_relocation_requires_the_extra_unit_to_remain_on_board(self):
        self.controller.guide.formation = SimpleNamespace(cells=((4, 4, "fish"),))
        stage = self.prepared()
        self.commit(stage)
        relocate = self.controller.observe(
            observation(count=1, placement=("fish", 0, 2)), self.now)
        self.commit(relocate)
        result = self.controller.observe(observation(count=0, cards=(card(),)), self.now)
        self.assertTrue(result.pause)
        self.assertFalse(self.controller.placed)

    def test_missing_guide_never_clears_board(self):
        action = self.stable(observation(count=15, stage=(1, 1)))
        self.assertTrue(action.pause)
        self.assertIn("1-1", action.reason)

    def test_missing_guide_retains_confirmed_stage_for_coverage_forecast(self):
        action = self.stable(observation(count=15, stage=(76, 5)))
        self.assertTrue(action.pause)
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

    def test_missing_stage_waits_for_settling_before_pausing_without_input(self):
        obs = observation(count=15, stage=None)
        self.assertIsNone(self.stable(obs))
        self.assertIsNone(self.controller.observe(obs, self.now + 7))
        self.assertTrue(self.controller.observe(obs, self.now + 9).pause)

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
        self.assertTrue(self.controller.observe(observation(), self.now).pause)

    def test_native_auto_battle_is_enabled_before_start(self):
        self.prepared()
        self.controller.placed = {"fish": (1, 2)}
        toggle = self.controller.observe(observation(count=1, auto=False), self.now)
        self.assertEqual(toggle.name, "auto_toggle")
        self.commit(toggle)
        self.assertIsNone(self.controller.observe(observation(count=1, auto=False), self.now))
        action = self.controller.observe(observation(count=1, auto=True), self.now + .4)
        self.assertEqual(action.name, "start")

    def test_default_failure_stops_and_finite_retry_is_counted_once(self):
        self.controller.stage = (26, 45)
        obs = observation(state="LOSS")
        self.assertTrue(self.stable(obs).pause)
        self.assertTrue(self.controller.observe(obs, self.now + 1).pause)
        self.assertEqual(self.controller.failures[(26, 45)], 1)
        self.settings["formations_retry_limit"] = 1
        self.controller.result_seen = False
        self.assertTrue(self.controller.observe(obs, self.now + 2).pause)
        self.assertEqual(self.controller.failures[(26, 45)], 2)

    def test_native_loss_beyond_arranged_stage_gets_first_guide_attempt(self):
        self.controller.stage = (26, 45)
        self.controller.battle_stage = (26, 47)
        action = self.stable(observation(state="LOSS", stage=None))
        self.assertEqual(action.name, "retry")
        self.assertNotIn((26, 47), self.controller.failures)

    def test_loss_screen_stage_takes_precedence_over_previous_battle(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        action = self.stable(observation(state="LOSS", stage=(26, 46)))
        self.assertEqual(action.name, "retry")
        self.assertNotIn((26, 45), self.controller.failures)

    def test_unreadable_loss_stage_is_checked_in_preparation_before_counting(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state="LOSS", stage=None))
        self.assertEqual(retry.name, "retry")
        self.assertFalse(self.controller.failures)
        self.commit(retry)
        action = self.stable(observation(count=15, stage=(26, 46)))
        self.assertEqual(action.name, "clear")
        self.assertFalse(self.controller.failures)

    def test_unreadable_same_guide_loss_stops_before_another_battle(self):
        self.controller.stage = self.controller.battle_stage = (26, 45)
        retry = self.stable(observation(state="LOSS", stage=None))
        self.commit(retry)
        action = self.stable(observation(count=15))
        self.assertTrue(action.pause)
        self.assertEqual(self.controller.failures[(26, 45)], 1)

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

    def test_loss_retry_navigation_can_pass_through_map(self):
        self.settings["formations_retry_limit"] = 1
        action = self.stable(observation(state="LOSS"))
        self.assertEqual(action.name, "retry")
        self.commit(action)
        action = self.stable(observation(state="MAP", stage=None))
        self.assertEqual(action.name, "map_start")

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


if __name__ == "__main__":
    unittest.main()
