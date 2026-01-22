#!/usr/bin/env python3
"""
Render API wrapper for bot-friendly deployments
Based on: https://docs.render.com/api

Usage:
    export RENDER_API_KEY="your-key-here"
    export RENDER_SERVICE_ID="srv-xxxxx"

    python render_api.py deploy
    python render_api.py set API_URL https://example.com
    python render_api.py set-bulk <<<'{"A":"1","B":"2"}'
    python render_api.py env
    python render_api.py logs 10
"""

import os
import json
import datetime as dt
import requests
import sys
from typing import Optional, Tuple
from creds import get_secret, get_service_id

API = "https://api.render.com/v1"

# Load API key from env or credentials file
RENDER_API_KEY = get_secret("RENDER_API_KEY")
RENDER_SERVICE_ID = os.environ.get("RENDER_SERVICE_ID")

if not RENDER_API_KEY:
    print("Error: missing RENDER_API_KEY (set env or Keychain service 'RENDER_API_KEY')")
    sys.exit(1)

HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}",
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def deploy(service_id: str):
    """Trigger a new deployment"""
    r = requests.post(f"{API}/services/{service_id}/deploys", headers=HDRS, json={})
    r.raise_for_status()
    return r.json()


def set_env(service_id: str, key: str, value: str):
    """Set a single environment variable"""
    r = requests.put(
        f"{API}/services/{service_id}/env-vars/{key}",
        headers=HDRS,
        json={"value": value},
    )
    r.raise_for_status()
    return r.json()


def set_env_bulk(service_id: str, kv: dict):
    """
    Replace ALL service-level env vars with exactly what's sent
    CAREFUL: This is destructive - it replaces all existing vars
    """
    body = [{"key": k, "value": v} for (k, v) in kv.items()]
    r = requests.put(
        f"{API}/services/{service_id}/env-vars",
        headers=HDRS,
        data=json.dumps(body),
    )
    r.raise_for_status()
    return r.json()


def list_env(service_id: str):
    """List all environment variables for a service"""
    r = requests.get(f"{API}/services/{service_id}/env-vars", headers=HDRS)
    r.raise_for_status()
    return r.json()


def _get_owner_id() -> Optional[str]:
    """Fetch the first owner ID for the account.

    Render returns a list; most accounts have a single owner/team. We use the
    first one as a sane default for log queries.
    """
    try:
        r = requests.get(f"{API}/owners", headers=HDRS)
        r.raise_for_status()
        owners = r.json()
        if owners and len(owners) > 0:
            return owners[0]["owner"]["id"]
    except Exception:
        pass
    return None


