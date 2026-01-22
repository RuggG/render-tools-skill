#!/usr/bin/env python3
"""
Deploy a Render service and monitor the deployment
Usage: python3 render_deploy.py [service-id]
"""

import sys
import time
import json
from render_api import deploy, logs, get_service

def monitor_deployment(service_id: str, check_interval: int = 10, max_wait: int = 600):
    """
    Deploy and monitor a Render service

    Args:
        service_id: The Render service ID
        check_interval: Seconds between status checks
        max_wait: Maximum seconds to wait for deployment
    """
    print(f"Triggering deployment for {service_id}...")

    # Trigger deployment
    try:
        result = deploy(service_id)
        deploy_id = result.get("id", "unknown")
        print(f"✓ Deployment started: {deploy_id}\n")
    except Exception as e:
        print(f"✗ Failed to trigger deployment: {e}")
        return False

    # Monitor logs
    print("Monitoring deployment logs (Ctrl+C to stop):\n")
    print("=" * 80)

    last_log_time = None
    elapsed = 0

    try:
        while elapsed < max_wait:
            # Get recent logs
            try:
                log_result = logs(service_id, minutes=2)
                log_entries = log_result.get("logs", [])

                # Show new logs only
                for entry in log_entries:
                    timestamp = entry.get("timestamp", "")
                    if last_log_time is None or timestamp > last_log_time:
                        text = entry.get("text", "")
                        print(f"{timestamp} {text}")
                        last_log_time = timestamp

                # Check service status
                service_info = get_service(service_id)
                service_status = service_info.get("suspended", "unknown")

                if service_status == "not_suspended":
                    print("\n" + "=" * 80)
                    print(f"✓ Service is live!")
                    print(f"  URL: {service_info.get('serviceDetails', {}).get('url', 'N/A')}")
                    return True

            except Exception as e:
                print(f"Error checking logs: {e}")

            time.sleep(check_interval)
            elapsed += check_interval

    except KeyboardInterrupt:
        print("\n\nMonitoring stopped by user")
        return None

    print(f"\n✗ Deployment monitoring timed out after {max_wait}s")
    return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        # Try to get from environment
        import os
        service_id = os.environ.get("RENDER_SERVICE_ID")
        if not service_id:
            print("Usage: python3 render_deploy.py <service-id>")
            print("Or set RENDER_SERVICE_ID environment variable")
            sys.exit(1)
    else:
        service_id = sys.argv[1]

    success = monitor_deployment(service_id)
    sys.exit(0 if success else 1)
