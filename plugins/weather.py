"""
Sample Jarvis Plugin: Weather
Demonstrates the plugin system. Drop .py files into plugins/ to auto-register tools.
"""

from core.tool_registry import tool
import urllib.request
import urllib.parse

@tool(name="weather", category="plugin", permission="safe",
      description="Get current weather for a city (sample plugin).",
      parameters={"type": "object", "properties": {
          "city": {"type": "string", "description": "City name"}},
          "required": ["city"]})
def weather(city):
    try:
        url = "https://wttr.in/" + urllib.parse.quote(city) + "?format=%C+%t+%h"
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = resp.read().decode("utf-8").strip()
        return {"ok": True, "city": city, "weather": result,
                "message": "Weather in %s: %s, sir." % (city, result)}
    except Exception as e:
        return {"ok": False, "error": str(e), "message": "Could not fetch weather, sir."}
