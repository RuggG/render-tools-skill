#!/usr/bin/env python3
"""
Fetch and display Render service logs with filtering

Usage:
    python3 render_logs.py [minutes] [service-id]     # Basic usage (backward compatible)
    python3 render_logs.py --minutes 30 --level error # Filter by severity
    python3 render_logs.py --grep "Exception|Error"   # Filter by regex pattern
    python3 render_logs.py --limit 100 --direction forward  # Control pagination
    python3 render_logs.py --since 2024-01-20T10:00:00Z     # RFC3339 start time
    python3 render_logs.py --json                     # Output raw JSON

Examples:
    python3 render_logs.py            # Last 5 minutes, default service
    python3 render_logs.py 30         # Last 30 minutes
    python3 render_logs.py 60 srv-xxx # Last 60 minutes for specific service
    python3 render_logs.py --minutes 10 --grep "error" --limit 50
    python3 render_logs.py --level error  # Show only errors
"""

import sys
import os
import re
import argparse
from datetime import datetime, timedelta, timezone
from render_api import logs

# Terminal coloring (disable with NO_COLOR=1)
USE_COLOR = os.environ.get("NO_COLOR") not in ("1", "true", "TRUE")


def _c(code: str) -> str:
    return code if USE_COLOR else ""


COLORS = {
    "red": _c("\033[91m"),
    "yellow": _c("\033[93m"),
    "dim": _c("\033[2m"),
    "reset": _c("\033[0m"),
}

# Level detection patterns (client-side filtering)
LEVEL_PATTERNS = {
    "error": re.compile(r"(?i)(error|exception|failed|fatal|panic|critical)"),
    "warn": re.compile(r"(?i)(warn|warning)"),
}


def detect_level(text: str) -> str:
    """Detect log level from text content."""
    if LEVEL_PATTERNS["error"].search(text):
        return "error"
    if LEVEL_PATTERNS["warn"].search(text):
        return "warn"
    return "info"


def colorize_by_level(text: str, level: str) -> str:
    """Apply color based on log level."""
    if level == "error":
        return f"{COLORS['red']}{text}{COLORS['reset']}"
    elif level == "warn":
        return f"{COLORS['yellow']}{text}{COLORS['reset']}"
    return text


def filter_logs(entries: list, level: str = None, grep: str = None) -> list:
    """Apply client-side filters to log entries."""
    filtered = entries

    # Filter by level (client-side)
    if level and level != "info":
        level_pattern = LEVEL_PATTERNS.get(level)
        if level_pattern:
            filtered = [e for e in filtered if level_pattern.search(e.get("text", ""))]

    # Filter by grep pattern (client-side)
    if grep:
        try:
            grep_pattern = re.compile(grep, re.IGNORECASE)
            filtered = [e for e in filtered if grep_pattern.search(e.get("text", ""))]
        except re.error as e:
            print(f"Warning: Invalid grep pattern '{grep}': {e}")

    return filtered


