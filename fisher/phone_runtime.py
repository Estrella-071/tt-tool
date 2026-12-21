# SPDX-License-Identifier: GPL-3.0-only
"""Phone runner: independent bounded capture, cancellable input, latest-only UI."""
from collections import deque
from copy import deepcopy
from dataclasses import replace
import queue
import json
import hashlib
import random
import threading
import time
import cv2
from .adb import Adb, StreamCapture, StreamFailure, MotionGate, ForegroundMonitor, crop_frame, validate_phone_settings
from .config import DEFAULTS, ROOT, DATA_ROOT
from .formations_vision import FormationDetector, _glyph
from .vision import read_image
from .device_profiles import DeviceProfileStore
from .controller import Controller, Decision
from .contact import PhoneDeliveryLatency
from .vision import annotate, LABELS
from .templates import W, H
from .phone_vision import PhoneDetector, RodRewards


CLASH_PACKAGE = "com.farlightgames.pgame.gp"


def preview_frame(enabled, full, frame, display, obs, prediction, box=None, alignment=(0., 0.)):
    if not enabled:
        return None
    if full:
        if prediction is None or obs.state != "TIMING" or box is None:
            return frame.image
        x, y, width, height = box
        scaled_height = max(H, round(height * W / width))
        point_x = x + (prediction / W + alignment[0]) * width
        point_y = y + (scaled_height - H + 399) * width / W + alignment[1] * height
        if not (x <= point_x < x + width and y <= point_y < y + height):
            return frame.image
        image = frame.image.copy()
        center = (round(point_x), round(point_y))
        cv2.circle(image, center, 7, (30, 30, 30), 3, cv2.LINE_AA)
        cv2.circle(image, center, 5, (255, 100, 255), 2, cv2.LINE_AA)
        return image
    return annotate(display, obs, prediction)


def validate_shape_marker(obs, phase, frame_time):
    """Reject a flash contour that disagrees with recent observed motion."""
    if not obs.scores.get('marker_shape') or obs.marker is None:
        return obs
    if phase.track is not None and phase.clock.anchor_time is not None:
        elapsed = frame_time-phase.clock.anchor_time
        if 0 <= elapsed <= .35:
            expected = phase._pixel(phase.clock.position_at(frame_time))
            if abs(obs.marker-expected) <= 12:
                return obs
    return replace(obs, marker=None, marker_left=None, marker_right=None)


