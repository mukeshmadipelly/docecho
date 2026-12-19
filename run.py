import os
import socket
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

URL = "http://127.0.0.1:8765/"


def start_local_ollama():
    """Use an existing server when present. A missing Ollama never blocks search."""
    if os.name != "nt" or os.environ.get("DOCECHO_START_OLLAMA") == "0":
        return
    executable = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama.exe"
    if not executable.is_file():
        return
    with socket.socket() as sock:
        sock.settimeout(0.5)
        if sock.connect_ex(("127.0.0.1", 11434)) == 0:
            return
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1",
               OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="2")
    try:
        subprocess.Popen([str(executable), "serve"], env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print("Ollama could not start. Search is still available.")


def already_running():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(URL, timeout=1) as res:
            return res.status == 200 and b"<title>DocEcho</title>" in res.read(1000)
    except OSError:
        return False


def open_workspace():
    from docecho.accounts import issue_setup
    from docecho.server import ROOT
    key = issue_setup(ROOT)
    webbrowser.open(URL + ("#setup=" + key if key else ""))


def open_when_ready():
    for _ in range(90):
        if already_running():
            open_workspace()
            return
        time.sleep(0.4)


if __name__ == "__main__":
    start_local_ollama()
    if already_running():
        open_workspace()
        raise SystemExit(0)
    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run("docecho.server:app", host="127.0.0.1", port=8765, access_log=False)
