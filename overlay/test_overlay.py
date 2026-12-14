#!/usr/bin/env python3
"""Headless tests for the overlay's mapping and event translation.

  QT_QPA_PLATFORM=offscreen python3 -m unittest test_overlay -v

No bridge, no phone, no window on screen: the bridge is a fake that records
the commands the overlay would send.
"""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import overlay  # noqa: E402

app = QApplication.instance() or QApplication([])


class FakeBridge:
    def __init__(self):
        self.sent = []
        self.ok = True
        self.last_error = ""

    def send(self, line):
        self.sent.append(line)

    def hover_to(self, x, y, buttons=0):
        self.sent.append(f"hover {x:.4f} {y:.4f}" + (f" {buttons}" if buttons else ""))


def mouse(kind, x, y, button=Qt.MouseButton.LeftButton, held=Qt.MouseButton.NoButton):
    p = QPointF(x, y)
    return QMouseEvent(kind, p, p, p, button, held, Qt.KeyboardModifier.NoModifier)


def key(kind, evdev, qtkey=0, mods=Qt.KeyboardModifier.NoModifier, repeat=False):
    return QKeyEvent(kind, qtkey, mods, evdev + 8, 0, 0, "", repeat)


class OverlayTest(unittest.TestCase):
    def make(self, w=508, h=684, landscape=False):
        b = FakeBridge()
        o = overlay.Overlay(b, landscape, True, 1179 / 2556)
        o.resize(w, h)
        return o, b

    def test_phone_rect_letterbox_portrait(self):
        # Slice 1 mirror: 508x684 content, phone image measured at x=97..413 (316 wide)
        o, _ = self.make()
        r = o.phone_rect()
        self.assertAlmostEqual(r.height(), 684)
        self.assertAlmostEqual(r.width(), 684 * 1179 / 2556, places=3)
        self.assertAlmostEqual(r.x(), (508 - r.width()) / 2, places=3)
        self.assertLess(abs(r.x() - 97), 2)

    def test_phone_rect_tall_window(self):
        o, _ = self.make(w=300, h=900)       # bars above and below
        r = o.phone_rect()
        self.assertAlmostEqual(r.width(), 300)
        self.assertGreater(r.y(), 0)

    def test_landscape_mapping(self):
        o, _ = self.make(w=900, h=500, landscape=True)
        r = o.phone_rect()
        self.assertAlmostEqual(r.width() / r.height(), 2556 / 1179, places=3)

    def test_click_centre_sends_position_then_press_then_release(self):
        o, b = self.make()
        r = o.phone_rect()
        cx, cy = r.center().x(), r.center().y()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, cx, cy))
        o.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, cx, cy))
        self.assertEqual(b.sent, ["abs 0.5000 0.5000 0", "abs 0.5000 0.5000 1", "abs 0.5000 0.5000 0"])

    def test_click_on_black_bar_is_ignored(self):
        o, b = self.make()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, 10, 300))
        o.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, 10, 300))
        self.assertEqual(b.sent, [])

    def test_corner_mapping(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, r.x() + 0.2 * r.width(), r.y() + 0.8 * r.height()))
        self.assertEqual(b.sent[0], "abs 0.2000 0.8000 0")

    def test_hover_inside_only(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, r.center().x(), r.center().y(), Qt.MouseButton.NoButton))
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, 5, 5, Qt.MouseButton.NoButton))
        self.assertEqual(b.sent, ["hover 0.5000 0.5000"])

    def test_drag_sends_every_move_with_button_held_and_clamps(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, r.center().x(), r.center().y()))
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, r.right() + 50, r.center().y(),
                               Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton))
        self.assertEqual(b.sent[-1], "hover 1.0000 0.5000 1")

    def test_right_click_is_button_2(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, r.center().x(), r.center().y(),
                                Qt.MouseButton.RightButton))
        self.assertEqual(b.sent[-1], "abs 0.5000 0.5000 2")

    def test_wheel_direction(self):
        o, b = self.make()
        r = o.phone_rect()
        p = QPointF(r.center())
        ev = QWheelEvent(p, p, QPoint(0, 0), QPoint(0, 240), Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        o.wheelEvent(ev)
        # wheel away from user (towards the top) = negative for the bridge
        self.assertEqual(b.sent, ["scroll -2"])

    def test_trackpad_small_deltas_accumulate(self):
        o, b = self.make()
        p = QPointF(o.phone_rect().center())
        def wheel(dx, dy):
            o.wheelEvent(QWheelEvent(p, p, QPoint(0, 0), QPoint(dx, dy), Qt.MouseButton.NoButton,
                                     Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        for _ in range(4):
            wheel(0, -40)                        # 160 total: one step, 40 carried
        self.assertEqual(b.sent, ["scroll 1"])
        wheel(0, -80)                            # 40 + 80 = another step
        self.assertEqual(b.sent, ["scroll 1", "scroll 1"])

    def test_horizontal_swipe_sends_pan(self):
        o, b = self.make()
        p = QPointF(o.phone_rect().center())
        o.wheelEvent(QWheelEvent(p, p, QPoint(0, 0), QPoint(240, 0), Qt.MouseButton.NoButton,
                                 Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        self.assertEqual(b.sent, ["pan -2"])

    def test_help_lists_every_overlay_key(self):
        import ui
        keys = " ".join(k for k, _ in ui.COMMANDS)
        for k in ("F1", "F2", "Ctrl + H", "Meta + Ctrl + U", "Ctrl + Alt + Q", "Ctrl + Alt + R"):
            self.assertIn(k, keys)
        ui.HelpWindow()                          # builds without error

    def test_help_names_this_pc_generically(self):
        import ui
        self.assertIn('"desk-pc" (this PC)', ui.app_switcher_setup("desk-pc"))
        self.assertIn("this PC's Bluetooth name", ui.app_switcher_setup(None))

    def test_typing_a_letter(self):
        o, b = self.make()
        o.keyPressEvent(key(QEvent.Type.KeyPress, 30))      # evdev KEY_A
        o.keyReleaseEvent(key(QEvent.Type.KeyRelease, 30))
        self.assertEqual(b.sent, ["kbd 0 4", "kbd 0"])

    def test_shift_and_autorepeat(self):
        o, b = self.make()
        o.keyPressEvent(key(QEvent.Type.KeyPress, 42))      # left shift
        o.keyPressEvent(key(QEvent.Type.KeyPress, 30))
        o.keyPressEvent(key(QEvent.Type.KeyPress, 30, repeat=True))
        o.keyReleaseEvent(key(QEvent.Type.KeyRelease, 30, repeat=True))
        o.keyReleaseEvent(key(QEvent.Type.KeyRelease, 30))
        o.keyReleaseEvent(key(QEvent.Type.KeyRelease, 42))
        self.assertEqual(b.sent, ["kbd 2", "kbd 2 4", "kbd 2", "kbd 0"])

    def test_ctrl_becomes_cmd(self):
        o, b = self.make()
        o.keyPressEvent(key(QEvent.Type.KeyPress, 29))      # left ctrl
        o.keyPressEvent(key(QEvent.Type.KeyPress, 46))      # c
        self.assertEqual(b.sent, ["kbd 8", "kbd 8 6"])

    def test_tab_and_ctrl_tab_reach_the_phone(self):
        # Qt can consume Tab for focus changes before keyPressEvent; it must not here
        o, b = self.make()
        o.show()
        ctrl = Qt.KeyboardModifier.ControlModifier
        QApplication.sendEvent(o, key(QEvent.Type.KeyPress, 15, Qt.Key.Key_Tab))
        QApplication.sendEvent(o, key(QEvent.Type.KeyRelease, 15, Qt.Key.Key_Tab))
        QApplication.sendEvent(o, key(QEvent.Type.KeyPress, 29, Qt.Key.Key_Control))
        QApplication.sendEvent(o, key(QEvent.Type.KeyPress, 15, Qt.Key.Key_Tab, ctrl))
        self.assertEqual(b.sent, ["kbd 0 43", "kbd 0", "kbd 8", "kbd 8 43"])   # Ctrl+Tab = Cmd+Tab
        o.close()

    def test_f1_home_and_f2_app_switcher(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, r.x() + 0.25 * r.width(), r.y() + 0.75 * r.height(),
                               Qt.MouseButton.NoButton))
        b.sent.clear()
        for code in (59, 60):
            o.keyPressEvent(key(QEvent.Type.KeyPress, code))
            o.keyReleaseEvent(key(QEvent.Type.KeyRelease, code))
        o.keyPressEvent(key(QEvent.Type.KeyPress, 59, repeat=True))     # autorepeat: no second Home
        self.assertEqual(b.sent, ["homekey", "abs 0.2500 0.7500 4", "abs 0.2500 0.7500 0"])

    def test_ctrl_alt_r_toggles_landscape_locally(self):
        o, b = self.make()
        mods = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
        o.keyPressEvent(key(QEvent.Type.KeyPress, 19, Qt.Key.Key_R, mods))
        self.assertTrue(o.landscape)
        self.assertFalse(any(s.startswith("kbd") and s.split()[-1] == "21" for s in b.sent))

    def test_focus_out_releases_everything(self):
        o, b = self.make()
        o.keyPressEvent(key(QEvent.Type.KeyPress, 30))
        r = o.phone_rect()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, r.center().x(), r.center().y()))
        b.sent.clear()
        o.focusOutEvent(None)
        self.assertEqual(b.sent, ["release"])


class FrameModeTest(unittest.TestCase):
    def make(self):
        b = FakeBridge()
        o = overlay.Overlay(b, False, True, 1179 / 2556, frame=True)
        h = 684 + 2 * o.BEZEL
        o.resize(round(684 * 1179 / 2556) + 2 * o.BEZEL, h)
        return o, b

    def test_mirror_corners_stay_inside_the_rounded_edge(self):
        # the mirror window's square corners sit at (BEZEL, BEZEL) etc. and must be covered
        o, _ = self.make()
        for h in (300, 696, 1400):
            w = round(h * 1320 / 2868)
            o.resize(w + 2 * o.BEZEL, h + 2 * o.BEZEL)
            path = o.outer_path()
            b = o.BEZEL
            for x, y in ((b, b), (b + w, b), (b, b + h), (b + w, b + h)):
                self.assertTrue(path.contains(QPointF(x, y)), (h, x, y))

    def test_screen_fills_the_inside_of_the_bezel(self):
        o, _ = self.make()
        r = o.phone_rect()
        self.assertAlmostEqual(r.x(), o.BEZEL, delta=1)
        self.assertAlmostEqual(r.y(), o.BEZEL, delta=1)
        self.assertAlmostEqual(r.height(), 684, delta=1)

    def test_bezel_click_is_not_sent_to_the_phone(self):
        o, b = self.make()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, 2, 300))
        o.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, 2, 300))
        self.assertEqual(b.sent, [])

    def test_corners_map_inside_the_screen(self):
        o, b = self.make()
        r = o.phone_rect()
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, r.x() + 1, r.y() + r.height() / 2))
        self.assertTrue(b.sent[0].startswith("abs 0.00"))

    def test_close_button_sits_in_the_top_bezel_inside_the_rounded_edge(self):
        o, _ = self.make()
        c = o.close_rect()
        self.assertLessEqual(c.bottom(), o.BEZEL)
        self.assertGreaterEqual(c.top(), 0)
        outer = o.outer_path()
        for pt in (c.topLeft(), c.topRight(), c.bottomLeft(), c.bottomRight()):
            self.assertTrue(outer.contains(pt), pt)

    def click_close(self, o, button=Qt.MouseButton.LeftButton, release_at=None):
        c = o.close_rect().center()
        r = release_at or c
        quit_calls = []
        app = QApplication.instance()
        real = app.quit
        app.quit = lambda: quit_calls.append(1)
        try:
            o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, c.x(), c.y(), button))
            o.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, r.x(), r.y(), button))
        finally:
            app.quit = real
        return quit_calls

    def test_frame_and_close_button_show_only_on_hover(self):
        o, _ = self.make()
        self.assertFalse(o.hovered)
        o.enterEvent(None)
        self.assertTrue(o.hovered)
        o.close_hover = True
        o.leaveEvent(None)
        self.assertFalse(o.hovered)
        self.assertFalse(o.close_hover)

    def test_frame_hides_when_a_window_move_starts(self):
        o, _ = self.make()
        o.show()
        o.enterEvent(None)
        o.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, 2, 300))   # on the bezel
        self.assertFalse(o.hovered)
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, 2, 310, Qt.MouseButton.NoButton))
        self.assertTrue(o.hovered)
        o.hide()

    def test_close_button_quits_and_sends_nothing(self):
        o, b = self.make()
        self.assertEqual(self.click_close(o), [1])
        self.assertEqual(b.sent, [])

    def test_close_button_needs_release_on_it(self):
        o, b = self.make()
        self.assertEqual(self.click_close(o, release_at=QPointF(o.width() / 2, o.height() / 2)), [])
        self.assertEqual(b.sent, [])

    def test_close_button_ignores_right_click(self):
        o, b = self.make()
        self.assertEqual(self.click_close(o, Qt.MouseButton.RightButton), [])
        self.assertEqual(b.sent, [])

    def test_no_frame_close_button_is_not_sent_to_the_phone(self):
        b = FakeBridge()
        o = overlay.Overlay(b, False, True, 1179 / 2556)
        o.resize(320, 684)
        self.assertEqual(self.click_close(o), [1])
        c = o.close_rect().center()
        o.mouseMoveEvent(mouse(QEvent.Type.MouseMove, c.x(), c.y(), Qt.MouseButton.NoButton))
        self.assertEqual(b.sent, [])


