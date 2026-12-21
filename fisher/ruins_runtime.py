# SPDX-License-Identifier: GPL-3.0-only
"""ADB Ruins Adventure runner; one verified action at a time."""
from collections import deque
import time
import cv2
from .adb import crop_frame
from .ruins_geometry import is_exchange_screen, shifted_to_reference
from .ruins_chest import card_reward_target, lobby_reward_target
from .phone_runtime import PhoneRunner
from .ruins import RuinsController, RuinsDetector
from .ruins_diagnostics import BossDiagnostics
from .ruins_geometry import RuinsGeometry
from .device_profiles import DeviceProfileStore


class SettlementProbe:
    """Check whether a long-lived transition disagrees with the device."""
    WAIT_SECONDS = 5.0
    RETRY_SECONDS = 5.0
    MAX_GAP = 1.0

    def __init__(self):
        self.reset()

    def reset(self):
        self.since = None
        self.last_milestone = None
        self.next_probe = 0.0

    def observe(self, state, now):
        if state == 'MILESTONE':
            if self.since is None:
                self.since = now
            self.last_milestone = now
        elif state != 'UNKNOWN':
            self.reset()
        elif self.last_milestone is not None and now-self.last_milestone > self.MAX_GAP:
            self.reset()
        return (self.since is not None and now-self.since >= self.WAIT_SECONDS
                and now >= self.next_probe)

    def checked(self, now):
        self.next_probe = now + self.RETRY_SECONDS


