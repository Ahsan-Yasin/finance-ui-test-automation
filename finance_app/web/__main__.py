"""Start the local Finance Manager web demo."""

import argparse
from pathlib import Path

from finance_app.web import create_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data", type=Path, default=Path("artifacts/demo-finance.json"))
    args = parser.parse_args()
    args.data.parent.mkdir(parents=True, exist_ok=True)
    create_app(args.data).run(host="127.0.0.1", port=args.port, threaded=False)


if __name__ == "__main__":
    main()