class BridgeClientTest(unittest.TestCase):
    """The real Bridge client against a throwaway Unix socket server that
    answers like uxhid.py (one line per connection) and records the lines."""

    def setUp(self):
        import socket
        import tempfile
        import threading
        import time
        self.time = time
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "s.sock")
        self.lines = []
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(self.path)
        self.srv.listen(8)

        def serve():
            while True:
                try:
                    c, _ = self.srv.accept()
                except OSError:
                    return
                with c:
                    line = c.makefile().readline().strip()
                    self.lines.append(line)
                    time.sleep(0.012)            # like the bridge's report interval
                    c.sendall(b"ok\n")
        threading.Thread(target=serve, daemon=True).start()

    def tearDown(self):
        self.srv.close()
        os.unlink(self.path)
        os.rmdir(self.dir)

    def wait_for(self, n, timeout=3):
        end = self.time.monotonic() + timeout
        while len(self.lines) < n and self.time.monotonic() < end:
            self.time.sleep(0.01)

    def test_order_and_hover_coalescing(self):
        b = overlay.Bridge(self.path)
        b.send("abs 0.1 0.1 0")
        for i in range(200):                     # a burst of hover moves
            b.hover_to(i / 200, 0.5)
        b.hover_to(0.7, 0.7, 1)                  # drag move, then release: order kept
        b.send("abs 0.9 0.9 0")
        self.wait_for(2)
        self.time.sleep(0.3)
        self.assertEqual(self.lines[0], "abs 0.1 0.1 0")
        self.assertEqual(self.lines[-1], "abs 0.9 0.9 0")
        self.assertEqual(self.lines[-2], "abs 0.7000 0.7000 1")
        self.assertLess(len(self.lines), 20, "hover burst should be coalesced")
        self.assertTrue(b.ok)

    def busy(self, b):
        b.send("status")                         # the sender is now busy for ~12 ms
        self.time.sleep(0.002)

    def test_later_move_never_jumps_ahead_of_a_press(self):
        # quick swipe start: hover pending, press, then a drag move with the button down
        b = overlay.Bridge(self.path)
        self.busy(b)
        b.hover_to(0.1, 0.1)
        b.send("abs 0.2000 0.2000 0")
        b.send("abs 0.2000 0.2000 1")
        b.hover_to(0.3, 0.3, 1)
        self.wait_for(5)
        self.time.sleep(0.1)
        self.assertEqual(self.lines, ["status", "abs 0.1000 0.1000 0", "abs 0.2000 0.2000 0",
                                      "abs 0.2000 0.2000 1", "abs 0.3000 0.3000 1"])

    def test_drag_end_is_not_lost_or_reordered(self):
        # swipe end: drag move pending, release, then a hover elsewhere
        b = overlay.Bridge(self.path)
        self.busy(b)
        b.hover_to(0.5, 0.5, 1)
        b.send("abs 0.6000 0.6000 0")
        b.hover_to(0.7, 0.7)
        self.wait_for(4)
        self.time.sleep(0.1)
        self.assertEqual(self.lines, ["status", "abs 0.5000 0.5000 1", "abs 0.6000 0.6000 0",
                                      "abs 0.7000 0.7000 0"])

    def test_unreachable_bridge_is_reported(self):
        b = overlay.Bridge(os.path.join(self.dir, "missing.sock"))
        b.send("status")
        self.time.sleep(0.2)
        self.assertFalse(b.ok)
        self.assertIn("not reachable", b.last_error)


if __name__ == "__main__":
    unittest.main()
