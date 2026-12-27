"""Start Pramaan. Works on macOS, Windows and Linux:  python3 run.py

The first start creates a private Python environment, installs six packages, downloads two local models
(about 2.5 GB, once) and reads the document. Later starts need no internet and take a few seconds.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / ".installed"


def stop(message: str) -> None:
    sys.exit(f"\n{message}\n")


def in_environment() -> bool:
    return Path(sys.prefix).resolve() == VENV.resolve()


def prepare_environment() -> None:
    wanted = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    if PYTHON.exists() and STAMP.exists() and STAMP.read_text(encoding="utf-8") == wanted:
        return
    print("1/3  Preparing Python packages (first start only) ...", flush=True)
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    pip = [str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    if subprocess.run([*pip, "-r", str(ROOT / "requirements.txt")]).returncode:
        stop("The Python packages could not be installed. Check the internet connection and run this again.")
    STAMP.write_text(wanted, encoding="utf-8")


def call(url: str, path: str, timeout: float = 3) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never through a proxy
    with opener.open(url + path, timeout=timeout) as response:
        return json.load(response)


def reachable(url: str) -> bool:
    try:
        call(url, "/api/version")
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def prepare_ollama(url: str, models: list[str]) -> None:
    if not reachable(url):
        program = shutil.which("ollama")
        if not program and not Path("/Applications/Ollama.app").exists():
            stop("Ollama is not installed. It runs the model on this computer.\n"
                 "Download it from https://ollama.com/download, open it once, then run this again.")
        print("     Starting Ollama ...", flush=True)
        if Path("/Applications/Ollama.app").exists():
            subprocess.run(["open", "-g", "-a", "Ollama"], check=False)
        else:
            subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if reachable(url):
                break
            time.sleep(0.5)
        else:
            stop("Ollama did not start. Open the Ollama app yourself, then run this again.")
    installed = {m["name"] for m in call(url, "/api/tags", 10).get("models", [])}
    for model in models:
        if model in installed or f"{model}:latest" in installed:
            continue
        print(f"2/3  Downloading {model} (first start only) ...", flush=True)
        if subprocess.run([shutil.which("ollama") or "/usr/local/bin/ollama", "pull", model]).returncode:
            stop(f"{model} could not be downloaded. Check the internet connection and run this again.")


def open_when_ready(address: str) -> None:
    for _ in range(100):
        try:
            call(address, "/api/status")
            webbrowser.open(address)
            return
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(0.3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the on-device document assistant.")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--setup-only", action="store_true", help="install everything, but do not start")
    options = parser.parse_args()
    if sys.version_info < (3, 10):
        stop(f"Python 3.10 or newer is needed. This is {sys.version.split()[0]}.")
    if not in_environment():
        prepare_environment()
        try:
            sys.exit(subprocess.run([str(PYTHON), str(ROOT / "run.py"), *sys.argv[1:]]).returncode)
        except KeyboardInterrupt:
            return

    sys.path.insert(0, str(ROOT))
    from app.config import load_settings
    from app.errors import AssistantError
    try:
        settings = load_settings()
    except (AssistantError, ValueError) as error:
        stop(str(error))
    prepare_ollama(settings.ollama_url, [settings.embed_model, settings.llm_model])
    if options.setup_only:
        print("Everything is installed.")
        return
    address = f"http://{settings.host}:{settings.port}"
    if not options.no_browser:
        threading.Thread(target=open_when_ready, args=(address,), daemon=True).start()
    print(f"3/3  Pramaan is running at {address}   (Ctrl+C stops it)", flush=True)
    import uvicorn

    from app.main import create_app
    try:
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
