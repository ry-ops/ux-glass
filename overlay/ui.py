"""ux-glass app chrome: the tray icon with its menu and the Help window,
styled after the m0n0 KDE theme (monochrome ink)."""

import services

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QDialog, QGridLayout, QLabel, QMenu, QPushButton,
                             QSystemTrayIcon, QVBoxLayout)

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


class Tray:
    """Panel icon; its menu holds Help, Step aside, Landscape and Quit."""

    def __init__(self, overlay, app):
        self.overlay = overlay
        self.help = None
        self.icon = QSystemTrayIcon(phone_icon())
        self.icon.setToolTip("ux-glass")
        menu = QMenu()
        menu.setStyleSheet(MENU_STYLE)
        self.menu = menu                      # keep a reference: Qt doesn't own it
        self.a_help = QAction("Help", menu, triggered=self.show_help)
        self.a_aside = QAction("Step aside", menu, checkable=True, triggered=self.set_aside)
        self.a_land = QAction("Landscape", menu, checkable=True, triggered=self.set_landscape)
        self.a_pan = QAction("Reverse sideways swipe", menu, checkable=True, triggered=self.set_pan_reversed)
        self.a_status = QAction("Starting…", menu, enabled=False)
        self.a_login = QAction("Start on login", menu, checkable=True, triggered=self.set_login)
        self.a_quit = QAction("Quit ux-glass", menu, triggered=app.quit)
        for a in (self.a_status, None, self.a_help, None, self.a_aside, self.a_land, self.a_pan,
                  None, self.a_login, self.a_quit):
            menu.addSeparator() if a is None else menu.addAction(a)
        menu.aboutToShow.connect(self.sync)
        self.icon.setContextMenu(menu)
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
        if reason == QSystemTrayIcon.ActivationReason.Trigger:        # left click
            self.set_aside(self.overlay.isVisible())

    def show_help(self):
        if self.help is None:
            self.help = HelpWindow()
        self.help.show()
        self.help.raise_()

    def set_aside(self, aside):
        self.overlay.setVisible(not aside)

    def set_pan_reversed(self, on):
        self.overlay.pan_sign = -1 if on else 1

    def set_landscape(self, on):
        self.overlay.set_landscape(on)
