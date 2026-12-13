#!/usr/bin/env python3
"""Measure how far the AssistiveTouch pointer moves per relative-mouse report.

Needs uxhid.py running (mode rel or all), the phone connected with
AssistiveTouch on, mirrored by UxPlay, on a static screen (e.g. App Library).

  python3 calibrate.py OUTDIR axis step reports [repeats]
  python3 calibrate.py OUTDIR locate          # where is the pointer now?

For each measurement: home the pointer to the top-left corner, send REPORTS
relative reports of STEP counts along AXIS (x or y), capture the mirror window,
park the pointer bottom-right, capture again. The pointer is the difference blob
that isn't in the bottom-right corner. Positions are fractions of the phone
screen (0..1), found from the mirror image.

Captures are written to OUTDIR and kept only for the measurement in progress.
"""

import os
import socket
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "ux-glass-hid.sock")
ASPECT = 1179 / 2556          # iPhone 6.1" class width/height; checked against capture
TITLE_BAR = 30                # UxPlay window decoration height in the crop


def hid(*args):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(SOCK)
    s.sendall((" ".join(str(a) for a in args) + "\n").encode())
    r = s.makefile().readline().strip()
    if not r.startswith("ok"):
        raise RuntimeError(r)
    return r


def shot(path):
    subprocess.run([sys.executable, os.path.join(HERE, "mirrorshot.py"), path],
                   check=True, capture_output=True)
    return Image.open(path).convert("L")


def phone_rect(img):
    """Phone screen inside the mirror crop: left edge and vertical extent from
    the leftmost non-black column; width from the aspect ratio."""
    w, h = img.size
    px = img.load()
    left = next(x for x in range(6, w) if sum(px[x, y] > 40 for y in range(TITLE_BAR, h, 4)) > 20)
    col = left + 6
    ys = [y for y in range(TITLE_BAR, h) if px[col, y] > 15]
    top, bottom = (ys[0], ys[-1]) if ys else (TITLE_BAR, h - 1)
    height = bottom - top + 1
    return left, top, height * ASPECT, height


def blobs(a, b, threshold=28, cell=6):
    """Clusters of changed pixels between two equally sized grey images."""
    w, h = a.size
    pa, pb = a.load(), b.load()
    cells = {}
    for y in range(TITLE_BAR, h):
        for x in range(w):
            if abs(pa[x, y] - pb[x, y]) > threshold:
                cells.setdefault((x // cell, y // cell), []).append((x, y))
    groups, seen = [], set()
    for c in cells:
        if c in seen:
            continue
        stack, pts = [c], []
        seen.add(c)
        while stack:
            cx, cy = stack.pop()
            pts += cells[(cx, cy)]
            for n in ((cx + dx, cy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if n in cells and n not in seen:
                    seen.add(n)
                    stack.append(n)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        groups.append((sum(xs) / len(xs), sum(ys) / len(ys), len(pts),
                       max(xs) - min(xs) + 1, max(ys) - min(ys) + 1))
    return groups


def pointer_blob(groups, rect):
    """The pointer is a compact blob (roughly 8-30 px across) away from the
    bottom-right parking corner."""
    left, top, pw, ph = rect
    cand = [g for g in groups if 30 <= g[2] <= 1500 and g[3] <= 40 and g[4] <= 40]
    if len(cand) == 2:                         # drop the parked pointer (furthest down-right)
        cand.remove(max(cand, key=lambda g: g[0] + g[1]))
    return cand


def measure(outdir, axis, step, reports):
    hid("home", "tl", 40, 400)
    dx, dy = (step * reports, 0) if axis == "x" else (0, step * reports)
    if step and reports:
        hid("move", dx, dy, step)
    a = shot(os.path.join(outdir, "a.png"))
    hid("home", "br", 40, 400)
    b = shot(os.path.join(outdir, "b.png"))
    if a.size != b.size:
        return None, "window resized between captures"
    rect = phone_rect(b)
    far = pointer_blob(blobs(a, b), rect)
    if len(far) != 1:
        return None, f"expected 1 pointer blob, found {len(far)}: {[(round(g[0]), round(g[1]), g[2]) for g in far]}"
    x, y = far[0][0], far[0][1]
    left, top, pw, ph = rect
    return ((x - left) / pw, (y - top) / ph), f"px=({x:.0f},{y:.0f}) phone={tuple(round(v) for v in rect)}"


def goto_error(outdir, x, y, cmd="goto"):
    """Send the pointer to (x, y) with the daemon's open-loop goto (relative
    mouse) or abs (absolute mouse) and measure where it actually is."""
    if cmd == "abs":
        hid("home", "br", 40, 400)            # start away from the target
        hid("abs", x, y)
        hid("abs", x, y)
    else:
        hid(cmd, x, y)
    a = shot(os.path.join(outdir, "a.png"))
    hid("home", "br", 40, 400)
    b = shot(os.path.join(outdir, "b.png"))
    if a.size != b.size:
        return None, "window resized between captures"
    rect = phone_rect(b)
    far = pointer_blob(blobs(a, b), rect)
    if len(far) != 1:
        return None, f"expected 1 pointer blob, found {len(far)}"
    left, top, pw, ph = rect
    return ((far[0][0] - left) / pw, (far[0][1] - top) / ph), f"phone={tuple(round(v) for v in rect)}"


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    if sys.argv[2] in ("grid", "point", "absgrid"):
        # accuracy over a 3x3 grid, or one point; error as fraction of width/height
        pts = ([(float(sys.argv[3]), float(sys.argv[4]))] if sys.argv[2] == "point" else
               [(x, y) for y in (0.2, 0.5, 0.8) for x in (0.2, 0.5, 0.8)])
        cmd = "abs" if sys.argv[2] == "absgrid" else "goto"
        for x, y in pts:
            pos, note = goto_error(outdir, x, y, cmd)
            if pos is None:
                print(f"target=({x},{y}) FAILED {note}", flush=True)
            else:
                print(f"target=({x},{y}) got=({pos[0]:.4f},{pos[1]:.4f}) "
                      f"err=({pos[0] - x:+.4f},{pos[1] - y:+.4f}) {note}", flush=True)
        return
    if sys.argv[2] == "locate":
        a = shot(os.path.join(outdir, "a.png"))
        hid("home", "br", 40, 400)
        b = shot(os.path.join(outdir, "b.png"))
        rect = phone_rect(b)
        print("phone rect", tuple(round(v) for v in rect), "blobs", pointer_blob(blobs(a, b), rect))
        return
    axis, step, reports = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    repeats = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    for i in range(repeats):
        pos, note = measure(outdir, axis, step, reports)
        if pos is None:
            print(f"{axis} step={step} reports={reports} run={i}: FAILED {note}", flush=True)
        else:
            print(f"{axis} step={step} reports={reports} run={i}: pos=({pos[0]:.4f},{pos[1]:.4f}) {note}",
                  flush=True)


if __name__ == "__main__":
    main()
