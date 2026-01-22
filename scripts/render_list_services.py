#!/usr/bin/env python3
"""
List Render services with brief details. Useful to get IDs quickly.

Usage:
  python3 render_list_services.py
  python3 render_list_services.py --repo https://github.com/org/repo
"""

import argparse
import os
from typing import List

import requests
from creds import get_secret

API = "https://api.render.com/v1"
RENDER_API_KEY = get_secret("RENDER_API_KEY")
HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}" if RENDER_API_KEY else "",
    "Accept": "application/json",
}


def list_services() -> List[dict]:
    r = requests.get(f"{API}/services", headers=HDRS)
    r.raise_for_status()
    result = r.json()
    services = result if isinstance(result, list) else [result]
    return [s.get("service", s) for s in services]


def parse_args():
    p = argparse.ArgumentParser(description="List Render services")
    p.add_argument("--repo", help="Filter by repo URL (exact match)")
    return p.parse_args()


def main() -> int:
    if not RENDER_API_KEY:
        print("Error: missing RENDER_API_KEY (set env or Keychain)")
        return 2

    args = parse_args()
    try:
        services = list_services()
    except Exception as e:
        print(f"Error listing services: {e}")
        return 2

    if args.repo:
        services = [s for s in services if s.get("repo") == args.repo]

    if not services:
        print("No services found")
        return 0

    print(f"Render Services ({len(services)})\n")
    for s in services:
        print(s.get("name", "(no name)"))
        print(f"  ID:     {s.get('id')}")
        print(f"  Repo:   {s.get('repo')}")
        print(f"  Branch: {s.get('branch')}")
        print(f"  URL:    {s.get('serviceDetails', {}).get('url', '')}")
        print(f"  Dash:   https://dashboard.render.com/web/{s.get('id')}")
        print()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

