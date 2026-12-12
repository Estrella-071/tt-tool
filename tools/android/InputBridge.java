// SPDX-License-Identifier: GPL-3.0-only
package org.tttool.input;

import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.MotionEvent;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.lang.reflect.Method;
import java.util.concurrent.atomic.AtomicBoolean;

/** A shell-identity input stream; no APK, service installation, or permissions changes. */
public final class InputBridge {
    private static final int PROTOCOL = 1;
    private final Object manager;
    private final Method inject;
    private final PrintWriter output = new PrintWriter(System.out, true);
    private final Object stateLock = new Object();
    private Gesture active;

    private InputBridge() throws Exception {
        Object selected = null;
        Method selectedMethod = null;
        for (String name : new String[] {
                "android.hardware.input.InputManagerGlobal",
                "android.hardware.input.InputManager"}) {
            try {
                Class<?> type = Class.forName(name);
                Object instance = type.getMethod("getInstance").invoke(null);
                if (instance != null) {
                    selectedMethod = type.getMethod("injectInputEvent", InputEvent.class, int.class);
                    selected = instance;
                    break;
                }
            } catch (ReflectiveOperationException ignored) {
                // Android 13 and earlier expose the legacy InputManager singleton.
            }
        }
        if (selected == null) {
            throw new IllegalStateException("InputManager injection unavailable");
        }
        manager = selected;
        inject = selectedMethod;
    }

    private void emit(String message) {
        synchronized (output) {
            output.println(message);
        }
    }

    private void event(long downTime, int action, float x, float y) throws Exception {
        long now = SystemClock.uptimeMillis();
        float pressure = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL ? 0f : 1f;
        MotionEvent event = MotionEvent.obtain(downTime, now, action, x, y, pressure,
                1f, 0, 1f, 1f, -1, 0);
        event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        try {
            // ASYNC enqueues in order and keeps CANCEL responsive if the app stalls.
            // The desktop verifies acceptance from a fresh board observation.
            if (!Boolean.TRUE.equals(inject.invoke(manager, event, 0))) {
                throw new IllegalStateException("Input event rejected");
            }
        } finally {
            event.recycle();
        }
    }

    private final class Gesture extends Thread {
        final int id;
        final int duration;
        final float[] points;
        final AtomicBoolean cancelled = new AtomicBoolean();

        Gesture(int id, int duration, float[] points) {
            super("tt-tool-gesture");
            this.id = id;
            this.duration = duration;
            this.points = points;
        }

        @Override public void run() {
            long downTime = SystemClock.uptimeMillis();
            float x = points[0], y = points[1];
            boolean down = false;
            String failure = null;
            try {
                if (cancelled.get()) {
                    return;
                }
                // Set before injection so even an uncertain DOWN gets a release.
                down = true;
                event(downTime, MotionEvent.ACTION_DOWN, x, y);
                emit("DOWN " + id);
                int count = points.length / 2;
                for (int index = 1; index < count; index++) {
                    long deadline = downTime + Math.round((double) duration * index / (count - 1));
                    while (!cancelled.get()) {
                        long remaining = deadline-SystemClock.uptimeMillis();
                        if (remaining <= 0) {
                            break;
                        }
                        SystemClock.sleep(Math.min(5, remaining));
                    }
                    if (cancelled.get()) {
                        break;
                    }
                    // If scheduling fell behind, resume at the current sample.
                    int due = (int) ((SystemClock.uptimeMillis() - downTime) * (count - 1) / duration);
                    index = Math.min(count - 1, Math.max(index, due));
                    x = points[index * 2];
                    y = points[index * 2 + 1];
                    event(downTime, MotionEvent.ACTION_MOVE, x, y);
                }
            } catch (Exception error) {
                cancelled.set(true);
                failure = error.getClass().getSimpleName();
            } finally {
                if (down) {
                    try {
                        event(downTime, cancelled.get() ? MotionEvent.ACTION_CANCEL : MotionEvent.ACTION_UP, x, y);
                    } catch (Exception error) {
                        failure = "ReleaseFailed";
                    }
                }
                synchronized (stateLock) {
                    if (active == this) {
                        active = null;
                    }
                }
                long elapsed = SystemClock.uptimeMillis() - downTime;
                if (failure != null) {
                    emit("ERR " + id + " " + failure);
                } else {
                    emit((cancelled.get() ? "CANCELLED " : "OK ") + id + " " + elapsed);
                }
            }
        }
    }

    private void start(String[] words) {
        int id = -1;
        try {
            id = Integer.parseInt(words[1]);
            int duration = Integer.parseInt(words[2]);
            int count = Integer.parseInt(words[3]);
            if (id < 1 || duration < 20 || duration > 1500 || count < 2 || count > 120
                    || words.length != 4 + count * 2) {
                throw new IllegalArgumentException("Invalid gesture bounds");
            }
            float[] points = new float[count * 2];
            for (int index = 0; index < points.length; index++) {
                float point = Float.parseFloat(words[index + 4]);
                if (Float.isNaN(point) || Float.isInfinite(point) || point < 0 || point > 20000) {
                    throw new IllegalArgumentException("Invalid coordinate");
                }
                points[index] = point;
            }
            synchronized (stateLock) {
                if (active != null) {
                    emit("ERR " + id + " Busy");
                    return;
                }
                active = new Gesture(id, duration, points);
                active.start();
            }
        } catch (Exception error) {
            emit("ERR " + id + " InvalidCommand");
        }
    }

    private void cancel() {
        synchronized (stateLock) {
            if (active != null) {
                active.cancelled.set(true);
            }
        }
    }

    private void close() {
        Gesture running;
        synchronized (stateLock) {
            running = active;
            if (running != null) {
                running.cancelled.set(true);
            }
        }
        if (running != null) {
            try {
                running.join(2000);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
    }

    public static void main(String[] args) throws Exception {
        final InputBridge bridge = new InputBridge();
        Runtime.getRuntime().addShutdownHook(new Thread(bridge::close));
        bridge.emit("READY " + PROTOCOL);
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(System.in, "UTF-8"))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.length() > 24000) {
                    bridge.emit("ERR -1 OversizedCommand");
                    continue;
                }
                String[] words = line.trim().split(" +");
                if (words[0].equals("G")) {
                    bridge.start(words);
                } else if (words[0].equals("C")) {
                    bridge.cancel();
                } else if (words[0].equals("Q")) {
                    break;
                } else {
                    bridge.emit("ERR -1 UnknownCommand");
                }
            }
        } finally {
            bridge.close();
            bridge.emit("BYE");
        }
        System.exit(0);
    }
}
