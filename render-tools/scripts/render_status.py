#!/usr/bin/env python3
"""
Get detailed status of a Render service
Usage: python3 render_status.py [service-id]
"""

import sys
import json
from datetime import datetime
import requests
from render_api import get_service, list_services
from creds import get_secret

API = "https://api.render.com/v1"
HDRS = {
    "Authorization": f"Bearer {get_secret('RENDER_API_KEY')}",
    "Accept": "application/json",
}


def _latest_deploy_status(service_id: str):
    try:
        r = requests.get(f"{API}/services/{service_id}/deploys", headers=HDRS)
        r.raise_for_status()
        deploys = r.json() or []
        if not deploys:
            return None
        dep = deploys[0].get("deploy", deploys[0])
        return {
            "id": dep.get("id"),
            "status": dep.get("status"),
            "createdAt": dep.get("createdAt"),
            "finishedAt": dep.get("finishedAt"),
        }
    except Exception:
        return None

def show_service_status(service_id: str):
    """Display detailed service status"""
    try:
        service = get_service(service_id)
    except Exception as e:
        print(f"Error fetching service: {e}")
        return False

    print(f"\n{'=' * 80}")
    print(f"Service: {service.get('name', 'Unknown')}")
    print(f"{'=' * 80}\n")

    # Basic info
    print(f"ID:           {service.get('id', 'N/A')}")
    print(f"Type:         {service.get('type', 'N/A')}")
    print(f"Suspended:    {service.get('suspended', 'N/A')}")
    print(f"Created:      {service.get('createdAt', 'N/A')}")
    print(f"Updated:      {service.get('updatedAt', 'N/A')}")

    # Git info
    print(f"\nGit:")
    print(f"  Repo:       {service.get('repo', 'N/A')}")
    print(f"  Branch:     {service.get('branch', 'N/A')}")
    print(f"  Auto Deploy: {service.get('autoDeploy', 'N/A')}")

    # Service details
    details = service.get('serviceDetails', {})
    print(f"\nDeployment:")
    print(f"  Region:     {details.get('region', 'N/A')}")
    print(f"  Plan:       {details.get('plan', 'N/A')}")
    print(f"  Environment: {details.get('env', 'N/A')}")
    print(f"  Instances:  {details.get('numInstances', 'N/A')}")
    print(f"  URL:        {details.get('url', 'N/A')}")

    # Docker details
    env_details = details.get('envSpecificDetails', {})
    if 'dockerfilePath' in env_details:
        print(f"\nDocker:")
        print(f"  Dockerfile: {env_details.get('dockerfilePath', 'N/A')}")
        print(f"  Context:    {env_details.get('dockerContext', 'N/A')}")

    # Latest deploy status
    dep = _latest_deploy_status(service.get('id', ''))
    if dep:
        print(f"\nLatest Deploy:")
        print(f"  ID:      {dep.get('id')}")
        print(f"  Status:  {dep.get('status')}")
        print(f"  Created: {dep.get('createdAt')}")
        print(f"  Finished:{dep.get('finishedAt', 'N/A')}")

    print(f"\nDashboard:  {service.get('dashboardUrl', 'N/A')}")
    print(f"{'=' * 80}\n")

    return True


def list_all_services():
    """List all services with brief info"""
    try:
        result = list_services()
    except Exception as e:
        print(f"Error listing services: {e}")
        return False

    services = result if isinstance(result, list) else [result]

    if not services:
        print("No services found")
        return True

    print(f"\n{'=' * 80}")
    print(f"Render Services ({len(services)})")
    print(f"{'=' * 80}\n")

    for item in services:
        svc = item.get('service', item)
        name = svc.get('name', 'Unknown')
        svc_id = svc.get('id', 'N/A')
        svc_type = svc.get('type', 'N/A')
        status = svc.get('suspended', 'N/A')
        url = svc.get('serviceDetails', {}).get('url', 'N/A')

        print(f"{name}")
        print(f"  ID:     {svc_id}")
        print(f"  Type:   {svc_type}")
        print(f"  Status: {status}")
        print(f"  URL:    {url}")
        print()

    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        # No service ID provided - list all services
        import os
        service_id = os.environ.get("RENDER_SERVICE_ID")
        if service_id:
            show_service_status(service_id)
        else:
            list_all_services()
    else:
        service_id = sys.argv[1]
        show_service_status(service_id)
