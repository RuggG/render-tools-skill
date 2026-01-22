#!/usr/bin/env python3
"""
List and manage Render workspaces (owners)

Usage:
    python3 render_workspaces.py              # List all workspaces
    python3 render_workspaces.py --current    # Show current workspace
    python3 render_workspaces.py --name Foo   # Filter by name
    python3 render_workspaces.py set <id>     # Print export command for workspace
    python3 render_workspaces.py --json       # Output raw JSON
"""

import sys
import os
import argparse
import json
import requests
from creds import get_secret, get_owner_id

API = "https://api.render.com/v1"
RENDER_API_KEY = get_secret("RENDER_API_KEY")

if not RENDER_API_KEY:
    print("Error: missing RENDER_API_KEY (set env or Keychain service 'RENDER_API_KEY')")
    sys.exit(1)

HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}",
    "Accept": "application/json",
}

# Terminal coloring (disable with NO_COLOR=1)
USE_COLOR = os.environ.get("NO_COLOR") not in ("1", "true", "TRUE")


def _c(code: str) -> str:
    return code if USE_COLOR else ""


COLORS = {
    "green": _c("\033[92m"),
    "yellow": _c("\033[93m"),
    "blue": _c("\033[94m"),
    "dim": _c("\033[2m"),
    "bold": _c("\033[1m"),
    "reset": _c("\033[0m"),
}


def list_workspaces(name_filter: str = None) -> list:
    """Fetch all workspaces/owners from Render API."""
    params = []
    if name_filter:
        params.append(("name[]", name_filter))

    r = requests.get(f"{API}/owners", headers=HDRS, params=params)
    r.raise_for_status()
    return r.json()


def display_workspaces(workspaces: list, current_id: str = None):
    """Display workspaces in a formatted list."""
    if not workspaces:
        print("No workspaces found")
        return

    print(f"\nRender Workspaces ({len(workspaces)})\n")

    for item in workspaces:
        owner = item.get("owner", item)
        owner_id = owner.get("id", "N/A")
        name = owner.get("name", "Unknown")
        email = owner.get("email", "")
        owner_type = owner.get("type", "unknown")

        is_current = current_id and owner_id == current_id
        marker = f"{COLORS['green']}*{COLORS['reset']} " if is_current else "  "

        print(f"{marker}{COLORS['bold']}{name}{COLORS['reset']} ({owner_id})          [{owner_type}]")
        if email:
            print(f"    {COLORS['dim']}{email}{COLORS['reset']}")
        print()

    # Show which is current
    if current_id:
        source = "env RENDER_OWNER_ID" if os.environ.get("RENDER_OWNER_ID") else "Keychain"
        print(f"Current: {current_id} (from {source})")
    else:
        print(f"{COLORS['dim']}No current workspace set. Use 'render_workspaces.py set <id>'{COLORS['reset']}")


def show_current():
    """Display the currently configured workspace."""
    current_id = get_owner_id()
    if not current_id:
        print("No workspace currently set")
        print("\nTo set a workspace:")
        print("  export RENDER_OWNER_ID=<workspace-id>")
        print("  # Or add to Keychain:")
        print("  # security add-generic-password -a default -s RENDER_OWNER_ID -w '<workspace-id>'")
        return

    source = "env RENDER_OWNER_ID" if os.environ.get("RENDER_OWNER_ID") else "Keychain"
    print(f"Current workspace: {current_id} (from {source})")

    # Try to fetch details
    try:
        workspaces = list_workspaces()
        for item in workspaces:
            owner = item.get("owner", item)
            if owner.get("id") == current_id:
                print(f"  Name: {owner.get('name', 'Unknown')}")
                print(f"  Type: {owner.get('type', 'unknown')}")
                if owner.get("email"):
                    print(f"  Email: {owner.get('email')}")
                break
    except Exception:
        pass


def set_workspace(workspace_id: str):
    """Print instructions for setting a workspace."""
    print(f"To use workspace {workspace_id}:\n")
    print(f"  export RENDER_OWNER_ID={workspace_id}")
    print()
    print("Or add to Keychain for persistence:")
    print(f"  security add-generic-password -U -a default -s RENDER_OWNER_ID -w '{workspace_id}'")


def parse_args():
    p = argparse.ArgumentParser(
        description="List and manage Render workspaces",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    p.add_argument("command", nargs="?", help="'set' to set workspace")
    p.add_argument("workspace_id", nargs="?", help="Workspace ID for 'set' command")
    p.add_argument("--current", action="store_true", help="Show current workspace")
    p.add_argument("--name", help="Filter workspaces by name")
    p.add_argument("--json", action="store_true", dest="output_json", help="Output raw JSON")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    # Handle 'set' command
    if args.command == "set":
        if not args.workspace_id:
            print("Error: workspace ID required for 'set' command")
            print("Usage: render_workspaces.py set <workspace-id>")
            sys.exit(1)
        set_workspace(args.workspace_id)
        sys.exit(0)

    # Handle --current flag
    if args.current:
        show_current()
        sys.exit(0)

    # List workspaces
    try:
        workspaces = list_workspaces(name_filter=args.name)
    except requests.HTTPError as e:
        print(f"Error fetching workspaces: {e}")
        sys.exit(1)

    if args.output_json:
        print(json.dumps(workspaces, indent=2))
    else:
        current_id = get_owner_id()
        display_workspaces(workspaces, current_id)
