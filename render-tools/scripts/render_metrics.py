#!/usr/bin/env python3
"""
Fetch and display Render service performance metrics

Usage:
    python3 render_metrics.py <service-id>                    # All metrics, last hour
    python3 render_metrics.py <service-id> --type cpu,memory  # Specific metrics
    python3 render_metrics.py <service-id> --minutes 30       # Custom time window
    python3 render_metrics.py <service-id> --json             # Raw JSON output

Metric types:
    cpu          - CPU usage percentage with limit
    memory       - Memory usage with limit
    bandwidth    - Network bandwidth out
    http_latency - HTTP latency percentiles (p50, p90, p99)
    http_count   - HTTP request count
    instances    - Instance count
    all          - cpu, memory, bandwidth (default)
"""

import sys
import os
import argparse
import json
from datetime import datetime, timedelta, timezone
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
    "red": _c("\033[91m"),
    "yellow": _c("\033[93m"),
    "blue": _c("\033[94m"),
    "dim": _c("\033[2m"),
    "bold": _c("\033[1m"),
    "reset": _c("\033[0m"),
}

# Mapping of user-facing metric types to API endpoints
METRIC_ENDPOINTS = {
    "cpu": ["cpu", "cpu-limit"],
    "memory": ["memory", "memory-limit"],
    "bandwidth": ["bandwidth"],
    "http_latency": ["http-latency"],
    "http_count": ["http-request-count"],
    "instances": ["instance-count"],
}

ALL_METRICS = ["cpu", "memory", "bandwidth"]


def fetch_metric(endpoint: str, resource_id: str, start_time: str, end_time: str,
                 resolution: int = 60, path: str = None, host: str = None) -> dict:
    """Fetch a single metric from the Render API."""
    params = [
        ("resourceIds[]", resource_id),
        ("startTime", start_time),
        ("endTime", end_time),
        ("resolution", resolution),
    ]
    if path:
        params.append(("path", path))
    if host:
        params.append(("host", host))

    r = requests.get(f"{API}/metrics/{endpoint}", headers=HDRS, params=params)
    r.raise_for_status()
    return r.json()


def get_service_name(service_id: str) -> str:
    """Get the service name from the API."""
    try:
        r = requests.get(f"{API}/services/{service_id}", headers=HDRS)
        r.raise_for_status()
        return r.json().get("name", service_id)
    except Exception:
        return service_id


def calculate_stats(data_points: list) -> dict:
    """Calculate statistics from metric data points."""
    if not data_points:
        return {"current": None, "average": None, "peak": None, "peak_at": None}

    values = [p.get("value", 0) for p in data_points if p.get("value") is not None]
    if not values:
        return {"current": None, "average": None, "peak": None, "peak_at": None}

    peak_value = max(values)
    peak_idx = values.index(peak_value)
    peak_time = data_points[peak_idx].get("time", "") if peak_idx < len(data_points) else None

    return {
        "current": values[-1] if values else None,
        "average": sum(values) / len(values),
        "peak": peak_value,
        "peak_at": peak_time,
    }


def format_bytes(b: float) -> str:
    """Format bytes to human-readable string."""
    if b is None:
        return "N/A"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(b) < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


def format_time(iso_time: str) -> str:
    """Format ISO time to HH:MM:SS."""
    if not iso_time:
        return "N/A"
    try:
        dt = datetime.fromisoformat(iso_time.replace("Z", "+00:00"))
        return dt.strftime("%H:%M:%S")
    except Exception:
        return iso_time


def display_cpu_metrics(cpu_data: dict, limit_data: dict):
    """Display CPU metrics."""
    data_points = cpu_data.get("data", [])
    limit_points = limit_data.get("data", [])

    stats = calculate_stats(data_points)
    limit = limit_points[-1].get("value", 1.0) if limit_points else 1.0

    print(f"\n{COLORS['bold']}CPU Usage:{COLORS['reset']}")
    if stats["current"] is not None:
        pct = stats["current"] * 100
        print(f"  Current:  {pct:.1f}%")
    if stats["average"] is not None:
        print(f"  Average:  {stats['average'] * 100:.1f}%")
    if stats["peak"] is not None:
        print(f"  Peak:     {stats['peak'] * 100:.1f}% at {format_time(stats['peak_at'])}")
    if limit:
        print(f"  Limit:    {limit} CPU")


