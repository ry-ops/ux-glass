"""Tests for the ux-glass supervisor (services.py) with harmless stand-in
children (sleep, false). No UxPlay, bridge or phone involved.

    python3 -m unittest test_services -v
"""

import os
import signal
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import services  # noqa: E402


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        services.STATE = self.tmp.name
        self.events = []
        self.logs = []
        services.RESTART_DELAYS = (0.05, 0.05, 0.05)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, argv, **kw):
        return services.Service("t", argv, self.logs.append,
                                lambda s: self.events.append(s.state), **kw)

    def run_until(self, svc, pred, timeout=3):
        end = time.monotonic() + timeout
        while not pred() and time.monotonic() < end:
            svc.poll()
            time.sleep(0.02)

    def test_start_and_stop(self):
        s = self.make(["sleep", "30"])
        s.start()
        pid = s.proc.pid
        self.assertEqual(s.state, "running")
        s.stop()
        self.assertEqual(s.state, "stopped")
        self.assertIsNone(s.proc)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_a_crashed_child_is_restarted(self):
        s = self.make(["sleep", "30"])
        s.start()
        first = s.proc.pid
        os.kill(first, signal.SIGKILL)
        self.run_until(s, lambda: s.proc is not None and s.proc.pid != first)
        self.assertEqual(s.state, "running")
        self.assertNotEqual(s.proc.pid, first)
        self.assertIn("restarting", self.events)
        s.stop()

    def test_gives_up_after_repeated_failures(self):
        s = self.make(["false"])
        s.start()
        self.run_until(s, lambda: s.state == "failed")
        self.assertEqual(s.state, "failed")
        self.assertEqual(len(s.failures), len(services.RESTART_DELAYS) + 1)

    def test_missing_program_fails_without_crashing(self):
        s = self.make(["/nonexistent/ux-glass-test"])
        s.start()
        self.run_until(s, lambda: s.state == "failed")
        self.assertEqual(s.state, "failed")

    def test_stop_kills_a_child_that_ignores_sigterm(self):
        services.STOP_GRACE = 0.3
        s = self.make(["sh", "-c", "trap '' TERM; sleep 30"])
        s.start()
        time.sleep(0.2)                       # let the shell set its trap
        s.stop()
        self.assertEqual(s.state, "stopped")
        services.STOP_GRACE = 3.0

    def test_no_restart_while_stopping(self):
        s = self.make(["sleep", "30"])
        s.start()
        s.stop()
        s.poll()
        self.assertIsNone(s.proc)
        self.assertNotIn("restarting", self.events)

    def test_output_goes_to_its_log(self):
        s = self.make(["sh", "-c", "echo hello-from-child"])
        s.start()
        s.proc.wait()
        s.stopping = True
        with open(s.log_path) as f:
            self.assertIn("hello-from-child", f.read())


    def test_clean_exit_ends_instead_of_restarting(self):
        s = self.make(["true"], clean_exit_ends=True)
        s.start()
        self.run_until(s, lambda: s.state == "ended")
        self.assertEqual(s.state, "ended")
        self.assertNotIn("restarting", self.events)

    def test_log_is_rotated_per_run(self):
        s = self.make(["sh", "-c", "echo run-one"])
        s.start()
        s.proc.wait()
        s2 = self.make(["sh", "-c", "echo run-two"])
        s2.start()
        s2.proc.wait()
        with open(s2.log_path) as f:
            now = f.read()
        with open(s2.log_path + ".old") as f:
            old = f.read()
        self.assertIn("run-two", now)
        self.assertNotIn("run-one", now)
        self.assertIn("run-one", old)


class ForeignBridgeTest(unittest.TestCase):
    def test_only_python_running_uxhid_counts(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(d, "uxhid.py")
            with open(script, "w") as f:
                f.write("import time\ntime.sleep(30)\n")
            viewer = subprocess.Popen(["sh", "-c", "sleep 30", "uxhid.py"])   # mentions it, isn't one
            bridge = subprocess.Popen([sys.executable, script, "--mode", "all"])
            try:
                time.sleep(0.3)
                pids = services.foreign_bridge()
                self.assertIn(bridge.pid, pids)
                self.assertNotIn(viewer.pid, pids)
            finally:
                for p in (viewer, bridge):
                    p.kill()
                    p.wait()


class SingleInstanceTest(unittest.TestCase):
    def test_second_lock_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            services.LOCK = os.path.join(d, "ux-glass.lock")
            first = services.single_instance()
            self.assertIsNotNone(first)
            # a second open file description can't take the lock
            self.assertIsNone(services.single_instance())
            first.close()
            again = services.single_instance()
            self.assertIsNotNone(again)
            again.close()


class AutostartTest(unittest.TestCase):
    def test_toggle(self):
        with tempfile.TemporaryDirectory() as d:
            services.AUTOSTART = os.path.join(d, "autostart", "ux-glass.desktop")
            self.assertFalse(services.autostart_enabled())
            services.set_autostart(True)
            self.assertTrue(services.autostart_enabled())
            with open(services.AUTOSTART) as f:
                text = f.read()
            self.assertIn("Exec=" + services.launcher(), text)
            services.set_autostart(False)
            self.assertFalse(services.autostart_enabled())


if __name__ == "__main__":
    unittest.main()
