import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.server import CaboServer


def main():
    parser = argparse.ArgumentParser(description="CABO Game Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port (default: 8765)")
    parser.add_argument("--record-dir", default="records", help="Game record directory (default: records)")
    args = parser.parse_args()

    server = CaboServer(host=args.host, port=args.port, record_dir=args.record_dir)
    server.run()


if __name__ == "__main__":
    main()
