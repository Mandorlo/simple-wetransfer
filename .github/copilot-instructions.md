# Copilot Instructions for WeTransfer Clone

## Project Overview
A lightweight file-sharing service for Raspberry Pi and Linux systems. Users share files via CLI, which are served through a persistent FastAPI HTTP service exposed via Tailscale Funnel for secure public URLs. Key design: cryptographically random share IDs, JSON-based state persistence, automatic expiration cleanup, and optional password protection.

## Architecture Essentials

### Service Model (Persistent vs. CLI)
- **Service Layer**: FastAPI HTTP server (`service.py`) runs continuously as systemd service, accepting file downloads and managing state
- **CLI Layer**: Typer app (`cli.py`) is **not a web server** — it's a local client that communicates with the running service via HTTP to create/manage shares
- **Critical Pattern**: CLI must always verify service is running via `check_service_running()` before operations. Users start service with `wetransfer-service` or systemd

### Data Flow: Creating a Share
```
CLI Input → Validate prerequisites (Tailscale) → Create Share model → Copy files to ~/.wetransfer-clone/shares/{share_id}/ → 
Save Share metadata to shares.json → Configure Tailscale Funnel → Return public URL
```

### Directory Structure: State & Files
- **State**: `~/.wetransfer-clone/shares.json` (Pydantic models serialized as JSON)
- **Files**: `~/.wetransfer-clone/shares/{share_id}/` isolated directory per share
- **Config**: `~/.wetransfer-clone/config.json` (service host/port), `.env` for env vars (HOST, PORT, TAILSCALE_ENABLED, DATA_DIR)

## Component Patterns

### Models (`models.py`) — Pydantic-Only Design
- **Share**: Core entity with unique ID (16-byte URL-safe token), expiration/download tracking, optional password (SHA-256 hash)
- **ShareMetadata**: Stores original file path and total size (for auditing, not security)
- **SharesDatabase**: Plain dict wrapper around `dict[str, Share]` for add/get/remove/cleanup operations
- **Pattern**: All models use `BaseModel` for serialization/validation. Always use `model_dump(mode="json")` when persisting to handle datetime serialization

### Storage (`storage.py`) — JSON Persistence & File Operations
- **Key Responsibility**: Isolate file system and JSON I/O from business logic
- **Invariant**: Share storage directory (`shares/{share_id}`) must be safe from path traversal — use `Path.is_relative_to()` validation
- **Load/Save Pattern**: `load_database()` reads fresh JSON, modifies in-memory, `save_database()` writes back (simple, debuggable, suitable for single-threaded use)
- **Cleanup**: `remove_share_storage()` deletes entire share directory recursively after expiration

### HTTP Service (`service.py`) — FastAPI + Background Cleanup
- **Endpoints**: File listing (`/s/{share_id}`), download (`/s/{share_id}/{filename}`), API metadata (`/api/shares`)
- **Automatic Expiration**: Checked on every request; APScheduler runs `cleanup_expired_shares()` every hour to delete expired shares and remove files
- **Lifespan Pattern**: Use FastAPI lifespan context manager for startup/shutdown (scheduler lifecycle)
- **No Authentication**: Assumes Tailscale Funnel provides network security; optional passwords are for sharing URL protection

### CLI (`cli.py`) — Typer + Rich
- **Command Structure**: Top-level `app = typer.Typer()` with subcommands (`create`, `list`, `remove`, etc.)
- **Prerequisite Checks**: Always call `ensure_prerequisites()` (Tailscale installed/connected) and `ensure_service_running()`
- **Output**: Use Rich for formatted tables and colored status messages; avoid plain print
- **File Handling**: Accept `Path` arguments with `exists=True` validation; resolve to absolute paths

## Critical Workflows

### Setup & Installation
```bash
uv sync                     # Install dependencies (uses pyproject.toml)
chmod +x setup.sh
./setup.sh                  # Installs systemd service, creates ~/.wetransfer-clone
wetransfer-service         # Start service (runs on HOST:PORT from config)
```

### Share Lifecycle
1. **Create**: `uv run share create file.txt -d 7 -n 10` → calls `Share.create()`, copies files, saves JSON, returns URL
2. **Access**: Browser hits `https://hostname.tailnet.ts.net/s/{share_id}` → service checks expiration, serves HTML listing
3. **Download**: User clicks file → service increments counter, returns file, checks if max downloads reached
4. **Expiration**: APScheduler removes expired shares hourly; next access returns 410 Gone

## External Integrations

### Tailscale
- **Used in CLI**: `check_tailscale_installed()`, `check_tailscale_connected()`, `get_tailscale_hostname()`, `configure_tailscale_funnel(port)`
- **Subprocess Pattern**: Call `tailscale` CLI, parse JSON output (especially `tailscale status --json` for hostname/DNSName)
- **Funnel**: Exposes local HTTP service to public Funnel URL; configured once per port in CLI

### Environment Configuration
- Load from `.env` in project root or `~/.wetransfer-clone/.env` (dotenv)
- **Variables**: `WETRANSFER_HOST` (127.0.0.1), `WETRANSFER_PORT` (8443 - must be 443, 8443, or 10000 for Tailscale Funnel), `WETRANSFER_DATA_DIR` (expanduser), `TAILSCALE_ENABLED` (bool)

## Development Notes

### Testing Considerations
- Service state is in `~/.wetransfer-clone/shares.json` — use test fixtures to isolate state
- File operations are real filesystem calls — test uses temp directories or mocks `shutil`
- Tailscale checks require actual Tailscale installation; mock subprocess for unit tests

### Common Patterns to Preserve
- **DateTime**: Always use `datetime.utcnow()` for consistency (not timezone-aware)
- **Serialization**: Pydantic `model_dump(mode="json")` for datetime → ISO string conversion
- **Error Handling**: Log via `logging` module (configured in service.py); use Rich console for CLI output
- **File Safety**: Always validate paths with `is_relative_to()` before serving files

### Naming Conventions
- CLI commands use lowercase, underscore-separated (`create`, `list`, `remove`)
- Share IDs are 16-byte URL-safe tokens (no "/" or "?" characters)
- File names in shares are preserved exactly from source (no sanitization)

---
**Last Updated**: January 2026  
**Stack**: Python 3.11+, FastAPI, Typer, Pydantic, APScheduler, Tailscale
