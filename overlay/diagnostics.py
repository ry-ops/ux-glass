"""ux-glass diagnostics: what the Debugging tab shows, as plain functions.

- parse_status(): the bridge's `status` reply as a dict;
- bluez_devices(): the phone-side view from BlueZ (paired / connected devices);
- verdict(): one line saying what is wrong, or that it should work;
- log_tail(): the end of a helper's log, optionally without the per-report lines;
- report(): everything above as text, to paste into a bug report.
"""

import ast
import os
import re
import time

STATUS_RE = re.compile(r"subscribed=(\{[^}]*\})")


def parse_status(reply):
    """'ok mode=all interval=0.012 subscribed={1: True} link=LE device=/org/...' -> dict.
    Returns None for a missing or error reply."""
    if not reply or not reply.startswith("ok"):
        return None
    out = {"subscribed": {}, "link": "", "device": "", "mode": "", "interval": ""}
    m = STATUS_RE.search(reply)
    rest = reply
    if m:
        try:
            out["subscribed"] = {int(k): bool(v) for k, v in ast.literal_eval(m.group(1)).items()}
        except (ValueError, SyntaxError):
            pass
        rest = reply[:m.start()] + reply[m.end():]
    for tok in rest.split()[1:]:
        k, sep, v = tok.partition("=")
        if sep and k in out and k != "subscribed":
            out[k] = "" if v == "-" else v
    return out


def bluez_devices():
    """Devices BlueZ knows that are paired or connected: list of dicts
    (path, address, address_type, name, paired, connected, icon). [] when BlueZ
    can't be asked."""
    try:
        import dbus
        bus = dbus.SystemBus()
        om = dbus.Interface(bus.get_object("org.bluez", "/"), "org.freedesktop.DBus.ObjectManager")
        objs = om.GetManagedObjects()
    except Exception:
        return []
    devs = []
    for path, ifaces in objs.items():
        d = ifaces.get("org.bluez.Device1")
        if not d or not (d.get("Paired") or d.get("Connected")):
            continue
        devs.append({"path": str(path), "address": str(d.get("Address", "")),
                     "address_type": str(d.get("AddressType", "")),
                     "name": str(d.get("Alias") or d.get("Name") or ""),
                     "paired": bool(d.get("Paired")), "connected": bool(d.get("Connected")),
                     "icon": str(d.get("Icon", ""))})
    devs.sort(key=lambda x: (not x["connected"], x["name"]))
    return devs


def verdict(bridge_state, status, devices):
    """(level, text): level is 'ok', 'warn' or 'bad'.
    bridge_state: the supervisor's state for the bridge ('running', ...) or None when attached.
    status: parse_status() result or None. devices: bluez_devices()."""
    if bridge_state not in (None, "running"):
        return "bad", f"The Bluetooth bridge isn't running ({bridge_state})."
    if status is None:
        return "bad", "The Bluetooth bridge doesn't answer. See its log below."
    subs = status["subscribed"]
    link = status["link"]
    if link == "BR/EDR":
        return "bad", ("The phone talks to the bridge over classic Bluetooth (BR/EDR). iOS takes "
                       "the pointer only over Bluetooth LE, so clicks do nothing. Re-pair: see "
                       "\"Fix a classic-only pairing\" below.")
    if not status["device"] and not any(d["connected"] for d in devices):
        return "warn", ("No phone is connected. Turn on AssistiveTouch, then pair or connect this "
                        "PC in the phone's Bluetooth settings.")
    if subs and not any(subs.values()):
        if not status["device"]:
            return "bad", ("A phone is connected to this PC, but it hasn't opened the bridge since the "
                           "bridge started: it's connected over classic Bluetooth only (audio, calls), "
                           "and clicks do nothing. Re-pair: see \"Fix a classic-only pairing\" below.")
        return "warn", ("The phone opened the bridge but hasn't turned on the pointer and keyboard. "
                        "Wait a few seconds; if it stays like this, re-pair.")
    if link == "LE" and subs and all(subs.values()):
        return "ok", "Connected over Bluetooth LE with every input on: the pointer should work."
    if subs and all(subs.values()):
        return "warn", ("Every input is on, but the link type isn't known yet (it's learned when "
                        "the phone reads the bridge). Restart the bridge to learn it.")
    return "warn", "Partly connected: some inputs are still off."


def log_tail(path, lines=200, include_reports=False):
    """Last `lines` lines of a log; without the per-report and pointer-move lines unless asked."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 512 * 1024))      # the end is enough
            text = f.read().decode(errors="replace")
    except OSError as e:
        return f"(can't read {path}: {e.strerror})"
    out = text.splitlines()
    if not include_reports:
        # per-report traffic, and the Debugging tab's own status polling
        noisy = (" report ", " cmd abs ", " cmd kbd ", " cmd scroll ", " cmd pan ", " cmd status",
                 "-> ok mode=")
        out = [ln for ln in out if not (any(n in ln for n in noisy) or ln.endswith("-> ok"))]
    return "\n".join(out[-lines:])


def report(helper_states, status_reply, devices, settings_values, log_path):
    """A plain-text snapshot for a bug report."""
    st = parse_status(status_reply)
    level, text = verdict(helper_states.get("Bluetooth"), st, devices)
    lines = [f"ux-glass diagnostics, {time.strftime('%F %T')}",
             f"verdict: {level}: {text}",
             "helpers: " + (", ".join(f"{k}={v}" for k, v in helper_states.items()) or "attached"),
             f"bridge status: {status_reply or '(no reply)'}",
             "bluetooth devices:"]
    lines += [f"  {d['name'] or '?'} {d['address']} ({d['address_type']}) "
              f"paired={d['paired']} connected={d['connected']} icon={d['icon']}" for d in devices] or ["  (none)"]
    lines.append("settings: " + ", ".join(f"{k}={v!r}" for k, v in settings_values.items()))
    lines.append(f"--- {log_path} (without per-report lines) ---")
    lines.append(log_tail(log_path, 80))
    return "\n".join(lines) + "\n"
