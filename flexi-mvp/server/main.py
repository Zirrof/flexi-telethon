"""Run the Flexi MVP:  python3 server/main.py  then open http://localhost:8000"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from flexi.api import serve  # noqa: E402
from flexi.service import FlexiService  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Flexi MVP server")
    parser.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to open it to your network")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default=os.path.join(HERE, "flexi.db"),
                        help="SQLite file (use :memory: for a throwaway demo)")
    args = parser.parse_args()

    svc = FlexiService(args.db, demo=True)
    web = os.path.join(os.path.dirname(HERE), "web")
    print("Flexi is running:  http://localhost:%d" % args.port)
    print("Reset the demo any time from the top bar, or POST /api/demo/reset")
    try:
        serve(svc, web, args.host, args.port)
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
