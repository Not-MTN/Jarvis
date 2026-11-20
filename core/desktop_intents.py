"""Small, offline grammar for common conversational desktop requests."""
import os
import re
import webbrowser
from urllib.parse import urlencode

SETTINGS = {
    "windows": "", "display": "display", "sound": "sound", "volume": "sound",
    "bluetooth": "bluetooth", "wifi": "network-wifi", "wi-fi": "network-wifi",
    "power": "powersleep", "battery": "batterysaver", "notifications": "notifications",
    "default app": "defaultapps", "default apps": "defaultapps",
}


def desktop_intent(text):
    text = text.strip().rstrip(".!?").strip()
    text = re.sub(r"^(?:(?:hey |ok |okay )?jarvis)[,\s]+", "", text, flags=re.I)
    text = re.sub(r"^(?:(?:please|(?:can|could|would|will) you)[,\s]+)+", "", text, flags=re.I)
    text = re.sub(r"[ ,]+(?:for me|please)(?=$)", "", text, flags=re.I)
    text = re.sub(r"[ ,]+(?:for me|please)(?=$)", "", text, flags=re.I)
    low = text.lower()
    if re.fullmatch(r"(?:turn|put|crank) (?:the |my )?(?:pc |system )?(?:volume|sound|audio) up(?: a bit)?|(?:turn|crank) it up|(?:make it )?(?:a bit )?louder|volume up", low):
        return "delta", 15
    if re.fullmatch(r"(?:turn|put) (?:the |my )?(?:pc |system )?(?:volume|sound|audio) down(?: a bit)?|turn it down|(?:make it )?(?:a bit )?quieter|volume down", low):
        return "delta", -15
    match = re.fullmatch(r"(?:(?:set|put|change) )?(?:the |my )?(?:pc |system )?volume (?:to |at )?(\d{1,3})\s*(?:%|percent)?", low)
    if match:
        return "volume", int(match[1])
    match = re.fullmatch(r"(?:open|show(?: me)?|take me to|go to) (?:the |my )?(?:(.+?) )?settings", low)
    if match and (page := match[1] or "windows") in SETTINGS:
        return "settings", SETTINGS[page]
    match = re.fullmatch(r"(?:google|look up|search(?: (?:the web|the internet|online|google))? for)\s+(.+)", text, re.I)
    if match:
        return "search", match[1]
    return None


def run_desktop_intent(intent, get_volume, set_volume):
    action, value = intent
    try:
        if action == "settings":
            if os.name != "nt":
                return "Windows Settings is only available on Windows."
            os.startfile("ms-settings:" + value)
            return "Opening Windows Settings."
        if action == "search":
            if webbrowser.open("https://www.google.com/search?" + urlencode({"q": value})):
                return f"Searching the web for {value}."
            return "I couldn't open your default browser."
        if action == "delta":
            current = get_volume()
            if current is None:
                return "I couldn't read the current system volume."
            value += current
        actual = set_volume(max(0, min(100, value)))
        if actual is not None:
            return f"System volume is now {actual} percent."
    except (OSError, RuntimeError):
        pass
    return "I couldn't complete that desktop action."
