"""Legacy CLI entry point.

The former CLI referenced a router class that no longer exists. The supported
application runs through the FastAPI core and the Electron HUD instead.
"""
import sys


def main():
    print(
        "The legacy voice CLI is retired; it is not the Jarvis core.\n"
        "On Windows, launch Start_Jarvis.bat for the core and HUD.\n"
        "To run only the core API, use: python core/server.py",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
