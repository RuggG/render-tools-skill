#!/usr/bin/env python3
"""
Monitor a Render deployment until it completes (or times out)

Usage:
  python3 monitor_deploy.py <service-id> [--interval 5] [--timeout 900]
  python3 monitor_deploy.py                # uses RENDER_SERVICE_ID if set, else lists services
"""

import sys
import os
import time
import argparse
import requests
from creds import get_secret

# Load credentials (env or Keychain)
RENDER_API_KEY = get_secret("RENDER_API_KEY")

API = "https://api.render.com/v1"
HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}" if RENDER_API_KEY else "",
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
    "reset": _c("\033[0m"),
}


def list_services_brief():
    try:
        r = requests.get(f"{API}/services", headers=HDRS)
        r.raise_for_status()
        result = r.json()
        services = result if isinstance(result, list) else [result]
        print("Available Render services:\n")
        for item in services:
            svc = item.get("service", item)
            name = svc.get("name", "Unknown")
            sid = svc.get("id", "N/A")
            url = svc.get("serviceDetails", {}).get("url", "")
            print(f"- {name}  ({sid})  {url}")
    except Exception as e:
        print(f"Failed to list services: {e}")


def get_latest_deploy(service_id: str):
    """Get the most recent deployment for a service"""
    r = requests.get(f"{API}/services/{service_id}/deploys", headers=HDRS)
    r.raise_for_status()
    deploys = r.json() or []
    return deploys[0].get("deploy", deploys[0]) if deploys else None


def get_service_info(service_id: str):
    r = requests.get(f"{API}/services/{service_id}", headers=HDRS)
    r.raise_for_status()
    return r.json()


SUCCESS_STATUSES = {"live", "deactivated"}
FAILURE_STATUSES = {"build_failed", "deploy_failed", "update_failed", "canceled"}


def monitor_deployment(service_id: str, check_interval: int = 5, max_wait: int = 900) -> bool:
    print(f"Monitoring deployment for {_c(COLORS['blue'])}{service_id}{_c(COLORS['reset'])}")
    print(f"Check interval: {check_interval}s, Max wait: {max_wait}s\n")

    start_time = time.time()
    last_status = None
    last_deploy_id = None

    while (time.time() - start_time) < max_wait:
        try:
            deploy = get_latest_deploy(service_id)
            if not deploy:
                elapsed = int(time.time() - start_time)
                print(f"[{elapsed}s] No deployment found yet…")
                time.sleep(check_interval)
                continue

            status = str(deploy.get("status", "unknown"))
            deploy_id = deploy.get("id")

            if status != last_status or deploy_id != last_deploy_id:
                elapsed = int(time.time() - start_time)
                print(f"[{elapsed}s] Deploy {deploy_id}: {status}")
                last_status = status
                last_deploy_id = deploy_id

            if status in SUCCESS_STATUSES:
                service = get_service_info(service_id)
                url = service.get("serviceDetails", {}).get("url")
                print(f"\n{COLORS['green']}✓ Deployment successful{COLORS['reset']}")
                if url:
                    print(f"URL: {url}")
                print(f"Dashboard: https://dashboard.render.com/web/{service_id}")
                return True

            if status in FAILURE_STATUSES:
                print(f"\n{COLORS['red']}✗ Deployment failed: {status}{COLORS['reset']}")
                print(f"Dashboard: https://dashboard.render.com/web/{service_id}")
                return False

        except requests.HTTPError as e:
            print(f"HTTP error: {e}")
            break
        except Exception as e:
            print(f"Error checking status: {e}")

        time.sleep(check_interval)

    print(f"\n{COLORS['yellow']}⏱ Timeout after {max_wait}s{COLORS['reset']}")
    print(f"Dashboard: https://dashboard.render.com/web/{service_id}")
    return False


def parse_args():
    p = argparse.ArgumentParser(description="Monitor a Render deployment until it completes")
    p.add_argument("service_id", nargs="?", help="Render service ID (srv-...)")
    p.add_argument("--interval", type=int, default=5, help="Polling interval in seconds")
    p.add_argument("--timeout", type=int, default=900, help="Max wait time in seconds")
    return p.parse_args()


if __name__ == "__main__":
    if not RENDER_API_KEY:
        print("Error: missing RENDER_API_KEY (set env or Keychain service 'RENDER_API_KEY')")
        sys.exit(1)

    args = parse_args()
    sid = args.service_id or os.environ.get("RENDER_SERVICE_ID")
    if not sid:
        print("No service ID provided. Use `python3 monitor_deploy.py <srv-id>` or set RENDER_SERVICE_ID.\n")
        list_services_brief()
        sys.exit(2)

    ok = monitor_deployment(sid, check_interval=args.interval, max_wait=args.timeout)
    sys.exit(0 if ok else 1)
