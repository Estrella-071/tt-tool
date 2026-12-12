# Continuous ADB gestures

`input-bridge.dex` is built from this repository's
[`InputBridge.java`](../../tools/android/InputBridge.java). It runs as the
existing ADB shell identity through `app_process`; it installs no Android app
and changes no device permissions. The helper accepts one bounded gesture at
a time and keeps the same pointer and `downTime` until UP or CANCEL.

The desktop verifies the local SHA-256, checks the content-addressed copy in
`/data/local/tmp`, and starts the helper only when an actual input session
requests preparation or a gesture. Preview and observation do not prepare it.
Preparation sends no touch event. Closing the connection, cancelling, or
reaching end-of-input cancels the current touch and closes the process. A
verified DEX cache may remain in `/data/local/tmp` for the next connection.

Rebuild with a local JDK and Android SDK:

```powershell
python tools/build_input_bridge.py --sdk D:\path\to\Android\sdk
```

The script uses `javac`, Android's `d8.jar`, and the SDK's `android.jar`. The
manifest records the source and DEX hashes and protocol version. Python,
Java, or the Android SDK are not required on the phone.

The implementation uses Android's
[InputManagerGlobal](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/hardware/input/InputManagerGlobal.java)
singleton, with the legacy
[InputManager](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/hardware/input/InputManager.java)
fallback, to inject
[MotionEvent](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/main/core/java/android/view/MotionEvent.java)
events. Support for these shell APIs must be checked on the connected device;
an input error stops the gesture instead of replaying it through another path.

Humanized paths use aggregate timing from a local sample of 18 placement drags:
they reach peak speed near 29–30% of the gesture and cover approximately 80% of
the path by half-time, followed by gentle settling. Small variations in pickup
clearance and bend geometry keep the route smooth while the initial vertical
lift avoids scrolling the roster. Long observed holds and changes of target
are not replayed. Disabling humanization retains deterministic geometry and
the original symmetric speed profile.

For fishing, the helper acknowledges each DOWN after Android accepts it. The
desktop treats the acknowledgement as a round-trip upper bound and smooths
recent samples when estimating timing; it is not an exact game-side timestamp.
The short fishing tap uses the same cancellable stream and always sends UP or
CANCEL. Existing formation gestures retain their original duration limits.
