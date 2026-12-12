# SPDX-License-Identifier: GPL-3.0-only
"""Versioned, lazy shell DEX transport for a single cancellable touch stream."""
from collections import deque
from hashlib import sha256
import json
import math
from pathlib import Path
import queue
import subprocess
import threading
import time

from .config import ROOT


def _cancelled(cancel):
    if cancel is None:
        return False
    return bool(cancel() if callable(cancel) else cancel.is_set())


class GestureTransport:
    def __init__(self, adb, assets=None):
        self.adb = adb
        self.assets = Path(assets or ROOT / 'assets/gestures')
        self.process = None
        self.responses = queue.Queue()
        self.stderr = deque(maxlen=20)
        self.write_lock = threading.Lock()
        self.stopping = threading.Event()
        self.sequence = 0
        self.readers = []

    def _send(self, line):
        with self.write_lock:
            process = self.process
            if process is None or process.poll() is not None:
                raise OSError('ADB 手勢輔助程序已停止')
            try:
                process.stdin.write((line+'\n').encode('ascii'))
                process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise OSError('ADB 手勢連線已中斷') from exc

    def _read_stdout(self):
        try:
            for line in iter(self.process.stdout.readline, b''):
                self.responses.put(line.decode('utf-8', 'replace').strip())
        finally:
            self.responses.put(None)

    def _read_stderr(self):
        for line in iter(self.process.stderr.readline, b''):
            self.stderr.append(line.decode('utf-8', 'replace').strip()[:240])

    def _prepare(self, cancel):
        if self.process is not None:
            if self.process.poll() is not None:
                raise OSError('ADB 手勢輔助程序已停止；請重新連線')
            return True
        if _cancelled(cancel) or self.stopping.is_set() or self.adb.closed.is_set():
            return False
        manifest = json.loads((self.assets / 'manifest.json').read_text(encoding='utf-8'))
        asset = self.assets / 'input-bridge.dex'
        digest = sha256(asset.read_bytes()).hexdigest()
        if (manifest.get('protocol') != 1 or manifest.get('sha256') != digest
                or manifest.get('main_class') != 'org.tttool.input.InputBridge'):
            raise OSError('手勢輔助程序校驗失敗')
        remote = '/data/local/tmp/tt-tool-input-'+digest[:16]+'.dex'
        try:
            cached = self.adb.call(['shell', 'sha256sum', remote], timeout=3)
        except OSError:
            cached = b''
        if cached.decode('ascii', 'replace').split()[:1] != [digest]:
            if _cancelled(cancel) or self.adb.closed.is_set():
                return False
            self.adb.call(['push', str(asset), remote], timeout=8)
            confirmed = self.adb.call(['shell', 'sha256sum', remote], timeout=3)
            if confirmed.decode('ascii', 'replace').split()[:1] != [digest]:
                raise OSError('手機上的手勢輔助程序校驗失敗')
        if _cancelled(cancel) or self.adb.closed.is_set():
            return False
        command = [self.adb.executable, '-s', self.adb.serial, 'shell',
                   'CLASSPATH='+remote, 'app_process', '/', manifest['main_class']]
        with self.adb._lock:
            if self.adb.closed.is_set():
                return False
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.adb._processes.add(self.process)
        self.readers = [threading.Thread(target=self._read_stdout, name='gesture-output', daemon=True),
                        threading.Thread(target=self._read_stderr, name='gesture-errors', daemon=True)]
        for reader in self.readers:
            reader.start()
        deadline = time.perf_counter()+5
        while time.perf_counter() < deadline:
            if _cancelled(cancel) or self.adb.closed.is_set():
                self.close()
                return False
            try:
                line = self.responses.get(timeout=.025)
            except queue.Empty:
                continue
            if line == 'READY 1':
                return True
            if line is None:
                break
        diagnostic = ' '.join(self.stderr)[-300:]
        self.close()
        raise OSError('無法啟動 ADB 手勢輔助程序'+('：'+diagnostic if diagnostic else ''))

    def prepare(self, cancel=None):
        """Verify and start the shell helper without sending any touch event."""
        if self.stopping.is_set():
            return False
        return self._prepare(cancel)

    def gesture(self, points, duration_ms=600, cancel=None):
        points = tuple(tuple(point) for point in points)
        if (isinstance(duration_ms, bool) or not isinstance(duration_ms, int)
                or not 100 <= duration_ms <= 1500 or not 2 <= len(points) <= 120
                or any(len(point) != 2 for point in points)
                or any(isinstance(value, bool) or not isinstance(value, (int, float))
                       or not math.isfinite(value) or not 0 <= value <= 20000
                       for point in points for value in point)):
            raise ValueError('手勢路徑或時間無效')
        if _cancelled(cancel) or self.stopping.is_set() or self.adb.closed.is_set():
            return False
        if not self._prepare(cancel):
            return False
        if _cancelled(cancel) or self.adb.closed.is_set():
            return False
        self.sequence += 1
        sequence = self.sequence
        coordinates = ' '.join(f'{value:.3f}' for point in points for value in point)
        self._send(f'G {sequence} {duration_ms} {len(points)} {coordinates}')
        deadline = time.perf_counter()+duration_ms/1000+2.5
        cancel_sent = False
        while time.perf_counter() < deadline:
            if not cancel_sent and (_cancelled(cancel) or self.stopping.is_set()
                                    or self.adb.closed.is_set()):
                self._send('C')
                cancel_sent = True
                deadline = min(deadline, time.perf_counter()+1.5)
            try:
                line = self.responses.get(timeout=.015)
            except queue.Empty:
                continue
            if line is None:
                break
            fields = line.split(' ', 2)
            if len(fields) < 2 or fields[1] != str(sequence):
                continue
            if fields[0] in ('OK', 'CANCELLED'):
                return fields[0] == 'OK' and not cancel_sent
            if fields[0] == 'ERR':
                raise OSError('ADB 手勢輸入失敗：'+fields[-1][:120])
        self.close()
        raise OSError('ADB 手勢輸入結果未確認；已取消觸控，請重新連線')

    def timed_tap(self, x, y, cancel=None):
        """Return the host-side upper bound until Android enqueues the touch."""
        if any(not isinstance(value, (int, float)) or isinstance(value, bool)
               or not math.isfinite(value) or not 0 <= value <= 20000 for value in (x, y)):
            raise ValueError('觸控位置無效')
        if _cancelled(cancel) or self.stopping.is_set() or self.adb.closed.is_set():
            return None
        if self.process is None or self.process.poll() is not None:
            raise OSError('觸控輔助程序尚未就緒')
        self.sequence += 1
        sequence = self.sequence
        started = time.perf_counter()
        self._send(f'G {sequence} 30 2 {x:.3f} {y:.3f} {x:.3f} {y:.3f}')
        deadline = started + 2.5
        down_delay = None
        cancel_sent = False
        while time.perf_counter() < deadline:
            if not cancel_sent and (_cancelled(cancel) or self.stopping.is_set() or self.adb.closed.is_set()):
                self._send('C')
                cancel_sent = True
            try:
                line = self.responses.get(timeout=.015)
            except queue.Empty:
                continue
            if line is None:
                break
            fields = line.split(' ', 2)
            if len(fields) < 2 or fields[1] != str(sequence):
                continue
            if fields[0] == 'DOWN':
                down_delay = (time.perf_counter() - started) * 1000
            elif fields[0] == 'OK':
                if down_delay is None:
                    raise OSError('觸控已送出，但無法確認按下時間')
                return down_delay
            elif fields[0] == 'CANCELLED':
                return down_delay
            elif fields[0] == 'ERR':
                raise OSError('ADB 觸控輸入失敗：' + fields[-1][:120])
        self.close()
        raise OSError('ADB 觸控結果未確認')

    def close(self):
        self.stopping.set()
        process = self.process
        if process is None:
            return
        try:
            if process.poll() is None:
                self._send('Q')
                process.wait(timeout=2.2)
        except (OSError, subprocess.TimeoutExpired):
            # Closing stdin also tells the remote helper to cancel and release.
            try:
                process.stdin.close()
            except OSError:
                pass
            try:
                process.wait(timeout=.4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
        finally:
            with self.adb._lock:
                self.adb._processes.discard(process)
            for reader in self.readers:
                if reader is not threading.current_thread():
                    reader.join(timeout=.3)
            for pipe in (process.stdin, process.stdout, process.stderr):
                try:
                    pipe.close()
                except (OSError, ValueError):
                    pass
