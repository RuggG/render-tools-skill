# Render API Patterns and Troubleshooting

Reference guide for edge cases, error patterns, and debugging strategies.

## API Endpoints

Base URL: `https://api.render.com/v1`

| Endpoint | Purpose |
|----------|---------|
| `GET /services` | List all services |
| `GET /services/{id}` | Service details |
| `POST /services/{id}/deploys` | Trigger deployment |
| `GET /services/{id}/deploys` | List deployments |
| `GET /services/{id}/env-vars` | List env vars |
| `GET /logs` | Fetch logs (requires ownerId) |
| `GET /owners` | List workspaces |
| `GET /metrics/{type}` | Performance metrics |

## Deployment Statuses

| Status | Meaning |
|--------|---------|
| `created` | Deploy initiated |
| `build_in_progress` | Building |
| `update_in_progress` | Deploying |
| `live` | Successfully deployed |
| `deactivated` | Service suspended |
| `build_failed` | Build phase failed |
| `update_failed` | Deploy phase failed |
| `canceled` | Manually canceled |

**Success states**: `live`, `deactivated`
**Failure states**: `build_failed`, `update_failed`, `canceled`

## Common Error Patterns

### ModuleNotFoundError
```
ModuleNotFoundError: No module named 'xxx'
```
**Causes**: Missing from requirements.txt, wrong PYTHONPATH, module renamed/moved
**Fix**: Check requirements.txt, verify import paths

### Build Failed - TypeScript
```
Type error: Property 'x' does not exist on type 'y'
```
**Causes**: Type mismatch, missing types
**Fix**: Check the file:line in error, fix type annotations

### Deploy Failed - Port Binding
```
Port 10000 is already in use
```
**Causes**: Previous process didn't exit cleanly
**Fix**: Usually resolves on retry; check for multiple processes in start command

### Empty Logs Response
Render's logs API sometimes returns entries with timestamps but no text.
**Workaround**: Direct user to dashboard URL:
```
https://dashboard.render.com/web/{service-id}/logs
```

## Logs API Quirks

The `/logs` endpoint requires careful parameter handling:

```python
# Array format for service IDs
params = [
    ("serviceIds[]", service_id),
    ("startTime", "2024-01-20T10:00:00Z"),
    ("endTime", "2024-01-20T11:00:00Z"),
    ("ownerId", owner_id),  # Required!
]
```

**Key points**:
- `ownerId` is often required even though docs say optional
- Use `serviceIds[]` (array notation) not `serviceId`
- Times must be RFC3339/ISO8601 format
- Returns max ~100 entries by default

## Metrics API

Available metric types:
- `cpu`, `cpu-limit` - CPU usage and allocation
- `memory`, `memory-limit` - Memory in bytes
- `bandwidth` - Network egress
- `http-latency` - Response times (has percentile field)
- `http-request-count` - Request volume
- `instance-count` - Running instances

**Parameters**:
```python
params = [
    ("resourceIds[]", service_id),
    ("startTime", start),
    ("endTime", end),
    ("resolution", 60),  # Minimum 30 seconds
]
```

## Multi-Service Repos

When a repo has multiple services (frontend + API):
1. Each service deploys independently
2. Use `render_list_services.py` to find all service IDs
3. Monitor each service separately
4. Check which `rootDir` each service uses in Render dashboard

## Credential Resolution Order

Scripts resolve credentials in this order:
1. Environment variable (e.g., `RENDER_API_KEY`)
2. macOS Keychain (service name matches env var name)
3. Default/fallback value (if provided)

**Keychain setup**:
```bash
security add-generic-password -a default -s RENDER_API_KEY -w 'rnd_xxx'
security add-generic-password -a default -s RENDER_SERVICE_ID -w 'srv-xxx'
security add-generic-password -a default -s RENDER_OWNER_ID -w 'usr-xxx'
```
