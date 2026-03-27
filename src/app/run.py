from __future__ import annotations

import argparse

from app.service import run


def main() -> None:
    parser = argparse.ArgumentParser(description="Camping availability monitor")
    parser.add_argument("--config", default="config/example.config.json", help="Path to config JSON")
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()
