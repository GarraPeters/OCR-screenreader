#!/usr/bin/env python3
"""
Listens for mouse clicks — takes a screenshot after each one.
Click to advance your slide, the script captures it automatically.

Usage:
    python screenshot_capture.py

Press Ctrl+C to stop.
Edit the CONFIG section below to adjust behavior.
"""

import os
import sys
import time
import subprocess
import threading

from PIL import Image

# ── CONFIG ────────────────────────────────────────────────────────────────────
BASE_DIR           = "/Users/wolfbird/Workspace/ocr-project/screenshots"
DELAY_AFTER_CLICK  = 0.5   # seconds to wait after your click before screenshotting
STARTUP_DELAY      = 3.0   # seconds before listening starts
MAX_SCREENSHOTS    = 0    # stop after this many screenshots (0 = unlimited)

# Pixels to crop from each edge (0 = no crop)
CROP_TOP    = 350
CROP_BOTTOM = 350
CROP_LEFT   = 500
CROP_RIGHT  = 500

# Stop when two consecutive screenshots are the same.
# DUPLICATE_THRESHOLD is the max mean pixel difference considered "identical" (0 = exact match only).
STOP_ON_DUPLICATE   = True
DUPLICATE_THRESHOLD = 1.0
# ─────────────────────────────────────────────────────────────────────────────

try:
    import pyautogui
except ImportError:
    print("pyautogui not found. Install it with:  pip install pyautogui pillow")
    raise SystemExit(1)

try:
    from pynput import keyboard
except ImportError:
    print("pynput not found. Install it with:  pip install pynput")
    raise SystemExit(1)

pyautogui.PAUSE = 0.05

count = 0
stop_event = threading.Event()
OUTPUT_DIR = ""
manual_mode = False
last_screenshot_path: str | None = None


def capture_frontmost_window(filename: str) -> bool:
    """Capture the frontmost window to filename. Returns True on success."""
    if sys.platform == "darwin":
        import Quartz
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID,
        )
        for w in windows:
            if w.get("kCGWindowLayer") == 0:
                window_id = w.get("kCGWindowNumber")
                subprocess.run(["screencapture", "-l", str(window_id), filename], check=True)
                return True
        return False
    elif sys.platform == "win32":
        import win32gui
        from PIL import ImageGrab
        hwnd = win32gui.GetForegroundWindow()
        if hwnd:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            img = ImageGrab.grab(bbox=(left, top, right, bottom))
            img.save(filename)
            return True
        return False
    return False


def is_duplicate(path_a: str, path_b: str) -> bool:
    import numpy as np
    a = np.array(Image.open(path_a).convert("RGB"), dtype=float)
    b = np.array(Image.open(path_b).convert("RGB"), dtype=float)
    if a.shape != b.shape:
        return False
    return float(np.abs(a - b).mean()) <= DUPLICATE_THRESHOLD


def take_screenshot() -> str:
    global count, last_screenshot_path
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    filename = os.path.join(OUTPUT_DIR, f"{count:04d}.png")
    if not capture_frontmost_window(filename):
        pyautogui.screenshot().save(filename)
    if any([CROP_TOP, CROP_BOTTOM, CROP_LEFT, CROP_RIGHT]):
        img = Image.open(filename)
        w, h = img.size
        img = img.crop((CROP_LEFT, CROP_TOP, w - CROP_RIGHT, h - CROP_BOTTOM))
        img.save(filename)

    if STOP_ON_DUPLICATE and last_screenshot_path and is_duplicate(last_screenshot_path, filename):
        os.remove(filename)
        print("\nDuplicate screenshot detected — end of slideshow.")
        stop_event.set()
        return filename

    print(f"  [{count:04d}] saved {filename}")
    last_screenshot_path = filename
    count += 1
    if not manual_mode and MAX_SCREENSHOTS and count >= MAX_SCREENSHOTS:
        print(f"\nReached {MAX_SCREENSHOTS} screenshots — stopping.")
        stop_event.set()
    return filename


