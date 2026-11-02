import os
import subprocess
import traceback

def run_shell(command: str, timeout: int = 45) -> dict:
    """Executes a shell command and captures stdout, stderr, and exit code."""
    try:
        proc = subprocess.run(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout
        )
        return {
            "success": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip()
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "returncode": -1,
            "stdout": "",
            "stderr": f"Command timed out after {timeout} seconds."
        }
    except Exception as e:
        return {
            "success": False,
            "returncode": -1,
            "stdout": "",
            "stderr": str(e)
        }

def read_file(filepath: str, max_lines: int = 200) -> dict:
    """Reads a file with line numbers for precise context."""
    if not os.path.exists(filepath):
        return {"success": False, "error": f"File '{filepath}' does not exist."}
    
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        
        numbered_lines = [f"{i+1:4d} | {line}" for i, line in enumerate(lines[:max_lines])]
        return {
            "success": True,
            "total_lines": len(lines),
            "content": "".join(numbered_lines)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def patch_file(filepath: str, target_block: str, replacement_block: str) -> dict:
    """Surgically finds an exact code block in a file and replaces it."""
    if not os.path.exists(filepath):
        return {"success": False, "error": f"File '{filepath}' not found."}
    
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        if target_block not in content:
            return {
                "success": False,
                "error": "Target code block not found in file. Make sure indentation and text match exactly."
            }

        new_content = content.replace(target_block, replacement_block, 1)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(new_content)

        return {"success": True, "message": f"Successfully patched '{filepath}'."}
    except Exception as e:
        return {"success": False, "error": str(e)}

def write_file(filepath: str, content: str) -> dict:
    """Writes or overwrites a file completely."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        return {"success": True, "message": f"File '{filepath}' written successfully."}
    except Exception as e:
        return {"success": False, "error": str(e)}