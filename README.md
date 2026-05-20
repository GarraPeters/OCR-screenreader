# Screenshot Capture & OCR

Captures screenshots of the active window one slide at a time, then automatically:

1. Compiles all screenshots into a PDF
2. Runs OCR to produce a searchable PDF (`_ocr.pdf`)
3. Generates an HTML file with headings and bold text preserved
4. Converts the HTML to an EPUB with the first screenshot as the cover

Supports **auto mode** (presses the right arrow key for you) and **manual mode** (you control the pace). Stops automatically when two consecutive screenshots are identical, indicating the end of the slideshow.

---

## macOS setup

### System tools

```bash
brew install tesseract ghostscript
brew install --cask calibre
```

| Tool | Purpose |
|---|---|
| `tesseract` | OCR engine used for HTML text extraction |
| `ghostscript` | PDF processing (required by ocrmypdf) |
| `calibre` | EPUB conversion (`ebook-convert`) |

### Python packages

```bash
pip install pyautogui pillow pynput ocrmypdf numpy pytesseract img2pdf
```

| Package | Purpose |
|---|---|
| `pyautogui` | Key simulation (auto mode) and fallback screenshots |
| `pillow` | Image cropping and processing |
| `pynput` | Global keyboard listener (manual mode) |
| `ocrmypdf` | Adds searchable text layer to the PDF |
| `numpy` | Pixel comparison for duplicate detection and content analysis |
| `pytesseract` | Word-level OCR for HTML heading and bold detection |
| `img2pdf` | Lossless PNG → PDF conversion |

`pyautogui` also installs `pyobjc-framework-quartz`, which is used to capture the active window only.

### macOS permissions

Grant both in **System Settings → Privacy & Security**:

- **Accessibility** — required by `pynput` to listen for keyboard events globally
- **Screen Recording** — required to capture the active window

> After adding your terminal app to each list, toggle it off and back on to ensure it takes effect.

---

## Windows setup

Use `screenshot_capture_windows.py` on Windows (simpler feature set: no auto-crop, no HTML/EPUB output).

### System tools

Install [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) and [Ghostscript](https://www.ghostscript.com/releases/gsdnld.html) using their Windows installers and ensure both are on your `PATH`. Install [Calibre](https://calibre-ebook.com/download_windows) for MOBI output.

### Python packages

```bash
pip install pyautogui pillow pynput ocrmypdf numpy pywin32
```

`pywin32` is used to capture the foreground window by its bounds.

### Windows permissions

No special permissions required. If `pynput` fails to receive key events, try running the terminal as Administrator.

---

## Configuration

Edit the variables at the top of `screenshot_capture.py`:

```python
BASE_DIR          = "..."   # folder where project subfolders are created
DELAY_AFTER_CLICK = 0.5     # seconds to wait after key press before screenshotting
STARTUP_DELAY     = 3.0     # seconds to switch to the browser before capture starts
MAX_SCREENSHOTS   = 0       # auto mode only — 0 for unlimited
```

### Manual cropping

Crop a fixed number of pixels from each edge to remove browser chrome:

```python
CROP_TOP    = 0
CROP_BOTTOM = 0
CROP_LEFT   = 0
CROP_RIGHT  = 0
```

### Auto-crop

Automatically detect the content area and crop to it. When enabled, this runs after the manual crop above:

```python
AUTO_CROP         = True
CONTENT_THRESHOLD = 15    # how different a pixel must be from the background to count as content
CONTENT_PADDING   = 50    # pixels of padding to add around the detected content area
```

### Duplicate detection

Stop automatically when two consecutive screenshots are identical:

```python
STOP_ON_DUPLICATE   = True
DUPLICATE_THRESHOLD = 1.0   # max mean pixel difference to consider "identical"
                            # 0 = exact match only; increase to allow minor rendering differences
```

---

## Usage

```bash
python3 screenshot_capture.py
```

You will be prompted for:

1. **Project name** — creates a subfolder under `BASE_DIR` and names all output files
2. **Mode** — `auto` or `manual` (defaults to `auto` if left blank)

Then switch to your browser window before the startup countdown finishes.

### Auto mode

Takes an initial screenshot, then automatically presses the right arrow key and captures after each advance. Stops when a duplicate is detected, after `MAX_SCREENSHOTS` is reached, or on Ctrl+C.

### Manual mode

Takes an initial screenshot and listens for right arrow key presses — each press triggers a screenshot after the configured delay. No screenshot limit applies. Duplicate detection still works. Press **Enter in the terminal** to finish and begin processing.

---

## Output

All files are saved to `BASE_DIR/<project_name>/`:

| File | Description |
|---|---|
| `<project_name>_ocr.pdf` | Searchable PDF with OCR text layer |
| `<project_name>.html` | Extracted text with headings and bold formatting |
| `<project_name>.epub` | EPUB ebook with cover image |
| `cover.png` | First screenshot, kept as the cover image |

The raw screenshots and the intermediate (non-OCR) PDF are deleted automatically after all output files are generated.