def fetch_logs(service_id: str, minutes: int = 5, limit: int = 100,
               direction: str = "backward", start_time: str = None,
               end_time: str = None, level: str = None, grep: str = None,
               output_json: bool = False):
    """Fetch and display logs with filtering."""
    import json

    if not output_json:
        print(f"Fetching logs for {service_id} (last {minutes} minutes)...\n")

    try:
        result = logs(service_id, minutes)
    except Exception as e:
        print(f"Error fetching logs: {e}")
        return False

    log_entries = result.get("logs", result if isinstance(result, list) else [])

    # Apply client-side filters
    if level or grep:
        original_count = len(log_entries)
        log_entries = filter_logs(log_entries, level=level, grep=grep)
        if not output_json:
            filter_desc = []
            if level:
                filter_desc.append(f"level={level}")
            if grep:
                filter_desc.append(f"grep='{grep}'")
            print(f"Filtered: {len(log_entries)}/{original_count} entries ({', '.join(filter_desc)})")

    # Reverse for forward direction
    if direction == "forward":
        log_entries = list(reversed(log_entries))

    # Apply limit after filtering
    if len(log_entries) > limit:
        log_entries = log_entries[:limit]
        if not output_json:
            print(f"(showing first {limit} entries)")

    if output_json:
        output = {
            "service_id": service_id,
            "minutes": minutes,
            "filters": {
                "level": level,
                "grep": grep,
            },
            "count": len(log_entries),
            "logs": log_entries,
            "hasMore": result.get("hasMore", False),
        }
        print(json.dumps(output, indent=2))
        return True

    if not log_entries:
        print(f"No logs found in last {minutes} minutes")
        if result.get("hasMore"):
            print("(More logs available - try increasing time window)")
        return True

    print(f"{'=' * 100}")
    print(f"{len(log_entries)} log entries")
    print(f"{'=' * 100}\n")

    for entry in log_entries:
        timestamp = entry.get("timestamp", "")
        text = entry.get("text", "")
        detected_level = detect_level(text)

        # Format timestamp
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                timestamp = dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                pass

        # Colorize output
        colored_text = colorize_by_level(text, detected_level)
        print(f"{COLORS['dim']}{timestamp}{COLORS['reset']} {colored_text}")

    # Show pagination info
    if result.get("hasMore"):
        print(f"\n{'=' * 100}")
        print("More logs available. Use a larger time window or increase --limit")
        print(f"{'=' * 100}")

    return True


def parse_args():
    """Parse command line arguments with backward compatibility."""
    p = argparse.ArgumentParser(
        description="Fetch Render service logs with filtering",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )

    # Positional args for backward compatibility
    p.add_argument("pos_minutes", nargs="?", type=int, help="Minutes (positional, for backward compat)")
    p.add_argument("pos_service_id", nargs="?", help="Service ID (positional, for backward compat)")

    # Named arguments
    p.add_argument("--minutes", type=int, help="Time window in minutes (default: 5)")
    p.add_argument("--service-id", dest="service_id", help="Service ID (srv-...)")
    p.add_argument("--level", choices=["error", "warn", "info"],
                   help="Filter by severity (client-side): error, warn, info")
    p.add_argument("--grep", help="Regex pattern to filter log text (client-side)")
    p.add_argument("--limit", type=int, default=100, help="Max entries to display (default: 100)")
    p.add_argument("--direction", choices=["forward", "backward"], default="backward",
                   help="Log order: forward (oldest first) or backward (newest first, default)")
    p.add_argument("--since", help="RFC3339 start time (alternative to --minutes)")
    p.add_argument("--until", help="RFC3339 end time (default: now)")
    p.add_argument("--json", action="store_true", dest="output_json", help="Output raw JSON")

    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    # Resolve minutes: --minutes wins, then positional, then default
    minutes = 5
    if args.minutes is not None:
        minutes = args.minutes
        if args.pos_minutes is not None:
            print(f"Warning: --minutes={args.minutes} overrides positional value {args.pos_minutes}")
    elif args.pos_minutes is not None:
        minutes = args.pos_minutes

    # If --since is provided, calculate minutes from it
    if args.since:
        try:
            since_dt = datetime.fromisoformat(args.since.replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            delta = now - since_dt
            minutes = max(1, int(delta.total_seconds() / 60))
            if args.minutes is not None or args.pos_minutes is not None:
                print(f"Warning: --since overrides minutes value, using {minutes} minutes")
        except ValueError as e:
            print(f"Error: Invalid --since format: {e}")
            print("Expected RFC3339 format, e.g., 2024-01-20T10:00:00Z")
            sys.exit(1)

    # Resolve service ID: --service-id wins, then positional, then env
    service_id = args.service_id or args.pos_service_id or os.environ.get("RENDER_SERVICE_ID")

    if not service_id:
        print("Error: No service ID provided")
        print("Set RENDER_SERVICE_ID or provide as argument")
        print(__doc__)
        sys.exit(1)

    success = fetch_logs(
        service_id=service_id,
        minutes=minutes,
        limit=args.limit,
        direction=args.direction,
        start_time=args.since,
        end_time=args.until,
        level=args.level,
        grep=args.grep,
        output_json=args.output_json,
    )
    sys.exit(0 if success else 1)
