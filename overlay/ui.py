"""ux-glass app chrome: the tray icon with its menu and the Help window,
styled after the m0n0 KDE theme (monochrome ink)."""

import math
import os
import subprocess

import diagnostics
import services
import settings as settings_mod

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                             QLineEdit, QMenu, QPlainTextEdit, QPushButton, QSpinBox,
                             QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget)

BG, TEXT, WHITE = "#231F20", "#E6E4E4", "#FFFFFF"
G1, G2, G3, G4, G5, G6 = "#2E2A2B", "#3A3637", "#4A4647", "#5C5859", "#8E8A8B", "#A8A4A5"

# (keys, what it does on the phone); one list feeds the Help window
COMMANDS = [
    ("Click", "Tap"),
    ("Quick click-drag sideways", "Swipe between pages (flick, don't hold first)"),
    ("Click, hold, then drag", "Drag (select text, move icons)"),
    ("Scroll / two-finger swipe up-down", "Scroll"),
    ("Two-finger swipe sideways", "Swipe between pages"),
    ("Type", "Type (keys by position, US layout)"),
    ("Ctrl + C, V, X, A, Z", "Cmd shortcuts: Ctrl works as Cmd"),
    ("F1  or  Ctrl + H", "Home Screen"),
    ("F2", "App Switcher (click empty space to leave)"),
    ("Meta + Ctrl + U", "Step ux-glass aside / bring it back"),
    ("Ctrl + Alt + R", "Portrait / landscape mapping"),
    ("Ctrl + Alt + Q  or  ✕ on the frame", "Quit ux-glass"),
]

def app_switcher_setup(pc_name=None):
    name = f'"{pc_name}" (this PC)' if pc_name else "this PC's Bluetooth name"
    return ("App Switcher setup, once per phone: on the iPhone open Settings › Accessibility › Touch › "
            f"AssistiveTouch › Pointer Devices › Devices › {name} › Customize Additional Buttons. "
            "When it asks for a button, press F2 over the mirror, then choose App Switcher.")

MENU_STYLE = f"""
QMenu {{ background: {BG}; color: {TEXT}; border: 1px solid {G3}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {G2}; color: {WHITE}; }}
QMenu::item:checked {{ color: {WHITE}; }}
QMenu::separator {{ height: 1px; background: {G2}; margin: 5px 8px; }}
"""

HELP_STYLE = f"""
QDialog {{ background: {BG}; }}
QLabel {{ color: {TEXT}; }}
QLabel#title {{ color: {WHITE}; font-size: 15pt; font-weight: 600; }}
QLabel#sub {{ color: {G5}; }}
QLabel#key {{ color: {WHITE}; background: {G2}; border: 1px solid {G3}; border-radius: 6px; padding: 3px 9px; }}
QLabel#note {{ color: {G6}; }}
QPushButton {{ color: {TEXT}; background: {G1}; border: 1px solid {G3}; border-radius: 8px; padding: 6px 20px; }}
QPushButton:hover {{ background: {G2}; color: {WHITE}; }}
"""

SETTINGS_STYLE = HELP_STYLE + f"""
QWidget#page {{ background: {BG}; }}
QTabWidget::pane {{ border: 1px solid {G3}; border-radius: 8px; top: -1px; }}
QTabBar::tab {{ color: {G5}; background: {G1}; border: 1px solid {G3}; border-bottom: none;
               border-top-left-radius: 6px; border-top-right-radius: 6px; padding: 6px 16px; margin-right: 2px; }}
QTabBar::tab:selected {{ color: {WHITE}; background: {G2}; }}
QCheckBox {{ color: {TEXT}; spacing: 8px; }}
QLineEdit, QSpinBox, QPlainTextEdit {{ color: {TEXT}; background: {G1}; border: 1px solid {G3};
               border-radius: 6px; padding: 4px 6px; selection-background-color: {G3}; }}
QPlainTextEdit {{ font-family: monospace; font-size: 9pt; }}
QPushButton:disabled {{ color: {G4}; }}
QLabel#ok {{ color: {WHITE}; background: #24402B; border-radius: 6px; padding: 8px; }}
QLabel#warn {{ color: {WHITE}; background: #4A3D1E; border-radius: 6px; padding: 8px; }}
QLabel#bad {{ color: {WHITE}; background: #4D2323; border-radius: 6px; padding: 8px; }}
QLabel#field {{ color: {G5}; }}
"""


