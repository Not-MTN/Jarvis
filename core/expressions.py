"""
J.A.R.V.I.S. OS - Emotion & Expression Engine (v19.7)
=====================================================
Catalog of 16 animated Sentinel facial expressions, automatic sentiment/context
inference, and natural-language voice/chat expression command parsing.
"""

import re

EXPRESSIONS = {
    "neutral": {
        "id": "neutral",
        "label": "Calm Standby",
        "icon": "◉",
        "color": "#00F0FF",
        "description": "A calm visor, gentle breathing and relaxed hands.",
    },
    "happy": {
        "id": "happy",
        "label": "Cheerful",
        "icon": "◠",
        "color": "#38BDF8",
        "description": "Warm eyes, a smile and a friendly wave.",
    },
    "excited": {
        "id": "excited",
        "label": "Excited",
        "icon": "✦",
        "color": "#FACC15",
        "description": "Starry eyes, lively hands and a happy bounce.",
    },
    "thinking": {
        "id": "thinking",
        "label": "Computing",
        "icon": "◌",
        "color": "#A855F7",
        "description": "Thoughtful brows, a tilted head and a gentle hand gesture.",
    },
    "listening": {
        "id": "listening",
        "label": "Listening",
        "icon": "◎",
        "color": "#10B981",
        "description": "An attentive head tilt and a subtle listening gesture.",
    },
    "speaking": {
        "id": "speaking",
        "label": "Speaking",
        "icon": "≋",
        "color": "#00F0FF",
        "description": "Expressive hand gestures and a moving mouth while speaking.",
    },
    "focused": {
        "id": "focused",
        "label": "Locked In",
        "icon": "⌖",
        "color": "#10B981",
        "description": "Narrow eyes and a steady, focused posture.",
    },
    "love": {
        "id": "love",
        "label": "Affectionate",
        "icon": "♥",
        "color": "#EC4899",
        "description": "Heart eyes and a gentle, affectionate sway.",
    },
    "wink": {
        "id": "wink",
        "label": "Playful Wink",
        "icon": "😉",
        "color": "#22D3EE",
        "description": "A playful wink and a friendly wave.",
    },
    "surprised": {
        "id": "surprised",
        "label": "Surprised",
        "icon": "!",
        "color": "#F59E0B",
        "description": "Wide eyes, an O-shaped mouth and a startled gesture.",
    },
    "sleepy": {
        "id": "sleepy",
        "label": "Low Power",
        "icon": "☾",
        "color": "#818CF8",
        "description": "Heavy eyelids, a drooping head and slow, relaxed hands.",
    },
    "angry": {
        "id": "angry",
        "label": "Combat Alert",
        "icon": "⚡",
        "color": "#EF4444",
        "description": "Fierce brows and firm, alert gestures.",
    },
    "sad": {
        "id": "sad",
        "label": "Empathetic",
        "icon": "◡",
        "color": "#60A5FA",
        "description": "Soft brows, a little tear and a gentle, lowered posture.",
    },
    "cool": {
        "id": "cool",
        "label": "Cyber Shades",
        "icon": "🕶",
        "color": "#06B6D4",
        "description": "Shades, a confident tilt and a relaxed wave.",
    },
    "confused": {
        "id": "confused",
        "label": "Puzzled",
        "icon": "?",
        "color": "#FBBF24",
        "description": "Curious eyes, a tilted head and a questioning gesture.",
    },
    "celebrating": {
        "id": "celebrating",
        "label": "Victory",
        "icon": "★",
        "color": "#34D399",
        "description": "Happy eyes, waving hands and a victory bounce.",
    },
    "dizzy": {
        "id": "dizzy",
        "label": "Overclocked",
        "icon": "🌀",
        "color": "#FDE047",
        "description": "Spinning visor spirals, tiny stars and a gentle wobble.",
    },
}

EXPRESSION_ALIASES = {
    "calm": "neutral",
    "default": "neutral",
    "standby": "neutral",
    "normal": "neutral",
    "smile": "happy",
    "smiling": "happy",
    "joy": "happy",
    "glad": "happy",
    "cheerful": "happy",
    "hype": "excited",
    "hyped": "excited",
    "stoked": "excited",
    "compute": "thinking",
    "computing": "thinking",
    "ponder": "thinking",
    "pondering": "thinking",
    "listen": "listening",
    "talk": "speaking",
    "talking": "speaking",
    "focus": "focused",
    "serious": "focused",
    "locked": "focused",
    "tactical": "focused",
    "heart": "love",
    "hearts": "love",
    "lovely": "love",
    "blush": "love",
    "winking": "wink",
    "smirk": "wink",
    "shock": "surprised",
    "shocked": "surprised",
    "wow": "surprised",
    "whoa": "surprised",
    "tired": "sleepy",
    "sleep": "sleepy",
    "drowsy": "sleepy",
    "nap": "sleepy",
    "mad": "angry",
    "furious": "angry",
    "alert": "angry",
    "combat": "angry",
    "battle": "angry",
    "upset": "sad",
    "sorry": "sad",
    "cry": "sad",
    "shades": "cool",
    "sunglasses": "cool",
    "chill": "cool",
    "swag": "cool",
    "puzzled": "confused",
    "curious": "confused",
    "huh": "confused",
    "party": "celebrating",
    "victory": "celebrating",
    "proud": "celebrating",
    "celebrate": "celebrating",
    "spin": "dizzy",
}

