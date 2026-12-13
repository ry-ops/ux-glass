#!/usr/bin/env python3
"""Capture only the UxPlay mirror window.

  python3 mirrorshot.py OUT.png

Asks KWin (scripting D-Bus API) for the current geometry of the UxPlay window
(resource class GStreamer), keeps it above other windows so nothing overlaps it,
takes a screen shot, crops it to the window and deletes the full-screen image
straight away. Prints the crop and the window geometry.

  python3 mirrorshot.py --release     # clear keepAbove again
  python3 mirrorshot.py OUT.png --no-raise   # capture without raising the window
"""

import os
import subprocess
import sys
import tempfile
import time

from PIL import Image

ENV = dict(os.environ, WAYLAND_DISPLAY="wayland-0", XDG_SESSION_TYPE="wayland",
           DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/1000/bus", DISPLAY=":0")

KWIN_JS = """
const ws = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (const w of ws) {
    if (w.resourceClass == "GStreamer") {
        %s
        const g = w.frameGeometry;
        print("UXSHOT|%s|" + Math.round(g.x) + "," + Math.round(g.y) + "," +
              Math.round(g.width) + "," + Math.round(g.height) + "|" + w.minimized);
    }
}
"""


def kwin(keep_above):
    tag = f"{os.getpid()}-{time.monotonic_ns()}"
    fd, js = tempfile.mkstemp(suffix=".js")
    with os.fdopen(fd, "w") as f:
        f.write(KWIN_JS % ("" if keep_above is None else f"w.keepAbove = {str(keep_above).lower()};", tag))
    try:
        q = ["qdbus6", "org.kde.KWin", "/Scripting"]
        subprocess.run(q + ["org.kde.kwin.Scripting.loadScript", js, "uxshot"], env=ENV,
                       check=True, capture_output=True)
        subprocess.run(q + ["org.kde.kwin.Scripting.start"], env=ENV, check=True, capture_output=True)
        geo = None
        for _ in range(20):
            time.sleep(0.1)
            log = subprocess.run(["journalctl", "--user", "--since", "-20s", "--no-pager", "-o", "cat"],
                                 capture_output=True, text=True).stdout
            for line in log.splitlines():
                if f"UXSHOT|{tag}|" in line:
                    parts = line.split("|")
                    geo = tuple(int(v) for v in parts[2].split(","))
                    if parts[3] == "true":
                        sys.exit("mirror window is minimised")
            if geo:
                break
        subprocess.run(q + ["org.kde.kwin.Scripting.unloadScript", "uxshot"], env=ENV, capture_output=True)
        if not geo:
            sys.exit("no UxPlay (GStreamer) window found")
        return geo
    finally:
        os.unlink(js)


def main():
    if sys.argv[1:] == ["--release"]:
        print("released", kwin(False))
        return
    raise_it = "--no-raise" not in sys.argv     # --no-raise: leave stacking alone (overlay on top is transparent)
    out = [a for a in sys.argv[1:] if a != "--no-raise"][0]
    x, y, w, h = kwin(True if raise_it else None)
    time.sleep(0.2)                           # let the compositor restack
    fd, full = tempfile.mkstemp(suffix=".png", dir=os.path.dirname(os.path.abspath(out)))
    os.close(fd)
    try:
        subprocess.run(["spectacle", "-b", "-n", "-f", "-o", full], env=ENV, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        Image.open(full).crop((x, y, x + w, y + h)).save(out)
    finally:
        os.unlink(full)
    print(out, f"window={x},{y},{w},{h}")


if __name__ == "__main__":
    main()
