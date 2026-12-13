# SPDX-License-Identifier: GPL-3.0-only
"""Main-stage input guards without controlling a device."""
import time
import random
import unittest
from unittest.mock import Mock, patch
import numpy as np

from fisher.adb import PHONE_DEFAULTS, Frame, StreamFailure, validate_phone_settings
from fisher.formations_controller import FormationAction
from fisher.formations_data import FormationGuide
from fisher.formations_controller import FormationsController
from fisher.formations_vision import FormationDetector, FormationObservation, RosterCard
from fisher.formations_runtime import FormationsRunner


class RuntimeTests(unittest.TestCase):
    @patch("fisher.phone_runtime.Adb")
    def setUp(self, _):
        self.runner = FormationsRunner("adb", "test", dict(PHONE_DEFAULTS), (2670, 1200))
        self.runner.controller = Mock()
        self.runner.controller.direct_drag = False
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

    def test_preview_reads_capture_without_waiting_for_recognition_or_input(self):
        capture = self.runner.capture
        capture.latest = self.frame
        capture.available.set()
        self.assertIs(self.runner.preview_snapshot(), self.frame)
        self.assertTrue(capture.available.is_set())
        self.runner.controller.observe.assert_not_called()
        self.runner.adb.prepare_gestures.assert_not_called()
        self.runner.adb.gesture.assert_not_called()

    def test_preview_rejects_disabled_stale_failed_and_closed_capture(self):
        capture = self.runner.capture
        for condition in ('disabled', 'stale', 'failed', 'capture_stopped', 'runner_stopped'):
            with self.subTest(condition=condition):
                self.runner.preview.set()
                self.runner.stop.clear()
                capture.stop.clear()
                capture.error = None
                capture.latest = self.frame
                if condition == 'disabled':
                    self.runner.preview.clear()
                elif condition == 'stale':
                    capture.latest = Frame(self.frame.image, time.perf_counter()-2,
                                           time.perf_counter()-2, .02, 1)
                elif condition == 'failed':
                    capture.error = OSError('stream interrupted')
                elif condition == 'capture_stopped':
                    capture.stop.set()
                else:
                    self.runner.stop.set()
                self.assertIsNone(self.runner.preview_snapshot())

    def test_preview_discards_a_capture_replaced_during_the_read(self):
        original = self.runner.capture

        def replace_capture():
            self.runner.capture = Mock()
            return self.frame, None

        with patch.object(original, 'peek', side_effect=replace_capture):
            self.assertIsNone(self.runner.preview_snapshot())

    def test_preview_rechecks_capture_stop_after_reading_the_frame(self):
        capture = self.runner.capture

        def stop_during_read():
            capture.stop.set()
            return self.frame, None

        with patch.object(capture, 'peek', side_effect=stop_during_read):
            self.assertIsNone(self.runner.preview_snapshot())

    def test_recognition_processes_new_frames_above_the_old_six_fps_limit(self):
        self.runner.active.clear()
        self.runner.foreground_ready = lambda now: True
        self.runner.capture = Mock()
        self.runner.capture.width, self.runner.capture.height = 720, 1602
        clock = [1000.]
        sequence = 0

        def snapshot():
            nonlocal sequence
            sequence += 1
            clock[0] = 1000.+sequence/60
            if sequence >= 61:
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], 1/60, sequence), None

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.return_value = FormationObservation(state='BATTLE', stage=(27, 9))
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]):
            self.runner._run()
        self.assertGreaterEqual(detector.detect.call_count, 25)
        self.assertLessEqual(detector.detect.call_count, 32)
        self.runner.adb.tap.assert_not_called()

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

    def test_uncertain_drag_waits_without_repeating_or_committing(self):
        self.runner.adb.swipe.side_effect = OSError("timeout")
        self.assertFalse(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.controller.commit.assert_not_called()
        self.runner.controller.invalidate.assert_called_once()
        self.assertTrue(self.runner.active.is_set())
        self.runner.controller._hold.assert_called_once()

    def test_disconnected_input_waits_for_reconnect_without_replaying_the_drag(self):
        self.runner.adb.swipe.side_effect = OSError("adb: device offline")
        self.assertFalse(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.adb.swipe.assert_called_once()
        self.runner.controller.commit.assert_not_called()
        self.runner.controller.invalidate.assert_called_once()
        self.assertTrue(self.runner.active.is_set())
        self.assertTrue(self.runner._connection_failure.retry)

    def test_usb_loss_during_gesture_preparation_reconnects_and_preserves_progress(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.session_started.set()
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.stage = controller.battle_stage = controller.confirmed_stage = (28, 35)
        controller.session_start_stage = (27, 25)
        controller.session_at = 900.
        controller.completed = 90
        controller.started = 18
        old = Mock(width=720, height=1602)
        first = Mock(width=720, height=1602)
        recovered = Mock(width=720, height=1602)
        for capture in (old, first, recovered):
            capture.thread.is_alive.return_value = False
        self.runner.capture = old
        clock, sequence = [1000.], [0]

        def missing():
            clock[0] += 1.
            return None, StreamFailure('USB disconnected')

        def snapshot():
            clock[0] += .25
            sequence[0] += 1
            if sequence[0] > 20:
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], .01, sequence[0]), None

        old.snapshot.side_effect = missing
        first.snapshot.side_effect = recovered.snapshot.side_effect = snapshot
        self.runner.adb.prepare_gestures.side_effect = [
            OSError("adb: error: failed to get feature set: device 'test' not found"), True]
        detector = Mock()
        detector.detect.return_value = FormationObservation(state='BATTLE', stage=(28, 36))
        messages = []

        def emit(data):
            messages.append(data)
            if (data.get('session_stats') or {}).get('current_stage') == [28, 36]:
                self.runner.stop.set()

        self.runner.emit = emit
        with patch.object(self.runner, '_create_capture', side_effect=[first, recovered]), \
                patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]):
            self.runner._run()
        self.assertFalse(any('error' in message for message in messages))
        reconnects = [message for message in messages if message.get('state') == '連線中斷']
        self.assertEqual(len(reconnects), 2)
        self.assertTrue(all(message['session_stats']['cleared'] == 90 for message in reconnects))
        self.assertTrue(all(message['session_stats']['running'] for message in reconnects))
        self.assertEqual(messages[-1]['session_stats']['start_stage'], [27, 25])
        self.assertEqual(messages[-1]['session_stats']['current_stage'], [28, 36])
        self.assertEqual(messages[-1]['session_stats']['cleared'], 91)
        self.assertEqual(controller.started, 18)
        self.assertEqual(self.runner.adb.prepare_gestures.call_count, 2)
        self.runner.adb.gesture.assert_not_called()
        self.runner.adb.tap.assert_not_called()
        first.start.assert_called_once()
        recovered.start.assert_called_once()

    def test_result_timeout_keeps_runner_active_and_enters_next_boss(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.session_started.set()
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.stage = (28, 61)
        controller.battle_stage = controller.confirmed_stage = (28, 69)
        controller.battle_seen = True
        controller.session_start_stage = (28, 39)
        controller.session_at = 900.
        controller.completed = 24
        self.runner.capture = Mock(width=720, height=1602)
        self.runner.capture.available.wait.return_value = None
        self.runner.capture.thread.is_alive.return_value = False
        preparation = FormationObservation(state='PREP', stage=(28, 69), unit_count=15)
        boss_map = FormationObservation(state='MAP', targets={'map_start': (.5, .95)})
        boss_prep = FormationObservation(state='PREP', stage=(28, 70), unit_count=15,
                                         targets={'clear': (.93, .57)})
        plan = ([(1000.+i*.4, preparation) for i in range(5)]
                + [(1011., preparation), (1011.4, boss_map), (1011.8, boss_map),
                   (1012.2, boss_map), (1013., boss_prep), (1013.4, boss_prep),
                   (1013.8, boss_prep), (1014.2, boss_prep)])
        clock, current, sequence = [999.], [preparation], [0]

        def snapshot():
            sequence[0] += 1
            if sequence[0] > len(plan):
                self.runner.stop.set()
                return None, None
            clock[0], current[0] = plan[sequence[0]-1]
            if sequence[0] == len(plan):
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], .01, sequence[0]), None

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.side_effect = lambda *args, **kwargs: current[0]
        actions, messages = [], []

        def send(action, frame, box):
            actions.append(action.name)
            controller.commit(action, clock[0])
            return True

        self.runner.emit = messages.append
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]), \
                patch.object(self.runner, '_send_action', side_effect=send), \
                patch.object(self.runner, '_pause') as pause:
            self.runner._run()
        pause.assert_not_called()
        self.assertEqual(actions, ['map_start', 'clear'])
        self.assertTrue(any(message.get('status') == '戰鬥結果尚未確認，持續等待'
                            for message in messages))
        self.assertTrue(all(message.get('active') for message in messages))
        self.assertEqual(messages[-1]['status'], '自動推關中')
        self.assertEqual(messages[-1]['session_stats']['start_stage'], [28, 39])
        self.assertEqual(messages[-1]['session_stats']['current_stage'], [28, 70])
        self.assertEqual(messages[-1]['session_stats']['cleared'], 25)
        self.assertTrue(messages[-1]['session_stats']['running'])

    def test_same_guide_native_loss_stays_active_without_automatic_battle_retry(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.session_started.set()
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.stage = controller.verified_stage = (29, 1)
        controller.formation = controller.guide.get(29, 1)
        controller.verification_current = True
        controller.session_start_stage = (28, 39)
        controller.session_at = 900.
        controller.completed = 36
        controller.commit(FormationAction('start'), 999.)
        battle = FormationObservation(state='BATTLE', stage=(29, 2))
        loss = FormationObservation(state='LOSS', stage=(29, 2),
                                    targets={'retry': (.3, .9)})
        prep = FormationObservation(state='PREP', stage=(29, 2), unit_count=15,
                                    targets={'clear': (.93, .57), 'start': (.8, .95)})
        plan = [battle]*4 + [loss]*3 + [prep]*6 + [battle]*3
        clock, current, sequence = [999.], [battle], [0]
        self.runner.capture = Mock(width=720, height=1602)
        self.runner.capture.available.wait.return_value = None
        self.runner.capture.thread.is_alive.return_value = False

        def snapshot():
            sequence[0] += 1
            clock[0] = 1000. + sequence[0]*.4
            current[0] = plan[sequence[0]-1]
            if sequence[0] == len(plan):
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], .01, sequence[0]), None

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.side_effect = lambda *args, **kwargs: current[0]
        actions, messages = [], []

        def send(action, frame, box):
            actions.append(action.name)
            controller.commit(action, clock[0])
            return True

        self.runner.emit = messages.append
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]), \
                patch.object(self.runner, '_send_action', side_effect=send), \
                patch.object(self.runner, '_pause') as pause:
            self.runner._run()
        pause.assert_not_called()
        # Retry only opens preparation; there is no clear, placement or start.
        self.assertEqual(actions, ['retry'])
        self.assertTrue(all(message['active'] for message in messages))
        self.assertTrue(any(message['session_stats']['waiting_for_manual'] for message in messages))
        self.assertFalse(messages[-1]['session_stats']['waiting_for_manual'])
        self.assertEqual(controller.started, 2)  # Verified start plus manual start.
        self.assertEqual(messages[-1]['session_stats']['cleared'], 37)
        self.assertEqual(messages[-1]['session_stats']['start_stage'], [28, 39])

    def test_fast_drag_uses_one_vertical_first_path_in_physical_pixels(self):
        self.runner.controller.direct_drag = True
        self.runner.settings['humanize'] = False
        self.assertTrue(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.adb.swipe.assert_not_called()
        self.runner.adb.gesture.assert_called_once()
        points, duration = self.runner.adb.gesture.call_args.args
        self.assertEqual(points[0], (120., 1975.8))
        self.assertAlmostEqual(points[-1][0], 600.)
        self.assertAlmostEqual(points[-1][1], 1068.)
        self.assertEqual(duration, 580)
        self.assertTrue(all(point[0] == 120. for point in points[:8]))
        self.assertLess(points[7][1], points[0][1])
        self.runner.controller.commit.assert_called_once()

    def test_acknowledged_gesture_cancel_does_not_commit_a_placement(self):
        self.runner.controller.direct_drag = True
        self.runner.controller.next_action_at = 0.
        self.runner.adb.gesture.return_value = False
        self.assertFalse(self.runner._send_action(self.action, self.frame, (0, 0, 720, 1602)))
        self.runner.controller.invalidate.assert_called_once()
        self.runner.controller.commit.assert_not_called()

    def test_human_drag_duration_scales_with_distance_and_stays_bounded(self):
        self.runner.controller.direct_drag = True
        self.runner.controller.next_action_at = 0.
        self.runner.settings['humanize'] = True
        durations = []
        for destination in ((.15, .65), (.8, .36)):
            self.runner.rng = random.Random(42)
            action = FormationAction('place', (.1, .74), destination, 'fish', (1, 2))
            self.assertTrue(self.runner._send_action(action, self.frame, (0, 0, 720, 1602)))
            durations.append(self.runner.adb.gesture.call_args.args[1])
        self.assertGreater(durations[1], durations[0])
        self.assertTrue(all(440 <= value <= 600 for value in durations))
        self.runner.adb.swipe.assert_not_called()

    def test_frame_buffered_before_gesture_preparation_is_not_scanned(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.capture = Mock()
        self.runner.capture.width, self.runner.capture.height = 720, 1602
        self.runner.capture.snapshot.return_value = (self.frame, None)
        self.runner.capture.available.wait.side_effect = lambda _: self.runner.stop.set()
        detector = Mock()
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector):
            self.runner._run()
        self.runner.adb.prepare_gestures.assert_called_once()
        detector.detect.assert_not_called()
        self.runner.adb.gesture.assert_not_called()
        self.runner.adb.tap.assert_not_called()

    def _single_passive_frame(self, controller=None):
        self.runner.active.clear()
        self.runner.capture = Mock()
        self.runner.capture.width, self.runner.capture.height = 720, 1602

        def snapshot():
            now = time.perf_counter()
            return Frame(self.frame.image, now, now, .01, 1), None

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.return_value = FormationObservation(state='PREP', stage=(26, 75))
        self.preview_detector = detector
        emitted = []

        def emit(data):
            emitted.append(data)
            self.runner.stop.set()

        self.runner.emit = emit
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector):
            if controller is None:
                self.runner._run()
            else:
                with patch('fisher.formations_runtime.FormationsController', return_value=controller):
                    self.runner._run()
        return emitted

    def test_preview_never_deploys_or_sends_gestures(self):
        self._single_passive_frame()
        self.assertTrue(self.preview_detector.detect.call_args.kwargs['recognize_equipped'])
        self.assertTrue(self.preview_detector.detect.call_args.kwargs['recognize_roster'])
        self.runner.adb.prepare_gestures.assert_not_called()
        self.runner.adb.gesture.assert_not_called()
        self.runner.adb.tap.assert_not_called()

    def test_active_clear_and_filter_selection_skip_roster_until_cards_are_needed(self):
        cases = (
            (True, None, None, False, False),
            (False, None, None, False, False),
            (True, 'water', FormationAction('clear'), False, False),
            (False, 'water', None, False, True),
            (False, 'water', FormationAction('place'), False, True),
            (True, None, None, True, True),
        )
        for clear_required, element, pending, manual, expected in cases:
            with self.subTest(clear=clear_required, element=element, pending=pending, manual=manual):
                self.runner.stop.clear()
                self.runner.active.set()
                self.runner.foreground_ready = lambda now: True
                self.runner.capture = Mock(width=720, height=1602)
                controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
                controller.clear_required = clear_required
                controller.filter = element
                controller.pending = pending
                controller.manual_intervention = manual
                clock = [1000.]
                sequence = [0]

                def snapshot():
                    clock[0] += 1.
                    sequence[0] += 1
                    return Frame(self.frame.image, clock[0], clock[0], .01, sequence[0]), None

                self.runner.capture.snapshot.side_effect = snapshot
                self.runner.emit = lambda data: self.runner.stop.set()
                detector = Mock()
                detector.detect.return_value = FormationObservation(state='PREP', stage=(26, 45), unit_count=15)
                with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                        patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                        patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]):
                    self.runner._run()
                self.assertEqual(detector.detect.call_args.kwargs['recognize_roster'], expected)

    def test_filter_transition_never_drags_using_the_old_mixed_roster_position(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.capture = Mock(width=720, height=1602)
        guide = FormationGuide()
        controller = FormationsController(guide, self.runner.settings, direct_drag=True)
        controller.stage = controller.confirmed_stage = (28, 30)
        controller.formation = guide.get(28, 30)
        controller.clear_required = False
        controller.commit(FormationAction('lightning'), 1000.)
        clock, sequence, sent = [1000.], [0], []
        grid = tuple(tuple((x, y) for x in FormationDetector.GRID_X) for y in FormationDetector.GRID_Y)
        old = RosterCard('cheerling', (.76, .74), .99, False,
                         (.69, .69, .84, .77), 'cheerspring:glitter', 'lightning')
        other = RosterCard('dewgrub', (.1, .74), .99, False,
                           (.03, .69, .18, .77), 'waveflutter', 'water')
        current = RosterCard('cheerling', (.1, .82), .99, False,
                             (.03, .77, .18, .85), 'cheerspring:glitter', 'lightning')

        def snapshot():
            sequence[0] += 1
            clock[0] = 1000. + sequence[0]*.1
            if sequence[0] > 30:
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], .01, sequence[0]), None

        def detect(*args, **kwargs):
            self.assertEqual(kwargs['expected_element'], 'lightning')
            ready = sequence[0] >= 12
            return FormationObservation(state='PREP', stage=(28, 30), unit_count=0,
                roster=(current,) if ready else (old, other),
                grid=grid,
                selected_element='lightning' if sequence[0] >= 8 else None)

        original_send = self.runner._send_action

        def send(action, frame, box):
            sent.append(action)
            self.assertGreaterEqual(sequence[0], 14)
            result = original_send(action, frame, box)
            self.runner.stop.set()
            return result

        self.runner.capture.snapshot.side_effect = snapshot
        self.runner.emit = lambda data: None
        detector = Mock()
        detector.detect.side_effect = detect
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]), \
                patch.object(self.runner, '_send_action', side_effect=send):
            self.runner._run()
        self.assertEqual(len(sent), 1)
        self.assertEqual((sent[0].name, sent[0].family, sent[0].point),
                         ('place', 'cheerling', current.center))
        self.runner.adb.tap.assert_not_called()
        self.runner.adb.gesture.assert_called_once()

    def test_paused_placement_does_not_repeat_expensive_landing_checks(self):
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.pending = FormationAction('place', (.1, .74), (.5, .4), 'dewgrub', (1, 2))
        self._single_passive_frame(controller)
        self.preview_detector.placement_present.assert_not_called()
        self.assertIsNotNone(controller.pending)

    def test_session_statistics_use_confirmed_stages_and_freeze_paused_time(self):
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.session_at = 100.
        controller.session_start_stage = (27, 11)
        controller.confirmed_stage = (27, 19)
        controller.completed = 8
        self.runner.paused_at = None
        stats = self.runner._session_stats(controller, 145.)
        self.assertEqual((stats['start_stage'], stats['current_stage'], stats['cleared']),
                         ([27, 11], [27, 19], 8))
        self.assertEqual(stats['elapsed_s'], 45.)
        self.runner.active.clear()
        self.runner.paused_at = 140.
        self.assertEqual(self.runner._session_stats(controller, 190.)['elapsed_s'], 40.)
        self.assertFalse(self.runner._session_stats(controller, 190.)['running'])

    def test_end_freezes_elapsed_time_and_a_new_session_resets_it(self):
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.session_at = 100.
        self.runner.session_started.set()
        self.runner.paused_at = 140.
        self.runner.commands.put(('end', 'done'))
        self.runner._controls(controller)
        self.assertEqual(self.runner._session_stats(controller, 200.)['elapsed_s'], 40.)
        self.runner.commands.put(('end', 'done again'))
        self.runner._controls(controller)
        self.assertEqual(self.runner._session_stats(controller, 250.)['elapsed_s'], 40.)
        self.runner.commands.put(('start', False))
        with patch('fisher.formations_runtime.time.perf_counter', return_value=300.):
            self.runner._controls(controller)
        self.assertEqual(self.runner._session_stats(controller, 305.)['elapsed_s'], 5.)
        self.assertIsNone(controller.session_start_stage)

    def test_resume_manual_wait_enables_one_stage_reconciliation(self):
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.session_at = 100.
        controller.manual_intervention = True
        self.runner.session_started.set()
        self.runner.active.clear()
        self.runner.paused_at = 140.
        self.runner.commands.put(('start', False))
        with patch('fisher.formations_runtime.time.perf_counter', return_value=150.):
            self.runner._controls(controller)
        self.assertTrue(controller.manual_resume_stage_check)

    def test_formation_metadata_is_copied_and_retains_actual_tier_difference(self):
        guide = FormationGuide()
        controller = FormationsController(guide, self.runner.settings, direct_drag=True)
        controller.confirmed_stage = (27, 11)
        controller.observed_forms = {'droppit': 'bubbit'}
        controller.verified_stage = (27, 10)
        controller.verified_placements = {'droppit': {'row': 3, 'column': 3, 'form': 'bubbit'}}
        details = self.runner._formation_details(guide, controller)
        cell = details['grid'][3][3]
        self.assertEqual((cell['guide_tier'], cell['owned_tier'], cell['tier_relation']), (3, 2, 'lower'))
        self.assertTrue(cell['verified'])
        controller.observed_forms['droppit'] = 'haplysia'
        controller.verified_placements['droppit']['column'] = 0
        self.assertEqual((cell['owned_form'], cell['actual_cell']), ('bubbit', [3, 3]))

    def test_preview_displays_the_alternative_when_it_is_being_applied(self):
        guide = FormationGuide()
        controller = FormationsController(guide, self.runner.settings, direct_drag=True)
        controller.confirmed_stage = controller.stage = (35, 44)
        controller.formation = guide.get_alternative(35, 44)
        controller.using_alternative = True
        details = self.runner._formation_details(guide, controller)
        self.assertEqual(details['grid'][1][0]['family'], 'pyropup')
        self.assertEqual(details['source_url'], 'https://www.taptap.cn/moment/864173810570495864')

    def test_failure_keeps_session_active_and_manual_battle_resumes_without_rebuilding(self):
        self.runner.foreground_ready = lambda now: True
        self.runner.session_started.set()
        self.runner.capture = Mock()
        self.runner.capture.width, self.runner.capture.height = 720, 1602
        clock = [1000.]
        sequence = 0

        def snapshot():
            nonlocal sequence
            sequence += 1
            clock[0] = 1000.+sequence*.1
            if sequence >= 31:
                self.runner.stop.set()
            return Frame(self.frame.image, clock[0], clock[0], .1, sequence), None

        def detect(*args, **kwargs):
            if sequence <= 8:
                return FormationObservation(state='LOSS', stage=(27, 11), targets={'retry': (.365, .895)})
            if sequence <= 22:
                return FormationObservation(state='PREP', stage=(27, 11), unit_count=15)
            return FormationObservation(state='BATTLE', stage=(27, 11))

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.side_effect = detect
        messages = []
        self.runner.emit = messages.append
        controller = FormationsController(FormationGuide(), self.runner.settings, direct_drag=True)
        controller.guide_attempted_stage = (27, 11)
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector), \
                patch('fisher.formations_runtime.FormationsController', return_value=controller), \
                patch('fisher.formations_runtime.time.perf_counter', side_effect=lambda: clock[0]):
            self.runner._run()
        self.assertTrue(any(message.get('active') and message['session_stats']['waiting_for_manual']
                            for message in messages))
        self.assertFalse(self.runner.controller.manual_intervention)
        self.assertEqual(self.runner.controller.started, 1)
        self.assertEqual(messages[-1]['status'], '自動推關中')
        self.runner.adb.tap.assert_called_once_with(438., 2389.65)
        self.runner.adb.gesture.assert_not_called()
        self.runner.adb.swipe.assert_not_called()
        self.assertFalse(self.runner.controller.placed)

    def test_coverage_metadata_uses_confirmed_battle_stage(self):
        guide = FormationGuide()
        controller = FormationsController(guide, self.runner.settings, direct_drag=True)
        controller.stage, controller.battle_stage = (26, 71), (26, 75)
        controller.confirmed_stage = (26, 75)
        messages = self._single_passive_frame(controller)
        coverage = messages[-1]['guide_coverage']
        self.assertEqual((coverage['chapter'], coverage['stage']), (26, 75))
        self.assertEqual(coverage['available_count'], 80)
        self.assertIsNone(coverage['next_missing_stage'])

    def test_missing_guide_stage_still_emits_coverage(self):
        guide = FormationGuide()
        controller = FormationsController(guide, self.runner.settings, direct_drag=True)
        controller.confirmed_stage = (76, 5)
        messages = self._single_passive_frame(controller)
        coverage = messages[-1]['guide_coverage']
        self.assertEqual((coverage['chapter'], coverage['next_missing_stage']), (76, 5))
        self.assertEqual(coverage['available_count'], 29)

    def test_preview_confirms_stage_and_forecasts_without_arming(self):
        self.runner.active.clear()
        self.runner.foreground_ready = lambda now: True
        self.runner.capture = Mock()
        self.runner.capture.width, self.runner.capture.height = 720, 1602
        self.runner.capture.available.wait.side_effect = lambda _: time.sleep(.04)
        sequence = 0

        def snapshot():
            nonlocal sequence
            sequence += 1
            now = time.perf_counter()
            return Frame(self.frame.image, now, now, .02, sequence), None

        self.runner.capture.snapshot.side_effect = snapshot
        detector = Mock()
        detector.detect.return_value = FormationObservation(state='PREP', stage=(76, 5))
        emitted = []
        began = time.perf_counter()

        def emit(data):
            emitted.append(data)
            if data.get('guide_coverage') is not None or time.perf_counter()-began > 2:
                self.runner.stop.set()

        self.runner.emit = emit
        with patch('fisher.formations_runtime.FormationDetector', return_value=detector):
            self.runner._run()
        self.assertEqual(emitted[-1]['guide_coverage']['next_missing_stage'], 5)
        self.assertIsNone(self.runner.controller.session_at)
        self.assertEqual((self.runner.controller.started, self.runner.controller.completed), (0, 0))
        self.runner.adb.prepare_gestures.assert_not_called()
        self.runner.adb.gesture.assert_not_called()
        self.runner.adb.tap.assert_not_called()

    def test_settings_reject_nonfinite_or_unbounded_retry_values(self):
        for invalid in (-1, 11, .5, True, float("nan")):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                validate_phone_settings(dict(PHONE_DEFAULTS, formations_retry_limit=invalid))


if __name__ == "__main__":
    unittest.main()