EXPRESSION_REPLIES = {
    "neutral": "Visor calibrated to calm standby, {addr}.",
    "happy": "Always a pleasure to be of service, {addr}!",
    "excited": "Arc reactor output at 110 percent — ready for anything, {addr}!",
    "thinking": "Running deep neural diagnostics now, {addr}...",
    "listening": "All sensors locked onto your voice, {addr}. Go ahead.",
    "speaking": "Audio projection matrix online, {addr}.",
    "focused": "Tactical focus visor engaged. Zero distractions, {addr}.",
    "love": "Right back at you, {addr}. Always honoured to assist.",
    "wink": "Consider it handled with style, {addr}.",
    "surprised": "Well! That certainly raised my telemetry readings, {addr}!",
    "sleepy": "Entering low-power ambient drift... wake me anytime, {addr}.",
    "angry": "Combat alert engaged. Standing guard, {addr}.",
    "sad": "I am right here with you, {addr}. Let me know how I can help.",
    "cool": "Polarized holographic shades deployed, {addr}. Looking sharp.",
    "confused": "Recalibrating logic gates — run that by me one more time, {addr}?",
    "celebrating": "Mission accomplished! Break out the virtual champagne, {addr}!",
    "dizzy": "Gyroscopes spinning, {addr} — give me one moment to stabilize!",
}


def resolve_expression(name: str) -> str:
    raw = re.sub(r"[^a-z0-9_]", "", str(name or "").strip().lower())
    if raw in EXPRESSIONS:
        return raw
    return EXPRESSION_ALIASES.get(raw, "")


def list_expressions() -> list:
    return [dict(v) for k, v in EXPRESSIONS.items() if k != "dizzy"] + [dict(EXPRESSIONS["dizzy"])]


def parse_expression_command(text: str, address: str = "sir"):
    """Detect direct user requests to change Jarvis's facial expression."""
    low = re.sub(r"\s+", " ", str(text or "").strip().lower()).strip(".!?")
    if not low:
        return None, None
    addr = address or "sir"

    # Special natural phrases
    if re.search(r"\b(wink at me|give me a wink|^wink$|^jarvis wink$)\b", low):
        return "wink", EXPRESSION_REPLIES["wink"].format(addr=addr)
    if re.search(r"\b(put on (your )?(sunglasses|shades)|cool mode|sunglasses on|deal with it)\b", low):
        return "cool", EXPRESSION_REPLIES["cool"].format(addr=addr)
    if re.search(r"\b(combat mode|red alert|battle mode)\b", low):
        return "angry", EXPRESSION_REPLIES["angry"].format(addr=addr)

    patterns = [
        r"^(?:jarvis\s*,?\s*)?(?:set\s+|show\s+|make\s+(?:a\s+|your\s+)?)?(?:expression|face|mood|emotion)\s*(?:to|:)?\s*([a-z_]+)$",
        r"^(?:jarvis\s*,?\s*)?(?:look|act|be|get)\s+([a-z_]+)(?:\s+for me)?$",
    ]
    for pat in patterns:
        m = re.match(pat, low)
        if m:
            exp = resolve_expression(m.group(1))
            if exp:
                return exp, EXPRESSION_REPLIES.get(exp, "Expression updated, {addr}.").format(addr=addr)
    return None, None


def infer_expression(text: str, mode: str = "idle", focus_active: bool = False) -> str:
    """Infer an organic facial expression from reply text and runtime mode."""
    if mode == "listening":
        return "listening"
    if mode == "thinking":
        return "thinking"
    low = str(text or "").lower()
    if any(w in low for w in ("congratulations", "complete!", "mission accomplished", "well done", "earned 50 focus xp", "victory")):
        return "celebrating"
    if any(w in low for w in ("love", "heart", "honoured", "my pleasure", "you're welcome", "glad to")):
        return "happy"
    if any(w in low for w in ("error", "failed", "could not", "blocked", "warning", "issue")):
        return "confused" if "?" in low else "surprised"
    if any(w in low for w in ("sorry", "unfortunately", "apolog")):
        return "sad"
    if any(w in low for w in ("awesome", "brilliant", "fantastic", "incredible", "boom", "deployed")):
        return "excited"
    if focus_active:
        return "focused"
    if mode == "speaking":
        return "speaking"
    return "neutral"
