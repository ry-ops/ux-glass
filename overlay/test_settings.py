#!/usr/bin/env python3
"""Headless tests for settings, diagnostics and the Settings window.

  QT_QPA_PLATFORM=offscreen python3 -m unittest test_settings -v

No bridge, BlueZ or phone: the bridge is a fake that answers `status` with a
canned reply, and BlueZ devices are given as plain dicts.
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication  # noqa: E402

import diagnostics  # noqa: E402
import overlay  # noqa: E402
import services  # noqa: E402
import settings  # noqa: E402
import ui  # noqa: E402

app = QApplication.instance() or QApplication([])

LE_REPLY = ("ok mode=all interval=0.012 subscribed={1: True, 2: True, 3: True, 4: True} "
            "link=LE device=/org/bluez/hci0/dev_7F_1E_18_FA_2A_7C")
CLASSIC_REPLY = ("ok mode=all interval=0.012 subscribed={1: True, 2: True, 3: True, 4: True} "
                 "link=BR/EDR device=/org/bluez/hci0/dev_F8_E2_52_D9_75_3F")
PHONE = {"path": "/org/bluez/hci0/dev_F8_E2_52_D9_75_3F", "address": "F8:E2:52:D9:75:3F",
         "address_type": "public", "name": "RY-OPS", "paired": True, "connected": True, "icon": "phone"}


class SettingsFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "ux-glass", "settings.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_without_a_file(self):
        s = settings.Settings(self.path)
        self.assertEqual(s.values, settings.DEFAULTS)
        self.assertFalse(os.path.exists(self.path))

    def test_set_saves_and_reloads(self):
        s = settings.Settings(self.path)
        self.assertTrue(s.set("bt_name", "m0n0 glass"))
        self.assertFalse(s.set("bt_name", "m0n0 glass"))      # unchanged
        self.assertEqual(settings.Settings(self.path)["bt_name"], "m0n0 glass")

    def test_bad_file_and_bad_values_fall_back(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertEqual(settings.Settings(self.path).values, settings.DEFAULTS)
        with open(self.path, "w") as f:
            json.dump({"frame": "yes", "unknown": 1, "landscape": True}, f)
        s = settings.Settings(self.path)
        self.assertTrue(s["frame"])                           # wrong type ignored
        self.assertTrue(s["landscape"])
        self.assertNotIn("unknown", s.values)

    def test_unknown_key_refused(self):
        with self.assertRaises(KeyError):
            settings.Settings(self.path).set("nope", 1)

    def test_parse_aspect(self):
        self.assertAlmostEqual(settings.parse_aspect("1320:2868"), 1320 / 2868)
        for bad in ("", "1320", "a:b", "0:5", "-1:2"):
            with self.assertRaises(ValueError):
                settings.parse_aspect(bad)


class DiagnosticsTest(unittest.TestCase):
    def test_parse_status(self):
        st = diagnostics.parse_status(CLASSIC_REPLY)
        self.assertEqual(st["link"], "BR/EDR")
        self.assertEqual(st["device"], PHONE["path"])
        self.assertEqual(st["subscribed"], {1: True, 2: True, 3: True, 4: True})
        old = diagnostics.parse_status("ok mode=all interval=0.012 subscribed={1: False, 3: True}")
        self.assertEqual(old["link"], "")                     # an older bridge: no link field
        self.assertEqual(old["subscribed"], {1: False, 3: True})
        none = diagnostics.parse_status("ok mode=all interval=0.012 subscribed={} link=- device=-")
        self.assertEqual((none["link"], none["device"]), ("", ""))
        self.assertIsNone(diagnostics.parse_status(""))
        self.assertIsNone(diagnostics.parse_status("err unknown command"))

    def test_verdicts(self):
        v = diagnostics.verdict
        p = diagnostics.parse_status
        self.assertEqual(v("restarting", None, [])[0], "bad")
        self.assertEqual(v("running", None, [])[0], "bad")
        level, text = v("running", p(CLASSIC_REPLY), [PHONE])
        self.assertEqual(level, "bad")
        self.assertIn("classic", text)
        self.assertEqual(v("running", p(LE_REPLY), [])[0], "ok")
        self.assertEqual(v(None, p(LE_REPLY), [])[0], "ok")    # attached: no supervisor state
        idle = p("ok mode=all interval=0.012 subscribed={1: False, 2: False} link=- device=-")
        self.assertIn("No phone", v("running", idle, [])[1])
        level, text = v("running", idle, [PHONE])            # connected, bridge never opened
        self.assertEqual(level, "bad")
        self.assertIn("classic Bluetooth only", text)
        opened = p("ok mode=all interval=0.012 subscribed={1: False} link=LE device=/x")
        self.assertIn("hasn't turned on", v("running", opened, [PHONE])[1])

    def test_log_tail_hides_reports(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write("14:41:46 1.0 device /org/bluez/x {'Connected': True}\n"
                    "14:42:01 2.0 cmd abs 0.9 0.3 0\n"
                    "14:42:01 2.0 report 3 00ce7e742b \n"
                    "14:42:01 2.0 -> ok\n"
                    "15:04:38 2.5 cmd status\n"
                    "15:04:38 2.5 -> ok mode=all interval=0.012 subscribed={} link=- device=-\n"
                    "14:45:38 3.0 -> ok mode=all interval=0.012 subscribed={}\n")
        try:
            short = diagnostics.log_tail(f.name)
            self.assertIn("Connected", short)
            self.assertNotIn("cmd status", short)
            self.assertNotIn("-> ok mode=all", short)
            self.assertNotIn("report 3", short)
            self.assertNotIn("cmd abs", short)
            self.assertIn("report 3", diagnostics.log_tail(f.name, include_reports=True))
            self.assertEqual(diagnostics.log_tail(f.name, lines=1).count("\n"), 0)
        finally:
            os.unlink(f.name)
        self.assertIn("can't read", diagnostics.log_tail("/nonexistent/bridge.log"))

    def test_report(self):
        text = diagnostics.report({"UxPlay": "running", "Bluetooth": "running"}, CLASSIC_REPLY,
                                  [PHONE], settings.DEFAULTS, "/nonexistent/bridge.log")
        self.assertIn("verdict: bad", text)
        self.assertIn("F8:E2:52:D9:75:3F (public)", text)
        self.assertIn("bt_name=''", text)


class BridgeQueryTest(unittest.TestCase):
    """Bridge.query() returns the reply, in order with plain sends."""

    def setUp(self):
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
                    c.sendall((LE_REPLY if line == "status" else "ok").encode() + b"\n")
        threading.Thread(target=serve, daemon=True).start()

    def tearDown(self):
        self.srv.close()
        os.unlink(self.path)
        os.rmdir(self.dir)

    def test_query(self):
        b = overlay.Bridge(self.path)
        got = []
        done = threading.Event()
        b.send("release")
        b.query("status", lambda r: (got.append(r), done.set()))
        self.assertTrue(done.wait(3))
        self.assertEqual(got, [LE_REPLY])
        self.assertEqual(self.lines, ["release", "status"])

    def test_query_unreachable(self):
        b = overlay.Bridge(os.path.join(self.dir, "missing.sock"))
        got = []
        done = threading.Event()
        b.query("status", lambda r: (got.append(r), done.set()))
        self.assertTrue(done.wait(3))
        self.assertEqual(got, [""])
        self.assertFalse(b.ok)


class FakeBridge:
    def __init__(self, reply=CLASSIC_REPLY):
        self.sent = []
        self.reply = reply
        self.ok = True
        self.last_error = ""

    def send(self, line):
        self.sent.append(line)

    def hover_to(self, x, y, buttons=0):
        self.sent.append(f"hover {x:.4f} {y:.4f}")

    def query(self, line, callback):
        self.sent.append(line)
        callback(self.reply)


class FakeHelper:
    def __init__(self, name, label, state="running"):
        self.name, self.label, self.state = name, label, state
        self.log_path = "/nonexistent/bridge.log"
        self.restarted_with = None

    def restart(self, argv=None):
        self.restarted_with = argv


class SettingsWindowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = settings.Settings(os.path.join(self.tmp.name, "settings.json"))
        self.bridge = FakeBridge()
        self.ov = overlay.Overlay(self.bridge, False, True, 1320 / 2868)
        self.ov.settings = self.cfg
        self.bridge_helper = FakeHelper("bridge", "Bluetooth")
        self.ctx = ui.Context(self.ov, self.bridge, self.cfg,
                              [FakeHelper("uxplay", "UxPlay"), self.bridge_helper])
        self.orig_devices = diagnostics.bluez_devices
        diagnostics.bluez_devices = lambda: [PHONE]
        self.w = ui.SettingsWindow(self.ctx)

    def tearDown(self):
        diagnostics.bluez_devices = self.orig_devices
        self.w.close()
        self.ov.close()
        self.tmp.cleanup()

    def test_general_toggles_apply_and_save(self):
        self.w.present(0)
        self.w.c_land.setChecked(True)
        self.assertTrue(self.ov.landscape)
        self.w.c_pan.setChecked(True)
        self.assertEqual(self.ov.pan_sign, -1)
        self.w.c_cmd.setChecked(False)
        self.assertFalse(self.ov.ctrl_as_cmd)
        saved = settings.Settings(self.cfg.path)
        self.assertTrue(saved["landscape"])
        self.assertTrue(saved["pan_reversed"])
        self.assertFalse(saved["ctrl_as_cmd"])

    def test_bad_aspect_not_saved(self):
        self.w.e_aspect.setText("wide")
        self.w._set_aspect()
        self.assertEqual(self.cfg["aspect"], settings.DEFAULTS["aspect"])
        self.assertIn("isn't W:H", self.w.l_aspect.text())
        self.w.e_aspect.setText("1206:2622")
        self.w._set_aspect()
        self.assertEqual(self.cfg["aspect"], "1206:2622")

    def test_name_restarts_bridge_with_it(self):
        self.w.e_name.setText("m0n0 glass")
        self.w._apply_name()
        self.assertEqual(self.cfg["bt_name"], "m0n0 glass")
        argv = self.bridge_helper.restarted_with
        self.assertEqual(argv[-2:], ["--name", "m0n0 glass"])

    def test_interval_sent_live(self):
        self.w.present(1)
        self.w.s_interval.setValue(20)
        self.assertIn("interval 20", self.bridge.sent)
        self.assertEqual(self.cfg["report_interval_ms"], 20)

    def test_debugging_shows_classic_link_and_fix(self):
        self.w.present(2)
        app.processEvents()
        self.assertIn("status", self.bridge.sent)
        self.assertEqual(self.w.l_verdict.objectName(), "bad")
        self.assertIn("classic", self.w.fields["link"].text())
        self.assertIn("RY-OPS F8:E2:52:D9:75:3F", self.w.fields["device"].text())
        self.assertIn("bluetoothctl remove F8:E2:52:D9:75:3F", self.w.l_fix.text())

    def test_debugging_connected_but_unopened_shows_fix(self):
        self.bridge.reply = "ok mode=all interval=0.012 subscribed={1: False, 2: False} link=- device=-"
        self.w.present(2)
        app.processEvents()
        self.assertEqual(self.w.l_verdict.objectName(), "bad")
        self.assertIn("bluetoothctl remove F8:E2:52:D9:75:3F", self.w.l_fix.text())

    def test_debugging_le_is_ok(self):
        self.bridge.reply = LE_REPLY
        self.w.present(2)
        app.processEvents()
        self.assertEqual(self.w.l_verdict.objectName(), "ok")
        self.assertEqual(self.w.l_fix.text(), "")

    def test_test_pointer_never_taps(self):
        self.w.test_pointer()
        moves = [ln for ln in self.bridge.sent if ln.startswith("abs ")]
        self.assertGreater(len(moves), 30)
        self.assertTrue(all(ln.endswith(" 0") for ln in moves))

    def test_attached_cannot_restart(self):
        ctx = ui.Context(self.ov, self.bridge, self.cfg, attached=True)
        self.assertFalse(ctx.restart_bridge())


class TrayMenuWindowTest(unittest.TestCase):
    """A left click on the tray opens the menu window; it never steps aside by itself."""

    def setUp(self):
        self.ov = overlay.Overlay(FakeBridge(), False, True, 1320 / 2868)
        self.ov.show()
        self.tray = ui.Tray(self.ov, app, None)

    def tearDown(self):
        self.tray.menu_win.hide()
        self.tray.icon.hide()
        self.ov.close()

    def test_left_click_opens_menu_not_aside(self):
        self.tray.on_activated(ui.QSystemTrayIcon.ActivationReason.Trigger)
        self.assertTrue(self.tray.menu_win.isVisible())
        self.assertTrue(self.ov.isVisible())
        self.assertEqual(self.tray.menu_win.windowTitle(), "ux-glass menu")   # kwin-follow.js finds it by this

    def test_rows_mirror_menu_and_pick_runs_action(self):
        self.tray.menu_win.popup()
        texts = [b.text() for b, _ in self.tray.menu_win.rows]
        self.assertIn("Help", texts)
        self.assertIn("Step aside", texts)
        self.assertNotIn("Settings…", texts)                 # hidden without a context
        aside = next(b for b, a in self.tray.menu_win.rows if a is self.tray.a_aside)
        aside.click()
        self.assertFalse(self.tray.menu_win.isVisible())
        self.assertFalse(self.ov.isVisible())                 # stepped aside on purpose

    def test_escape_closes(self):
        from PyQt6.QtCore import QEvent, Qt as _Qt
        from PyQt6.QtGui import QKeyEvent
        self.tray.menu_win.popup()
        self.tray.menu_win.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, _Qt.Key.Key_Escape,
                                                   _Qt.KeyboardModifier.NoModifier))
        self.assertFalse(self.tray.menu_win.isVisible())


class ServiceRestartTest(unittest.TestCase):
    def test_restart_uses_new_argv_and_clears_failures(self):
        tmp = tempfile.TemporaryDirectory()
        services.STATE = tmp.name
        try:
            states = []
            s = services.Service("t", ["sleep", "30"], lambda *_: None, lambda x: states.append(x.state))
            s.start()
            first = s.proc.pid
            s.failures = [time.monotonic()]
            s.restart(["sleep", "31"])
            self.assertEqual(s.state, "running")
            self.assertNotEqual(s.proc.pid, first)
            self.assertEqual(s.argv, ["sleep", "31"])
            self.assertEqual(s.failures, [])
            self.assertFalse(s.stopping)
            s.stop()
            self.assertEqual(states, ["running", "stopped", "running", "stopped"])
        finally:
            tmp.cleanup()

    def test_bridge_argv_name(self):
        self.assertNotIn("--name", services.bridge_argv())
        self.assertEqual(services.bridge_argv("x y")[-2:], ["--name", "x y"])


if __name__ == "__main__":
    unittest.main()
