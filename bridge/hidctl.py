#!/usr/bin/env python3
"""Send one command to the uxhid.py daemon and print its reply.

  python3 hidctl.py status
  python3 hidctl.py home tl
  python3 hidctl.py move 300 500
  python3 hidctl.py click
  python3 hidctl.py abstap 0.5 0.5
  python3 hidctl.py touchtap 0.5 0.5
  python3 hidctl.py type "hello"
"""

import os
import shlex
import socket
import sys

SOCK_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "ux-glass-hid.sock")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(SOCK_PATH)
    s.sendall((shlex.join(sys.argv[1:]) + "\n").encode())
    reply = s.makefile().readline().strip()
    print(reply)
    return 0 if reply.startswith("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