def phone_icon(size=64):
    """A rounded phone outline in the theme's text colour, drawn so no asset is needed."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    w = size * 0.5
    body = QRectF((size - w) / 2, size * 0.06, w, size * 0.88)
    path = QPainterPath()
    path.addRoundedRect(body, size * 0.12, size * 0.12)
    p.setPen(QPen(QColor(TEXT), size * 0.07))
    p.drawPath(path)
    p.setBrush(QColor(TEXT))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(size / 2 - size * 0.08, size * 0.13, size * 0.16, size * 0.05), 2, 2)
    p.drawEllipse(QPointF(size / 2, size * 0.55), size * 0.08, size * 0.08)    # a touch
    p.end()
    return QIcon(pm)


class HelpWindow(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ux-glass help")
        # the phone frame is kept above normal windows; Help must not open behind it
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowIcon(phone_icon())
        self.setStyleSheet(HELP_STYLE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        title = QLabel("ux-glass")
        title.setObjectName("title")
        sub = QLabel("Use your iPhone from this PC, through the mirror window.")
        sub.setObjectName("sub")
        lay.addWidget(title)
        lay.addWidget(sub)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for row, (keys, what) in enumerate(COMMANDS):
            k = QLabel(keys)
            k.setObjectName("key")
            grid.addWidget(k, row, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(QLabel(what), row, 1)
        lay.addSpacing(6)
        lay.addLayout(grid)
        note = QLabel(app_switcher_setup(services.bluetooth_name()))
        note.setObjectName("note")
        note.setWordWrap(True)
        lay.addSpacing(6)
        lay.addWidget(note)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        lay.addSpacing(4)
        lay.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.setFixedWidth(500)


class Context:
    """What the Settings window and tray act on, built by overlay.main()."""

    def __init__(self, overlay, bridge, settings, helpers=None, attached=False):
        self.overlay = overlay
        self.bridge = bridge
        self.settings = settings
        self.helpers = helpers if helpers is not None else []
        self.attached = attached

    def helper(self, name):
        return next((h for h in self.helpers if h.name == name), None)

    def helper_states(self):
        return {h.label: h.state for h in self.helpers}

    def bridge_log(self):
        h = self.helper("bridge")
        return h.log_path if h else os.path.join(services.STATE, "bridge.log")

    def apply_interval(self):
        self.bridge.send(f"interval {self.settings['report_interval_ms']}")

    def restart_bridge(self):
        """Restart the bridge with the current settings. False when ux-glass didn't start it."""
        h = self.helper("bridge")
        if h is None:
            return False
        h.restart(services.bridge_argv(self.settings["bt_name"]))
        return True


class _Replies(QObject):
    """Carries a bridge reply from the bridge thread to the GUI thread."""
    status = pyqtSignal(str)