def logs(resource_id: str, minutes: int = 5, owner_id: Optional[str] = None):
    """Fetch logs for the last N minutes for a given resource with fallback.

    - Accepts a service ID (srv-...) or a deploy ID (dep-...).
    - Tries Render's array params (serviceIds[]/deployIds[]) first.
    - Falls back to the more forgiving 'resource=<id>' format on 400s or empty logs.
    - Auto-resolves ownerId when possible.
    """
    end = dt.datetime.utcnow()
    start = end - dt.timedelta(minutes=minutes)

    # Determine ownerId if missing
    if not owner_id:
        if resource_id.startswith("srv-"):
            try:
                svc = get_service(resource_id)
                owner_id = svc.get("ownerId")
            except Exception:
                owner_id = None
        if not owner_id:
            owner_id = _get_owner_id()

    # Helper to request logs with given params
    def _fetch(params: list) -> Tuple[dict, bool]:
        r = requests.get(f"{API}/logs", headers=HDRS, params=params)
        try:
            r.raise_for_status()
        except requests.HTTPError:
            return {"error": r.text, "status": r.status_code}, False
        data = r.json()
        return data, True

    # First attempt: array params
    param_key = "serviceIds[]" if resource_id.startswith("srv-") else (
        "deployIds[]" if resource_id.startswith("dep-") else "resource"
    )
    params = [
        (param_key, resource_id),
        ("startTime", start.strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("endTime", end.strftime("%Y-%m-%dT%H:%M:%SZ")),
    ]
    if owner_id:
        params.append(("ownerId", owner_id))

    data, http_ok = _fetch(params)
    if http_ok:
        return data

    # Fallback: use resource=<id> format (more robust in practice)
    fb_params = [
        ("resource", resource_id),
        ("startTime", start.strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("endTime", end.strftime("%Y-%m-%dT%H:%M:%SZ")),
    ]
    if owner_id:
        fb_params.append(("ownerId", owner_id))
    fb_data, fb_http_ok = _fetch(fb_params)
    if fb_http_ok:
        return fb_data

    # If both fail, raise with the more informative fallback payload
    msg = fb_data.get("error") if isinstance(fb_data, dict) else str(fb_data)
    raise requests.HTTPError(f"Failed to fetch logs (primary and fallback): {msg}")


def list_services():
    """List all services in the account"""
    r = requests.get(f"{API}/services", headers=HDRS)
    r.raise_for_status()
    return r.json()


def get_service(service_id: str):
    """Get details about a specific service"""
    r = requests.get(f"{API}/services/{service_id}", headers=HDRS)
    r.raise_for_status()
    return r.json()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]  # deploy | set | set-bulk | env | logs | services | info

    if cmd == "services":
        print(json.dumps(list_services(), indent=2))
    elif cmd == "info":
        # Prefer explicit service id, else env
        sid = None
        # Accept: info <SERVICE_ID>
        if len(sys.argv) > 2 and not sys.argv[2].startswith("-"):
            sid = sys.argv[2]
        sid = sid or RENDER_SERVICE_ID
        if not sid:
            print("Error: RENDER_SERVICE_ID not set and no service ID provided")
            sys.exit(1)
        print(json.dumps(get_service(sid), indent=2))
    elif cmd in {"deploy", "set", "set-bulk", "env", "logs"}:
        # Parse positional args after the command
        args = sys.argv[2:]

        # Identify service id and minutes from args (CLI takes precedence over env)
        sid = None
        minutes = 5
        for a in args:
            if a.isdigit():
                minutes = int(a)
            elif a.startswith("srv-") or a.startswith("dep-"):
                sid = a
        sid = sid or RENDER_SERVICE_ID

        if cmd in {"deploy", "set", "set-bulk", "env"} and not sid:
            print("Error: RENDER_SERVICE_ID not set and no service ID provided")
            sys.exit(1)

        if cmd == "deploy":
            print(json.dumps(deploy(sid), indent=2))
        elif cmd == "set":
            if len(args) < 2:
                print("Usage: render_api.py set KEY VALUE [SERVICE_ID]")
                sys.exit(1)
            key, val = args[0], args[1]
            print(json.dumps(set_env(sid, key, val), indent=2))
        elif cmd == "set-bulk":
            kv = json.load(sys.stdin)  # pass JSON on stdin: {"KEY":"VALUE", ...}
            print(json.dumps(set_env_bulk(sid, kv), indent=2))
        elif cmd == "env":
            print(json.dumps(list_env(sid), indent=2))
        elif cmd == "logs":
            if not sid:
                print("Error: RENDER_SERVICE_ID not set and no service/deploy ID provided")
                sys.exit(1)
            result = logs(sid, minutes)
            # Pretty print logs
            log_entries = result.get("logs", result if isinstance(result, list) else [])
            if log_entries:
                print(f"=== {len(log_entries)} log entries (last {minutes} minutes) ===\n")
                for entry in log_entries:
                    timestamp = entry.get("timestamp", "")
                    text = entry.get("text", entry.get("message", ""))
                    print(f"{timestamp} {text}")
            else:
                msg = result.get("message") if isinstance(result, dict) else None
                print(f"No logs found in last {minutes} minutes" + (f" ({msg})" if msg else ""))
                if isinstance(result, dict) and result.get("hasMore"):
                    print("(More logs available - increase time window)")
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)