class ErrorRecoveryGate:
    """Confirm an on-screen dialog repeatedly and back off between retries."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.point = None
        self.since = None
        self.count = 0
        self.attempts = 0
        self.next_attempt = 0.

    def observe(self, point, now):
        if point is None:
            self.reset()
            return False
        if self.point is None or max(abs(a-b) for a, b in zip(point, self.point)) > .025:
            self.reset()
            self.point, self.since = point, now
        self.count += 1
        return self.count >= 3 and now-self.since >= .15 and now >= self.next_attempt

    def dispatched(self, now):
        self.attempts += 1
        self.next_attempt = now + (8. if self.attempts == 1 else 30.)


class PhoneRecovery:
    """Keep a phone session armed through recoverable observation timeouts."""
    ACK_STABLE_SECONDS = .45
    CAST_RETRY_SECONDS = 1.5
    # Below the stream failure threshold; supports slow but fresh devices.
    ACK_MAX_GAP = 2.9

    def __init__(self):
        self.reset()

    def reset(self):
        self.ack = None
        self.since = self.seen = None
        self.frames = 0

    def resolve(self, controller, obs, decision, now):
        ack = controller.pending_ack
        if isinstance(ack, tuple) and len(ack) == 2 and ack[0] in ('IDLE', 'BITE') and obs.state == ack[0]:
            if (self.ack != ack or self.seen is None or now < self.seen
                    or now-self.seen > self.ACK_MAX_GAP):
                self.ack, self.since, self.frames = ack, now, 0
            self.seen = now
            self.frames += 1
        else:
            self.reset()
        if (decision.action == 'CAST' and not controller.cfg['continuous_fishing']
                and controller.cast_attempt_count >= controller.cfg['max_casts']):
            return Decision(reason='達到下鉤次數上限', pause=True, pause_code='cast_limit')
        # A cast can be ignored while another player's item animation plays.
        # Retry only after the idle screen is repeatedly confirmed and the
        # previous input has had time to take effect.
        cast_stalled = (self.ack and self.ack[0] == 'IDLE' and self.frames >= 3
                        and self.since is not None and now-self.since >= self.ACK_STABLE_SECONDS
                        and now-self.ack[1] >= self.CAST_RETRY_SECONDS)
        if cast_stalled and (not decision.pause or decision.pause_code == 'action_ack_timeout'):
            if (not controller.cfg['continuous_fishing'] and
                    controller.cast_attempt_count >= controller.cfg['max_casts']):
                return Decision(reason='達到下鉤次數上限', pause=True, pause_code='cast_limit')
            return Decision(action='CAST', reason='下鉤未生效，畫面已確認，重新下鉤', ack_retry=True)
        if not decision.pause:
            return decision
        if decision.pause_code == 'action_ack_timeout':
            if (self.ack and self.frames >= 3 and self.since is not None
                    and now-self.since >= self.ACK_STABLE_SECONDS):
                action = 'CAST' if self.ack[0] == 'IDLE' else 'HOOK'
                if (action == 'CAST' and not controller.cfg['continuous_fishing']
                        and controller.cast_attempt_count >= controller.cfg['max_casts']):
                    return Decision(reason='達到下鉤次數上限', pause=True, pause_code='cast_limit')
                reason = '畫面已確認，重新下鉤' if action == 'CAST' else '畫面已確認，重新拉鉤'
                return Decision(action=action, reason=reason, ack_retry=True)
            return Decision(reason='等待畫面穩定後重試')
        if decision.pause_code == 'unknown_timeout':
            controller.unknown_since = now
            return Decision(reason='畫面未確認，持續等待')
        if decision.pause_code == 'wait_timeout':
            controller.entered = now
            return Decision(reason='等待上鉤，持續確認畫面')
        if decision.pause_code in ('timing_timeout', 'hit_ack_timeout'):
            controller.entered = now
            controller.phase = type(controller.phase)(controller.cfg, controller.latency, controller.speed)
            controller.contact = type(controller.contact)(controller.cfg, controller.latency, controller.speed)
            controller.motion.clear()
            controller.target = controller.target_candidate = controller.shot_target = None
            controller.target_count = 0
            controller.shot_locked = controller.round_reset_seen = False
            return Decision(reason='重新確認判定畫面')
        return decision


class ObservationHold:
    """Defer screen deadlines once for overlapping observation interruptions."""
    def __init__(self):
        self.since = None

    def begin(self, now):
        if self.since is None:
            self.since = now

    def end(self, controller, now):
        if self.since is None:
            return False
        controller.defer_observation_timers(max(0., now-self.since))
        self.since = None
        return True


class FishingNumberReader(FormationDetector):
    """Read the rod balance from the confirmed fishing idle screen."""
    def __init__(self):
        assets = ROOT / 'assets' / 'formations' / 'ui'
        self.digit_variants = [
            [_glyph(read_image(path, cv2.IMREAD_GRAYSCALE))
             for path in [assets / f'digit{number}.png', *sorted(assets.glob(f'digit{number}_*.png'))]]
            for number in range(10)
        ]

    def rods(self, image):
        text = self._read_text(image, (.45, .9, .59, .935), .25, 200)
        if not text:
            return None
        text = text.replace('-', '')
        return int(text) if text.isdigit() and len(text) <= 7 else None


class PhoneRunner:
    def __init__(self, executable, serial, settings, initial_shape, package=CLASH_PACKAGE, *, ffmpeg="ffmpeg"):
        self.settings = validate_phone_settings(settings)
        self.adb = Adb(executable, serial)
        self.shape = tuple(initial_shape)
        self.package = package
        self.ffmpeg = ffmpeg
        self.capture = self._create_capture()
        self.foreground_at = 0.
        self.foreground_ok = False
        self.foreground_recovered = threading.Event()
        self.foreground_note = "等待前景驗證"
        self.guard_thread = threading.Thread(target=self._guard, name="phone-foreground", daemon=True)
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.active = threading.Event()
        self.session_started = threading.Event()
        self.paused_at = None
        self.observe_only = True
        self.commands = queue.SimpleQueue()
        self.messages = queue.Queue(maxsize=2)
        self.thread = threading.Thread(target=self._run, name="phone-control", daemon=True)
        self.full_preview = threading.Event()
        self.preview = threading.Event()
        self.preview.set()
        self.gate = MotionGate()
        self.recovery = PhoneRecovery()
        self.pending = None
        self.status = "等待手機畫面"
        self.capture_times = deque(maxlen=30)
        self.action_ms = None
        self.action_point = None
        self.hook_point = None
        self.alignment = (0.0, 0.0)
        self.last_package_check = 0
        self.controller = None
        self.checkpoint_path = DATA_ROOT / 'logs' / ('fishing-session-' + hashlib.sha256(serial.encode()).hexdigest()[:16] + '.json')
        self.recovered_counts = None
        self.checkpoint_counts = None
        self.timed_touch_ready = False
        self.rod_reader = None
        self.rod_balance = None
        self.rods_used = None
        self.rod_candidate = None
        self.rod_candidate_samples = 0
        self.rod_last_scan = 0.0
        self.rod_confirmed_at = 0.0
        self.rod_wait_started = None
        self.elapsed_before_resume = 0
        self.recovered_result_counted = False
        if type(self).__name__ == 'PhoneRunner':
            try:
                checkpoint = json.loads(self.checkpoint_path.read_text(encoding='utf-8'))
                if checkpoint.get('interrupted') is True:
                    self.recovered_counts = (int(checkpoint['casts']), int(checkpoint['results']))
                    self.rods_used = checkpoint.get('rods_used')
                    self.rod_balance = checkpoint.get('rod_balance')
                    self.elapsed_before_resume = int(checkpoint.get('elapsed', 0))
                    self.recovered_result_counted = bool(checkpoint.get('result_counted', False))
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.rng = random.Random()

    def _create_capture(self):
        return StreamCapture(self.adb, self.shape, self.settings["stream_delay_ms"]/1000,
                             self.settings["timing_uncertainty_ms"]/1000, ffmpeg=self.ffmpeg)

    def _stream_failure(self, frame, error, started, now):
        if error:
            return error if isinstance(error, StreamFailure) else StreamFailure(str(error))
        if frame is None and now-started > 6:
            return self.capture.failure("等待第一張可用畫面")
        if frame is not None and now-frame.received_at > 3:
            return self.capture.failure("手機畫面沒有更新")
        return None

    def _usable_frame(self, now, ready_message, active_message):
        self.ready.set()
        reconnecting = self.status.startswith("影像串流中斷")
        starting = self.status in ("等待手機畫面", "等待遊戲進入前景", ready_message)
        if self.active.is_set():
            if reconnecting:
                self.status = active_message
        elif starting or reconnecting:
            self.status = ready_message if self.foreground_ready(now) else "等待遊戲進入前景"

    def _fatal_stream(self, failure):
        self._pause(failure.message)
        self.emit({"error": failure.message, "diagnostic": failure.diagnostic, "fatal": True})

    def emit(self, data):
        try:
            self.messages.put_nowait(data)
        except queue.Full:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                pass
            try:
                self.messages.put_nowait(data)
            except queue.Full:
                pass

    def start(self):
        self.capture.start()
        self.guard_thread.start()
        self.thread.start()

    def pause(self, reason="已暫停"):
        self.active.clear()
        self.commands.put(("pause", reason))

    def end(self, reason="已結束"):
        self.active.clear()
        self.commands.put(("end", reason))

    def arm(self, observe_only):
        self.commands.put(("start", bool(observe_only)))

    def reconfigure(self, settings, reset_calibration=False):
        """Queue a validated change for the control thread without ending a run."""
        cfg = validate_phone_settings(deepcopy(settings))
        if self.stop.is_set():
            return False
        if reset_calibration:
            cfg['_reset_calibration'] = True
        self.commands.put(('reconfigure', cfg))
        return True

    def close(self):
        self.active.clear()
        self.stop.set()
        self.ready.clear()
        self.capture.stop.set()
        self.capture.close()
        self.adb.close()

    def _guard(self):
        monitor = ForegroundMonitor(self.package)
        while not self.stop.is_set() and not self.adb.closed.is_set():
            try:
                package, error = self.adb.foreground(), None
            except OSError as exc:
                package, error = None, str(exc)
            now = time.perf_counter()
            was_foreground = self.foreground_ok
            self.foreground_ok, reason = monitor.update(now, package, error)
            if self.foreground_ok and not was_foreground:
                self.foreground_recovered.set()
            self.foreground_at = now
            self.foreground_note = monitor.last_reason
            if not self.foreground_ok:
                # No input during uncertainty; transient failures do not disarm.
                self.pending = None
                # A floating window can own focus while the game remains open.
                # Keep the session armed, but never tap until focus is verified.
            self.stop.wait(.25)

    def _pause(self, reason, now=None):
        if self.session_started.is_set() and self.paused_at is None:
            self.paused_at = time.perf_counter() if now is None else now
        self.active.clear()
        self.pending = None
        self.gate.reset()
        self.recovery.reset()
        self.status = reason

    def _save_fishing_checkpoint(self, controller, interrupted):
        if type(self).__name__ != 'PhoneRunner':
            return
        elapsed = self.elapsed_before_resume + max(0, int((self.paused_at if self.paused_at is not None else time.perf_counter()) - controller.started))
        counts = (controller.cast_count, controller.result_count, bool(interrupted),
                  self.rods_used, self.rod_balance, elapsed, controller.result_counted)
        if counts == self.checkpoint_counts:
            return
        try:
            self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.checkpoint_path.with_suffix('.tmp')
            temporary.write_text(json.dumps({'casts': counts[0], 'results': counts[1],
                                             'interrupted': counts[2], 'rods_used': counts[3],
                                             'rod_balance': counts[4], 'elapsed': counts[5],
                                             'result_counted': counts[6]}), encoding='utf-8')
            temporary.replace(self.checkpoint_path)
            self.checkpoint_counts = counts
        except (OSError, MemoryError):
            pass

    def _command(self, name, arg, controller, now):
        if name == "pause":
            self._pause(arg, now)
        elif name == "end":
            self._save_fishing_checkpoint(controller, False)
            self.recovered_counts = None
            self._pause(arg, now)
            self.session_started.clear()
            self.paused_at = None
        elif name == "start":
            if self.active.is_set():
                return
            self.observe_only = arg
            if not self.session_started.is_set():
                controller.reset(now)
                if self.recovered_counts is not None:
                    controller.cast_count, controller.result_count = self.recovered_counts
                    controller.result_counted = self.recovered_result_counted
                    self.recovered_counts = None
                else:
                    self.rods_used = None
                    self.rod_balance = None
                    self.elapsed_before_resume = 0
                self.session_started.set()
            elif self.paused_at is not None:
                elapsed = max(0., now-self.paused_at)
                controller.started += elapsed
                controller.defer_observation_timers(elapsed)
                controller.phase = type(controller.phase)(controller.cfg, controller.latency, controller.speed)
            self.paused_at = None
            self.gate.reset()
            self.recovery.reset()
            self.pending = None
            self.active.set()
            self.status = "觀察測試中 · 不點擊" if arg else "自動釣魚中"

    def foreground_ready(self, now):
        return self.foreground_ok and now-self.foreground_at <= .8

    def _send(self, d, frame, box):
        now = time.perf_counter()
        if not self.active.is_set() or self.stop.is_set() or self.observe_only:
            return False
        if now-frame.captured_at > self.settings["max_frame_age"]:
            self.pending = None
            return False
        if d.valid_until is not None and now > d.valid_until:
            self.pending = None
            return False
        if d.action == "HIT" and not self.gate.fresh(now):
            self.pending = None
            return False
        # A separate guard refreshes foreground state; never block a hit deadline
        # on dumpsys. Reject stale foreground evidence before sending input.
        if not self.foreground_ok or now-self.foreground_at > .8:
            self.pending = None
            return False
        if self.settings["humanize"] and d.action != "HIT":
            lo, hi = (.015, .040) if d.action == "HOOK" else (.030, .090) if d.action == "CLOSE" else (.040, .120)
            until = time.perf_counter() + self.rng.uniform(lo, hi)
            while time.perf_counter() < until:
                if not self.active.is_set() or self.stop.is_set():
                    return False
                time.sleep(min(.001, max(0, until-time.perf_counter())))
        now = time.perf_counter()
        if (not self.active.is_set() or self.stop.is_set()
                or not self.foreground_ok or now-self.foreground_at > .8
                or now-frame.captured_at > self.settings["max_frame_age"]
                or (d.valid_until is not None and now > d.valid_until)):
            self.pending = None
            return False
        x, y, w, h = box
        start = time.perf_counter()
        sx = self.shape[1]/frame.image.shape[1]
        sy = self.shape[0]/frame.image.shape[0]
        targeted = d.action in ("CLOSE", "ERROR_CLOSE") or d.action.startswith("ROD_")
        point = (self.action_point if targeted and self.action_point
                 else self.hook_point if d.action == "HOOK" and self.hook_point
                 else (min(1., max(0., self.settings["tap_x"] + self.alignment[0])),
                       min(1., max(0., self.settings["tap_y"] + self.alignment[1]))))
        px, py = (x + point[0]*w)*sx, (y + point[1]*h)*sy
        if self.settings["humanize"]:
            # Keep timing unchanged while varying the touch point slightly.
            radius = min(w*sx, h*sy)*.008
            angle = self.rng.uniform(0, 6.283185307179586)
            distance = radius*self.rng.random()**.5
            import math
            px = min((x+w)*sx-1, max(x*sx, px+math.cos(angle)*distance))
            py = min((y+h)*sy-1, max(y*sy, py+math.sin(angle)*distance))
        try:
            if d.action == 'HIT' and self.timed_touch_ready:
                measured = self.adb.timed_tap(px, py, cancel=lambda: not self.active.is_set() or self.stop.is_set())
                if measured is None:
                    self.pending = None
                    return False
                self.controller.latency.observe_ack(measured)
            elif self.settings["humanize"]:
                hold = None if d.action == 'HIT' else self.rng.randint(35, 75)
                self.adb.tap(px, py, hold_ms=hold)
            else:
                self.adb.tap(px, py)
        except OSError as exc:
            if d.action == 'HIT':
                self.timed_touch_ready = False
            return self._uncertain_input(d, exc)
        end = time.perf_counter()
        self.action_ms = (end-start)*1000
        # ADB completion is not the actual touch timestamp. Do not learn it as such.
        self._commit_input(d, start if d.action == "HIT" and self.timed_touch_ready else end)
        self.pending = None
        if (type(self).__name__ == 'PhoneRunner' and d.action == 'CAST'
                and not self.timed_touch_ready and self.active.is_set()):
            try:
                self.timed_touch_ready = bool(self.adb.prepare_gestures(
                    cancel=lambda: not self.active.is_set() or self.stop.is_set()))
            except OSError:
                self.timed_touch_ready = False
        return True

    def _uncertain_input(self, decision, exc):
        # The device may have received the touch before adb failed. Never resend
        # blindly: retain the controller acknowledgement/shot lock and wait for
        # a newly recognised state transition.
        self.pending = None
        self.gate.reset()
        self._commit_input(decision, time.perf_counter())
        self.status = "ADB 輸入結果未確認，等待畫面確認：" + str(exc)
        return False

    def _commit_input(self, decision, now):
        if decision.action == 'ERROR_CLOSE' or decision.action.startswith('ROD_'):
            return
        if decision.ack_retry:
            self.controller.commit(decision.action, now, ack_retry=True)
        else:
            self.controller.commit(decision.action, now)

    def _run(self):
        cfg = dict(DEFAULTS)
        cfg.update(result_wait_s=self.settings["result_wait_s"],
                   result_retry_s=self.settings["result_retry_s"],
                   result_retry_jitter_ms=100 if self.settings["humanize"] else 0,
                   input_latency_ms=self.settings["input_latency_ms"], adaptive_latency=False,
                   continuous_fishing=self.settings["continuous"],
                   max_casts=int(self.settings["max_casts"]),
                   max_session_minutes=self.settings["max_session_minutes"])
        controller = self.controller = Controller(cfg)
        if type(self).__name__ == 'PhoneRunner':
            controller.latency = PhoneDeliveryLatency(self.settings["input_latency_ms"])
            controller.phase.latency = controller.latency
            controller.contact.latency = controller.latency
        controller.reset(time.perf_counter())
        if self.recovered_counts is not None:
            controller.cast_count, controller.result_count = self.recovered_counts
        try:
            detector = PhoneDetector(ROOT / "assets/templates", cfg["template_threshold"])
        except (OSError, ValueError, cv2.error) as exc:
            self._pause("辨識資源無法載入：" + str(exc))
            self.emit({"error": self.status, "fatal": True})
            self.capture.close()
            self.adb.close()
            return
        profiles = DeviceProfileStore()
        profile_serial = self.adb.serial
        profile_crop = self.settings['crop']
        detector.adaptive = self.settings['layout_mode'] == 'auto'
        stored_alignment = profiles.load(profile_serial, self.shape, 'fishing', profile_crop) if detector.adaptive else None
        detector.set_alignment(stored_alignment)
        if stored_alignment is not None:
            self.alignment = stored_alignment
        saved_alignment = stored_alignment
        last_profile_save = 0.
        sequence, last_ui, last_frame = 0, 0., None
        last_ui_sequence = -1
        last_processed = 0.
        observation_hold = ObservationHold()
        reconnect_attempts = 0
        next_reconnect = 0.0
        started = time.perf_counter()
        decision, obs, display = Decision(), None, None
        error_gate = ErrorRecoveryGate()
        rods = RodRewards()
        try:
            while not self.stop.is_set():
                try:
                    while not self.commands.empty():
                        name, arg = self.commands.get()
                        if name == 'end' or (name == 'reconfigure' and not arg['auto_rod']):
                            rods.reset()
                        if name == 'reconfigure':
                            reset_calibration = arg.pop('_reset_calibration', False)
                            previous = self.settings
                            self.settings = arg
                            cfg.update(result_wait_s=arg['result_wait_s'], result_retry_s=arg['result_retry_s'],
                                       result_retry_jitter_ms=100 if arg['humanize'] else 0,
                                       input_latency_ms=arg['input_latency_ms'],
                                       continuous_fishing=arg['continuous'], max_casts=int(arg['max_casts']),
                                       max_session_minutes=arg['max_session_minutes'])
                            controller.latency.base_ms = float(arg['input_latency_ms'])
                            controller.phase = type(controller.phase)(cfg, controller.latency, controller.speed)
                            controller.motion.clear();self.pending = None;self.gate.reset();self.recovery.reset()
                            controller.candidate='UNKNOWN';controller.candidate_count=0
                            self.hook_point=self.action_point=None
                            self.capture.delay=arg['stream_delay_ms']/1000
                            self.capture.uncertainty=arg['timing_uncertainty_ms']/1000
                            if reset_calibration:
                                profiles.clear(profile_serial, self.shape, 'fishing', previous['crop'])
                                profiles.clear(profile_serial, self.shape, 'fishing', arg['crop'])
                            if reset_calibration or previous['layout_mode'] != arg['layout_mode'] or previous['crop'] != arg['crop']:
                                detector = PhoneDetector(ROOT / "assets/templates", cfg["template_threshold"])
                                detector.adaptive = arg['layout_mode'] == 'auto'
                                profile_crop = arg['crop']
                                stored_alignment = profiles.load(profile_serial, self.shape, 'fishing', profile_crop) if detector.adaptive else None
                                detector.set_alignment(stored_alignment)
                                self.alignment = stored_alignment or (0., 0.)
                                saved_alignment = stored_alignment;last_profile_save = 0.
                            current, _ = self.capture.snapshot()
                            if current is not None:
                                sequence = current.sequence
                            last_frame = obs = display = None
                            error_gate.reset()
                            last_ui_sequence = -1
                            last_processed = 0.
                        else:
                            command_now = time.perf_counter()
                            if name in ('pause', 'end'):
                                observation_hold.end(controller, command_now)
                                error_gate.reset()
                            if name == 'start' and not self.active.is_set():
                                rods.resume(command_now)
                            self._command(name, arg, controller, command_now)
                    if self.session_started.is_set():
                        self._save_fishing_checkpoint(controller, True)
                    frame, error = self.capture.snapshot()
                    now = time.perf_counter()
                    if self.active.is_set() and not self.foreground_ready(now):
                        observation_hold.begin(now)
                    failure = self._stream_failure(frame, error, started, now)
                    if failure:
                        self.ready.clear()
                        if not failure.retry:
                            self._fatal_stream(failure)
                            break
                        self.pending = None
                        self.gate.reset()
                        self.recovery.reset()
                        if self.active.is_set():
                            observation_hold.begin(now)
                        if now < next_reconnect:
                            self.stop.wait(min(.1, next_reconnect-now))
                            continue
                        reconnect_attempts += 1
                        self.status = f"影像串流中斷，正在重連（第 {reconnect_attempts} 次）"
                        self.emit({"status": self.status, "state": "連線中斷", "reason": failure.message, "diagnostic": failure.diagnostic,
                                   "active": self.active.is_set(), "casts": controller.cast_count,
                                   "results": controller.result_count, "fps": 0, "capture_ms": 0,
                                   "action_ms": self.action_ms, "age_ms": 0, "image": None})
                        self.capture.close()
                        self.capture.thread.join(timeout=4)
                        if self.stop.is_set():
                            break
                        if self.capture.thread.is_alive():
                            self._pause("舊影像串流無法停止，請重新連線")
                            self.emit({"error": self.status, "fatal": True})
                            break
                        self.capture = self._create_capture()
                        self.capture.start()
                        sequence, last_frame, obs, display = 0, None, None, None
                        last_ui_sequence = -1
                        self.capture_times.clear()
                        started = time.perf_counter()
                        next_reconnect = started + min(2 ** min(reconnect_attempts, 4), 10)
                        continue
                    if frame and now-frame.received_at < self.settings["max_frame_age"]:
                        reconnect_attempts = 0
                    if frame and frame.sequence != sequence and now-last_processed >= self.settings["capture_interval"]:
                        last_processed = now
                        sequence = frame.sequence
                        if tuple(frame.image.shape[:2]) != (self.capture.height, self.capture.width):
                            raise OSError("手機方向或解析度改變；請重新連線並框選")
                        if now-frame.captured_at > self.settings["max_frame_age"]:
                            self.pending = None
                            self.gate.reset()
                            self.recovery.reset()
                            if self.active.is_set():
                                observation_hold.begin(now)
                            if self.active.is_set():
                                self.status = "畫面延遲，等待新畫面恢復"
                            continue
                        last_frame = frame
                        if self.foreground_recovered.is_set():
                            self.foreground_recovered.clear()
                            self.pending = None
                            self.gate.reset()
                            self.recovery.reset()
                            controller.phase = type(controller.phase)(cfg, controller.latency, controller.speed)
                        raw, box = crop_frame(frame.image, self.settings["crop"])
                        obs, display = detector.detect(raw)
                        obs = validate_shape_marker(obs, controller.phase, frame.captured_at)
                        if (type(self).__name__ == 'PhoneRunner' and self.session_started.is_set()
                                and obs.state == 'IDLE' and now-self.rod_last_scan >= .08):
                            self.rod_last_scan = now
                            if self.rod_reader is None:
                                self.rod_reader = FishingNumberReader()
                            balance = self.rod_reader.rods(raw)
                            if balance is not None:
                                if balance == self.rod_candidate:
                                    self.rod_candidate_samples += 1
                                else:
                                    self.rod_candidate = balance
                                    self.rod_candidate_samples = 1
                                if self.rod_candidate_samples >= 2:
                                    plausible = self.rod_balance is None or balance >= self.rod_balance - 100
                                    if plausible:
                                        self.rod_confirmed_at = now
                                        if self.rod_balance is None:
                                            self.rods_used = self.rods_used if self.rods_used is not None else 0
                                        elif balance < self.rod_balance:
                                            self.rods_used += self.rod_balance - balance
                                        self.rod_balance = balance
                        active_message = "觀察測試中 · 不點擊" if self.observe_only else "自動釣魚中"
                        self._usable_frame(now, "畫面已就緒，可以開始釣魚。", active_message)
                        alignment = getattr(detector, 'alignment', None)
                        if (getattr(detector, 'alignment_ready', False)
                                and isinstance(alignment, tuple) and len(alignment) == 2):
                            self.alignment = alignment
                            count = getattr(detector, '_alignment_count', 0)
                            if (isinstance(count, int) and count >= 6 and now-last_profile_save >= 20
                                    and (saved_alignment is None
                                         or max(abs(a-b) for a, b in zip(alignment, saved_alignment)) >= .003)):
                                if profiles.save(profile_serial, self.shape, 'fishing', alignment, profile_crop):
                                    saved_alignment = alignment
                                last_profile_save = now
                        self.hook_point = ((obs.scores["hook_x"], obs.scores["hook_y"])
                                           if "hook_x" in obs.scores else None)
                        self.action_point = ((obs.scores["tap_x"], obs.scores["tap_y"])
                                             if "tap_x" in obs.scores else None)
                        now = time.perf_counter()
                        self.capture_times.append(frame.received_at)
                        if obs.state != 'ERROR':
                            error_gate.reset()
                        # A flash can obscure the overall screen while the
                        # marker outline is still measurable. Keep the clock
                        # and direction current, but never act on UNKNOWN.
                        if (obs.state == 'UNKNOWN' and obs.marker is not None
                                and obs.scores.get('hit_flash') and obs.scores.get('marker_shape')):
                            phase = controller.phase
                            phase.clock.observe(frame.captured_at, phase._fraction(obs.marker))
                            self.gate.observe(replace(obs, state='TIMING'), frame.captured_at)
                            moving = False
                        else:
                            moving = self.gate.observe(obs, frame.captured_at)
                        self.pending = None
                        if self.active.is_set() and not self.foreground_ready(now):
                            observation_hold.begin(now)
                            self.pending=None;self.gate.reset();self.recovery.reset();decision=Decision(reason='等待遊戲恢復前景')
                        elif self.active.is_set():
                            rod = None
                            if self.settings['auto_rod'] and obs.state != 'ERROR' and not self.observe_only:
                                claim_point = self.action_point if obs.variant == 'claim' else None
                                rod = rods.observe(raw, obs.state, now, claim_point=claim_point)
                            if rod is not None:
                                observation_hold.begin(now)
                                self.gate.reset()
                                self.recovery.reset()
                                action, self.action_point = rod
                                if rods.deadline and now >= rods.deadline:
                                    decision = Decision(reason='魚竿領取畫面未確認，已暫停', pause=True)
                                else:
                                    decision = Decision(action=action, reason='自動領取魚竿中')
                            elif obs.state == 'ERROR':
                                observation_hold.begin(now)
                                self.gate.reset()
                                self.recovery.reset()
                                decision = Decision(reason='正在確認遊戲錯誤提示')
                                if error_gate.observe(self.action_point, now) and not self.observe_only:
                                    self._send(Decision(action='ERROR_CLOSE'), frame, box)
                                    error_gate.dispatched(time.perf_counter())
                            else:
                                if observation_hold.end(controller, now):
                                    self.gate.reset();self.recovery.reset();moving=False
                                    controller.phase=type(controller.phase)(cfg,controller.latency,controller.speed)
                                    self.status = "觀察測試中 · 不點擊" if self.observe_only else "自動釣魚中"
                                decision = controller.step(obs, frame.captured_at, now)
                                decision = self.recovery.resolve(controller, obs, decision, now)
                            if obs.state == "TIMING":
                                phase = controller.phase
                                if moving and not decision.pause and decision.action == "HIT" and phase.clock.anchor_time is not None:
                                    # Bootstrap from measured motion, including a leftward start.
                                    if phase.clock.direction_at(frame.captured_at) != self.gate.direction:
                                        u = phase._fraction(obs.marker)-phase.clock.left
                                        phase.clock.anchor_phase = u if self.gate.direction > 0 else 2*phase.clock.length-u
                                        phase.clock.anchor_time = frame.captured_at
                                    decision = Decision(**phase.plan(now))
                                if not decision.pause and not moving:
                                    decision = Decision(reason="等待連續移動樣本；停幀或方向不明時不點擊")
                                elif not decision.pause and phase.target is not None:
                                    width = phase.target[1]-phase.target[0]
                                    velocity = abs(decision.velocity)
                                    # Bound capture-time uncertainty + configured delivery jitter.
                                    uncertainty = frame.uncertainty if frame.uncertainty is not None else frame.duration/2 + .012
                                    if velocity and width/(2*velocity) <= uncertainty:
                                        decision = Decision(reason="黃條窗口小於截圖時序誤差，本趟略過")
                            if (type(self).__name__ == 'PhoneRunner' and decision.action == 'CAST'
                                    and not self.observe_only):
                                if self.rod_wait_started is None:
                                    self.rod_wait_started = now
                                if now - self.rod_confirmed_at > .20 and now - self.rod_wait_started < .45:
                                    decision = Decision(reason='確認下鉤前魚竿數量')
                                else:
                                    self.rod_wait_started = None
                            if decision.pause:
                                self._pause(decision.reason)
                            elif decision.action and not self.observe_only:
                                if decision.action == "HIT":
                                    self.pending = decision, frame, box
                                else:
                                    sent = self._send(decision, frame, box)
                                    if sent and decision.action.startswith('ROD_'):
                                        rods.dispatched(decision.action, time.perf_counter())
                        else:
                            decision = Decision(reason=self.status)
                    if self.pending and self.active.is_set():
                        d, source, box = self.pending
                        if now-source.captured_at > self.settings["max_frame_age"] or not self.gate.fresh(now):
                            self.pending = None
                        elif now >= d.send_at:
                            self._send(d, source, box)
                    if last_frame and now-last_frame.received_at > self.settings["max_frame_age"]:
                        self.pending = None
                        self.gate.reset()
                        # A processed frame can age out between deliberately sparse
                        # scans even while new capture frames are arriving. Discard
                        # timed input immediately, but keep recovery evidence until
                        # the capture itself has actually stopped producing frames.
                        if frame is None or now-frame.received_at > self.recovery.ACK_MAX_GAP:
                            if self.active.is_set():
                                observation_hold.begin(now)
                                self.status = "畫面延遲，等待新畫面恢復"
                            self.recovery.reset()
                    now = time.perf_counter()
                    if (last_frame is not None and obs is not None and display is not None and sequence != last_ui_sequence
                            and now-last_ui >= (.010 if self.preview.is_set() else .15)):
                        times = self.capture_times
                        fps = (len(times)-1)/(times[-1]-times[0]) if len(times)>1 and times[-1]>times[0] else 0
                        self.emit({"status": self.status, "state": LABELS.get(obs.state, '遊戲錯誤提示'), "reason": ("前景確認中，暫停輸入：" + self.foreground_note
                                              if self.active.is_set() and not self.foreground_ready(now) else decision.reason),
                                   "active": self.active.is_set(), "casts": controller.cast_count,
                                   "results": controller.result_count, "rods_used": self.rods_used, "elapsed": self.elapsed_before_resume + max(0, int((self.paused_at if self.paused_at is not None else now) - controller.started)) if self.session_started.is_set() else None, "fps": fps, "capture_fps": self.capture.fps(now),
                                   "capture_ms": last_frame.duration*1000, "action_ms": self.action_ms,
                                   "age_ms": (now-last_frame.captured_at)*1000,
                                   "image": preview_frame(self.preview.is_set(), self.full_preview.is_set(), last_frame, display, obs, decision.predicted_x, box, self.alignment)})
                        last_ui = now
                        last_ui_sequence = sequence
                    # Wake for a new frame or the planned input deadline, whichever
                    # comes first. A fixed 25 ms wait can miss a narrow target when
                    # the next frame arrives after the planned send time.
                    wait_time = .025
                    if self.pending and self.active.is_set():
                        remaining = self.pending[0].send_at-time.perf_counter()
                        wait_time = min(wait_time, max(0., remaining))
                    self.capture.available.wait(wait_time)
                except (cv2.error, MemoryError) as exc:
                    if isinstance(exc, cv2.error) and getattr(exc, 'code', None) != -4:
                        raise
                    self.pending = None
                    self.gate.reset()
                    self.recovery.reset()
                    observation_hold.begin(time.perf_counter())
                    last_frame = obs = display = frame = None
                    self.ready.clear()
                    self.status = '記憶體不足，等待資源恢復'
                    self.emit({'status': self.status, 'state': '等待恢復',
                               'reason': '記憶體不足，暫停輸入並自動重試',
                               'active': self.active.is_set(), 'casts': controller.cast_count,
                               'results': controller.result_count, 'fps': 0, 'capture_ms': 0,
                               'action_ms': self.action_ms, 'age_ms': 0, 'image': None})
                    self.stop.wait(3)
                    sequence = 0
                    last_processed = 0.
                    continue
        except (OSError, ValueError, cv2.error) as exc:
            self._pause(str(exc))
            self.emit({"error": str(exc), "fatal": True})
        except Exception as exc:
            self._pause(str(exc))
            self.emit({"error": "工作階段停止：" + str(exc), "fatal": True})
        finally:
            self.active.clear()
            self.ready.clear()
            self.capture.close()
            self.adb.close()
            self.capture.thread.join(timeout=4)
