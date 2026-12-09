"""Run the local demo and open the browser after Uvicorn starts listening."""
import argparse
from threading import Thread
import webbrowser

import uvicorn


def open_browser(url: str) -> None:
    try:
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Could not open a browser automatically. Open {url} in your browser.", flush=True)


class LocalServer(uvicorn.Server):
    async def startup(self, sockets=None):
        # Uvicorn sets started only after app startup and successful socket binding.
        await super().startup(sockets=sockets)
        if self.started:
            url = f"http://127.0.0.1:{self.config.port}/"
            print(f"Research Desk is ready at {url}", flush=True)
            Thread(target=open_browser, args=(url,), daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser(description="Start Research Desk on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    server = LocalServer(uvicorn.Config("app.main:app", host="127.0.0.1", port=args.port))
    try:
        server.run()
    except KeyboardInterrupt:
        return 0
    if not server.started:
        print("Research Desk failed to start. Check the server output above.", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