def display_memory_metrics(mem_data: dict, limit_data: dict):
    """Display memory metrics."""
    data_points = mem_data.get("data", [])
    limit_points = limit_data.get("data", [])

    stats = calculate_stats(data_points)
    limit_bytes = limit_points[-1].get("value") if limit_points else None

    print(f"\n{COLORS['bold']}Memory Usage:{COLORS['reset']}")
    if stats["current"] is not None and limit_bytes:
        pct = (stats["current"] / limit_bytes) * 100
        print(f"  Current:  {format_bytes(stats['current'])} / {format_bytes(limit_bytes)} ({pct:.1f}%)")
    elif stats["current"] is not None:
        print(f"  Current:  {format_bytes(stats['current'])}")

    if stats["average"] is not None and limit_bytes:
        avg_pct = (stats["average"] / limit_bytes) * 100
        print(f"  Average:  {avg_pct:.1f}%")
    if stats["peak"] is not None:
        peak_pct = (stats["peak"] / limit_bytes * 100) if limit_bytes else 0
        print(f"  Peak:     {format_bytes(stats['peak'])} ({peak_pct:.1f}%) at {format_time(stats['peak_at'])}")


def display_bandwidth_metrics(bw_data: dict):
    """Display bandwidth metrics."""
    data_points = bw_data.get("data", [])
    if not data_points:
        print(f"\n{COLORS['bold']}Bandwidth:{COLORS['reset']}")
        print("  No data available")
        return

    total = sum(p.get("value", 0) for p in data_points if p.get("value") is not None)
    print(f"\n{COLORS['bold']}Bandwidth:{COLORS['reset']}")
    print(f"  Out:      {format_bytes(total)}")


def display_http_latency_metrics(latency_data: dict):
    """Display HTTP latency metrics."""
    data_points = latency_data.get("data", [])
    if not data_points:
        print(f"\n{COLORS['bold']}HTTP Latency:{COLORS['reset']}")
        print("  No data available")
        return

    # Group by percentile
    percentiles = {"p50": [], "p90": [], "p99": []}
    for p in data_points:
        pct = p.get("percentile")
        val = p.get("value")
        if pct and val is not None:
            key = f"p{int(pct)}"
            if key in percentiles:
                percentiles[key].append(val)

    print(f"\n{COLORS['bold']}HTTP Latency:{COLORS['reset']}")
    for pct, values in percentiles.items():
        if values:
            avg_ms = (sum(values) / len(values)) * 1000  # Convert to ms
            print(f"  {pct}:      {avg_ms:.0f}ms")


def display_http_count_metrics(count_data: dict, minutes: int):
    """Display HTTP request count metrics."""
    data_points = count_data.get("data", [])
    if not data_points:
        print(f"\n{COLORS['bold']}HTTP Requests:{COLORS['reset']}")
        print("  No data available")
        return

    total = sum(p.get("value", 0) for p in data_points if p.get("value") is not None)
    rate = total / minutes if minutes > 0 else 0

    print(f"\n{COLORS['bold']}HTTP Requests (last {minutes} min):{COLORS['reset']}")
    print(f"  Total:    {total:,} requests")
    print(f"  Rate:     ~{rate:.0f} req/min")


def display_instance_metrics(instance_data: dict):
    """Display instance count metrics."""
    data_points = instance_data.get("data", [])
    if not data_points:
        print(f"\n{COLORS['bold']}Instances:{COLORS['reset']}")
        print("  No data available")
        return

    current = data_points[-1].get("value", 0) if data_points else 0
    print(f"\n{COLORS['bold']}Instances:{COLORS['reset']}")
    print(f"  Running:  {int(current)}")


