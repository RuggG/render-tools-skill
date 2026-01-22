#!/usr/bin/env python3
"""
Credential helpers: prefer env vars; fallback to macOS Keychain.

Usage:
  from creds import get_secret
  API_KEY = get_secret('RENDER_API_KEY')

Keychain setup examples:
  security add-generic-password -a default -s RENDER_API_KEY -w 'rnd_xxx'
  security add-generic-password -a default -s RENDER_SERVICE_ID_my-service -w 'srv-xxxxx'
"""

import os
import subprocess
from typing import Optional


def _kc_read(service: str) -> Optional[str]:
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            check=True,
            capture_output=True,
            text=True,
        )
        return out.stdout.strip() or None
    except Exception:
        return None


def get_secret(name: str, default: Optional[str] = None) -> Optional[str]:
    # 1) Env var first
    val = os.environ.get(name)
    if val:
        return val
    # 2) macOS Keychain by service label
    val = _kc_read(name)
    if val:
        return val
    return default


def get_service_id(friendly_name: str, default: Optional[str] = None) -> Optional[str]:
    # Try env var e.g. RENDER_SERVICE_ID or RENDER_SERVICE_ID_my-service
    env_keys = [
        "RENDER_SERVICE_ID",
        f"RENDER_SERVICE_ID_{friendly_name}",
    ]
    for key in env_keys:
        val = os.environ.get(key)
        if val:
            return val
    # Keychain entries
    kc_labels = [
        f"RENDER_SERVICE_ID_{friendly_name}",
        "RENDER_SERVICE_ID",
    ]
    for label in kc_labels:
        val = _kc_read(label)
        if val:
            return val
    return default


def get_owner_id(default: Optional[str] = None) -> Optional[str]:
    """Get Render owner/workspace ID from env var or Keychain.

    Used by tools that need to scope API calls to a specific workspace.

    Keychain setup:
      security add-generic-password -a default -s RENDER_OWNER_ID -w 'usr-xxx'
    """
    return get_secret("RENDER_OWNER_ID", default)
