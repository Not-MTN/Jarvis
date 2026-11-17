"""
J.A.R.V.I.S. OS - Screen capture + OCR
========================================
Capture the screen and extract text from it using OCR.

Jarvis can:
  * Take a screenshot ("capture my screen")
  * Read text on screen ("what does my screen say?")
  * OCR a specific image file

Uses PIL for capture and pytesseract (if installed) for OCR.
Falls back gracefully if tesseract is not available.
"""

import os
import time

from core.tool_registry import tool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCREENS_DIR = os.path.join(ROOT_DIR, "creations", "screenshots")


def _ensure_dirs():
    os.makedirs(SCREENS_DIR, exist_ok=True)


def _capture() -> str | None:
    """Capture the primary screen and save to screenshots/. Returns file path."""
    try:
        from PIL import ImageGrab
        _ensure_dirs()
        img = ImageGrab.grab()
        file_name = "screen-%d.png" % int(time.time() * 1000)
        file_path = os.path.join(SCREENS_DIR, file_name)
        img.save(file_path)
        return file_path
    except Exception:
        return None


def _ocr(image_path: str) -> str:
    """Extract text from an image file using pytesseract if available."""
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(image_path)
        return pytesseract.image_to_string(img).strip()
    except Exception:
        # Try easyocr as fallback
        try:
            import easyocr
            reader = easyocr.Reader(["en"], gpu=False)
            result = reader.readtext(image_path, detail=0)
            return "\n".join(result).strip()
        except Exception:
            return ""


@tool(name="screen_capture", category="screen", permission="safe",
      description="Capture the current screen to a PNG file.",
      parameters={"type": "object", "properties": {}})
def screen_capture():
    path = _capture()
    if not path:
        return {"ok": False, "error": "capture_failed",
                "message": "Could not capture the screen. PIL/Pillow may not be installed."}
    return {"ok": True, "image_path": path, "message": "Screen captured, sir."}


@tool(name="screen_ocr", category="screen", permission="safe",
      description="Extract text from an image file using OCR.",
      parameters={"type": "object", "properties": {
          "image_path": {"type": "string", "description": "Path to the image file"}},
          "required": ["image_path"]})
def screen_ocr(image_path):
    if not os.path.exists(image_path):
        return {"ok": False, "error": "file_not_found", "message": "File not found: " + image_path}
    text = _ocr(image_path)
    if not text:
        return {"ok": False, "error": "ocr_empty",
                "message": "No text found in the image. Tesseract may not be installed."}
    return {"ok": True, "text": text, "image_path": image_path,
            "message": "OCR complete, sir."}


@tool(name="screen_read", category="screen", permission="safe",
      description="Capture the screen and read any text on it via OCR.",
      parameters={"type": "object", "properties": {}})
def screen_read():
    path = _capture()
    if not path:
        return {"ok": False, "error": "capture_failed",
                "message": "Could not capture the screen."}
    text = _ocr(path)
    if not text:
        return {"ok": True, "image_path": path, "text": "",
                "message": "Screen captured but no readable text found."}
    return {"ok": True, "image_path": path, "text": text,
            "message": "Screen read, sir."}
