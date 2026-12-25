#!/usr/bin/env python3
"""squad_join_bot.py - watch world chat on every adb device and join a squad on request.

Usage: python squad_join_bot.py squad_config.json [max_devices]
Requires: bot_fleet.py in the same folder, pip install opencv-python numpy, adb in PATH.
"""
import json
import sys
import threading
from pathlib import Path

import cv2

from bot_fleet import adb, find_template, launch_app, list_devices, screenshot

MAX_CONSECUTIVE_ERRORS = 5


def crop(screen, roi):
    """roi = [x, y, w, h] in screen pixels, or None for the whole screen."""
    if not roi:
        return screen, (0, 0)
    x, y, w, h = roi
    height, width = screen.shape[:2]
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        raise ValueError(f"chat_roi {roi} does not fit the {width}x{height} screen")
    return screen[y:y + h, x:x + w], (x, y)


def tap(serial, pos):
    adb(serial, "shell", "input", "tap", str(pos[0]), str(pos[1]))


def wait_for(serial, template, threshold, timeout_s, poll_s, stop):
    """Poll until the template appears; returns its position or None on timeout/stop."""
    waited = 0.0
    while not stop.is_set():
        pos = find_template(screenshot(serial), template, threshold)
        if pos:
            return pos
        if waited >= timeout_s:
            return None
        stop.wait(poll_s)
        waited += poll_s
    return None


def worker(serial, cfg, tpl, stop):
    tag = f"[{serial}]"
    thr = cfg["match_threshold"]
    errors = 0
    in_squad = False
    try:
        if cfg.get("package") and cfg.get("launch_app", False):
            launch_app(serial, cfg["package"])
        while not stop.is_set():
            try:
                screen = screenshot(serial)
                errors = 0
            except Exception as exc:
                errors += 1
                print(f"{tag} screenshot failed ({errors}/{MAX_CONSECUTIVE_ERRORS}): {exc}")
                if errors >= MAX_CONSECUTIVE_ERRORS:
                    return
                stop.wait(2.0)
                continue

            if find_template(screen, tpl["in_squad"], thr):
                if not in_squad:
                    print(f"{tag} in a squad, idling")
                in_squad = True
                stop.wait(cfg["in_squad_poll_s"])
                continue
            if in_squad:
                print(f"{tag} left the squad, watching world chat again")
            in_squad = False

            region, (ox, oy) = crop(screen, cfg.get("chat_roi"))
            hit = find_template(region, tpl["join_button"], thr)
            if not hit:
                stop.wait(cfg["poll_interval_s"])
                continue

            tap(serial, (hit[0] + ox, hit[1] + oy))
            print(f"{tag} tapped join at {(hit[0] + ox, hit[1] + oy)}")
            stop.wait(cfg["after_tap_delay_s"])

            if "confirm" in tpl:
                pos = wait_for(serial, tpl["confirm"], thr, cfg["confirm_timeout_s"],
                               cfg["poll_interval_s"], stop)
                if pos:
                    tap(serial, pos)
                    print(f"{tag} tapped confirm at {pos}")
                else:
                    print(f"{tag} confirm dialog not seen within {cfg['confirm_timeout_s']}s")

            if wait_for(serial, tpl["in_squad"], thr, cfg["verify_timeout_s"],
                        cfg["poll_interval_s"], stop):
                print(f"{tag} joined")
            else:
                print(f"{tag} join not confirmed, cooling down {cfg['retry_cooldown_s']}s")
                stop.wait(cfg["retry_cooldown_s"])
    except Exception as exc:  # one broken instance must not stop the others
        print(f"{tag} fatal: {exc}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    names = {"join_button": cfg.get("join_button_template"),
             "in_squad": cfg.get("in_squad_template"),
             "confirm": cfg.get("confirm_template")}
    for required in ("join_button", "in_squad"):
        if not names[required]:
            print(f"config: '{required}_template' is unset")
            return 2
    tpl = {}
    for key, name in names.items():
        if not name:
            continue
        path = Path(cfg["template_dir"]) / name
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            print(f"missing or unreadable template: {path}")
            return 2
        tpl[key] = img

    devices = list_devices()
    if len(sys.argv) > 2:
        devices = devices[: int(sys.argv[2])]
    if not devices:
        print("no adb devices in 'device' state")
        return 1

    stop = threading.Event()
    threads = [threading.Thread(target=worker, args=(d, cfg, tpl, stop), daemon=True) for d in devices]
    for t in threads:
        t.start()
    try:
        while any(t.is_alive() for t in threads):
            stop.wait(0.5)
    except KeyboardInterrupt:
        stop.set()
    for t in threads:
        t.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