class SettingsWindow(QDialog):
    """Settings in three tabs: General, Bluetooth and Debugging."""

    REFRESH_MS = 2000

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.cfg = ctx.settings
        self.last_reply = ""
        self.devices = []
        self.replies = _Replies()
        self.replies.status.connect(self._on_status)
        self.setWindowTitle("ux-glass settings")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)   # above the phone frame
        self.setWindowIcon(phone_icon())
        self.setStyleSheet(SETTINGS_STYLE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._general(), "General")
        self.tabs.addTab(self._bluetooth(), "Bluetooth")
        self.tabs.addTab(self._debugging(), "Debugging")
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        lay.addWidget(self.tabs)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        lay.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.resize(640, 640)

    @staticmethod
    def _page():
        w = QWidget()
        w.setObjectName("page")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        return w, lay

    @staticmethod
    def _note(text):
        n = QLabel(text)
        n.setObjectName("note")
        n.setWordWrap(True)
        return n

    # --- General -------------------------------------------------------------
    def _general(self):
        page, lay = self._page()
        ov = self.ctx.overlay
        self.c_land = QCheckBox("Landscape mapping (Ctrl+Alt+R)")
        self.c_land.toggled.connect(ov.set_landscape)        # the overlay saves it
        self.c_pan = QCheckBox("Reverse sideways swipe")
        self.c_pan.toggled.connect(self._set_pan)
        self.c_cmd = QCheckBox("PC Ctrl works as iOS Cmd")
        self.c_cmd.toggled.connect(self._set_cmd)
        self.c_login = QCheckBox("Start ux-glass on login")
        self.c_login.toggled.connect(services.set_autostart)
        for c in (self.c_land, self.c_pan, self.c_cmd, self.c_login):
            lay.addWidget(c)
        lay.addSpacing(8)
        lay.addWidget(self._note("These apply the next time ux-glass starts:"))
        self.c_frame = QCheckBox("Phone frame around the mirror (no title bar, rounded corners)")
        self.c_frame.toggled.connect(lambda on: self.cfg.set("frame", on))
        lay.addWidget(self.c_frame)
        form = QFormLayout()
        self.e_aspect = QLineEdit()
        self.e_aspect.setPlaceholderText(settings_mod.DEFAULTS["aspect"])
        self.e_aspect.editingFinished.connect(self._set_aspect)
        form.addRow(QLabel("Phone screen W:H (portrait)"), self.e_aspect)
        lay.addLayout(form)
        self.l_aspect = self._note("")
        lay.addWidget(self.l_aspect)
        lay.addStretch(1)
        lay.addWidget(self._note(f"Saved in {self.cfg.path}. Command-line options override them "
                                 "for one run."))
        return page

    def _set_pan(self, on):
        self.ctx.overlay.pan_sign = -1 if on else 1
        self.cfg.set("pan_reversed", on)

    def _set_cmd(self, on):
        self.ctx.overlay.ctrl_as_cmd = on
        self.cfg.set("ctrl_as_cmd", on)

    def _set_aspect(self):
        text = self.e_aspect.text().strip() or settings_mod.DEFAULTS["aspect"]
        try:
            settings_mod.parse_aspect(text)
        except ValueError:
            self.l_aspect.setText(f"\"{text}\" isn't W:H, e.g. 1320:2868. Not saved.")
            return
        self.l_aspect.setText("")
        self.cfg.set("aspect", text)

    # --- Bluetooth -----------------------------------------------------------
    def _bluetooth(self):
        page, lay = self._page()
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.e_name = QLineEdit()
        self.e_name.setPlaceholderText(f"this PC's name ({services.bluetooth_name() or 'unknown'})")
        apply = QPushButton("Apply and restart the bridge")
        apply.clicked.connect(self._apply_name)
        self.b_apply_name = apply
        row = QHBoxLayout()
        row.addWidget(self.e_name, 1)
        row.addWidget(apply)
        form.addRow(QLabel("Advertised name"), row)
        self.s_interval = QSpinBox()
        self.s_interval.setRange(4, 100)
        self.s_interval.setSuffix(" ms")
        self.s_interval.valueChanged.connect(self._set_interval)
        form.addRow(QLabel("Delay between reports"), self.s_interval)
        lay.addLayout(form)
        lay.addWidget(self._note(
            "Advertised name: what the bridge advertises over Bluetooth LE. An iPhone that already "
            "knows this PC keeps showing the PC's own name: both use the same Bluetooth address, "
            "and once connected iOS reads the PC's name from it."))
        lay.addWidget(self._note(
            "Delay between reports: 12 ms is reliable; at 4 ms the phone drops reports. "
            "Applies at once."))
        if self.ctx.attached:
            apply.setEnabled(False)
            lay.addWidget(self._note("Attached to a bridge ux-glass didn't start: the name can't "
                                     "be changed from here."))
        lay.addStretch(1)
        return page

    def _apply_name(self):
        self.cfg.set("bt_name", self.e_name.text().strip())
        self.ctx.restart_bridge()             # main() re-sends the report delay once it runs

    def _set_interval(self, ms):
        if self.cfg.set("report_interval_ms", int(ms)):
            self.ctx.apply_interval()

    # --- Debugging -----------------------------------------------------------
    def _debugging(self):
        page, lay = self._page()
        self.l_verdict = QLabel("Checking…")
        self.l_verdict.setObjectName("warn")
        self.l_verdict.setWordWrap(True)
        lay.addWidget(self.l_verdict)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.fields = {}
        for row, (key, label) in enumerate((("helpers", "Helpers"), ("link", "Phone link"),
                                            ("device", "Phone device"), ("inputs", "Inputs on"),
                                            ("devices", "Bluetooth devices"))):
            k = QLabel(label)
            k.setObjectName("field")
            v = QLabel("…")
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(k, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(v, row, 1)
            self.fields[key] = v
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        buttons = QGridLayout()
        for i, (text, fn, tip) in enumerate((
                ("Refresh", self.refresh, "Ask the bridge and BlueZ again"),
                ("Test pointer", self.test_pointer,
                 "Move the phone's pointer in a circle, without tapping"),
                ("Release keys", lambda: self.ctx.bridge.send("release"),
                 "Let go of every key and button on the phone"),
                ("Restart bridge", self._restart_bridge, "Stop and start the Bluetooth bridge"),
                ("Open logs folder", self.open_logs, services.STATE),
                ("Copy diagnostics", self.copy_report,
                 "Copy status, devices, settings and the log's end to the clipboard"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            buttons.addWidget(b, i // 3, i % 3)
            if text == "Restart bridge":
                b.setEnabled(not self.ctx.attached)
        lay.addLayout(buttons)
        self.l_copied = self._note("")
        lay.addWidget(self.l_copied)

        self.l_fix = self._note("")
        self.l_fix.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.l_fix)

        top = QHBoxLayout()
        top.addWidget(self._note("Bridge log"), 1)
        self.c_reports = QCheckBox("Show every report")
        self.c_reports.toggled.connect(lambda _: self._show_log())
        top.addWidget(self.c_reports)
        lay.addLayout(top)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        lay.addWidget(self.log_view, 1)
        return page

    def refresh(self):
        if self.tabs.currentIndex() != 2:
            return
        self.ctx.bridge.query("status", self.replies.status.emit)
        self.devices = diagnostics.bluez_devices()
        self._show_log()

    def _on_status(self, reply):
        self.last_reply = reply
        st = diagnostics.parse_status(reply)
        states = self.ctx.helper_states()
        level, text = diagnostics.verdict(states.get("Bluetooth"), st, self.devices)
        self.l_verdict.setObjectName(level)
        self.l_verdict.setText(text)
        self.l_verdict.style().unpolish(self.l_verdict)    # restyle for the new object name
        self.l_verdict.style().polish(self.l_verdict)
        f = self.fields
        f["helpers"].setText(", ".join(f"{k}: {v}" for k, v in states.items())
                             or "attached to a running UxPlay and bridge")
        if st is None:
            for k in ("link", "device", "inputs"):
                f[k].setText("—")
        else:
            f["link"].setText({"LE": "Bluetooth LE (right)", "BR/EDR": "classic BR/EDR (iOS ignores the pointer)"}
                              .get(st["link"], st["link"] or "not known yet"))
            dev = st["device"]
            match = next((d for d in self.devices if d["path"] == dev), None)
            f["device"].setText(f"{match['name']} {match['address']} ({match['address_type']})"
                                if match else (dev or "none"))
            names = {1: "keyboard", 2: "scroll", 3: "pointer", 4: "touch"}
            subs = st["subscribed"]
            f["inputs"].setText(", ".join(f"{names.get(r, r)} {'on' if v else 'off'}"
                                          for r, v in sorted(subs.items())) or "—")
        f["devices"].setText("\n".join(
            f"{d['name'] or '?'}  {d['address']} ({d['address_type']})"
            f"{'  connected' if d['connected'] else ''}{'  paired' if d['paired'] else ''}"
            for d in self.devices) or "none paired or connected")
        self._show_fix(st)

    def _show_fix(self, st):
        classic = st and st["link"] == "BR/EDR"
        unopened = (st and not st["device"] and st["subscribed"] and not any(st["subscribed"].values())
                    and any(d["connected"] for d in self.devices))
        if not (classic or unopened):
            self.l_fix.setText("")
            return
        match = (next((d for d in self.devices if d["path"] == st["device"]), None)
                 or next((d for d in self.devices if d["connected"] and d["icon"] == "phone"), None)
                 or next((d for d in self.devices if d["connected"]), None))
        addr = match["address"] if match else "<phone address>"
        self.l_fix.setText(
            "Fix a classic-only pairing: (1) on the phone, Settings › Bluetooth › ⓘ next to this PC › "
            f"Forget This Device; (2) on the PC, run: bluetoothctl remove {addr}; (3) on the phone, "
            "turn Bluetooth off and on, then pair this PC under Other Devices while ux-glass runs. "
            "This also removes the phone's audio and calls pairing with this PC.")

    def _show_log(self):
        bar = self.log_view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        text = diagnostics.log_tail(self.ctx.bridge_log(), 300, self.c_reports.isChecked())
        if text != self.log_view.toPlainText():
            self.log_view.setPlainText(text)
            if at_end:
                bar.setValue(bar.maximum())

    def test_pointer(self):
        """A circle around the screen's centre with no button held: visible on the phone, never a tap."""
        for i in range(73):
            a = 2 * math.pi * i / 72
            self.ctx.bridge.send(f"abs {0.5 + 0.3 * math.cos(a):.4f} {0.5 + 0.2 * math.sin(a):.4f} 0")

    def _restart_bridge(self):
        if self.ctx.restart_bridge():
            QTimer.singleShot(1800, self.refresh)

    def open_logs(self):
        subprocess.Popen(["xdg-open", services.STATE], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)

    def copy_report(self):
        text = diagnostics.report(self.ctx.helper_states(), self.last_reply, self.devices,
                                  self.cfg.values, self.ctx.bridge_log())
        QGuiApplication.clipboard().setText(text)
        self.l_copied.setText("Diagnostics copied to the clipboard.")
        QTimer.singleShot(4000, lambda: self.l_copied.setText(""))

    # --- show / hide -----------------------------------------------------------
    def sync(self):
        """Fill the controls from the live state, without triggering their handlers."""
        ov, cfg = self.ctx.overlay, self.cfg
        for w, v in ((self.c_land, ov.landscape), (self.c_pan, ov.pan_sign < 0),
                     (self.c_cmd, ov.ctrl_as_cmd), (self.c_login, services.autostart_enabled()),
                     (self.c_frame, cfg["frame"])):
            w.blockSignals(True)
            w.setChecked(v)
            w.blockSignals(False)
        self.e_aspect.setText(cfg["aspect"])
        self.e_name.setText(cfg["bt_name"])
        self.s_interval.blockSignals(True)
        self.s_interval.setValue(cfg["report_interval_ms"])
        self.s_interval.blockSignals(False)

    def present(self, tab=0):
        self.sync()
        self.tabs.setCurrentIndex(tab)
        self.show()
        self.raise_()
        self.activateWindow()
        self.timer.start(self.REFRESH_MS)
        self.refresh()

    def hideEvent(self, ev):
        self.timer.stop()
        super().hideEvent(ev)


MENU_WINDOW_STYLE = f"""
QWidget#menuwin {{ background: {BG}; border: 1px solid {G3}; border-radius: 8px; }}
QPushButton {{ color: {TEXT}; background: transparent; border: none; border-radius: 5px;
               padding: 6px 18px 6px 8px; text-align: left; }}
QPushButton:hover, QPushButton:focus {{ background: {G2}; color: {WHITE}; outline: none; }}
QPushButton:checked {{ color: {WHITE}; }}
QLabel {{ color: {G5}; padding: 6px 18px 6px 30px; }}
QFrame#sep {{ background: {G2}; }}
"""


def _check_icon(on, size=14):
    """A tick for checked items, or blank of the same size, so all labels line up."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    if on:
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(WHITE), 1.8))
        p.drawPolyline([QPointF(size * 0.18, size * 0.55), QPointF(size * 0.42, size * 0.78),
                        QPointF(size * 0.84, size * 0.24)])
        p.end()
    return QIcon(pm)


class MenuWindow(QWidget):
    """The tray menu as a small window, for a left click on the tray icon. On Wayland
    a popup menu can't open from a tray click (no input on any of our windows), so
    this is a frameless window instead; kwin-follow.js puts it at the pointer. It
    lists the menu's actions; a pick runs the action and closes it, as does Esc or
    a click elsewhere."""

    CAPTION = "ux-glass menu"                 # kwin-follow.js finds it by this and the pid

    def __init__(self, menu, before_show=None):
        super().__init__()
        self.menu = menu
        self.before_show = before_show
        self.was_active = False
        self.setWindowTitle(self.CAPTION)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(MENU_WINDOW_STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.box = QWidget()
        self.box.setObjectName("menuwin")
        self.lay = QVBoxLayout(self.box)
        self.lay.setContentsMargins(6, 6, 6, 6)
        self.lay.setSpacing(0)
        outer.addWidget(self.box)
        self.rows = []
        self.never_active = QTimer(self, singleShot=True, interval=8000)
        self.never_active.timeout.connect(self._maybe_close)

    def _build(self):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.rows = []
        from PyQt6.QtWidgets import QFrame
        for a in self.menu.actions():
            if not a.isVisible():
                continue
            if a.isSeparator():
                holder = QWidget()
                hl = QVBoxLayout(holder)
                hl.setContentsMargins(8, 5, 8, 5)
                sep = QFrame()
                sep.setObjectName("sep")
                sep.setFixedHeight(1)
                hl.addWidget(sep)
                self.lay.addWidget(holder)
                continue
            if not a.isEnabled():
                self.lay.addWidget(QLabel(a.text()))
                continue
            b = QPushButton(_check_icon(a.isCheckable() and a.isChecked()), a.text())
            b.setFlat(True)
            b.clicked.connect(lambda _=False, a=a: self._pick(a))
            self.lay.addWidget(b)
            self.rows.append((b, a))

    def _pick(self, action):
        self.hide()
        action.trigger()                      # a checkable action toggles, as in the menu

    def popup(self):
        if self.before_show:
            self.before_show()
        self._build()
        self.adjustSize()
        self.was_active = False
        if self.isVisible():
            self.hide()                       # shown again: KWin places it at the pointer anew
        self.show()
        self.raise_()
        self.activateWindow()
        if self.rows:
            self.rows[0][0].setFocus()
        self.never_active.start()

    def _maybe_close(self):
        # never got focus (so a click elsewhere wouldn't close it) and not in use
        if self.isVisible() and not self.isActiveWindow() and not self.underMouse():
            self.hide()

    def changeEvent(self, ev):
        if ev.type() == ev.Type.ActivationChange:
            if self.isActiveWindow():
                self.was_active = True
            elif self.was_active:
                self.hide()                   # clicked elsewhere
        super().changeEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(ev)


class Tray:
    """Panel icon; its menu holds Help, Settings, Step aside, Landscape and Quit.
    Right click: Plasma shows the menu itself. Left click: the same menu, as MenuWindow."""

    def __init__(self, overlay, app, ctx=None):
        self.overlay = overlay
        self.ctx = ctx
        self.help = None
        self.settings_win = None
        self.icon = QSystemTrayIcon(phone_icon())
        self.icon.setToolTip("ux-glass")
        menu = QMenu()
        menu.setStyleSheet(MENU_STYLE)
        self.menu = menu                      # keep a reference: Qt doesn't own it
        self.a_help = QAction("Help", menu, triggered=self.show_help)
        self.a_settings = QAction("Settings…", menu, triggered=lambda: self.show_settings(0))
        self.a_debug = QAction("Debugging…", menu, triggered=lambda: self.show_settings(2))
        self.a_aside = QAction("Step aside", menu, checkable=True, triggered=self.set_aside)
        self.a_land = QAction("Landscape", menu, checkable=True, triggered=self.set_landscape)
        self.a_pan = QAction("Reverse sideways swipe", menu, checkable=True, triggered=self.set_pan_reversed)
        self.a_status = QAction("Starting…", menu, enabled=False)
        self.a_login = QAction("Start on login", menu, checkable=True, triggered=self.set_login)
        self.a_quit = QAction("Quit ux-glass", menu, triggered=app.quit)
        if ctx is None:                       # no settings to show (tests)
            self.a_settings.setVisible(False)
            self.a_debug.setVisible(False)
        for a in (self.a_status, None, self.a_help, self.a_settings, self.a_debug, None, self.a_aside, self.a_land, self.a_pan,
                  None, self.a_login, self.a_quit):
            menu.addSeparator() if a is None else menu.addAction(a)
        menu.aboutToShow.connect(self.sync)
        self.icon.setContextMenu(menu)
        self.menu_win = MenuWindow(menu, before_show=self.sync)
        self.icon.activated.connect(self.on_activated)
        self.icon.show()

    def sync(self):
        self.a_aside.setChecked(not self.overlay.isVisible())
        self.a_land.setChecked(self.overlay.landscape)
        self.a_pan.setChecked(self.overlay.pan_sign < 0)
        self.a_login.setChecked(services.autostart_enabled())

    def set_status(self, text):
        self.a_status.setText(text)
        self.icon.setToolTip("ux-glass\n" + text)

    def set_login(self, on):
        services.set_autostart(on)

    def on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:        # left click: the menu
            self.menu_win.popup()

    def show_help(self):
        if self.help is None:
            self.help = HelpWindow()
        self.help.show()
        self.help.raise_()

    def show_settings(self, tab=0):
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self.ctx)
        self.settings_win.present(tab)

    def _save(self, key, value):
        if self.ctx is not None:
            self.ctx.settings.set(key, value)

    def set_aside(self, aside):
        self.overlay.setVisible(not aside)

    def set_pan_reversed(self, on):
        self.overlay.pan_sign = -1 if on else 1
        self._save("pan_reversed", bool(on))

    def set_landscape(self, on):
        self.overlay.set_landscape(on)       # the overlay saves it