def save_pdf() -> str | None:
    images = sorted(
        [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR) if f.endswith(".png")]
    )
    if not images:
        return None
    project_name = os.path.basename(OUTPUT_DIR)
    pdf_path = os.path.join(OUTPUT_DIR, f"{project_name}.pdf")
    frames = [Image.open(img).convert("RGB") for img in images]
    frames[0].save(pdf_path, save_all=True, append_images=frames[1:])
    print(f"PDF saved → {pdf_path}")
    return pdf_path


def run_ocr(pdf_path: str) -> str:
    import ocrmypdf
    ocr_path = pdf_path.replace(".pdf", "_ocr.pdf")
    print("Running OCR...")
    ocrmypdf.ocr(pdf_path, ocr_path, deskew=True)
    print(f"OCR PDF saved → {ocr_path}")
    return ocr_path


def save_mobi(ocr_pdf_path: str) -> None:
    from pdfminer.high_level import extract_text

    if sys.platform == "win32":
        EBOOK_CONVERT = r"C:\Program Files\Calibre2\ebook-convert.exe"
    else:
        EBOOK_CONVERT = "/Applications/calibre.app/Contents/MacOS/ebook-convert"
    if not os.path.exists(EBOOK_CONVERT):
        print("Calibre not found — skipping MOBI output. Install from https://calibre-ebook.com")
        return

    print("Extracting text for MOBI...")
    text = extract_text(ocr_pdf_path)

    project_name = os.path.basename(OUTPUT_DIR)
    html_path = os.path.join(OUTPUT_DIR, f"{project_name}.html")
    mobi_path = os.path.join(OUTPUT_DIR, f"{project_name}.mobi")

    with open(html_path, "w", encoding="utf-8") as f:
        paragraphs = "".join(
            f"<p>{line.strip()}</p>\n"
            for line in text.splitlines()
            if line.strip()
        )
        f.write(f"<html><head><meta charset='utf-8'><title>{project_name}</title></head>"
                f"<body>{paragraphs}</body></html>")

    subprocess.run([EBOOK_CONVERT, html_path, mobi_path], check=True)
    print(f"MOBI saved → {mobi_path}")


def cleanup_pngs() -> None:
    pngs = [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR) if f.endswith(".png")]
    for path in pngs:
        os.remove(path)
    print(f"Removed {len(pngs)} PNG file(s).")


def run_auto() -> None:
    print(f"Capturing {MAX_SCREENSHOTS} screenshots → '{OUTPUT_DIR}/'")
    print("Press Ctrl+C to stop early.\n")
    try:
        take_screenshot()
        while not stop_event.is_set():
            pyautogui.press("right")
            time.sleep(DELAY_AFTER_CLICK)
            take_screenshot()
    except KeyboardInterrupt:
        pass


def run_manual() -> None:
    global manual_mode
    manual_mode = True
    print(f"Press → to capture each screenshot → '{OUTPUT_DIR}/'")
    print("Press Enter in this terminal to finish.\n")

    def on_press(key):
        if stop_event.is_set():
            return False
        if key == keyboard.Key.right:
            threading.Timer(DELAY_AFTER_CLICK, take_screenshot).start()

    key_listener = keyboard.Listener(on_press=on_press)
    key_listener.start()
    take_screenshot()

    input()  # blocks until Enter is pressed in the terminal
    stop_event.set()
    key_listener.stop()


def main() -> None:
    global OUTPUT_DIR

    project_name = input("Project name: ").strip() or "output"
    mode = input("Mode (auto/manual) [auto]: ").strip().lower() or "auto"
    OUTPUT_DIR = os.path.join(BASE_DIR, project_name)

    print(f"Starting in {STARTUP_DELAY:.0f} seconds — switch to your browser now...")
    time.sleep(STARTUP_DELAY)

    if mode == "manual":
        run_manual()
    else:
        run_auto()

    print(f"\nDone. {count} screenshot(s) saved to '{OUTPUT_DIR}/'")
    pdf_path = save_pdf()
    if pdf_path:
        ocr_path = run_ocr(pdf_path)
        save_mobi(ocr_path)
        cleanup_pngs()


if __name__ == "__main__":
    main()
