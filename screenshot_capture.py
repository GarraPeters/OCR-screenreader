#!/usr/bin/env python3
"""
Captures screenshots of the active window, one per slide advance.
Compiles them into a searchable OCR PDF, an HTML file, and an EPUB.

Usage:
    python screenshot_capture.py

Auto mode: presses the right arrow key automatically.
Manual mode: captures on each right arrow key press you make.
Press Ctrl+C (or Enter in manual mode) to stop early.
Edit the CONFIG section below to adjust behavior.
"""

import os
import time
import subprocess
import threading

import Quartz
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

# Automatically detect the content area and crop to it.
# When True, overrides the manual CROP_* values above.
# CONTENT_THRESHOLD: how different a pixel must be from the background to count as content.
# CONTENT_PADDING: pixels of padding to add around the detected content bounds.
AUTO_CROP          = True
CONTENT_THRESHOLD  = 15
CONTENT_PADDING    = 50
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


def get_frontmost_window_id() -> int | None:
    windows = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID,
    )
    for w in windows:
        if w.get("kCGWindowLayer") == 0:
            return w.get("kCGWindowNumber")
    return None


def detect_content_bounds(img: Image.Image) -> tuple[int, int, int, int]:
    import numpy as np
    arr = np.array(img.convert("RGB"), dtype=float)
    h, w = arr.shape[:2]

    border = 5
    edge_pixels = np.concatenate([
        arr[:border].reshape(-1, 3),
        arr[-border:].reshape(-1, 3),
        arr[:, :border].reshape(-1, 3),
        arr[:, -border:].reshape(-1, 3),
    ])
    bg = np.median(edge_pixels, axis=0)

    mask = np.abs(arr - bg).mean(axis=2) > CONTENT_THRESHOLD
    rows = np.any(mask, axis=1)
    cols = np.any(mask, axis=0)

    if not rows.any():
        return (0, 0, w, h)

    top    = int(np.argmax(rows))
    bottom = int(h - np.argmax(rows[::-1]))
    left   = int(np.argmax(cols))
    right  = int(w - np.argmax(cols[::-1]))

    return (
        max(0, left   - CONTENT_PADDING),
        max(0, top    - CONTENT_PADDING),
        min(w, right  + CONTENT_PADDING),
        min(h, bottom + CONTENT_PADDING),
    )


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
    window_id = get_frontmost_window_id()
    if window_id:
        subprocess.run(["screencapture", "-l", str(window_id), filename], check=True)
        img = Image.open(filename)
        if any([CROP_TOP, CROP_BOTTOM, CROP_LEFT, CROP_RIGHT]):
            w, h = img.size
            img = img.crop((CROP_LEFT, CROP_TOP, w - CROP_RIGHT, h - CROP_BOTTOM))
        if AUTO_CROP:
            img = img.crop(detect_content_bounds(img))
        img.save(filename)
    else:
        pyautogui.screenshot().save(filename)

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
    import img2pdf
    images = sorted(
        [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR) if f.endswith(".png")]
    )
    if not images:
        return None
    project_name = os.path.basename(OUTPUT_DIR)
    pdf_path = os.path.join(OUTPUT_DIR, f"{project_name}.pdf")
    with open(pdf_path, "wb") as f:
        f.write(img2pdf.convert(images))
    print(f"PDF saved → {pdf_path}")
    return pdf_path


def run_ocr(pdf_path: str) -> None:
    import ocrmypdf
    ocr_path = pdf_path.replace(".pdf", "_ocr.pdf")
    print("Running OCR...")
    ocrmypdf.ocr(pdf_path, ocr_path, deskew=True)
    print(f"OCR PDF saved → {ocr_path}")


EBOOK_CONVERT = "/Applications/calibre.app/Contents/MacOS/ebook-convert"


def save_epub(html_path: str, cover_path: str | None = None) -> None:
    if not os.path.exists(EBOOK_CONVERT):
        print("Calibre not found — skipping EPUB output. Install from https://calibre-ebook.com")
        return
    project_name = os.path.basename(OUTPUT_DIR)
    out_path = os.path.join(OUTPUT_DIR, f"{project_name}.epub")
    print("Converting to EPUB...")
    cmd = [EBOOK_CONVERT, html_path, out_path]
    if cover_path and os.path.exists(cover_path):
        cmd += ["--cover", cover_path]
    subprocess.run(cmd, check=True)
    print(f"EPUB saved → {out_path}")


