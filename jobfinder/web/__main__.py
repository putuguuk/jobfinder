"""Start the dashboard: python -m jobfinder.web"""
import os
import socket
import threading
import time
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PORT = int(os.environ.get("JOBFINDER_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"


def already_running() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, PORT)) == 0


def main() -> None:
    if already_running():
        print(f"JobFinder is already running. Opening {URL}")
        webbrowser.open(URL)
        return
    if os.environ.get("JOBFINDER_NO_BROWSER") != "1":
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(URL)),
                         daemon=True).start()
    print(f"\n  JobFinder dashboard: {URL}\n  Keep this window open. Close it to stop.\n")
    uvicorn.run("jobfinder.web.app:app", host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
