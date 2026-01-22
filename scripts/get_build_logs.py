#!/usr/bin/env python3
"""
Get build logs for the latest Render deployment
Handles the Render API quirks to fetch deployment logs

Usage:
  python3 get_build_logs.py                # default service via env
  python3 get_build_logs.py --service srv-xxx
  python3 get_build_logs.py --summary      # print summarized errors only
"""

import sys
import os
import argparse
import re
import requests
from datetime import datetime, timedelta
from creds import get_secret

RENDER_API_KEY = get_secret("RENDER_API_KEY")
RENDER_SERVICE_ID = os.environ.get("RENDER_SERVICE_ID")
OWNER_ID = None

API = "https://api.render.com/v1"
HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}" if RENDER_API_KEY else "",
    "Accept": "application/json"
}

def parse_args():
    p = argparse.ArgumentParser(description="Fetch latest build logs for a Render deployment")
    p.add_argument("--service", help="Service ID (srv-...)")
    p.add_argument("--summary", action="store_true", help="Show summarized errors/warnings")
    return p.parse_args()

def ensure_creds(service_id: str):
    if not RENDER_API_KEY:
        print("Error: Missing RENDER_API_KEY")
        sys.exit(1)
    if not service_id:
        print("Error: Missing service ID (set RENDER_SERVICE_ID or pass --service)")
        sys.exit(1)


def get_owner_id():
    """Get owner ID from API"""
    global OWNER_ID
    if OWNER_ID:
        return OWNER_ID

    r = requests.get(f"{API}/owners", headers=HDRS)
    r.raise_for_status()
    owners = r.json()
    if owners and len(owners) > 0:
        OWNER_ID = owners[0]["owner"]["id"]
        return OWNER_ID
    raise Exception("No owner found")


def get_latest_deploy(service_id):
    """Get the most recent deployment"""
    r = requests.get(f"{API}/services/{service_id}/deploys", headers=HDRS)
    r.raise_for_status()
    deploys = r.json()

    if not deploys:
        return None

    # Return the first deploy (most recent)
    return deploys[0].get("deploy", deploys[0])


def get_deploy_logs(deploy_id, owner_id, start=None, end=None):
    """Get logs for a specific deployment"""
    # Render logs API needs owner_id and a suitable time window
    if end is None:
        end = datetime.utcnow()
    if start is None:
        start = end - timedelta(hours=2)

    params = [
        ("deployIds[]", deploy_id),
        ("ownerId", owner_id),
        ("startTime", start.strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("endTime", end.strftime("%Y-%m-%dT%H:%M:%SZ"))
    ]

    r = requests.get(f"{API}/logs", headers=HDRS, params=params)
    r.raise_for_status()
    return r.json()


def extract_summary_lines(lines):
    # Keep lines that indicate errors/warnings or common failure patterns
    patterns = [
        r"\b(error|failed|failure|exception|traceback)\b",
        r"ModuleNotFoundError|ImportError|TypeError|NameError|ReferenceError",
        r"npm ERR!|yarn ERR!|pnpm ERR!",
        r"Cannot find module|module not found",
        r"TS\d{3,}",
        r"Build failed|Compilation failed|compiler error",
    ]
    rx = re.compile("|".join(patterns), re.IGNORECASE)
    out = []
    for ln in lines:
        if rx.search(ln):
            out.append(ln)
    # Deduplicate while preserving order
    seen = set()
    uniq = []
    for ln in out:
        if ln not in seen:
            uniq.append(ln)
            seen.add(ln)
    return uniq[-100:]  # tail to keep most recent context


def main():
    args = parse_args()
    service_id = args.service or RENDER_SERVICE_ID
    ensure_creds(service_id)

    print(f"Fetching latest deployment for {service_id}...\n")

    # Get owner ID
    try:
        owner_id = get_owner_id()
        print(f"Owner ID: {owner_id}")
    except Exception as e:
        print(f"Error getting owner ID: {e}")
        return False

    # Get latest deployment
    try:
        deploy = get_latest_deploy(service_id)
        if not deploy:
            print("No deployments found")
            return False

        print(f"Latest Deploy: {deploy['id']}")
        print(f"  Status: {deploy['status']}")
        print(f"  Created: {deploy['createdAt']}")
        print(f"  Finished: {deploy.get('finishedAt', 'In progress')}")
        print()

    except Exception as e:
        print(f"Error getting deployment: {e}")
        return False

    # Get logs
    print(f"{'=' * 100}")
    print("Build Logs:")
    print(f"{'=' * 100}\n")

    # Compute window first; used for fallback too
    dep_start_iso = deploy.get('startedAt') or deploy.get('createdAt')
    dep_end_iso = deploy.get('finishedAt')
    dep_start = datetime.fromisoformat(dep_start_iso.replace('Z', '+00:00')) if dep_start_iso else None
    dep_end = datetime.fromisoformat(dep_end_iso.replace('Z', '+00:00')) if dep_end_iso else None

    start_win = (dep_start - timedelta(minutes=10)) if dep_start else None
    end_win = (dep_end + timedelta(minutes=10)) if dep_end else None

    try:
        # Try deploy-scoped logs first
        result = get_deploy_logs(deploy['id'], owner_id, start=start_win, end=end_win)

        logs = result.get("logs")
        if logs and len(logs) > 0:
            lines = [f"{log.get('timestamp','')} {log.get('text','')}" for log in logs]
            if args.summary:
                print("Summary (errors/warnings):\n")
                for ln in extract_summary_lines(lines):
                    print(ln)
            else:
                for ln in lines:
                    print(ln)

            if (not args.summary) and result.get("hasMore"):
                print(f"\n{'=' * 100}")
                print("More logs available (truncated)")
        else:
            print("No direct deploy logs via API; falling back to service logs around the deploy window.\n")
            raise RuntimeError("Deploy logs empty; use service logs fallback")

    except Exception as e:
        # Fallback: query service logs across deploy window
        # Determine time window: startedAt -10m to finishedAt +10m (or now)
        print(f"Fallback to service logs due to: {e}\n")
        if not dep_start:
            print("Missing deploy start time; cannot build time window")
            return True

        start_dt = dep_start - timedelta(minutes=10)
        end_dt = datetime.utcnow() if not dep_end else (dep_end + timedelta(minutes=10))

        params = [
            ("resource", service_id),  # robust fallback
            ("ownerId", owner_id),
            ("startTime", start_dt.strftime("%Y-%m-%dT%H:%M:%SZ")),
            ("endTime", end_dt.strftime("%Y-%m-%dT%H:%M:%SZ")),
        ]
        r = requests.get(f"{API}/logs", headers=HDRS, params=params)
        r.raise_for_status()
        svc_result = r.json()
        svc_logs = svc_result.get("logs", svc_result if isinstance(svc_result, list) else [])
        if not svc_logs:
            print("No service logs found in fallback window")
        else:
            lines = [f"{entry.get('timestamp','')} {entry.get('text', entry.get('message',''))}" for entry in svc_logs]
            if args.summary:
                print("Summary (errors/warnings):\n")
                for ln in extract_summary_lines(lines):
                    print(ln)
            else:
                for ln in lines:
                    print(ln)
        print(f"\nView in dashboard: https://dashboard.render.com/web/{service_id}")
        return False

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