def save_html() -> None:
    import pytesseract
    import numpy as np
    from collections import defaultdict

    images = sorted(
        [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR) if f.endswith(".png")]
    )
    if not images:
        return

    project_name = os.path.basename(OUTPUT_DIR)
    html_path = os.path.join(OUTPUT_DIR, f"{project_name}.html")
    print("Analysing screenshots for HTML...")

    # First pass — collect all word heights to find the document median
    all_heights: list[int] = []
    page_data: list[tuple] = []
    for img_path in images:
        img = Image.open(img_path).convert("RGB")
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        page_data.append((img, data))
        for i, text in enumerate(data["text"]):
            if text.strip() and int(data["conf"][i]) > 0 and data["height"][i] > 0:
                all_heights.append(data["height"][i])

    median_h = sorted(all_heights)[len(all_heights) // 2] if all_heights else 20

    body_parts: list[str] = []

    for img, data in page_data:
        arr = np.array(img.convert("L"), dtype=float)

        # Estimate page background from edge pixels
        border = 5
        edge = np.concatenate([arr[:border].ravel(), arr[-border:].ravel(),
                                arr[:, :border].ravel(), arr[:, -border:].ravel()])
        bg = float(np.median(edge))

        # Compute ink density for every valid word
        ink: list[float] = []
        valid: list[int] = []
        for i, text in enumerate(data["text"]):
            if not text.strip() or int(data["conf"][i]) <= 0 or data["height"][i] <= 0:
                ink.append(0.0)
                continue
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            region = arr[y:y + h, x:x + w]
            density = float(np.mean(region < bg - 40)) if region.size else 0.0
            ink.append(density)
            valid.append(i)

        median_ink = float(np.median([ink[i] for i in valid])) if valid else 0.2

        # Group words into paragraphs by (block_num, par_num)
        paragraphs: dict = defaultdict(list)
        for i in valid:
            key = (data["block_num"][i], data["par_num"][i])
            paragraphs[key].append(i)

        for key in sorted(paragraphs):
            indices = paragraphs[key]
            words: list[str] = []
            block_h = sorted([data["height"][i] for i in indices])
            block_median_h = block_h[len(block_h) // 2]

            for i in indices:
                word = data["text"][i].strip()
                if not word:
                    continue
                # Bold: ink density well above the page median for normal text
                if ink[i] > median_ink * 1.4:
                    word = f"<strong>{word}</strong>"
                words.append(word)

            line = " ".join(words)
            if not line.strip():
                continue
            if block_median_h > median_h * 1.4:
                body_parts.append(f"  <h2>{line}</h2>")
            elif block_median_h > median_h * 1.2:
                body_parts.append(f"  <h3>{line}</h3>")
            else:
                body_parts.append(f"  <p>{line}</p>")

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(
            f"<!DOCTYPE html>\n<html lang='en'>\n<head>\n"
            f"  <meta charset='utf-8'>\n  <title>{project_name}</title>\n"
            f"</head>\n<body>\n"
            + "\n".join(body_parts)
            + "\n</body>\n</html>\n"
        )
    print(f"HTML saved → {html_path}")


def cleanup_pngs() -> None:
    pngs = sorted(
        [os.path.join(OUTPUT_DIR, f) for f in os.listdir(OUTPUT_DIR) if f.endswith(".png")]
    )
    if not pngs:
        return
    cover_path = os.path.join(OUTPUT_DIR, "cover.png")
    os.rename(pngs[0], cover_path)
    print(f"Cover saved → {cover_path}")
    for path in pngs[1:]:
        os.remove(path)
    print(f"Removed {len(pngs) - 1} PNG file(s).")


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
        run_ocr(pdf_path)
        os.remove(pdf_path)
        project_name = os.path.basename(OUTPUT_DIR)
        html_path = os.path.join(OUTPUT_DIR, f"{project_name}.html")
        save_html()
        cleanup_pngs()
        cover_path = os.path.join(OUTPUT_DIR, "cover.png")
        save_epub(html_path, cover_path)


if __name__ == "__main__":
    main()
