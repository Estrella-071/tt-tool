# SPDX-License-Identifier: GPL-3.0-only
"""Offline pipe-protocol and lifecycle checks; no ADB device operations."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from fisher.adb import Adb
from fisher.config import ROOT
from fisher.gesture_transport import GestureTransport


REAL_POPEN = subprocess.Popen
FAKE_HELPER = r'''
import sys, threading, time
cancel = threading.Event()
running = None
print('READY 1', flush=True)
def gesture(number, duration):
    print('DOWN '+number, flush=True)
    aborted = cancel.wait(duration/1000)
    print(('CANCELLED' if aborted else 'OK')+' '+number+' '+str(duration), flush=True)
for line in sys.stdin:
    words = line.split()
    if words[0] == 'G':
        cancel.clear()
        running = threading.Thread(target=gesture, args=(words[1], int(words[2])))
        running.start()
    elif words[0] == 'C':
        cancel.set()
    elif words[0] == 'Q':
        cancel.set()
        if running is not None: running.join()
        print('BYE', flush=True)
        break
'''


class RecordingWriter:
    def __init__(self, stream, writes):
        self.stream, self.writes = stream, writes

    def write(self, data):
        self.writes.append(data.decode('ascii').strip())
        return self.stream.write(data)

    def flush(self):
        self.stream.flush()

    def close(self):
        self.stream.close()


class GestureTransportTests(unittest.TestCase):
    def setUp(self):
        self.digest = json.loads((ROOT / 'assets/gestures/manifest.json').read_text())['sha256']
        self.adb = Mock()
        self.adb.serial = 'explicit-test-device'
        self.adb.executable = 'fake-adb'
        self.adb.closed = threading.Event()
        self.adb._lock = threading.Lock()
        self.adb._processes = set()
        self.adb.call.return_value = (self.digest+'  cached.dex\n').encode('ascii')
        self.writes = []
        self.commands = []
        self.fake_script = FAKE_HELPER
        self.transport = GestureTransport(self.adb)

    def tearDown(self):
        self.transport.close()

    def helper(self, command, **kwargs):
        self.commands.append(command)
        process = REAL_POPEN([sys.executable, '-u', '-c', self.fake_script], **kwargs)
        process.stdin = RecordingWriter(process.stdin, self.writes)
        return process

    def test_cancel_before_input_never_deploys_or_starts_helper(self):
        self.assertFalse(self.transport.gesture(((10, 20), (30, 40)), cancel=lambda: True))
        self.adb.call.assert_not_called()
        self.assertIsNone(self.transport.process)

    def test_warm_helper_reuses_verified_cache_and_preserves_one_command_per_gesture(self):
        with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
            self.assertTrue(self.transport.gesture(((10, 20), (20, 25), (30, 40)), 100))
            self.assertTrue(self.transport.gesture(((30, 40), (40, 50)), 100))
        self.assertEqual(len(self.commands), 1)
        self.assertIn('explicit-test-device', self.commands[0])
        self.adb.call.assert_called_once()
        self.assertEqual(sum(line.startswith('G ') for line in self.writes), 2)

    def test_timed_tap_observes_down_ack_and_reuses_helper(self):
        with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
            self.assertTrue(self.transport.prepare())
            measured = self.transport.timed_tap(10, 20)
        self.assertIsInstance(measured, float)
        self.assertGreaterEqual(measured, 0)
        self.assertEqual(sum(line.startswith('G ') for line in self.writes), 1)

    def test_cancel_during_gesture_waits_for_touch_end_acknowledgement(self):
        cancelled = threading.Event()
        timer = threading.Timer(.12, cancelled.set)
        with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
            self.assertTrue(self.transport.prepare())
            timer.start()
            started = time.perf_counter()
            self.assertFalse(self.transport.gesture(((10, 20), (30, 40)), 1000, cancelled))
            self.assertLess(time.perf_counter()-started, .7)
        timer.join()
        self.assertIn('C', self.writes)
        self.assertEqual(sum(line.startswith('G ') for line in self.writes), 1)

    def test_prepare_has_no_touch_and_close_releases_stream_resources(self):
        with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
            self.assertTrue(self.transport.prepare())
            self.assertEqual(self.writes, [])
            process = self.transport.process
            self.transport.close()
        self.assertEqual(self.writes, ['Q'])
        self.assertIsNotNone(process.poll())
        self.assertFalse(self.adb._processes)
        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)

    @patch('fisher.adb.shutil.which', return_value='adb.exe')
    def test_explicit_prepare_renews_startup_cancelled_and_dead_helpers(self, _):
        adb = Adb(serial='explicit-test-device')
        adb.call = self.adb.call
        self.fake_script = 'import time; time.sleep(.2)\n'+FAKE_HELPER
        cancelled = threading.Event()
        timer = threading.Timer(.05, cancelled.set)
        try:
            with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
                timer.start()
                self.assertFalse(adb.prepare_gestures(cancelled))
                first = adb._gesture_transport
                self.assertTrue(first.stopping.is_set())
                self.assertTrue(adb.prepare_gestures())
                second = adb._gesture_transport
                self.assertIsNot(first, second)
                second.process.terminate()
                second.process.wait(timeout=2)
                self.assertTrue(adb.prepare_gestures())
                self.assertIsNot(second, adb._gesture_transport)
        finally:
            timer.join()
            adb.close()
        self.assertFalse(any(line.startswith('G ') for line in self.writes))

    def test_mismatched_remote_hash_is_pushed_then_verified_before_launch(self):
        self.adb.call.side_effect = [b'old-hash  cached.dex\n', b'pushed',
                                     (self.digest+'  cached.dex\n').encode('ascii')]
        with patch('fisher.gesture_transport.subprocess.Popen', side_effect=self.helper):
            self.assertTrue(self.transport.gesture(((10, 20), (30, 40)), 100))
        self.assertEqual([call.args[0][0] for call in self.adb.call.call_args_list],
                         ['shell', 'push', 'shell'])

    def test_invalid_paths_and_corrupt_local_asset_never_reach_device(self):
        for points in ((), ((10, 20),), ((float('nan'), 20), (30, 40)),
                       ((10, 20, 30), (30, 40))):
            with self.subTest(points=points), self.assertRaises(ValueError):
                self.transport.gesture(points)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / 'input-bridge.dex').write_bytes(b'changed')
            (path / 'manifest.json').write_text(json.dumps({'protocol': 1, 'sha256': 'wrong'}))
            with self.assertRaises(OSError):
                GestureTransport(self.adb, path).gesture(((10, 20), (30, 40)))
        self.adb.call.assert_not_called()

    def test_packaged_dex_matches_auditable_source_and_manifest(self):
        manifest = json.loads((ROOT / 'assets/gestures/manifest.json').read_text())
        dex = (ROOT / 'assets/gestures/input-bridge.dex').read_bytes()
        source = (ROOT / manifest['source']).read_bytes()
        self.assertTrue(dex.startswith(b'dex\n'))
        self.assertEqual(sha256(dex).hexdigest(), manifest['sha256'])
        self.assertEqual(sha256(source).hexdigest(), manifest['source_sha256'])

    @patch('fisher.adb.shutil.which', return_value='adb.exe')
    def test_adb_close_keeps_old_callers_and_closes_helper_gracefully(self, _):
        adb = Adb(serial='test')
        adb.close()
        self.assertTrue(adb.closed.is_set())
        adb = Adb(serial='test')
        helper = Mock()
        adb._gesture_transport = helper
        process = Mock()
        process.poll.return_value = None
        adb._processes.add(process)
        adb.close()
        helper.close.assert_called_once()
        process.kill.assert_called_once()


if __name__ == '__main__':
    unittest.main()
