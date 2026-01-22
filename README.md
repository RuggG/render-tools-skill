# render-tools

A Claude Code skill for deploying, monitoring, and debugging [Render](https://render.com) services.

## Installation

### Option 1: Project-level

```bash
git clone https://github.com/RuggG/render-tools-skill.git
cp -r render-tools-skill/render-tools .claude/skills/
```

### Option 2: Global

```bash
git clone https://github.com/RuggG/render-tools-skill.git
cp -r render-tools-skill/render-tools ~/.claude/skills/
```

## Prerequisites

Set your Render API key via environment variable or macOS Keychain:

```bash
export RENDER_API_KEY="rnd_xxx"

# Or store in Keychain (persists across sessions):
security add-generic-password -a default -s RENDER_API_KEY -w 'rnd_xxx'
```

## What's Included

| Script | Purpose |
|--------|---------|
| `render_status.py` | List services or get service details |
| `render_logs.py` | Fetch logs with filtering (`--level`, `--grep`) |
| `render_metrics.py` | CPU, memory, bandwidth, HTTP latency metrics |
| `render_workspaces.py` | List and manage workspaces |
| `monitor_deploy.py` | Monitor deployment until complete |
| `render_api.py` | Core API wrapper (deploy, env vars, etc.) |
| `get_build_logs.py` | Fetch build-phase logs |

## Usage Examples

Once installed, Claude Code will automatically use these tools when you ask about Render deployments:

- "Check the status of my Render services"
- "Show me the last 30 minutes of logs for srv-xxx"
- "What's the CPU usage on my API service?"
- "Deploy my service and monitor until it's live"
- "Filter logs for errors only"

## License

MIT
