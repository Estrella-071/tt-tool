# SPDX-License-Identifier: GPL-3.0-only
"""ADB main-stage runner using the existing connection and foreground guards."""
from collections import deque
from types import SimpleNamespace
import math
import time

import cv2

from .adb import StreamCapture, StreamFailure, crop_frame
from .formations_controller import FormationsController
from .formations_data import FormationGuide
from .formations_vision import FormationDetector
from .gestures import drag_path
from .phone_runtime import PhoneRunner


class FormationsRunner(PhoneRunner):
    @staticmethod
    def _transient_connection_error(error):
        message = str(error).casefold()
        return (('device' in message and 'not found' in message)
                or any(marker in message for marker in (
                    'device offline', 'device unauthorized', 'device is unauthorized',
                    'no devices/emulators found', 'transport error', 'transport is closing',
                    'cannot connect to daemon', 'connection refused', 'error: closed',
                    'device disconnected', 'connection reset', 'broken pipe', 'adb 回應逾時',
                    'adb 手勢連線已中斷', 'adb 手勢輔助程序已停止',
                    'adb 手勢輸入結果未確認；已取消觸控')))

    def _session_stats(self, controller, now):
        ended_at = getattr(self, '_session_ended_at', None)
        stopped_at = ended_at if ended_at is not None else self.paused_at
        elapsed = 0.
        if controller.session_at is not None:
            elapsed = max(0., (stopped_at if stopped_at is not None else now)-controller.session_at)
        return {
            'start_stage': list(controller.session_start_stage) if controller.session_start_stage else None,
            'current_stage': list(controller.confirmed_stage) if controller.confirmed_stage else None,
            'cleared': controller.completed, 'elapsed_s': elapsed,
            'running': self.active.is_set() and controller.session_at is not None,
            'waiting_for_manual': getattr(controller, 'manual_intervention', False),
        }

    @staticmethod
    def _formation_details(guide, controller):
        stage = controller.confirmed_stage
        if stage is None:
            return None
        def describe(formation):
            active = (controller.formation is None or
                      (formation is not None and controller.stage == stage
                       and set(formation.cells) == set(controller.formation.cells)))
            details = guide.formation_details(
                *stage, observed_forms=dict(controller.observed_forms),
                verified_placements=({family: dict(value) for family, value in controller.verified_placements.items()}
                                     if active else {}),
                applied_stage=controller.verified_stage, formation=formation)
            details['verification_current'] = controller.verification_current and active
            details['waiting_for_manual'] = getattr(controller, 'manual_intervention', False)
            return details

        primary = guide.get(*stage)
        alternative = guide.get_alternative(*stage)
        get_third = getattr(guide, 'get_third', None)
        third = get_third(*stage) if get_third else None
        formations = [item for item in (primary, alternative, third) if item is not None]
        active = controller.formation if controller.stage == stage else None
        selected = next((index for index, item in enumerate(formations)
                         if active is not None and set(item.cells) == set(active.cells)), 0)
        details = describe(formations[selected] if formations else None)
        if len(formations) > 1:
            variants = [describe(item) for item in formations]
            failed = getattr(controller, 'formation_failed', lambda stage, formation: False)
            for item, formation in zip(variants, formations):
                item['failed'] = failed(stage, formation)
            details['variants'] = variants
            details['selected_variant'] = selected
        return details

    def preview_snapshot(self):
        """Read the newest decoded image independently of recognition or input.

        Images are immutable; the UI copies outside the capture lock. This read
        does not consume the control worker's notification or observe the game.
        """
        capture = self.capture
        if self.stop.is_set() or not self.preview.is_set() or capture.stop.is_set():
            return None
        frame, error = capture.peek()
        if (capture is not self.capture or self.stop.is_set() or not self.preview.is_set()
                or capture.stop.is_set() or error is not None or frame is None
                or time.perf_counter()-frame.captured_at > self.settings['max_frame_age']):
            return None
        return frame

    def _gesture_cancelled(self):
        return (not self.active.is_set() or self.stop.is_set()
                or not self.commands.empty() or not self.foreground_ready(time.perf_counter()))

    def _create_capture(self):
        capture = StreamCapture(self.adb, self.shape, self.settings["stream_delay_ms"] / 1000,
                                self.settings["timing_uncertainty_ms"] / 1000, ffmpeg=self.ffmpeg)
        # Card portraits and stage digits need more detail than the timing bar.
        capture.width = min(720, self.shape[1])
        capture.bitrate = 6000000
        capture.width -= capture.width % 2
        capture.height = round(self.shape[0] / self.shape[1] * capture.width / 2) * 2
        return capture

    def _input_allowed(self, frame):
        now = time.perf_counter()
        return (self.active.is_set() and not self.stop.is_set() and not self.observe_only
                and self.commands.empty() and self.foreground_ready(now)
                and now - frame.captured_at <= self.settings["max_frame_age"])

    def _send_action(self, action, frame, box):
        if not self._input_allowed(frame):
            return False
        x, y, width, height = box

        def physical(point):
            fx, fy = point
            if not (0 < fx < 1 and 0 < fy < 1):
                raise ValueError("攻略操作位置超出遊戲畫面")
            return ((x + fx * width) * self.shape[1] / frame.image.shape[1],
                    (y + fy * height) * self.shape[0] / frame.image.shape[0])

        start = physical(action.point)
        end = physical(action.end) if action.end is not None else None
        if not self._input_allowed(frame):
            return False
        before = time.perf_counter()
        try:
            if end is not None:
                placing = action.name in ("place", "stage", "relocate")
                if placing and self.controller.direct_drag:
                    duration = 580
                    if self.settings["humanize"]:
                        # Scale by screen width so the same move has the same
                        # timing at different capture/device resolutions. Keep
                        # fast travel and a short finish, without replaying the
                        # long initial/final holds in the recorded hand traces.
                        distance = math.dist(start, end) / self.shape[1]
                        duration = round(min(600, max(440, 430 + 100*distance
                                                     + self.rng.uniform(-25, 25))))
                    path = drag_path(start, end, (self.shape[1], self.shape[0]),
                                     roster=action.name == "place",
                                     humanize=self.settings["humanize"], rng=self.rng,
                                     duration_ms=duration)
                    if not self.adb.gesture(path, duration, cancel=self._gesture_cancelled):
                        self.controller.invalidate()
                        return False
                else:
                    self.adb.swipe(start, end, 1400 if placing else 450)
            else:
                self.adb.tap(*start)
        except OSError as exc:
            self.controller.invalidate()
            if self._transient_connection_error(exc):
                # Never replay an uncertain input; rebuild from fresh frames
                # after the capture and gesture connection have recovered.
                self._connection_failure = StreamFailure('ADB 連線中斷，正在等待恢復', str(exc))
            else:
                self.controller.input_recovery_at = time.perf_counter()
                self.controller._hold("操作結果未確認，重新確認畫面")
                self.status = self.controller.reason
            return False
        done = time.perf_counter()
        self.action_ms = (done - before) * 1000
        self.action_point = action.point
        self.controller.commit(action, done)
        if self.controller.direct_drag and self.settings["humanize"]:
            self.controller.next_action_at += self.rng.uniform(-.025, .035)
        self.status = action.reason
        # Decoded frames buffered before completion cannot acknowledge the input.
        self._input_completed_at = done
        return True

    def _controls(self, controller):
        while not self.commands.empty():
            name, arg = self.commands.get()
            if name in ("pause", "end"):
                self._pause(arg)
                controller.invalidate()
                if name == "end":
                    if getattr(self, '_session_ended_at', None) is None:
                        self._session_ended_at = (self.paused_at if self.paused_at is not None
                                                  else time.perf_counter())
                    self.session_started.clear()
                    self.paused_at = None
            elif name == "start" and not self.active.is_set():
                self.observe_only = bool(arg)
                if not self.session_started.is_set():
                    controller.reset()
                    controller.session_at = time.perf_counter()
                    self._session_ended_at = None
                    self.session_started.set()
                elif self.paused_at is not None and controller.session_at is not None:
                    controller.session_at += time.perf_counter() - self.paused_at
                    if controller.manual_intervention:
                        controller.manual_resume_stage_check = True
                controller.invalidate()
                self.paused_at = None
                self.active.set()
                self.status = "觀察測試中 · 不點擊" if self.observe_only else "自動推關中"
            elif name == "reconfigure":
                arg.pop("_reset_calibration", None)
                self.settings = arg
                controller.reconfigure(arg)
                self.capture.delay = arg["stream_delay_ms"] / 1000
                self.capture.uncertainty = arg["timing_uncertainty_ms"] / 1000
                if self.active.is_set():
                    self.observe_only = arg["formations_observe_only"]
            elif name == 'select_manual_formation':
                if self.active.is_set() and not self.observe_only and controller.manual_intervention:
                    self._manual_formation_request = arg

    def _run(self):
        self._input_completed_at = 0.
        self._connection_failure = None
        self._session_ended_at = None
        self._manual_formation_request = None
        sequence = 0
        last_frame = None
        obs = None
        started = time.perf_counter()
        last_ui = 0.
        next_scan_at = 0.
        recognition_at = 0.
        scan_interval = 1/30
        times = deque(maxlen=30)
        reconnect_at = 0.
        reconnects = 0
        coverage_stage = None
        coverage = None
        details_key = None
        details = None
        inventory_read = False
        last_manual = False
        gestures_ready = False
        try:
            guide = FormationGuide()
            detector = FormationDetector()
            controller = self.controller = FormationsController(guide, self.settings, direct_drag=True)
            while not self.stop.is_set():
                self._controls(controller)
                frame, error = self.capture.snapshot()
                now = time.perf_counter()
                failure = self._stream_failure(frame, self._connection_failure or error, started, now)
                self._connection_failure = None
                if failure:
                    gestures_ready = False
                    self.ready.clear()
                    controller.invalidate()
                    if not failure.retry:
                        self._fatal_stream(failure)
                        break
                    if now < reconnect_at:
                        self._connection_failure = failure
                        self.stop.wait(.1)
                        continue
                    reconnects += 1
                    self.status = f"影像串流中斷，正在重連（第 {reconnects} 次）"
                    self.emit({"status": self.status, "reason": failure.message,
                               "state": "連線中斷", "diagnostic": failure.diagnostic,
                               "casts": controller.started, "results": controller.completed,
                               "session_stats": self._session_stats(controller, now),
                               "guide_coverage": coverage,
                               "formation_details": self._formation_details(guide, controller),
                               "active": self.active.is_set(), "fps": 0., "capture_fps": 0.,
                               "age_ms": 0., "image": None})
                    self.capture.close()
                    self.capture.thread.join(timeout=4)
                    if self.stop.is_set():
                        break
                    if self.capture.thread.is_alive():
                        raise OSError("舊影像串流無法停止，請重新連線")
                    self.capture = self._create_capture()
                    self.capture.start()
                    sequence = 0
                    last_frame = obs = None
                    times.clear()
                    inventory_read = False
                    started = time.perf_counter()
                    reconnect_at = started + min(2 ** min(reconnects, 3), 8)
                    continue
                if (controller.direct_drag and self.active.is_set() and not self.observe_only
                        and not gestures_ready and frame is not None
                        and now-frame.captured_at <= self.settings['max_frame_age']
                        and self.foreground_ready(now)):
                    try:
                        gestures_ready = self.adb.prepare_gestures(cancel=self._gesture_cancelled)
                    except OSError as exc:
                        if not self._transient_connection_error(exc):
                            raise
                        controller.invalidate()
                        self._connection_failure = StreamFailure('ADB 連線中斷，正在等待恢復', str(exc))
                        continue
                    if gestures_ready:
                        # Preparation may outlast this frame; require a newer
                        # frame before any input, including after reconnect.
                        self._input_completed_at = time.perf_counter()
                    else:
                        controller.invalidate()
                if (frame is not None and frame.sequence != sequence and now >= next_scan_at
                        and now - frame.captured_at <= self.settings["max_frame_age"]
                        and (not self.active.is_set()
                             or frame.captured_at > self._input_completed_at + .20)):
                    sequence = frame.sequence
                    scan_started = now
                    # Follow a 30 Hz deadline, counting detection time in the
                    # budget. Missed jobs are discarded rather than queued.
                    next_scan_at += scan_interval
                    if next_scan_at <= scan_started:
                        next_scan_at = scan_started + scan_interval
                    if tuple(frame.image.shape[:2]) != (self.capture.height, self.capture.width):
                        raise OSError("手機方向或解析度改變，請重新連線")
                    raw, box = crop_frame(frame.image, self.settings["crop"])
                    # Equipped cards cannot be selected again. Their checkmarks
                    # and dimming change the portrait after every placement;
                    # recognize only selectable portraits, keeping live bounds
                    # and equipped flags for every card.
                    manual = getattr(controller, 'manual_intervention', False)
                    if manual and not last_manual:
                        inventory_read = False
                    last_manual = manual
                    read_equipped = not inventory_read and (not self.active.is_set() or manual)
                    pending = controller.pending
                    # Clearing needs only the counter and controls. Recognizing
                    # every newly bright portrait here delays the receipt and
                    # can make the frame too old to send the next filter tap.
                    read_roster = (not self.active.is_set() or manual
                                   or (not controller.clear_required and controller.filter is not None
                                       and (pending is None or pending.name not in
                                            ('clear', 'auto_toggle', 'start'))))
                    expected_element = None
                    if pending is not None and pending.name in ('water', 'fire', 'grass', 'rock', 'lightning'):
                        expected_element = pending.name
                    obs = detector.detect(raw, recognize_equipped=read_equipped,
                                          recognize_roster=read_roster,
                                          expected_element=expected_element)
                    request = self._manual_formation_request
                    if request is not None:
                        stage, index = request
                        self._manual_formation_request = None
                        if (self.active.is_set() and self.foreground_ready(now)
                                and controller.manual_intervention and obs.state == 'PREP'
                                and obs.stage is not None and tuple(obs.stage) == stage
                                and controller.confirmed_stage == stage):
                            get_third = getattr(guide, 'get_third', None)
                            boards = [guide.get(*stage), guide.get_alternative(*stage),
                                      get_third(*stage) if get_third else None]
                            boards = [board for board in boards if board is not None]
                            if 0 <= index < len(boards) and obs.unit_count is not None:
                                selected = boards[index]
                                matches = (obs.unit_count == len(selected.cells) and all(
                                    detector.placement_present(raw, family, row, column)
                                    for row, column, family in selected.cells))
                                controller.select_manual_formation(stage, index, matches)
                    if read_equipped and obs.state == 'PREP':
                        inventory_read = True
                    if (self.active.is_set() and pending is not None
                            and pending.name in ("place", "stage", "relocate")
                            and obs.state == "PREP"):
                        matched = detector.placement_present(raw, pending.family, *pending.cell)
                        values = vars(obs).copy()
                        values["placement"] = (pending.family, *pending.cell) if matched else None
                        obs = SimpleNamespace(**values)
                    now = time.perf_counter()
                    last_frame = frame
                    recognition_at = now
                    reconnects = 0
                    times.append(frame.received_at)
                    active_message = "觀察測試中 · 不點擊" if self.observe_only else "自動推關中"
                    self._usable_frame(now, "畫面已就緒，可以開始推關。", active_message)
                    if self.foreground_recovered.is_set():
                        self.foreground_recovered.clear()
                        controller.invalidate()
                        inventory_read = False
                    if self.active.is_set() and self.foreground_ready(now):
                        if frame.captured_at > self._input_completed_at + .20:
                            was_waiting = controller.waiting_for_recovery
                            was_manual = getattr(controller, 'manual_intervention', False)
                            action = controller.observe(obs, now)
                            if (was_manual or getattr(controller, 'manual_intervention', False)
                                    or controller.waiting_for_recovery):
                                self.status = controller.reason
                            elif was_waiting or self.status == '已偵測到手動開戰，繼續自動推關':
                                self.status = active_message
                            if action is not None:
                                if action.pause:
                                    self._pause(action.reason)
                                elif self.observe_only:
                                    self.status = "觀察測試中 · 不點擊"
                                else:
                                    self._send_action(action, frame, box)
                    elif self.active.is_set():
                        controller.invalidate()
                    elif self.foreground_ready(now):
                        # Forecast guide gaps before Start and while paused, without
                        # advancing the automation or acknowledging any input.
                        controller.observe_stage(obs, now, read_only=True)
                now = time.perf_counter()
                if last_frame is not None and obs is not None and now - last_ui >= .15:
                    display_stage = (controller.battle_stage if obs.state == "BATTLE"
                                     and controller.battle_stage is not None else obs.stage)
                    stage_text = f"{display_stage[0]}-{display_stage[1]}" if display_stage else ""
                    confirmed_stage = controller.confirmed_stage
                    if confirmed_stage != coverage_stage:
                        coverage = (guide.chapter_coverage(*confirmed_stage)
                                    if confirmed_stage is not None else None)
                        coverage_stage = confirmed_stage
                    current_details_key = (
                        confirmed_stage, tuple(sorted(controller.observed_forms.items())),
                        getattr(controller, 'using_alternative', False),
                        getattr(controller, 'using_third', False),
                        frozenset(getattr(controller, 'confirmed_failed_boards', ())),
                        tuple((family, value['row'], value['column'], value.get('form'))
                              for family, value in sorted(controller.verified_placements.items())),
                        controller.verified_stage, controller.verification_current,
                        getattr(controller, 'manual_intervention', False))
                    if current_details_key != details_key:
                        details = self._formation_details(guide, controller)
                        details_key = current_details_key
                    reason = controller.reason
                    if self.active.is_set() and not self.foreground_ready(now):
                        reason = "等待遊戲恢復前景"
                    elif stage_text:
                        reason = stage_text + " · " + reason
                    fps = ((len(times) - 1) / (times[-1] - times[0])
                           if len(times) > 1 and times[-1] > times[0] else 0.)
                    self.emit({"status": self.status,
                               "state": controller.LABELS.get(obs.state, "等待確認畫面"),
                               "reason": reason, "casts": controller.started,
                               "results": controller.completed, "active": self.active.is_set(),
                               "fps": fps, "capture_fps": self.capture.fps(now),
                               "recognition_at": recognition_at,
                               "guide_coverage": coverage,
                               "formation_details": details,
                               "session_stats": self._session_stats(controller, now),
                               "age_ms": (now - last_frame.captured_at) * 1000,
                               "image": last_frame.image if self.preview.is_set() else None})
                    last_ui = now
                self.capture.available.wait(.025)
        except (OSError, ValueError, KeyError, cv2.error) as exc:
            self._pause(str(exc))
            self.emit({"error": str(exc), "fatal": True})
        except Exception as exc:
            self._pause(str(exc))
            self.emit({"error": "推關工作階段停止：" + str(exc), "fatal": True})
        finally:
            self.active.clear()
            self.ready.clear()
            self.capture.close()
            self.adb.close()
            self.capture.thread.join(timeout=4)
