#!/usr/bin/env python3
"""
Monitor Render deployments for all services tied to the current repo.

Usage:
  python3 monitor_repo_deploys.py               # detects repo from local git
  python3 monitor_repo_deploys.py --repo URL   # explicit repo URL (https or ssh)
  python3 monitor_repo_deploys.py --interval 5 --timeout 1200

Behavior:
  - Lists Render services whose `repo` matches the detected repo
  - Monitors their latest deployments in parallel
  - Prints status transitions and a final summary
  - Exits non-zero if any service fails or on timeout
"""

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple

import requests
from creds import get_secret

API = "https://api.render.com/v1"
RENDER_API_KEY = get_secret("RENDER_API_KEY")
HDRS = {
    "Authorization": f"Bearer {RENDER_API_KEY}" if RENDER_API_KEY else "",
    "Accept": "application/json",
}

USE_COLOR = os.environ.get("NO_COLOR") not in ("1", "true", "TRUE")
RESET = "\033[0m" if USE_COLOR else ""
RED = "\033[91m" if USE_COLOR else ""
GREEN = "\033[92m" if USE_COLOR else ""
YELLOW = "\033[93m" if USE_COLOR else ""
BLUE = "\033[94m" if USE_COLOR else ""


def normalize_repo_url(url: str) -> str:
    """Normalize git remote URLs to https://github.com/org/repo form for comparison."""
    url = url.strip()
    if url.startswith("git@"):
        # git@github.com:org/repo.git
        m = re.match(r"git@([^:]+):(.+?)\.git$", url)
        if m:
            host = m.group(1)
            path = m.group(2)
            return f"https://{host}/{path}"
        return url
    if url.startswith("https://") or url.startswith("http://"):
        url = re.sub(r"\.git$", "", url)
        return url
    # bare path
    return url


def current_repo_url() -> Optional[str]:
    try:
        out = subprocess.run(
            ["git", "remote", "get-url", "origin"], capture_output=True, text=True, check=True
        )
        return normalize_repo_url(out.stdout.strip())
    except Exception:
        return None


def list_services() -> List[dict]:
    r = requests.get(f"{API}/services", headers=HDRS)
    r.raise_for_status()
    result = r.json()
    services = result if isinstance(result, list) else [result]
    return [s.get("service", s) for s in services]


def get_latest_deploy(service_id: str) -> Optional[dict]:
    r = requests.get(f"{API}/services/{service_id}/deploys", headers=HDRS)
    r.raise_for_status()
    deploys = r.json() or []
    return deploys[0].get("deploy", deploys[0]) if deploys else None


def monitor_service(service: dict, interval: int, max_wait: int, out_lock: threading.Lock, results: Dict[str, str]):
    sid = service.get("id")
    name = service.get("name")
    start = time.time()
    last = None
    last_dep = None
    success = {"live", "deactivated"}
    failure = {"build_failed", "deploy_failed", "update_failed", "canceled"}

    with out_lock:
        print(f"Monitoring {BLUE}{name}{RESET} ({sid})")

    while (time.time() - start) < max_wait:
        try:
            dep = get_latest_deploy(sid)
            if not dep:
                with out_lock:
                    print(f"  - No deployment found yet for {name}…")
                time.sleep(interval)
                continue
            st = str(dep.get("status", "unknown"))
            dep_id = dep.get("id")
            if st != last or dep_id != last_dep:
                elapsed = int(time.time() - start)
                with out_lock:
                    print(f"[{elapsed:>3}s] {name}: {st} ({dep_id})")
                last = st
                last_dep = dep_id

            if st in success:
                results[sid] = "success"
                with out_lock:
                    print(f"  {GREEN}✓ {name} live{RESET}")
                return
            if st in failure:
                results[sid] = f"failure:{st}"
                with out_lock:
                    print(f"  {RED}✗ {name} {st}{RESET}  https://dashboard.render.com/web/{sid}")
                return
        except Exception as e:
            with out_lock:
                print(f"  {YELLOW}! Error on {name}: {e}{RESET}")
        time.sleep(interval)

    results[sid] = "timeout"
    with out_lock:
        print(f"  {YELLOW}⏱ Timeout for {name}{RESET}")


def parse_args():
    p = argparse.ArgumentParser(description="Monitor all Render services connected to a repo")
    p.add_argument("--repo", help="Repo URL (https or ssh). Defaults to local git origin")
    p.add_argument("--interval", type=int, default=5, help="Polling interval seconds")
    p.add_argument("--timeout", type=int, default=1200, help="Max wait seconds for each service")
    return p.parse_args()


def main() -> int:
    if not RENDER_API_KEY:
        print("Error: missing RENDER_API_KEY (set env or Keychain service 'RENDER_API_KEY')")
        return 2

    args = parse_args()
    repo = normalize_repo_url(args.repo) if args.repo else current_repo_url()
    if not repo:
        print("Could not detect repo. Use --repo <url>.")
        return 2

    print(f"Detected repo: {BLUE}{repo}{RESET}")
    try:
        services = list_services()
    except Exception as e:
        print(f"Error listing services: {e}")
        return 2

    # Match by exact normalized URL or suffix match to be forgiving
    def matches(svc_repo: str) -> bool:
        if not svc_repo:
            return False
        s = normalize_repo_url(svc_repo)
        return s == repo or s.endswith(repo.replace("https://", ""))

    targets = [s for s in services if matches(s.get("repo", ""))]
    if not targets:
        print("No services found for this repo.")
        print("Known repos with services:")
        seen = set()
        for s in services:
            r = s.get("repo")
            if r and r not in seen:
                print(f" - {normalize_repo_url(r)}")
                seen.add(r)
        return 1

    print(f"Found {len(targets)} service(s):")
    for t in targets:
        print(f" - {t.get('name')} ({t.get('id')})")
    print()

    lock = threading.Lock()
    results: Dict[str, str] = {}
    threads: List[threading.Thread] = []
    for svc in targets:
        th = threading.Thread(
            target=monitor_service, args=(svc, args.interval, args.timeout, lock, results), daemon=True
        )
        th.start()
        threads.append(th)

    for th in threads:
        th.join()

    # Summary
    failed: List[Tuple[str, str, str]] = []
    succeeded: List[Tuple[str, str]] = []
    timed_out: List[Tuple[str, str]] = []
    for svc in targets:
        sid = svc.get("id")
        name = svc.get("name")
        res = results.get(sid, "timeout")
        if res.startswith("failure"):
            _, reason = res.split(":", 1)
            failed.append((name, sid, reason))
        elif res == "success":
            succeeded.append((name, sid))
        else:
            timed_out.append((name, sid))

    print("\nSummary:")
    for name, sid in succeeded:
        print(f"  {GREEN}✓ {name}{RESET} ({sid})")
    for name, sid, reason in failed:
        print(f"  {RED}✗ {name}{RESET} ({sid})  {reason}")
    for name, sid in timed_out:
        print(f"  {YELLOW}⏱ {name}{RESET} ({sid}) timeout")

    if failed or timed_out:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