class RuinsRunner(PhoneRunner):
    def _detector_for(self, settings, reset_calibration=False):
        """Build the selected layout without touching auto profiles in manual mode."""
        adaptive = settings.get('layout_mode', 'auto') == 'auto'
        profiles = DeviceProfileStore() if adaptive else None
        if profiles is not None and reset_calibration:
            profiles.clear(self.adb.serial, self.shape, 'ruins', crop=settings['crop'])
        saved_offset = (profiles.load(self.adb.serial, self.shape, 'ruins', crop=settings['crop'])
                        if profiles is not None and not reset_calibration else None)
        return RuinsDetector(offset=saved_offset, adaptive=adaptive), profiles, saved_offset

    def _apply_reconfigure(self, controller, detector, profiles, settings, reset_calibration=False):
        """Called on the control thread after receiving a reconfigure command."""
        old = self.settings
        rebuild = (reset_calibration or old.get('layout_mode', 'auto') != settings.get('layout_mode', 'auto')
                   or old['crop'] != settings['crop'])
        saved_offset = None
        if rebuild:
            detector, profiles, saved_offset = self._detector_for(settings, reset_calibration)
        self.settings = settings
        controller.reconfigure(settings)
        self.capture.delay = settings.get('stream_delay_ms', 60)/1000
        self.capture.uncertainty = settings.get('timing_uncertainty_ms', 12)/1000
        return detector, profiles, saved_offset, rebuild

    def _run(self):
        controller = self.controller = RuinsController(self.settings, self.rng)
        diagnostics = BossDiagnostics()
        settlement_probe = SettlementProbe()
        try:
            crop = self.settings['crop']
            detector, profiles, saved_offset = self._detector_for(self.settings)
        except (OSError, ValueError, cv2.error) as exc:
            self._pause('遺跡辨識資源無法載入：' + str(exc))
            self.emit({'error': self.status, 'fatal': True})
            self.capture.close(); self.adb.close()
            return
        sequence = 0
        last_ui_sequence = -1
        last_frame = None
        last_scan = last_ui = 0.
        started = time.perf_counter()
        retry_at = 0.
        attempts = 0
        vision_failures = 0
        times = deque(maxlen=30)
        last_saved_offset = saved_offset or (0., 0.)
        last_profile_write = started
        obs = None
        try:
            while not self.stop.is_set():
                while not self.commands.empty():
                    name, arg = self.commands.get()
                    now = time.perf_counter()
                    if name == 'pause':
                        settlement_probe.reset()
                        self._pause(arg, now)
                        controller.clear_observation()
                    elif name == 'end':
                        settlement_probe.reset()
                        self._pause(arg, now)
                        self.session_started.clear(); self.paused_at = None
                        controller.clear_observation()
                    elif name == 'start' and not self.active.is_set():
                        self.observe_only = arg
                        if not self.session_started.is_set():
                            controller.reset(); self.session_started.set()
                        controller.clear_observation()
                        settlement_probe.reset()
                        self.paused_at = None; self.active.set()
                        self.status = '自動探險中'
                    elif name == 'reconfigure':
                        settlement_probe.reset()
                        reset_calibration = arg.pop('_reset_calibration', False)
                        detector, profiles, saved_offset, rebuilt = self._apply_reconfigure(
                            controller, detector, profiles, arg, reset_calibration)
                        crop = self.settings['crop']
                        if rebuilt:
                            last_saved_offset = saved_offset or (0., 0.)
                            last_profile_write = now
                        # The first observation after changing configuration must
                        # come from a new frame, never a pending old-layout frame.
                        current, _ = self.capture.snapshot()
                        if current is not None:
                            sequence = current.sequence
                        obs = last_frame = None
                        last_ui_sequence = -1
                frame, error = self.capture.snapshot()
                now = time.perf_counter()
                failure = self._stream_failure(frame, error, started, now)
                if failure:
                    self.ready.clear()
                    if not failure.retry:
                        self._fatal_stream(failure)
                        break
                    if now < retry_at:
                        self.stop.wait(min(.1, retry_at-now)); continue
                    attempts += 1
                    self.status = f'影像串流中斷，正在重連（第 {attempts} 次）'
                    self.emit({'status': self.status, 'state': '連線中斷', 'reason': failure.message, 'diagnostic': failure.diagnostic,
                               'casts': controller.started, 'results': controller.completed,
                               'active': self.active.is_set(), 'fps': 0., 'capture_fps': 0.,
                               'age_ms': 0., 'image': None})
                    self.capture.close(); self.capture.thread.join(timeout=4)
                    if self.stop.is_set(): break
                    if self.capture.thread.is_alive():
                        self._pause('舊影像串流無法停止，請重新連線')
                        self.emit({'error': self.status, 'fatal': True}); break
                    self.capture = self._create_capture()
                    self.capture.start()
                    sequence = 0; last_frame = obs = None
                    last_ui_sequence = -1
                    times.clear()
                    controller.clear_observation()
                    settlement_probe.reset()
                    started = time.perf_counter()
                    retry_at = started + min(2 ** min(attempts, 4), 10)
                    continue
                if frame and now-frame.received_at < self.settings['max_frame_age']:
                    attempts = 0
                if frame and frame.sequence != sequence:
                    sequence = frame.sequence
                    if tuple(frame.image.shape[:2]) != (self.capture.height, self.capture.width):
                        raise OSError('手機方向或解析度改變，請重新連線')
                    if now-frame.captured_at > self.settings['max_frame_age']:
                        controller.clear_observation()
                        continue
                    last_frame = frame
                    last_scan = now
                    raw, box = crop_frame(frame.image, self.settings['crop'])
                    try:
                        obs = detector.detect(raw)
                    except (cv2.error, SystemError, MemoryError) as exc:
                        # OpenCV can fail transiently under system resource pressure.
                        # Discard this frame and never act on a stale observation.
                        controller.clear_observation()
                        obs = last_frame = None
                        vision_failures += 1
                        self.status = '畫面辨識暫時失敗，正在重試'
                        self.emit({'status': self.status, 'state': '等待畫面確認',
                                   'reason': str(exc), 'active': self.active.is_set(),
                                   'casts': controller.started, 'results': controller.completed,
                                   'fps': 0., 'capture_fps': self.capture.fps(now),
                                   'age_ms': 0., 'image': None})
                        self.stop.wait(min(.25 * 2**min(vision_failures-1, 3), 2.))
                        continue
                    if vision_failures:
                        vision_failures = 0
                        self.status = '自動探險中' if self.active.is_set() else '畫面已就緒，可以開始探險。'
                    active_message = '觀察測試中 · 不點擊' if self.observe_only else '自動探險中'
                    self._usable_frame(now, '畫面已就緒，可以開始探險。', active_message)
                    crop_offset = (detector.geometry.offset[0]*detector.viewport[1],detector.geometry.offset[1])
                    if (profiles is not None and detector.geometry.ready and now-last_profile_write >= 15
                            and max(abs(a-b) for a,b in zip(crop_offset,last_saved_offset)) >= .001):
                        if profiles.save(self.adb.serial, self.shape, 'ruins', crop_offset, crop=crop):
                            last_saved_offset = crop_offset
                        last_profile_write = now
                    times.append(frame.received_at)
                    now = time.perf_counter()
                    if self.foreground_recovered.is_set():
                        self.foreground_recovered.clear()
                        controller.clear_observation()
                    if self.active.is_set() and self.foreground_ready(now):
                        if settlement_probe.observe(obs.state, now):
                            # A decoder can keep delivering old frames even
                            # while frame rate and apparent frame age look fine.
                            # Compare with a fresh device screenshot before
                            # rebuilding the stream; never tap from this probe.
                            try:
                                fresh = self.adb.capture(timeout=2)
                                fresh_raw, _ = crop_frame(fresh.image, self.settings['crop'])
                                fresh_obs = detector.detect(fresh_raw)
                            except (OSError, ValueError, cv2.error, SystemError):
                                fresh_obs = None
                            now = time.perf_counter()
                            settlement_probe.checked(now)
                            if not self.active.is_set() or self.stop.is_set() or not self.commands.empty():
                                continue
                            if fresh_obs is not None and fresh_obs.state == 'CLAIM':
                                self.capture.close()
                                self.capture.thread.join(timeout=4)
                                if self.stop.is_set():
                                    break
                                if self.capture.thread.is_alive():
                                    self._pause('舊影像串流無法停止，請重新連線')
                                    self.emit({'error': self.status, 'fatal': True})
                                    break
                                self.capture = self._create_capture()
                                self.capture.start()
                                sequence = 0
                                last_frame = obs = None
                                last_ui_sequence = -1
                                times.clear()
                                controller.clear_observation()
                                settlement_probe.reset()
                                started = time.perf_counter()
                                continue
                        action = controller.observe(obs, now)
                        input_result = 'observe_only' if action and self.observe_only else None
                        if action and not self.observe_only:
                            try:
                                input_result = self._ruins_tap(controller, action, frame, box,
                                                               None if controller.fallback_fight else obs.chance,
                                                               detector.geometry.offset, detector.viewport, obs.target)
                            except (cv2.error, SystemError, MemoryError):
                                # If input may have been sent, require fresh
                                # confirmation before attempting it again.
                                controller.commit(action, time.perf_counter(), uncertain=True)
                                controller.clear_observation()
                                obs = last_frame = None
                                vision_failures += 1
                                self.status = '畫面辨識暫時失敗，正在重試'
                                self.stop.wait(.25)
                                continue
                        diagnostics.observe(obs, controller, action, now, input_result)
                    else:
                        controller.clear_observation()
                now = time.perf_counter()
                if (last_frame is not None and obs is not None
                        and sequence != last_ui_sequence
                        and now-last_ui >= (.006 if self.preview.is_set() else .15)):
                    reason = ''
                    if obs.state == 'BOSS':
                        if controller.fallback_fight and not self.observe_only:
                            reason = '未能確認勝率，正在戰鬥'
                        elif obs.chance is None or not controller.boss_confirmed:
                            reason = '勝率尚未確認，稍後自動戰鬥'
                        elif controller.treasure_uncertain:
                            reason = '寶藏類型尚未確認，稍後自動戰鬥'
                        elif controller.odds_conflict:
                            reason = '勝率讀值互相矛盾，稍後自動戰鬥'
                        else:
                            threshold = controller.red_threshold if controller.valuable or obs.red else controller.normal_threshold
                            choice = '撤離' if obs.chance < threshold else '戰鬥'
                            bonus = f' + {obs.bonus}%' if obs.bonus else ''
                            reward = '紅色寶藏 · ' if controller.valuable or obs.red else ''
                            reason = f'{reward}勝率 {obs.base}%{bonus} = {obs.chance}% · {choice}（門檻 {threshold}%）'
                    elif self.active.is_set() and not self.foreground_ready(now):
                        reason = '等待遊戲恢復前景'
                    fps = (len(times)-1)/(times[-1]-times[0]) if len(times)>1 and times[-1]>times[0] else 0.
                    self.emit({'status': self.status, 'state': controller.LABELS[obs.state], 'reason': reason,
                               'casts': controller.started, 'results': controller.completed,
                               'active': self.active.is_set(), 'fps': fps,
                               'capture_fps': self.capture.fps(now), 'age_ms': (now-last_frame.captured_at)*1000,
                               'image': last_frame.image if self.preview.is_set() else None})
                    last_ui = now; last_ui_sequence = sequence
                self.capture.available.wait(.025)
        except (OSError, ValueError, cv2.error) as exc:
            self._pause(str(exc)); self.emit({'error': str(exc), 'fatal': True})
        except Exception as exc:
            self._pause(str(exc)); self.emit({'error': '探險工作階段停止：' + str(exc), 'fatal': True})
        finally:
            self.active.clear(); self.ready.clear(); self.capture.close(); self.adb.close()
            self.capture.thread.join(timeout=4)

    def _ruins_tap(self, controller, action, frame, box, chance=None, offset=None, viewport=None, target=None):
        now = time.perf_counter()
        if (not self.active.is_set() or self.stop.is_set() or self.observe_only
                or not self.commands.empty()
                or not self.foreground_ready(now)
                or now-frame.captured_at > self.settings['max_frame_age']):
            return 'not_sent'
        latest, error = self.capture.peek()
        if (error is not None or latest is None
                or now-latest.captured_at > self.settings['max_frame_age']
                or is_exchange_screen(frame.image) or is_exchange_screen(latest.image)):
            return 'not_sent'
        if action in ('CARD_REWARD', 'LOBBY_REWARD'):
            x, y, w, h = box
            latest_crop = latest.image[y:y+h, x:x+w]
            left, width = viewport or (0., 1.)
            x1 = max(0, min(latest_crop.shape[1]-1, round(left*latest_crop.shape[1])))
            x2 = max(x1+1, min(latest_crop.shape[1], round((left+width)*latest_crop.shape[1])))
            scaled = cv2.resize(latest_crop[:, x1:x2], (360, 800), interpolation=cv2.INTER_AREA)
            scaled = shifted_to_reference(scaled, RuinsGeometry.bounded(offset) or (0., 0.))
            check = card_reward_target if action == 'CARD_REWARD' else lobby_reward_target
            if check(scaled) is None:
                return 'not_sent'
        x, y, w, h = box
        if action in ('ERROR', 'CHEST', 'CARD_REWARD', 'LOBBY_REWARD'):
            if target is None:return 'not_sent'
            point = target
        else:
            point = self.settings.get('ruins_points', {}).get(action, controller.POINTS[action])
        fx, fy = point
        if action not in ('ERROR', 'CHEST', 'CARD_REWARD', 'LOBBY_REWARD') and self.settings.get('layout_mode', 'auto') == 'auto':
            dx, dy = RuinsGeometry.bounded(offset) or (0., 0.)
            left, width = viewport or (0., 1.)
            default = controller.POINTS[action]
            is_default = all(abs(a-b)<1e-6 for a,b in zip(point,default))
            fx = left + width*(fx+dx) if is_default else fx + width*dx
            fy += dy
        fx, fy = min(.99, max(.01, fx)), min(.99, max(.01, fy))
        px = (x + fx*w)*self.shape[1]/frame.image.shape[1]
        py = (y + fy*h)*self.shape[0]/frame.image.shape[0]
        if self.settings['humanize']:
            px += self.rng.uniform(-.004, .004)*w*self.shape[1]/frame.image.shape[1]
            py += self.rng.uniform(-.002, .002)*h*self.shape[0]/frame.image.shape[0]
        if not self.commands.empty():
            return 'not_sent'
        try:
            if self.settings['humanize']:
                self.adb.tap(px, py, hold_ms=self.rng.randint(45,90))
            else:
                self.adb.tap(px, py)
        except OSError as exc:
            controller.commit(action, time.perf_counter(), uncertain=True)
            self.status = 'ADB 輸入結果未確認，持續確認畫面：' + str(exc)
            return 'uncertain'
        done = time.perf_counter()
        self.action_ms = (done-now)*1000
        controller.commit(action, done)
        if action in ('FIGHT','RETREAT'):
            controller.last_boss = (chance, '戰鬥' if action == 'FIGHT' else '撤離')
        self.status = '自動探險中'
        return 'sent'
