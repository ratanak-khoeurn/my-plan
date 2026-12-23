"""Single-command launcher for My-plane."""

from __future__ import annotations

import argparse
import threading
import webbrowser

from backend.api import run_server
from backend.config import DEFAULT_HOST, DEFAULT_PORT


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the My-plane workspace and REST API server.")
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Bind host (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Bind port (default: {DEFAULT_PORT})")
    parser.add_argument("--open", action="store_true", help="Open My-plane automatically in your browser.")
    args = parser.parse_args()

    if args.open:
        url = f"http://{args.host}:{args.port}"
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
