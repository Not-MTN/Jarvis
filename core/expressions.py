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
        "description": "Attentive Stark visor with smooth gaze tracking and natural blink.",
    },
    "happy": {
        "id": "happy",
        "label": "Cheerful",
        "icon": "◠",
        "color": "#38BDF8",
        "description": "Warm curved visor eyes with an upbeat smile arc.",
    },
    "excited": {
        "id": "excited",
        "label": "Excited",
        "icon": "✦",
        "color": "#FACC15",
        "description": "Sparkling star-glint eyes, energetic bounce, and radiant aura.",
    },
    "thinking": {
        "id": "thinking",
        "label": "Computing",
        "icon": "◌",
        "color": "#A855F7",
        "description": "Asymmetric analytical brow with orbiting neural thought dots.",
    },
    "listening": {
        "id": "listening",
        "label": "Listening",
        "icon": "◎",
        "color": "#10B981",
        "description": "Active radar pulse rings with live microphone reactive visor.",
    },
    "speaking": {
        "id": "speaking",
        "label": "Speaking",
        "icon": "≋",
        "color": "#00F0FF",
        "description": "Harmonic multi-band equalizer mouth synchronized to speech.",
    },
    "focused": {
        "id": "focused",
        "label": "Locked In",
        "icon": "⌖",
        "color": "#10B981",
        "description": "Sharp tactical visor lock for Deep Work and Focus Shield.",
    },
    "love": {
        "id": "love",
        "label": "Affectionate",
        "icon": "♥",
        "color": "#EC4899",
        "description": "Glowing neon heart eyes with warm rose aura particles.",
    },
    "wink": {
        "id": "wink",
        "label": "Playful Wink",
        "icon": "😉",
        "color": "#22D3EE",
        "description": "Cheeky single-eye wink with a confident Stark smirk.",
    },
    "surprised": {
        "id": "surprised",
        "label": "Surprised",
        "icon": "!",
        "color": "#F59E0B",
        "description": "Wide hollow ring eyes and alert spark glyph.",
    },
    "sleepy": {
        "id": "sleepy",
        "label": "Low Power",
        "icon": "☾",
        "color": "#818CF8",
        "description": "Heavy half-closed eyelids with drifting Zzz particles.",
    },
    "angry": {
        "id": "angry",
        "label": "Combat Alert",
        "icon": "⚡",
        "color": "#EF4444",
        "description": "Fierce crimson tactical brows and high-alert energy pulse.",
    },
    "sad": {
        "id": "sad",
        "label": "Empathetic",
        "icon": "◡",
        "color": "#60A5FA",
        "description": "Soft downturned empathetic eyes and gentle blue glow.",
    },
    "cool": {
        "id": "cool",
        "label": "Cyber Shades",
        "icon": "🕶",
        "color": "#06B6D4",
        "description": "Neon holographic sunglasses with animated lens shimmer.",
    },
    "confused": {
        "id": "confused",
        "label": "Puzzled",
        "icon": "?",
        "color": "#FBBF24",
        "description": "Asymmetric curious eyes, tilted head, and floating question glyph.",
    },
    "celebrating": {
        "id": "celebrating",
        "label": "Victory",
        "icon": "★",
        "color": "#34D399",
        "description": "Joyful arcs surrounded by orbiting golden celebration sparks.",
    },
    "dizzy": {
        "id": "dizzy",
        "label": "Overclocked",
        "icon": "🌀",
        "color": "#FDE047",
        "description": "Spinning spiral visor eyes and orbiting stars after rapid pokes.",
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
