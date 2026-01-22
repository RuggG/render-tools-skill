---
name: render-tools
description: |
  Render deployment and monitoring tools. Use when user wants to:
  - Deploy services to Render or trigger deployments
  - Check deployment status, logs, or build errors
  - Monitor CPU, memory, bandwidth, HTTP latency metrics
  - Manage Render workspaces or list services
  - Debug failed deployments or view service health
  Triggers: "deploy to render", "check render logs", "render status",
  "deployment failed", "render metrics", "render service", "render workspace"
---

# Render Tools

Deploy, monitor, and debug Render services from the command line.

## Prerequisites

API key must be available via env var or macOS Keychain:
```bash
export RENDER_API_KEY="rnd_xxx"
# Or: security add-generic-password -a default -s RENDER_API_KEY -w 'rnd_xxx'
```

## Quick Reference

| Task | Command |
|------|---------|
| List services | `python3 render_status.py` |
| Service details | `python3 render_status.py <srv-id>` |
| Trigger deploy | `python3 render_api.py deploy` |
| Monitor deploy | `python3 monitor_deploy.py <srv-id>` |
| View logs | `python3 render_logs.py [minutes] [srv-id]` |
| Filter errors | `python3 render_logs.py --level error` |
| View metrics | `python3 render_metrics.py <srv-id>` |
| List workspaces | `python3 render_workspaces.py` |

All scripts are in `scripts/` and support `--help`.

## Key Workflows

### Deploy and Monitor
```bash
python3 render_api.py deploy
python3 monitor_deploy.py <srv-id> --interval 5 --timeout 900
```

### Debug Failed Deployment
```bash
# Check status
python3 render_status.py <srv-id>

# Get logs, filter for errors
python3 render_logs.py --minutes 30 --level error
python3 render_logs.py --grep "ModuleNotFoundError|ImportError"

# Build logs if failed during build phase
python3 get_build_logs.py <srv-id>
```

### Check Performance
```bash
# All metrics (cpu, memory, bandwidth) for last hour
python3 render_metrics.py <srv-id>

# Specific metrics, custom window
python3 render_metrics.py <srv-id> --type cpu,memory --minutes 30

# HTTP latency for specific endpoint
python3 render_metrics.py <srv-id> --type http_latency --path /api/health
```

## Important Behavior

- **Deployment queuing**: Render queues deployments per service. If a deploy is in progress, new ones queue until it finishes/fails. To deploy immediately, cancel the current deploy or wait.
- **Logs API quirks**: Render's logs API sometimes returns empty text. If logs appear empty, direct user to the dashboard URL.
- **Service ID resolution**: Scripts check `RENDER_SERVICE_ID` env var as fallback when no ID provided.
- **Output formats**: All scripts support `--json` for machine-readable output. Terminal colors respect `NO_COLOR=1`.

## See Also

For API edge cases, error patterns, and troubleshooting, see `references/render_api_patterns.md`.