def fetch_and_display_metrics(service_id: str, metric_types: list, start_time: str,
                               end_time: str, resolution: int, path: str, host: str,
                               output_json: bool, minutes: int):
    """Fetch and display requested metrics."""
    service_name = get_service_name(service_id)

    if not output_json:
        print("=" * 80)
        print(f"Metrics for: {service_name} ({service_id})")
        start_display = start_time.replace("T", " ").replace("Z", " UTC")
        end_display = end_time.replace("T", " ").replace("Z", " UTC")
        print(f"Time range: {start_display} - {end_display} (resolution: {resolution}s)")
        print("=" * 80)

    results = {
        "service_id": service_id,
        "service_name": service_name,
        "time_range": {
            "start": start_time,
            "end": end_time,
            "resolution_seconds": resolution,
        },
        "metrics": {},
    }

    for metric_type in metric_types:
        endpoints = METRIC_ENDPOINTS.get(metric_type, [])
        metric_data = {}

        for endpoint in endpoints:
            try:
                data = fetch_metric(endpoint, service_id, start_time, end_time,
                                   resolution, path, host)
                metric_data[endpoint] = data
            except requests.HTTPError as e:
                if not output_json:
                    print(f"\n{COLORS['yellow']}Warning: Could not fetch {endpoint}: {e}{COLORS['reset']}")
                metric_data[endpoint] = {"error": str(e), "data": []}

        if output_json:
            results["metrics"][metric_type] = metric_data
        else:
            # Display based on metric type
            if metric_type == "cpu":
                display_cpu_metrics(
                    metric_data.get("cpu", {}),
                    metric_data.get("cpu-limit", {})
                )
            elif metric_type == "memory":
                display_memory_metrics(
                    metric_data.get("memory", {}),
                    metric_data.get("memory-limit", {})
                )
            elif metric_type == "bandwidth":
                display_bandwidth_metrics(metric_data.get("bandwidth", {}))
            elif metric_type == "http_latency":
                display_http_latency_metrics(metric_data.get("http-latency", {}))
            elif metric_type == "http_count":
                display_http_count_metrics(metric_data.get("http-request-count", {}), minutes)
            elif metric_type == "instances":
                display_instance_metrics(metric_data.get("instance-count", {}))

    if output_json:
        print(json.dumps(results, indent=2))
    else:
        print()


def parse_args():
    p = argparse.ArgumentParser(
        description="Fetch Render service performance metrics",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    p.add_argument("service_id", nargs="?", help="Service ID (srv-...)")
    p.add_argument("--type", dest="metric_types", default="all",
                   help="Comma-separated metrics: cpu,memory,bandwidth,http_latency,http_count,instances,all")
    p.add_argument("--minutes", type=int, default=60, help="Time window in minutes (default: 60)")
    p.add_argument("--start", help="RFC3339 start time (overrides --minutes)")
    p.add_argument("--end", help="RFC3339 end time (default: now)")
    p.add_argument("--resolution", type=int, default=60,
                   help="Seconds between data points (min 30, default 60)")
    p.add_argument("--path", help="Filter HTTP metrics by path")
    p.add_argument("--host", help="Filter HTTP metrics by host")
    p.add_argument("--json", action="store_true", dest="output_json", help="Output raw JSON")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    # Resolve service ID
    service_id = args.service_id or os.environ.get("RENDER_SERVICE_ID")
    if not service_id:
        print("Error: No service ID provided")
        print("Set RENDER_SERVICE_ID or provide as argument")
        sys.exit(1)

    # Parse metric types
    if args.metric_types == "all":
        metric_types = ALL_METRICS
    else:
        metric_types = [t.strip() for t in args.metric_types.split(",")]
        # Validate metric types
        for mt in metric_types:
            if mt not in METRIC_ENDPOINTS:
                print(f"Error: Unknown metric type '{mt}'")
                print(f"Valid types: {', '.join(METRIC_ENDPOINTS.keys())}, all")
                sys.exit(1)

    # Calculate time range
    now = datetime.now(timezone.utc)
    if args.start:
        start_time = args.start
    else:
        start_dt = now - timedelta(minutes=args.minutes)
        start_time = start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    if args.end:
        end_time = args.end
    else:
        end_time = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Validate resolution
    resolution = max(30, args.resolution)

    try:
        fetch_and_display_metrics(
            service_id=service_id,
            metric_types=metric_types,
            start_time=start_time,
            end_time=end_time,
            resolution=resolution,
            path=args.path,
            host=args.host,
            output_json=args.output_json,
            minutes=args.minutes,
        )
    except requests.HTTPError as e:
        print(f"Error fetching metrics: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
