#!/usr/bin/env python3
"""bot_fleet.py - one worker per adb device (emulator instance).

Usage: python bot_fleet.py config.json [max_devices]
Requires: pip install opencv-python numpy ; adb in PATH.
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

ADB = "adb"


def adb(serial: str, *args: str, timeout: int = 20, binary: bool = False):
    r = subprocess.run([ADB, "-s", serial, *args], capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"adb {' '.join(args)} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout if binary else r.stdout.decode(errors="replace")


def list_devices() -> list[str]:
    out = subprocess.run([ADB, "devices"], capture_output=True, text=True, timeout=20).stdout
    devices = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) == 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices


def screenshot(serial: str) -> np.ndarray:
    png = adb(serial, "exec-out", "screencap", "-p", binary=True)
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("screencap returned undecodable data")
    return img


def find_template(screen: np.ndarray, template: np.ndarray, threshold: float):
    if template.shape[0] > screen.shape[0] or template.shape[1] > screen.shape[1]:
        return None  # template taken at a different resolution than this instance
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(result)
    if score < threshold:
        return None
    h, w = template.shape[:2]
    return loc[0] + w // 2, loc[1] + h // 2


def launch_app(serial: str, package: str) -> None:
    adb(serial, "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")


def worker(serial: str, cfg: dict, templates: dict, stop: threading.Event) -> None:
    tag = f"[{serial}]"
    try:
        launch_app(serial, cfg["package"])
        for step in cfg["steps"]:
            tpl = templates[step["template"]]
            deadline = time.monotonic() + step["timeout_s"]
            while not stop.is_set():
                pos = find_template(screenshot(serial), tpl, cfg["match_threshold"])
                if pos:
                    adb(serial, "shell", "input", "tap", str(pos[0]), str(pos[1]))
                    print(f"{tag} step '{step['name']}': tapped {pos}")
                    time.sleep(step.get("after_delay_s", 1.0))
                    break
                if time.monotonic() > deadline:
                    print(f"{tag} step '{step['name']}': timeout, stopping this worker")
                    return
                time.sleep(cfg["poll_interval_s"])
    except Exception as exc:  # one broken instance must not stop the others
        print(f"{tag} error: {exc}")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if not cfg.get("package"):
        print("config: 'package' is unset. Find it with: adb shell pm list packages | findstr /i fire")
        return 2
    templates = {}
    for step in cfg["steps"]:
        path = Path(cfg["template_dir"]) / step["template"]
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            print(f"missing or unreadable template: {path}")
            return 2
        templates[step["template"]] = img

    devices = list_devices()
    if len(sys.argv) > 2:
        devices = devices[: int(sys.argv[2])]
    if not devices:
        print("no adb devices in 'device' state; start your emulator instances and enable adb")
        return 1

    stop = threading.Event()
    threads = [threading.Thread(target=worker, args=(d, cfg, templates, stop), daemon=True) for d in devices]
    for t in threads:
        t.start()
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)
    except KeyboardInterrupt:
        stop.set()
    for t in threads:
        t.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
