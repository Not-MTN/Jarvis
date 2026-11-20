"""Start a local Ollama server if no process already owns its local port."""
from pathlib import Path
import os
import shutil
import socket
import subprocess


def main():
    try:
        with socket.create_connection(('127.0.0.1', 11434), timeout=1):
            print('Ollama port is already in use; not starting a second server.')
            return 0
    except OSError:
        pass
    binary = shutil.which('ollama.exe')
    if not binary and os.environ.get('LOCALAPPDATA'):
        installed = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Ollama' / 'ollama.exe'
        if installed.is_file():
            binary = str(installed)
    if not binary:
        print('Ollama is not installed or not on PATH. Install Ollama and relaunch Jarvis.')
        return 1
    log_path = Path(__file__).resolve().parents[1] / 'storage' / 'ollama_startup.log'
    try:
        with log_path.open('ab') as log:
            subprocess.Popen([binary, 'serve'], stdin=subprocess.DEVNULL, stdout=log,
                             stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        print('Ollama launch requested; the startup report checks whether it becomes available.')
        return 0
    except OSError as exc:
        print(f'Ollama launch failed: {exc}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
