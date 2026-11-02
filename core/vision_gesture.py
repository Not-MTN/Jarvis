"""
J.A.R.V.I.S. OS - hand-gesture desktop control (optional)
==========================================================
Uses a webcam + MediaPipe Hands to turn hand movement into cursor motion and
pinches into clicks. Intended for Windows (primary target). Degrades silently
when OpenCV/MediaPipe, a camera, or system OpenGL (libGL on Linux) is missing.

Safety by design:
  * Off by default. Must be explicitly enabled via /api/system/gesture or voice.
  * Runs in its own thread with a stop flag; never blocks the core.
  * Camera frame never leaves the machine; nothing is saved or uploaded.
  * A "fist held >1s" is the emergency kill-switch that disables gesture mode.
"""

from __future__ import annotations

import os
import threading
import time

try:  # pyautogui moves the real cursor - only import when actually enabled
    import pyautogui
    pyautogui.FAILSAFE = True
    _HAS_PYAUTOGUI = True
except Exception:  # pragma: no cover - degraded without the dependency
    pyautogui = None
    _HAS_PYAUTOGUI = False

_HAS_CV = False
_HAS_MP = False
try:
    import cv2  # noqa: F401
    _HAS_CV = True
except Exception:
    cv2 = None
try:
    import mediapipe as mp  # noqa: F401
    _HAS_MP = True
except Exception:
    mp = None


class GestureController:
    def __init__(self):
        self.enabled = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._camera_index = 0
        self._smooth = 0.35          # cursor smoothing (0..1, higher = smoother/slower)
        self._pinch_dist = 0.045     # normalized distance below which we treat as a pinch/click
        self._last_click = 0.0
        self._click_cooldown = 0.55  # seconds between clicks
        self._fist_start = None      # timestamp when fist first detected
        self._fist_hold_kill = 1.2   # seconds of sustained fist to kill gesture mode
        self._last_gesture = "idle"
        self._status = "disabled"

    # ------------------------------------------------------------------ public API
    def status(self) -> dict:
        return {
            "ok": True,
            "enabled": self.enabled,
            "running": self._thread is not None and self._thread.is_alive(),
            "deps": {"opencv": _HAS_CV, "mediapipe": _HAS_MP, "pyautogui": _HAS_PYAUTOGUI},
            "gesture": self._last_gesture,
            "hint": self._hint(),
        }

    def _hint(self) -> str:
        if not _HAS_CV or not _HAS_MP:
            return "Install opencv-python-headless + mediapipe, then enable gesture control."
        if not _HAS_PYAUTOGUI:
            return "Install pyautogui to move the cursor."
        if self.enabled:
            return "Gesture control active — index finger moves cursor, pinch clicks, fist holds to disable."
        return "Gesture control disabled — enable it to control the desktop by hand."

    def start(self) -> dict:
        if self.enabled and self._thread and self._thread.is_alive():
            return self.status()
        if not (_HAS_CV and _HAS_MP and _HAS_PYAUTOGUI):
            self.enabled = False
            self._status = "deps_missing"
            return {"ok": False, "error": "dependencies_missing",
                    "hint": "pip install opencv-python-headless mediapipe pyautogui (camera required)"}
        self._stop.clear()
        self.enabled = True
        self._status = "running"
        self._thread = threading.Thread(target=self._loop, name="jarvis-gesture", daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self.enabled = False
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._status = "disabled"
        self._last_gesture = "idle"
        self._fist_start = None
        return self.status()

    def toggle(self) -> dict:
        return self.stop() if self.enabled else self.start()

    # ------------------------------------------------------------------ internals
    def _loop(self) -> None:
        try:
            import cv2 as _cv2
            import mediapipe as _mp
        except Exception:
            self.enabled = False
            self._status = "deps_missing"
            return

        cap = None
        try:
            cap = _cv2.VideoCapture(self._camera_index)
            if not cap or not cap.isOpened():
                self._status = "camera_unavailable"
                self.enabled = False
                return

            hands = _mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                min_detection_confidence=0.7,
                min_tracking_confidence=0.6,
            )

            cur_x, cur_y = pyautogui.position()

            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.02)
                    continue

                frame = _cv2.flip(frame, 1)
                h, w = frame.shape[:2]
                rgb = _cv2.cvtColor(frame, _cv2.COLOR_BGR2RGB)
                res = hands.process(rgb)

                gesture = "idle"
                if res.multi_hand_landmarks:
                    lm = res.multi_hand_landmarks[0].landmark
                    # normalized coordinates (0..1)
                    ix, iy = lm[8].x, lm[8].y          # index tip
                    tx, ty = lm[4].x, lm[4].y          # thumb tip
                    mx, my = lm[5].x, lm[5].y          # middle MCP (palm ref)

                    pinch = ((ix - tx) ** 2 + (iy - ty) ** 2) ** 0.5

                    # Open palm -> move cursor toward index tip (screen space)
                    sx, sy = pyautogui.size()
                    target_x = ix * sx
                    target_y = iy * sy
                    cur_x += (target_x - cur_x) * self._smooth
                    cur_y += (target_y - cur_y) * self._smooth
                    try:
                        pyautogui.moveTo(cur_x, cur_y)
                    except Exception:
                        pass

                    # Fist detection: all fingertips below their MCPs -> closed hand
                    fingertips = [8, 12, 16, 20]
                    mcp_idx = [5, 9, 13, 17]
                    closed = all(lm[f].y > lm[m].y for f, m in zip(fingertips, mcp_idx))

                    now = time.time()
                    if closed:
                        if self._fist_start is None:
                            self._fist_start = now
                        elif now - self._fist_start > self._fist_hold_kill:
                            gesture = "kill"
                            break
                    else:
                        self._fist_start = None

                    if pinch < self._pinch_dist and not closed:
                        gesture = "pinch"
                        if now - self._last_click > self._click_cooldown:
                            try:
                                pyautogui.click()
                            except Exception:
                                pass
                            self._last_click = now
                    elif not closed:
                        gesture = "move"

                self._last_gesture = gesture
                time.sleep(0.02)
        except Exception as e:
            self._status = f"error:{e}"
            self.enabled = False
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            try:
                hands.close()
            except Exception:
                pass
            self.enabled = False
            self._thread = None
            self._status = "stopped"
            self._last_gesture = "idle"

_GESTURE = GestureController()


def gesture_status() -> dict:
    return _GESTURE.status()


def gesture_start() -> dict:
    return _GESTURE.start()


def gesture_stop() -> dict:
    return _GESTURE.stop()


def gesture_toggle() -> dict:
    return _GESTURE.toggle()
