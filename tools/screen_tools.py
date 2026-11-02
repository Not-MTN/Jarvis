import mss
import io
import base64
import requests
from PIL import Image

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

def capture_screen_base64():
    """Captures desktop in high-resolution format optimized for code/terminal text reading."""
    with mss.MSS() as sct:
        mon = sct.monitors[1]
        raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        
        orig_w, orig_h = mon["width"], mon["height"]
        scale_w = 1280
        scale_h = int((scale_w / orig_w) * orig_h)
        scaled_img = img.resize((scale_w, scale_h), Image.Resampling.LANCZOS)
        
        buf = io.BytesIO()
        scaled_img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode("utf-8")

def extract_error_from_screen():
    """Uses MiniCPM-V to scan the screen for error messages, tracebacks, and file paths."""
    b64_img = capture_screen_base64()
    
    prompt = """Analyze this desktop screenshot carefully.
Look for any terminal window, IDE editor, or browser console displaying an error, traceback, or bug.

Output a structured diagnosis:
- Error Type: (e.g. NameError, SyntaxError, FileNotFoundError, 500 Server Error)
- File Involved: (exact path or file name mentioned, e.g. C:\\...\\app.py)
- Broken Code / Traceback: (the exact error message or line)
- Recommended Fix: (short diagnosis)

If NO error is visible on screen, output strictly: NO_ERROR_FOUND"""

    payload = {
        "model": "minicpm-v",
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [b64_img]
            }
        ],
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 250}
    }
    
    try:
        res = requests.post(OLLAMA_URL, json=payload, timeout=35)
        text = res.json().get("message", {}).get("content", "").strip()
        return text
    except Exception as e:
        return f"Error capturing screen diagnostic: {e}"