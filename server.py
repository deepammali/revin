"""
LinkedIn Profile Scraper — minimal CLI.

Usage:
    python3 server.py fetch <vanity>    # fetch a profile
    python3 server.py login            # log in via .env credentials
    python3 server.py --help
"""

from __future__ import annotations

import logging
import sys
import json
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)

# Make the package importable when running as `python server.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse

from auth import login_and_save_state
from browser import fetch_profile


def cmd_fetch(args: argparse.Namespace) -> int:
    data = fetch_profile(args.vanity, headless=not args.headful)
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if data.get("_error"):
        return 1
    return 0


def cmd_login(args: argparse.Namespace) -> int:
    print(f"[cli] logging into LinkedIn (headless={not args.headful})...")
    ok = login_and_save_state(
        storage_state_path=args.state_path,
        headless=not args.headful,
    )
    if ok:
        print(f"[cli] saved storage state to {args.state_path}")
        return 0
    print("[cli] login failed — check the credentials and the page output")
    return 1


def main() -> int:
    p = argparse.ArgumentParser(
        prog="server.py",
        description="LinkedIn Profile Scraper (minimal CLI)",
    )
    p.add_argument(
        "--headful",
        action="store_true",
        help="Run the browser in headful (visible) mode. Useful for debugging login.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="Fetch a profile by vanity name")
    p_fetch.add_argument("vanity", help="The vanity name, e.g. 'example'")
    p_fetch.set_defaults(func=cmd_fetch)

    p_login = sub.add_parser("login", help="Log in via .env credentials and save storage_state.json")
    p_login.add_argument(
        "--state-path",
        default="storage_state.json",
        help="Where to save the browser storage state (default: storage_state.json)",
    )
    p_login.set_defaults(func=cmd_login)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
