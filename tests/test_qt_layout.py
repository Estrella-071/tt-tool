# SPDX-License-Identifier: GPL-3.0-only
"""Responsive behavior and full-device preview regressions."""
import os
import queue
import time
import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch, Mock
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6 import QtCore, QtGui, QtWidgets, QtTest
from qt_fishing import FishingWindow, PhonePreview, STYLE, traditional_text
from fisher.adb import Device, Frame
from fisher.formations_data import FormationGuide
from fisher.project import VERSION
from adb_app import PHONE_DEFAULTS
import numpy as np

class QtLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.guide = FormationGuide()
        # The Windows offscreen plugin does not enumerate installed fonts.
        if os.name == 'nt' and not QtGui.QFontDatabase.families():
            for name in ('msjh.ttc', 'msjhbd.ttc', 'segoeui.ttf', 'segoeuib.ttf'):
                QtGui.QFontDatabase.addApplicationFont(str(Path(os.environ['WINDIR']) / 'Fonts' / name))
    def setUp(self):
        self.real_refresh=FishingWindow.refresh
        self.refresh=patch.object(FishingWindow,'refresh',lambda _:None);self.refresh.start()
        self.temp=tempfile.TemporaryDirectory();self.w=FishingWindow('fishing');self.w.settings_path=Path(self.temp.name)/'settings.json';self.w.language_path=Path(self.temp.name)/'ui.json';self.w.show();QtTest.QTest.qWait(950)
    def tearDown(self):
        self.w.close();self.app.processEvents();self.refresh.stop();self.temp.cleanup()
    def test_width_and_aspect_control_layout_and_keep_actions_reachable(self):
        for width,height,vertical in ((1250,900,False),(900,700,False),(700,650,False),(700,850,True),(900,1100,True)):
            with self.subTest(width=width,height=height):
                self.w.resize(width,height);QtTest.QTest.qWait(60)
                actual=self.w.body.direction()==QtWidgets.QBoxLayout.Direction.TopToBottom
                self.assertEqual(actual,vertical)
                self.assertEqual(self.w.compact_controls.isVisible(),vertical)
                if vertical:
                    self.assertLessEqual(self.w.left.height(),self.w.body_scroll.viewport().height())
        self.assertEqual((self.w.minimumWidth(),self.w.minimumHeight()),(680,600))
        self.assertEqual((self.w.maximumWidth(),self.w.maximumHeight()),(3840,2160))
    def test_title_bar_is_single_line_and_centered_at_minimum_width(self):
        labels = (self.w.title_brand, self.w.title_version, self.w.title_subtitle, self.w.title_transport)
        for width in (self.w.minimumWidth(), 1180):
            self.w.resize(width, 750)
            for language in ('zh_TW', 'en', 'ja', 'ko'):
                with self.subTest(language=language, width=width):
                    self.w.set_language(language, persist=False)
                    self.app.processEvents()
                    self.assertEqual(self.w.title_version.text(), f'v{VERSION}')
                    self.assertGreaterEqual(self.w.title_layout.geometry().height(), 40)
                    self.assertEqual(self.w.max_button.visibleRegion().boundingRect(), self.w.max_button.rect())
                    if width == 1180:
                        self.assertTrue(self.w.title_subtitle.isVisible())
                    visible = [label for label in labels if label.isVisible()]
                    self.assertTrue(all(label in visible for label in (self.w.title_brand, self.w.title_version, self.w.title_transport)))
                    title_labels = [label for label in visible if label is not self.w.title_transport]
                    bottoms = [label.geometry().bottom() for label in title_labels]
                    self.assertLessEqual(max(bottoms)-min(bottoms), 1)
                    self.assertEqual(self.w.title_version.contentsMargins().bottom(), 5)
                    self.assertEqual(self.w.title_subtitle.contentsMargins().bottom(), 5)
                    self.assertLessEqual(abs(self.w.title_transport.geometry().center().y()
                                             - self.w.max_button.geometry().center().y()), 1)
                    for label in visible:
                        self.assertFalse(label.wordWrap())
                        self.assertGreaterEqual(label.width(), label.sizeHint().width())

    def test_default_size_shows_actions_and_graphical_settings_without_scrolling(self):
        self.w.resize(1180,900);QtTest.QTest.qWait(100)
        self.assertEqual(self.w.right_scroll.verticalScrollBar().maximum(),0)
        for widget in (self.w.advanced_toggle,self.w.start_btn,self.w.pause_btn):
            self.assertTrue(widget.isVisible())
            self.assertLess(widget.mapTo(self.w,widget.rect().bottomRight()).y(),self.w.height())
        self.assertFalse(self.w.findChildren(QtWidgets.QDoubleSpinBox))
        with patch('qt_fishing.VisualSettingsDialog') as factory:
            factory.return_value.exec.return_value=QtWidgets.QDialog.DialogCode.Rejected
            self.w.advanced_toggle.click()
            factory.assert_called_once()

    def test_maximize_and_restore_preserves_geometry_and_limits(self):
        self.w.resize(900,700);QtTest.QTest.qWait(50)
        before=QtCore.QRect(self.w.geometry());self.w.toggle_maximize();QtTest.QTest.qWait(50)
        self.assertTrue(self.w.window_expanded)
        self.assertLessEqual(self.w.width(),3840);self.assertLessEqual(self.w.height(),2160)
        self.w.toggle_maximize();QtTest.QTest.qWait(50)
        self.assertFalse(self.w.window_expanded)
        self.assertEqual(self.w.geometry(),before)
    def test_preview_zoom_can_be_opened_by_keyboard(self):
        image=QtGui.QImage(360,800,QtGui.QImage.Format.Format_RGB32);image.fill(QtGui.QColor('blue'))
        self.w.preview_label.setImage(image);self.w.preview_label.setFocus()
        QtTest.QTest.keyClick(self.w.preview_label,QtCore.Qt.Key.Key_Return)
        self.assertIsNotNone(self.w.zoom_dialog)
        self.assertEqual(self.w.zoom_preview.image.size(),image.size())
        self.w.zoom_dialog.close();self.app.processEvents()
        self.assertIsNone(self.w.zoom_dialog)
    def test_connection_waits_for_stream_and_does_not_bind_to_launcher(self):
        self.w.selected_device = 'fixture'
        self.w.devices = [Device('fixture', 'device')]
        self.w.update_device_items()
        self.w.ffmpeg_path = 'custom-ffmpeg'
        self.w.pending_start = True
        with patch('qt_fishing.Adb') as adb, patch('qt_fishing.PhoneRunner') as factory, \
                patch('qt_fishing.shutil.which', return_value='custom-ffmpeg'), \
                patch.object(self.w, 'background', side_effect=lambda work, done: done(work())):
            adb.return_value.capture.return_value = Mock(image=np.zeros((800, 360, 3), dtype=np.uint8))
            runner = factory.return_value
            runner.ready.is_set.return_value = False
            runner.active.is_set.return_value = False
            runner.session_started.is_set.return_value = False
            self.w.connect_device()
            adb.return_value.foreground.assert_not_called()
            self.assertEqual(factory.call_args.args[3:], ((800, 360),))
            self.assertEqual(factory.call_args.kwargs, {'ffmpeg': 'custom-ffmpeg'})
            self.assertFalse(self.w.start_btn.isEnabled())
            self.assertEqual(self.w.headline.text(), self.w.tr('等待手機畫面'))
            runner.arm.assert_not_called()
            runner.messages.empty.side_effect = [False, True]
            runner.messages.get_nowait.return_value = {
                'status': '畫面已就緒，可以開始釣魚。', 'state': '', 'reason': '', 'image': None,
                'fps': 0, 'age_ms': 0, 'casts': 0, 'results': 0,
            }
            runner.ready.is_set.return_value = True
            self.w.poll()
            runner.arm.assert_called_once_with(False)
            self.assertTrue(self.w.start_btn.isEnabled())
            self.w.runner = None

    def test_connection_tools_apply_ffmpeg_path_without_reopening(self):
        path = Path(self.temp.name) / 'ffmpeg.exe'
        path.touch()
        label = self.w.label('')
        self.w.set_tool_path('ffmpeg_path', str(path), label)
        self.assertEqual(self.w.ffmpeg_path, str(path))
        saved = json.loads(self.w.language_path.read_text(encoding='utf-8'))
        self.assertEqual(saved['ffmpeg_path'], str(path))
        with patch('qt_fishing.shutil.which', side_effect=['adb.exe', str(path)]), \
                patch('qt_fishing.subprocess.run') as probe, patch.object(self.w, 'refresh') as refresh, \
                patch.object(self.w, 'background', side_effect=lambda work, done: done(work())):
            self.w.retry_connection(Mock())
            self.assertEqual([call.args[0] for call in probe.call_args_list],
                             [['adb.exe', 'version'], [str(path), '-version']])
            refresh.assert_called_once_with()

    def test_startup_capture_retries_transient_disconnect_for_selected_device(self):
        self.w.selected_device = 'fixture'
        self.w.devices = [Device('fixture', 'device')]
        self.w.update_device_items()
        with patch('qt_fishing.Adb') as adb, patch('qt_fishing.PhoneRunner') as factory, \
                patch('qt_fishing.shutil.which', return_value='ffmpeg'), \
                patch('qt_fishing.time.sleep'), \
                patch.object(self.w, 'background', side_effect=lambda work, done: done(work())):
            adb.return_value.capture.side_effect = [OSError('device offline'),
                Mock(image=np.zeros((800, 360, 3), dtype=np.uint8))]
            self.w.connect_device()
            self.assertEqual(adb.return_value.capture.call_count, 2)
            self.assertEqual(factory.call_args.args[1], 'fixture')
            self.assertEqual(self.w.preferred_device, 'fixture')
            self.w.runner = None

    def test_startup_capture_limits_timeout_retries(self):
        self.w.selected_device = 'phone'
        self.w.devices = [Device('phone', 'device')]
        self.w.update_device_items()
        with (patch('qt_fishing.Adb') as adb,
              patch('qt_fishing.shutil.which', return_value='ffmpeg'),
              patch('qt_fishing.time.sleep') as sleep,
              patch.object(self.w, 'background', side_effect=lambda work, done: done(work()))):
            adb.return_value.capture.side_effect = OSError('ADB 回應逾時')
            with self.assertRaises(OSError):
                self.w.connect_device()
            self.assertEqual(adb.return_value.capture.call_count, 2)
            adb.return_value.capture.assert_called_with(timeout=2)
            sleep.assert_called_once_with(.3)

    def test_remembers_selected_device_during_discovery_loss_without_switching_to_another(self):
        self.w.preferred_device = self.w.selected_device = 'phone'
        with patch('qt_fishing.shutil.which', return_value='adb.exe'), patch('qt_fishing.Adb.devices') as devices, \
                patch.object(self.w, 'background', side_effect=lambda work, done: done(work())), \
                patch.object(self.w, 'connect_device') as connect:
            devices.return_value = [Device('emulator', 'device')]
            self.real_refresh(self.w)
            self.assertIsNone(self.w.selected_device)
            self.assertEqual(self.w.preferred_device, 'phone')
            self.assertEqual(self.w.headline.text(), '等待上次選擇的手機重新連線')
            connect.assert_not_called()
            devices.return_value = [Device('emulator', 'device'), Device('phone', 'device')]
            self.real_refresh(self.w)
            self.assertEqual(self.w.selected_device, 'phone')
            connect.assert_called_once_with()

    def test_fatal_runner_message_is_not_overwritten_by_a_later_status(self):
        runner = self.raw_preview_runner(None)
        runner.messages.put({'error': 'stream failed', 'fatal': True})
        runner.messages.put({'status': 'ready', 'state': '', 'reason': '', 'image': None,
                             'fps': 0., 'age_ms': 0., 'casts': 0, 'results': 0})
        self.w.runner = runner
        self.w.poll()
        self.assertIsNone(self.w.runner)
        self.assertIn('stream failed', self.w.detail.text())

    def test_start_arms_fishing_not_observation(self):
        runner=Mock();runner.active.is_set.return_value=False;runner.session_started.is_set.return_value=False;runner.settings=self.w.settings();self.w.runner=runner
        with patch.object(self.w,'save',return_value=runner.settings):self.w.start()
        runner.arm.assert_called_once_with(False);self.w.runner=None
    def test_resume_keeps_pending_settings_for_next_session(self):
        runner=Mock();runner.active.is_set.return_value=False;runner.session_started.is_set.return_value=True;self.w.runner=runner
        with patch.object(self.w,'save') as save:self.w.start()
        save.assert_not_called();runner.arm.assert_called_once_with(False);self.w.runner=None
    def test_action_buttons_reflect_runner_state(self):
        self.assertFalse(self.w.start_btn.isEnabled());self.assertFalse(self.w.pause_btn.isEnabled())
        runner=Mock();runner.active.is_set.return_value=False;runner.session_started.is_set.return_value=False;self.w.runner=runner;self.w.update_action_buttons()
        self.assertTrue(self.w.start_btn.isEnabled());self.assertFalse(self.w.pause_btn.isEnabled());self.assertEqual(self.w.start_btn.text(),'開始釣魚')
        runner.active.is_set.return_value=True;runner.session_started.is_set.return_value=True;self.w.update_action_buttons()
        self.assertTrue(self.w.start_btn.isEnabled());self.assertEqual(self.w.start_btn.text(),'暫停釣魚');self.assertTrue(self.w.pause_btn.isEnabled())
        runner.active.is_set.return_value=False;self.w.update_action_buttons()
        self.assertEqual(self.w.start_btn.text(),'繼續釣魚');self.assertTrue(self.w.pause_btn.isEnabled());self.w.runner=None
    def test_space_toggles_and_end_is_separate(self):
        runner=Mock();runner.active.is_set.return_value=False;runner.session_started.is_set.return_value=False;runner.settings=self.w.settings();self.w.runner=runner
        with patch.object(self.w,'save',return_value=runner.settings):
            self.w.activateWindow();self.w.setFocus();QtTest.QTest.qWait(20)
            QtTest.QTest.keyClick(self.w,QtCore.Qt.Key.Key_Space);self.app.processEvents()
            runner.arm.assert_called_once_with(False)
            runner.active.is_set.return_value=True;QtTest.QTest.keyClick(self.w,QtCore.Qt.Key.Key_Space);self.app.processEvents()
            runner.pause.assert_called_once_with()
            self.w.end();runner.end.assert_called_once_with()
        self.w.runner=None
    def test_modes_are_parallel_and_switch_stops_existing_session(self):
        runner=Mock();runner.active.is_set.return_value=True;runner.session_started.is_set.return_value=True
        self.w.runner=runner
        with patch.object(self.w,'connect_device') as connect:
            self.w.switch_mode('ruins')
        runner.close.assert_called_once_with();connect.assert_called_once_with()
        self.assertEqual(self.w.mode,'ruins');self.assertEqual(self.w.control_title.text(),'遺跡探險')
        self.assertEqual(self.w.stat_titles[1].text(),'已完成');self.assertFalse(self.w.advanced_toggle.isHidden())
        self.assertEqual(self.w.ruins_mode.objectName(),'modeSelected')
        self.w.runner=None;self.w.switch_mode('fishing')
        self.assertEqual(self.w.control_title.text(),'釣魚控制')
        self.assertFalse(self.w.advanced_toggle.isHidden())

    def test_main_stage_mode_uses_own_controls_and_persists_selection(self):
        self.w.switch_mode('formations')
        self.assertEqual(self.w.mode, 'formations')
        self.assertEqual(self.w.control_title.text(), '主線推關')
        self.assertEqual(self.w.stat_titles[1].text(), '已通關')
        self.assertEqual(self.w.formations_mode.objectName(), 'modeSelected')
        self.assertTrue(self.w.formations_source.isVisible())
        saved = json.loads(self.w.language_path.read_text(encoding='utf-8'))
        self.assertEqual(saved['activity'], 'formations')
        self.w.switch_mode('fishing')
        self.assertFalse(self.w.formations_source.isVisible())

    def test_main_stage_observation_arms_without_phone_input(self):
        self.w.switch_mode('formations')
        settings = self.w.settings()
        settings['formations_observe_only'] = True
        self.w.apply_settings(settings)
        runner = Mock()
        runner.active.is_set.return_value = False
        runner.session_started.is_set.return_value = False
        runner.ready.is_set.return_value = True
        runner.settings = self.w.settings()
        self.w.runner = runner
        with patch.object(self.w, 'save', return_value=runner.settings):
            self.w.start()
        runner.arm.assert_called_once_with(True)
        self.w.runner = None

    def raw_preview_frame(self, color, sequence=1, age=.02):
        image = np.full((400, 180, 3), color, dtype=np.uint8)
        now = time.perf_counter()
        return Frame(image, now - age, now, .001, sequence)

    def raw_preview_runner(self, frame):
        runner = Mock()
        runner.messages = queue.SimpleQueue()
        runner.capture = Mock()
        runner.capture.stop.is_set.return_value = False
        runner.capture.error = None
        runner.settings = self.w.settings()
        runner.stop.is_set.return_value = False
        runner.active.is_set.return_value = False
        runner.ready.is_set.return_value = True
        runner.session_started.is_set.return_value = False
        runner.preview_snapshot.return_value = frame
        return runner

    def test_main_stage_preview_advances_while_busy_worker_has_no_messages(self):
        self.w.switch_mode('formations')
        first = self.raw_preview_frame((0, 0, 255))
        runner = self.raw_preview_runner(first)
        self.w.runner = runner
        self.w.poll()
        self.assertTrue(runner.messages.empty())
        self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('red'))
        first_id = self.w.preview_label.frame_id
        second = self.raw_preview_frame((255, 0, 0), sequence=2)
        runner.preview_snapshot.return_value = second
        self.w.poll()
        self.assertEqual(self.w.preview_label.frame_id, first_id + 1)
        self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('blue'))
        self.w.poll()
        self.assertEqual(self.w.preview_label.frame_id, first_id + 1)
        runner.arm.assert_not_called()
        runner.ready.set.assert_not_called()
        self.w.runner = None

    def test_main_stage_status_image_cannot_overwrite_newer_raw_preview(self):
        self.w.switch_mode('formations')
        self.w.set_language('en', persist=False)
        frame = self.raw_preview_frame((255, 0, 0))
        runner = self.raw_preview_runner(frame)
        status = dict(status='自動推關中', state='主線戰鬥', reason='', casts=1, results=0,
                      image=self.raw_preview_frame((0, 0, 255)).image, fps=2.5,
                      capture_fps=60., age_ms=9999., recognition_at=time.perf_counter())
        runner.messages.put(status)
        self.w.runner = runner
        self.w.poll()
        self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('blue'))
        self.assertIn('Recognition 2.5 fps', self.w.metrics.text())
        self.assertNotIn('9999', self.w.metrics.text())
        runner.messages.put(dict(status, recognition_at=time.perf_counter() - 1.))
        self.w.poll()
        self.assertIn('Recognition 0.0 fps', self.w.metrics.text())
        self.w.runner = None

    def test_main_stage_preview_rejects_disabled_stale_and_stopped_frames(self):
        self.w.switch_mode('formations')
        runner = self.raw_preview_runner(self.raw_preview_frame((0, 0, 255)))
        self.w.runner = runner
        self.w.poll()
        self.w.preview.setChecked(False)
        runner.preview_snapshot.reset_mock()
        self.w.poll()
        runner.preview_snapshot.assert_not_called()
        self.assertTrue(self.w.preview_label.image.isNull())
        self.w.preview.setChecked(True)
        runner.preview_snapshot.return_value = self.raw_preview_frame((255, 0, 0), sequence=2, age=5.)
        self.w.poll()
        self.assertTrue(self.w.preview_label.image.isNull())
        runner.preview_snapshot.return_value = self.raw_preview_frame((255, 0, 0), sequence=3)
        self.w.poll()
        self.assertFalse(self.w.preview_label.image.isNull())
        runner.stop.is_set.return_value = True
        self.w.poll()
        self.assertTrue(self.w.preview_label.image.isNull())
        runner.stop.is_set.return_value = False
        runner.capture.stop.is_set.return_value = True
        self.w.poll()
        self.assertTrue(self.w.preview_label.image.isNull())
        runner.capture.stop.is_set.return_value = False
        runner.capture.error = 'decoder stopped'
        self.w.poll()
        self.assertTrue(self.w.preview_label.image.isNull())
        self.w.runner = None

    def test_main_stage_preview_sequence_reset_on_new_capture_and_session(self):
        self.w.switch_mode('formations')
        first = self.raw_preview_frame((0, 0, 255))
        runner = self.raw_preview_runner(first)
        self.w.runner = runner
        self.w.poll()
        runner.capture = Mock()
        runner.capture.stop.is_set.return_value = False
        runner.capture.error = None
        runner.preview_snapshot.return_value = Frame(
            self.raw_preview_frame((255, 0, 0)).image,
            first.captured_at, first.received_at, first.duration, first.sequence)
        self.w.poll()
        self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('blue'))
        replacement = self.raw_preview_runner(Frame(
            self.raw_preview_frame((0, 255, 0)).image,
            first.captured_at, first.received_at, first.duration, first.sequence))
        replacement.capture = runner.capture
        self.w.runner = replacement
        self.w.poll()
        self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('lime'))
        self.w.disconnect()
        replacement.preview_snapshot.reset_mock()
        self.w.poll()
        replacement.preview_snapshot.assert_not_called()
        self.assertTrue(self.w.preview_label.image.isNull())

    def test_other_activities_keep_worker_annotated_preview(self):
        for mode in ('fishing', 'ruins'):
            with self.subTest(mode=mode):
                self.w.switch_mode(mode)
                runner = self.raw_preview_runner(self.raw_preview_frame((255, 0, 0)))
                annotated = self.raw_preview_frame((0, 0, 255)).image
                runner.messages.put(dict(status='已暫停', state='', reason='',
                                         casts=0, results=0, image=annotated,
                                         fps=1., age_ms=7., capture_fps=60.))
                self.w.runner = runner
                self.w.poll()
                runner.preview_snapshot.assert_not_called()
                self.assertEqual(self.w.preview_label.image.pixelColor(90, 200), QtGui.QColor('red'))
                self.w.runner = None

    def test_main_stage_settings_keep_fishing_geometry_and_enable_limits(self):
        self.w.switch_mode('formations')
        before = self.w.settings()
        dialog, observe, continuous, fields, humanize = self.w.formations_settings_dialog()
        self.assertFalse(observe.isChecked())
        self.assertEqual(humanize.isChecked(), before['humanize'])
        continuous.setChecked(False)
        self.assertTrue(fields['max_casts'].isEnabled())
        self.assertTrue(fields['max_session_minutes'].isEnabled())
        self.assertNotIn('formations_retry_limit', fields)
        dialog.reject()
        dialog.deleteLater()
        self.assertEqual(self.w.settings(), before)

    def test_main_stage_human_drag_setting_saves_without_changing_geometry(self):
        self.w.switch_mode('formations')
        before = self.w.settings()
        dialog, observe, continuous, fields, humanize = self.w.formations_settings_dialog()
        humanize.setChecked(False)
        with patch.object(self.w, 'formations_settings_dialog',
                          return_value=(dialog, observe, continuous, fields, humanize)), \
                patch.object(dialog, 'exec', return_value=QtWidgets.QDialog.DialogCode.Accepted):
            self.w.open_formations_settings()
        after = self.w.settings()
        self.assertFalse(after['humanize'])
        for key in ('crop', 'tap_x', 'tap_y', 'ruins_points'):
            self.assertEqual(after[key], before[key])
        saved = json.loads(self.w.settings_path.read_text(encoding='utf-8'))
        self.assertFalse(saved['humanize'])

    def test_main_stage_mode_translates_at_compact_width(self):
        self.w.switch_mode('formations')
        self.w.resize(700, 650)
        for language in ('en', 'ja', 'ko'):
            self.w.set_language(language, persist=False)
            self.app.processEvents()
            self.assertNotIn('主線', self.w.control_title.text())
            self.assertLessEqual(self.w.formations_mode.width(), self.w.right_scroll.viewport().width())
            self.assertNotIn('開始推關', self.w.start_btn.text())
            self.assertTrue(self.w.compact_controls.isVisible())
        self.w.set_language('zh_TW', persist=False)

    def test_three_activity_buttons_share_one_row_in_all_locales(self):
        self.w.setStyleSheet(STYLE)
        self.w.switch_mode('formations')
        buttons = (self.w.fishing_mode, self.w.ruins_mode, self.w.formations_mode)
        for width in (700, 1180):
            self.w.resize(width, 650 if width == 700 else 900)
            for language in ('zh_TW', 'en', 'ja', 'ko'):
                with self.subTest(width=width, language=language):
                    self.w.set_language(language, persist=False)
                    self.app.processEvents()
                    self.assertEqual(len({button.geometry().y() for button in buttons}), 1)
                    for button in buttons:
                        self.assertGreaterEqual(button.width(), button.fontMetrics().horizontalAdvance(button.text()) + 12)
                    self.assertLessEqual(buttons[-1].geometry().right(),
                                         self.w.right_scroll.widget().width())

    def formation_details(self, *, current=False, waiting=False):
        details = self.guide.formation_details(
            27, 11, observed_forms={'punchimp': 'punchimp'},
            verified_placements={'punchimp': {'row': 1, 'column': 1, 'form': 'punchimp'}},
            applied_stage=(27, 11) if current else (27, 9))
        details['verification_current'] = current
        details['waiting_for_manual'] = waiting
        return details

    def test_guide_popup_contains_only_large_reference_sprites_and_accessible_details(self):
        self.w.switch_mode('formations')
        self.w.update_formation_details(self.formation_details())
        self.assertIsNone(self.w.formation_board)
        self.w.formation_info.click()
        dialog, board = self.w.formation_dialog, self.w.formation_board
        self.assertEqual(dialog.width(), dialog.height())
        self.assertGreaterEqual(dialog.width(), 500)
        self.assertEqual(len(board.cells), 5)
        self.assertTrue(all(len(row) == 5 for row in board.cells))
        self.assertEqual(sum(cell.data is not None for row in board.cells for cell in row), 15)
        self.assertFalse(dialog.findChildren(QtWidgets.QLabel))
        self.assertFalse(dialog.findChildren(QtWidgets.QPushButton))
        self.assertTrue(all(not cell.text() for row in board.cells for cell in row))
        cell = board.cells[1][1]
        self.assertGreaterEqual(cell.width(), 90)
        self.assertEqual((cell.data['guide_form'], cell.data['owned_form']), ('rockwu', 'punchimp'))
        self.assertFalse(cell.guide_icon.isNull())
        self.assertEqual(cell.toolTip(), '')
        expected = QtGui.QIcon(cell.data['guide_icon_path']).pixmap(96, 96).toImage()
        self.assertEqual(cell.guide_icon.pixmap(96, 96).toImage(), expected)
        self.assertIn('Rockwu', cell.accessibleName())
        self.assertIn('Punchimp', cell.accessibleName())
        self.assertIn('第 3 型態', cell.accessibleName())
        self.assertIn('第 1 型態', cell.accessibleName())
        self.assertIn('27-9', cell.accessibleName())
        self.assertIn('不代表目前站位', cell.accessibleName())
        cell.click()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(cell.fill_color.name(), '#ead7d5')
        details = self.formation_details()
        details['grid'][1][1]['tier_relation'] = 'higher'
        self.w.update_formation_details(details)
        self.assertEqual(cell.fill_color.name(), '#c4dbcc')
        self.assertEqual(board.cells[0][0].fill_color.name(), '#ebf8e8')
        self.assertEqual(board.cells[0][1].fill_color.name(), '#def5de')

    def test_snowcub_guide_icon_has_transparent_background(self):
        from fisher.formations_widgets import _guide_icon
        for form in ('snowcub', 'polarpaw'):
            with self.subTest(form=form):
                icon = _guide_icon(self.guide.form_details(form)['icon_path'], form)
                image = icon.pixmap(200, 200).toImage()
                self.assertEqual(image.pixelColor(15, 35).alpha(), 0)
                self.assertGreater(image.pixelColor(100, 100).alpha(), 0)

    def test_two_guide_boards_display_side_by_side_with_confirmed_failures(self):
        self.w.switch_mode('formations')
        primary = self.guide.formation_details(35, 44)
        alternative = self.guide.formation_details(35, 44, formation=self.guide.get_alternative(35, 44))
        primary['failed'] = True
        alternative['failed'] = False
        details = dict(primary, variants=[primary, alternative], selected_variant=0)
        self.w.update_formation_details(details)
        self.w.formation_info.click()
        dialog = self.w.formation_dialog
        self.assertEqual(len(dialog.headings), 2)
        self.assertTrue(dialog.headings[0].failed)
        self.assertFalse(dialog.headings[1].failed)
        self.assertEqual(dialog.board.cells[1][1].data['family'], 'voltkit')
        self.assertEqual(dialog.second_board.cells[1][0].data['family'], 'pyropup')
        self.assertLess(dialog.board.mapTo(dialog, QtCore.QPoint()).x(),
                        dialog.second_board.mapTo(dialog, QtCore.QPoint()).x())
        self.w.update_formation_details(dict(details, verification_current=True))
        self.assertEqual(dialog.second_board.cells[1][0].data['family'], 'pyropup')

    def test_three_guide_boards_display_simultaneously(self):
        self.w.switch_mode('formations')
        boards = [self.guide.get(35, 60), self.guide.get_alternative(35, 60),
                  self.guide.get_third(35, 60)]
        variants = [self.guide.formation_details(35, 60, formation=board)
                    for board in boards]
        variants[0]['failed'] = variants[1]['failed'] = True
        variants[2]['failed'] = False
        self.w.update_formation_details(dict(variants[0], variants=variants))
        self.w.formation_info.click()
        dialog = self.w.formation_dialog
        self.assertEqual([heading.failed for heading in dialog.headings], [True, True, False])
        self.assertEqual(dialog.extra_boards[1][2].cells[2][0].data['family'], 'voltfawn')
        self.assertLess(dialog.extra_boards[0][0].x(), dialog.extra_boards[1][0].x())

    def test_guide_source_opens_current_localized_chapter_instead_of_submission_evidence(self):
        self.w.switch_mode('formations')
        details = self.formation_details()
        details['source_url'] = 'https://discord.com/channels/evidence'
        self.w.update_formation_details(details)
        with patch('qt_fishing.QtGui.QDesktopServices.openUrl', return_value=True) as open_url:
            for language, prefix in (('zh_TW', '/zh-hant'), ('en', ''), ('ja', ''), ('ko', '/ko')):
                self.w.set_language(language, persist=False)
                self.w.formations_source.click()
                self.assertEqual(open_url.call_args.args[0].toString(),
                                 f'https://critterformations.com{prefix}/chapter/27/')
            details['stage'] = [28, 1]
            self.w.update_formation_details(details)
            self.w.formations_source.click()
            self.assertEqual(open_url.call_args.args[0].toString(),
                             'https://critterformations.com/ko/chapter/28/')
            self.w.update_formation_details(None, clear=True)
            self.w.open_formations_source()
            self.assertEqual(open_url.call_args.args[0].toString(), 'https://critterformations.com/')

    def test_manual_wait_is_annotated_without_ending_the_active_session(self):
        self.w.switch_mode('formations')
        details = self.formation_details(current=True, waiting=True)
        runner = self.raw_preview_runner(None)
        runner.active.is_set.return_value = True
        runner.session_started.is_set.return_value = True
        runner.messages.put(dict(status='自動推關中', state='主線佈陣', reason='',
                                 casts=2, results=4, image=None, fps=1., age_ms=20.,
                                 formation_details=details,
                                 session_stats=dict(start_stage=[27, 5], current_stage=[27, 11],
                                                    cleared=6, elapsed_s=123.9, running=True,
                                                    waiting_for_manual=True)))
        self.w.runner = runner
        self.w.poll()
        self.w.formation_info.click()
        cell = self.w.formation_board.cells[1][1]
        self.assertIn('等待手動調整', cell.accessibleName())
        self.assertEqual(cell.fill_color.name(), '#ead7d5')
        self.assertEqual(self.w.compact_start.text(), '暫停推關')
        runner.end.assert_not_called()
        runner.pause.assert_not_called()
        details['waiting_for_manual'] = False
        self.w.update_formation_details(details)
        self.assertNotIn('等待手動調整', cell.accessibleName())
        self.assertEqual(cell.fill_color.name(), '#ead7d5')
        self.w.runner = None

    def test_guide_popup_is_non_modal_reuses_one_window_and_does_not_end_runner(self):
        self.w.switch_mode('formations')
        self.w.update_formation_details(self.formation_details(current=True, waiting=True))
        runner = self.raw_preview_runner(None)
        runner.active.is_set.return_value = True
        self.w.runner = runner
        self.w.formation_info.click()
        dialog = self.w.formation_dialog
        self.assertIsNotNone(dialog)
        self.assertFalse(dialog.isModal())
        self.assertIsNone(self.app.activeModalWidget())
        self.assertFalse(self.w.end_shortcut.isEnabled())
        self.w.formation_info.click()
        self.assertIs(self.w.formation_dialog, dialog)
        dialog.hide()
        self.assertTrue(self.w.end_shortcut.isEnabled())
        self.w.formation_info.click()
        self.assertIs(self.w.formation_dialog, dialog)
        self.assertTrue(dialog.isVisible())
        dialog.activateWindow()
        QtTest.QTest.qWait(30)
        QtTest.QTest.keyClick(dialog, QtCore.Qt.Key.Key_Escape)
        self.app.processEvents()
        self.assertIsNone(self.w.formation_dialog)
        self.assertTrue(self.w.end_shortcut.isEnabled())
        runner.pause.assert_not_called()
        runner.end.assert_not_called()
        runner.close.assert_not_called()
        self.w.update_formation_details(self.formation_details(current=True, waiting=False))
        self.w.formation_info.click()
        self.w.formation_board.cells[0][0].click()
        self.app.processEvents()
        self.assertIsNone(self.w.formation_dialog)
        self.w.formation_info.click()
        QtTest.QTest.mouseClick(self.w.formation_board, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(2, 2))
        self.app.processEvents()
        self.assertIsNone(self.w.formation_dialog)
        runner.end.assert_not_called()
        self.w.runner = None

    def test_manual_wait_click_enqueues_selected_formation(self):
        self.w.switch_mode('formations')
        self.w.update_formation_details(self.formation_details(current=True, waiting=True))
        runner = self.raw_preview_runner(None)
        runner.commands = queue.Queue()
        self.w.runner = runner
        self.w.formation_info.click()
        self.w.formation_board.cells[0][0].click()
        self.assertEqual(runner.commands.get_nowait(), ('select_manual_formation', ((27, 11), 0)))
        self.w.formation_dialog.close()
        self.w.runner = None

    def test_manual_wait_heading_selects_its_formation(self):
        self.w.switch_mode('formations')
        variants = [self.guide.formation_details(35, 63),
                    self.guide.formation_details(35, 63, formation=self.guide.get_alternative(35, 63))]
        details = dict(variants[0], variants=variants, waiting_for_manual=True)
        self.w.update_formation_details(details)
        runner = self.raw_preview_runner(None)
        runner.commands = queue.Queue()
        self.w.runner = runner
        self.w.formation_info.click()
        QtTest.QTest.mouseClick(self.w.formation_dialog.headings[1], QtCore.Qt.MouseButton.LeftButton)
        self.assertEqual(runner.commands.get_nowait(), ('select_manual_formation', ((35, 63), 1)))
        self.w.formation_dialog.close()
        self.w.runner = None

    def test_manual_wait_hero_keeps_short_heading_and_full_instruction(self):
        self.w.switch_mode('formations')
        instruction = '等待手動調整佈陣；請在遊戲中開始戰鬥'
        self.w.show_status(instruction, '主線佈陣', instruction)
        self.assertEqual(self.w.headline.text(), '等待手動調整')
        # Real worker messages include the current stage in the reason.
        self.w.show_status(instruction, '主線佈陣', '27-11 · ' + instruction)
        self.assertIn('請在遊戲中開始戰鬥', self.w.detail.text())

    def test_four_main_stage_statistics_use_backend_stage_and_paused_elapsed(self):
        self.w.switch_mode('formations')
        stats = dict(start_stage=[27, 11], current_stage=[27, 15], cleared=4,
                     elapsed_s=123.9, running=False)
        self.w.update_session_stats(stats)
        values = self.w.formation_stats.values
        self.assertEqual([values[key].text() for key in ('start_stage', 'current_stage', 'cleared', 'elapsed_s')],
                         ['27-11', '27-15', '4', '00:02:03'])
        QtTest.QTest.qWait(40)
        self.assertEqual(values['elapsed_s'].text(), '00:02:03')
        self.assertFalse(self.w.stats.isVisible())
        self.assertTrue(self.w.formation_stats.isVisible())
        self.w.switch_mode('fishing')
        self.assertTrue(self.w.stats.isVisible())
        self.assertFalse(self.w.formation_stats.isVisible())
        self.assertIsNone(self.w.session_stats)

    def test_main_stage_guide_forecast_survives_transient_status_and_clears_on_mode_change(self):
        self.w.switch_mode('formations')
        coverage = dict(chapter=28, stage=20, total_stages=80, available_count=78,
                        missing_count=2, missing_ranges=[[31, 32]],
                        next_missing_stage=31, next_missing_range=[31, 32])
        runner = Mock()
        runner.messages = queue.SimpleQueue()
        runner.active.is_set.return_value = False
        runner.ready.is_set.return_value = True
        runner.session_started.is_set.return_value = False
        runner.messages.put(dict(status='自動推關中', state='主線戰鬥', reason='unstructured status',
                                 casts=0, results=0, image=None, fps=0, age_ms=0,
                                 guide_coverage=coverage))
        self.w.runner = runner
        self.w.poll()
        self.assertEqual(self.w.mode_summary.text(), '第 28 章攻略：78/80 關')
        forecast = '預計需手動處理：28-31（攻略未收錄）'
        self.assertEqual(self.w.guide_forecast.text(), forecast)
        self.assertIn('28-31–32', self.w.guide_forecast.toolTip())
        self.w.show_status('自動推關中', '主線戰鬥', '28-21 · 等待戰鬥結果')
        self.w.update_guide_coverage(None)
        self.assertEqual(self.w.guide_forecast.text(), forecast)
        self.w.runner = None
        self.w.switch_mode('fishing')
        self.assertIsNone(self.w.guide_coverage)
        self.assertFalse(self.w.guide_forecast.isVisible())

    def test_main_stage_guide_forecast_distinguishes_remaining_coverage_and_translates(self):
        self.w.switch_mode('formations')
        coverage = dict(chapter=28, stage=20, total_stages=80, available_count=78,
                        missing_count=2, missing_ranges=[[31, 32]],
                        next_missing_stage=31, next_missing_range=[31, 32])
        self.w.update_guide_coverage(coverage)
        for language in ('en', 'ja', 'ko'):
            self.w.set_language(language, persist=False)
            self.assertIn('78/80', self.w.mode_summary.text())
            self.assertIn('28-31', self.w.guide_forecast.text())
            self.assertNotIn('攻略未收錄', self.w.guide_forecast.text())
        self.w.set_language('zh_TW', persist=False)
        coverage.update(stage=40, next_missing_stage=None, next_missing_range=None)
        self.w.update_guide_coverage(coverage)
        self.assertEqual(self.w.guide_forecast.text(), '本章後續攻略完整')
        coverage.update(available_count=80, missing_count=0, missing_ranges=[])
        self.w.update_guide_coverage(coverage)
        self.assertEqual(self.w.guide_forecast.text(), '本章攻略完整')
        self.w.update_guide_coverage(None, clear=True)
        self.assertEqual(self.w.guide_forecast.text(), '等待辨識關卡，檢查本章攻略缺漏')



    def test_cancel_graphical_settings_keeps_connection_and_settings(self):
        before=self.w.settings();runner=Mock();runner.active.is_set.return_value=True
        runner.capture.snapshot.return_value=(type('Frame',(),{'image':np.zeros((800,360,3),dtype=np.uint8)})(),None);self.w.runner=runner
        with patch('qt_fishing.VisualSettingsDialog') as dialog:
            dialog.return_value.exec.return_value=QtWidgets.QDialog.DialogCode.Rejected
            self.w.open_settings()
        self.assertIs(self.w.runner,runner);runner.close.assert_not_called();runner.pause.assert_not_called()
        self.assertEqual(self.w.settings(),before);self.w.runner=None

    def test_graphical_settings_apply_and_persist_both_ruins_thresholds(self):
        self.w.switch_mode('ruins');settings=self.w.settings()
        settings['ruins_normal_threshold']=55;settings['ruins_red_threshold']=25
        with patch('qt_fishing.VisualSettingsDialog') as dialog:
            dialog.return_value.exec.return_value=QtWidgets.QDialog.DialogCode.Accepted
            dialog.return_value.result_settings.return_value=settings
            dialog.return_value.reset_device_calibration=False
            self.w.open_settings()
        self.assertEqual(self.w.settings()['ruins_normal_threshold'],55)
        self.assertEqual(self.w.settings()['ruins_red_threshold'],25)
        self.assertEqual(json.loads(self.w.settings_path.read_text(encoding='utf-8'))['ruins_red_threshold'],25)
        self.assertIn('55%',self.w.mode_summary.text());self.assertIn('25%',self.w.mode_summary.text())

    def test_live_mode_switch_reconfigures_without_closing_or_resetting_session(self):
        runner=Mock();runner.active.is_set.return_value=True;runner.session_started.is_set.return_value=True
        runner.capture.snapshot.return_value=(type('Frame',(),{'image':np.zeros((800,360,3),dtype=np.uint8)})(),None)
        self.w.runner=runner;settings=self.w.settings();settings['layout_mode']='manual'
        with patch('qt_fishing.VisualSettingsDialog') as dialog:
            dialog.return_value.exec.return_value=QtWidgets.QDialog.DialogCode.Accepted
            dialog.return_value.result_settings.return_value=settings
            dialog.return_value.reset_device_calibration=False
            self.w.open_settings()
        runner.reconfigure.assert_called_once()
        self.assertEqual(runner.reconfigure.call_args.args[0]['layout_mode'],'manual')
        runner.close.assert_not_called();runner.pause.assert_not_called();runner.end.assert_not_called()
        self.w.runner=None

    def test_language_switch_translates_live_status_without_changing_decision(self):
        self.w.switch_mode('ruins')
        self.w.show_status('自動探險中','遭遇首領','紅色寶藏 · 勝率 30% + 8% = 38% · 戰鬥（門檻 30%）')
        for lang in ('en','ja','ko'):
            self.w.set_language(lang,persist=False)
            self.assertNotIn('紅色寶藏',self.w.detail.text())
            self.assertIn('38%',self.w.detail.text())
        self.w.set_language('zh_TW',persist=False)
        self.assertIn('紅色寶藏',self.w.detail.text())

    def test_language_preference_persists_without_modifying_activity_settings(self):
        before=self.w.settings();self.w.set_language('ko')
        self.assertEqual(json.loads(self.w.language_path.read_text(encoding='utf-8'))['language'],'ko')
        self.assertEqual(self.w.settings(),before)

    @unittest.skipUnless(os.name=='nt','uses Windows Traditional Chinese locale mapping')
    def test_runtime_messages_are_traditional(self):
        self.assertEqual(traditional_text('等待鱼上钩 · 画面未确认，已暂停'),'等待魚上鉤 · 畫面未確認，已暫停')
    def test_auto_connect_only_one_authorized_device(self):
        with (patch('qt_fishing.shutil.which', return_value='adb.exe'),
              patch('qt_fishing.Adb.devices') as devices,
              patch.object(self.w, 'background', side_effect=lambda work, done: done(work())),
              patch.object(self.w, 'connect_device') as connect):
            devices.return_value = [Device('one', 'device')]
            self.real_refresh(self.w)
            connect.assert_called_once_with()
            connect.reset_mock()
            devices.return_value.append(Device('two', 'device'))
            self.real_refresh(self.w)
            connect.assert_not_called()
            self.w.auto_connect = False
            devices.return_value = [Device('one', 'device')]
            self.real_refresh(self.w)
            connect.assert_not_called()

    def test_cancel_ignores_late_capture_even_during_new_attempt(self):
        epoch = self.w.connection_epoch
        self.w.disconnect()
        self.w.busy = True
        done = Mock()
        self.w.q.put((epoch, done, Mock(), None))
        self.w.poll()
        done.assert_not_called()
        self.assertTrue(self.w.busy)
        self.assertFalse(self.w.auto_connect)

    def test_mode_change_during_capture_uses_latest_mode_without_starting(self):
        self.w.devices = [Device('phone', 'device')]
        self.w.selected_device = 'phone'
        self.w.update_device_items()
        self.w.pending_start = True
        with (patch.object(self.w, 'background') as background,
              patch('qt_fishing.shutil.which', return_value='ffmpeg'),
              patch('qt_fishing.RuinsRunner') as factory):
            self.w.connect_device()
            self.w.busy = True
            self.w.switch_mode('ruins')
            self.w.busy = False
            background.call_args.args[1](Mock(image=np.zeros((800, 360, 3), dtype=np.uint8)))
            factory.return_value.start.assert_called_once()
            factory.return_value.arm.assert_not_called()
            self.assertFalse(self.w.pending_start)
            self.w.runner = None

    def test_ready_mode_switch_reuses_display_without_second_screenshot(self):
        previous = Mock(shape=(2670, 1200))
        previous.adb.serial = self.w.selected_device = 'phone'
        previous.ready.is_set.return_value = True
        self.w.runner = previous
        with patch('qt_fishing.RuinsRunner') as factory, patch('qt_fishing.Adb') as adb:
            self.w.switch_mode('ruins')
            previous.close.assert_called_once()
            adb.assert_not_called()
            self.assertEqual(factory.call_args.args[3], (2670, 1200))
            factory.return_value.arm.assert_not_called()
            self.w.runner = None

    def test_discovery_retries_even_if_old_device_list_was_authorized(self):
        self.w.devices=[type('Device',(),{'state':'device'})()]
        with patch.object(self.w,'refresh') as refresh:
            self.w.scan_if_needed();refresh.assert_called_once_with()
            refresh.reset_mock();self.w.auto_connect=False;self.w.scan_if_needed();refresh.assert_not_called()
    def test_device_selector_distinguishes_transports_and_refresh(self):
        self.w.devices = [Device('7a0a36cc', 'device', 'model:24129PN74G'),
                          Device('192.168.31.170:46671', 'device', 'model:24129PN74G'),
                          Device('emulator-5554', 'offline')]
        self.w.selected_device = '192.168.31.170:46671'
        self.w.update_device_items()
        usb = self.w.device.findData('7a0a36cc')
        wifi = self.w.device.findData('192.168.31.170:46671')
        emulator = self.w.device.findData('emulator-5554')
        self.assertIn('USB', self.w.device.itemText(usb))
        self.assertIn('Wi-Fi', self.w.device.itemText(wifi))
        self.assertIn('模擬器', self.w.device.itemText(emulator))
        self.assertFalse(self.w.device.itemIcon(usb).isNull())
        self.assertFalse(self.w.device.itemIcon(wifi).isNull())
        self.w.set_connected(True)
        self.assertIn('Wi-Fi', self.w.title_transport.text())
        self.assertFalse(self.w.refresh_btn.isEnabled())
        self.w.set_connected(False)
        self.assertEqual(self.w.title_transport.text(), 'ADB')
        self.assertTrue(self.w.refresh_btn.isEnabled())

    def test_refresh_reads_market_name_and_emulator_identity(self):
        devices = [Device('phone', 'device', 'model:24129PN74G'),
                   Device('127.0.0.1:5555', 'device', 'model:generic')]
        def properties(args, **kwargs):
            if args[1] == 'phone':
                return b'[ro.product.marketname]: [Xiaomi 15]\r\n'
            return b'[ro.hardware]: [ldplayer]\n'
        with (patch('qt_fishing.shutil.which', return_value='adb.exe'),
              patch('qt_fishing.Adb.devices', return_value=devices),
              patch('qt_fishing.Adb.call', side_effect=properties),
              patch.object(self.w, 'background', side_effect=lambda work, done: done(work()))):
            self.w.auto_connect = False
            self.real_refresh(self.w)
        self.assertIn('Xiaomi 15', self.w.device.itemText(self.w.device.findData('phone')))
        self.assertIn('雷電模擬器', self.w.device.itemText(self.w.device.findData('127.0.0.1:5555')))

    def test_device_names_prefer_market_name_and_keep_serial(self):
        self.w.devices = [Device('phone', 'device', 'model:24129PN74G')]
        self.w.device_names['phone'] = 'Xiaomi 15'
        self.w.selected_device = 'phone'
        self.w.update_device_items()
        text = self.w.device.itemText(self.w.device.findData('phone'))
        self.assertIn('Xiaomi 15', text)
        self.assertIn('phone', text)
        self.assertEqual(self.w.device.count(), 2)

    def test_close_fades_before_ending_the_session(self):
        runner = Mock()
        self.w.runner = runner
        with patch.object(self.w, 'motion_enabled', return_value=True):
            self.w.close()
            self.assertTrue(self.w.isVisible())
            self.assertEqual(self.w.fade_action, 'close')
            runner.close.assert_not_called()
            QtTest.QTest.qWait(250)
        self.assertFalse(self.w.isVisible())
        runner.close.assert_called_once_with()
        self.assertIsNone(self.w.runner)
    def test_close_dismisses_owned_usb_guide(self):
        self.w.show_usb_help()
        dialog = self.app.activeModalWidget()
        self.assertIsInstance(dialog, QtWidgets.QDialog)
        self.assertTrue(dialog.isVisible())
        self.w.close()
        self.assertIsNone(self.app.activeModalWidget())
        self.assertFalse(self.w.isVisible())
    def test_preview_retains_complete_device_image(self):
        image=QtGui.QImage(360,800,QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor('blue'));image.setPixelColor(180,0,QtGui.QColor('red'));image.setPixelColor(180,799,QtGui.QColor('green'))
        self.w.preview_label.setImage(image)
        self.assertEqual((self.w.preview_label.image.width(),self.w.preview_label.image.height()),(360,800))
        self.assertEqual(self.w.preview_label.image.pixelColor(180,0),QtGui.QColor('red'))
        self.assertEqual(self.w.preview_label.image.pixelColor(180,799),QtGui.QColor('green'))

    def test_narrow_empty_phone_preview_has_no_fragmented_placeholder(self):
        preview = PhonePreview()
        preview.setFixedSize(210, 180)
        preview.setText('Phone screen appears after connecting')
        preview.show()
        self.app.processEvents()
        rendered = preview.grab().toImage()
        center = rendered.rect().center()
        colors = {rendered.pixelColor(x, y).name()
                  for x in range(center.x() - 12, center.x() + 12)
                  for y in range(center.y() - 30, center.y() + 30)}
        self.assertEqual(colors, {'#242231'})
        preview.close()

if __name__=='__main__':unittest.main()
