# Architecture Documentation

## Overview

WeTransfer Clone is a simple file-sharing system designed for Raspberry Pi and Linux environments. It uses a persistent HTTP service with Tailscale Funnel to create secure, temporary public URLs for sharing files with expiration and download limits.

## Design Philosophy

- **Persistent service**: HTTP server runs continuously, avoiding startup overhead
- **Simple state management**: JSON-based storage for easy debugging and manual editing
- **Security by design**: Cryptographically random share IDs, optional passwords, access controls
- **Resource efficient**: Suitable for resource-constrained devices like Raspberry Pi
- **User-friendly CLI**: Simple commands for common operations

## System Architecture

### High-Level Components

```
┌─────────────────────────────────────────────────────────────┐
│                         User (CLI)                          │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────┐
│                    CLI Tool (Typer)                          │
│  Commands: create, list, remove, info, cleanup, status      │
└──────────┬───────────────────────────────────┬───────────────┘
           │                                   │
           │ Local API                         │ Tailscale CLI
           ▼                                   ▼
┌────────────────────────┐        ┌──────────────────────────┐
│  FastAPI HTTP Service  │        │   Tailscale Funnel       │
│  • File serving        │◄───────┤   • Public HTTPS URLs    │
│  • Access control      │        │   • Secure tunneling     │
│  • Download tracking   │        └──────────────────────────┘
│  • Auto cleanup        │
└──────────┬─────────────┘
           │
           ▼
┌────────────────────────────────────────────────────────────┐
│                    Storage Layer                           │
│  • File system operations                                  │
│  • JSON state persistence (~/.wetransfer-clone/)          │
│  • Share directory management                              │
└────────────────────────────────────────────────────────────┘
```

## Directory Structure

### Application Structure

```
src/wetransfer_clone/
├── __init__.py       # Package initialization
├── models.py         # Pydantic data models (Share, ShareMetadata, SharesDatabase)
├── storage.py        # File system and JSON persistence
├── service.py        # FastAPI HTTP service
├── cli.py            # Typer CLI interface
└── utils.py          # Helper functions (Tailscale, file operations)
```

### User Data Structure

```
~/.wetransfer-clone/
├── shares.json       # State database (all share metadata)
├── config.json       # Service configuration (port, host)
├── shares/           # Active shared files
│   ├── <share-id-1>/
│   │   ├── file1.txt
│   │   └── file2.pdf
│   └── <share-id-2>/
│       └── document.docx
└── service.log       # Service logs (if run as daemon)
```

## Component Details

### 1. Data Models (`models.py`)

**ShareMetadata**
- Stores original file path and total size
- Created timestamp

**Share**
- Unique ID (16-byte URL-safe random token)
- Creation and expiration timestamps
- Download limits and counters
- Optional password hash (SHA-256)
- List of files in the share
- Methods: `is_expired()`, `increment_downloads()`, `create()`

**SharesDatabase**
- Dictionary of all shares
- Methods: `add_share()`, `get_share()`, `remove_share()`, `cleanup_expired()`

### 2. Storage Layer (`storage.py`)

**Responsibilities:**
- Manages `~/.wetransfer-clone/` directory structure
- JSON serialization/deserialization of share database
- File copy operations to isolated share directories
- Safe file serving (prevents path traversal)
- Configuration persistence

**Key Methods:**
- `load_database()` / `save_database()`: JSON persistence
- `create_share_storage()`: Copy files to share directory
- `remove_share_storage()`: Clean up share files
- `get_share_file()`: Safe file retrieval with path validation

### 3. HTTP Service (`service.py`)

**Technology:** FastAPI with Uvicorn

**Endpoints:**

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/` | Service info |
| GET | `/health` | Health check |
| GET | `/s/{share_id}` | HTML file listing |
| GET | `/s/{share_id}/{filename}` | File download |
| GET | `/api/shares` | List all shares (JSON) |
| DELETE | `/api/shares/{share_id}` | Delete share (JSON) |

**Background Tasks:**
- Cleanup scheduler runs every hour (APScheduler)
- Removes expired shares automatically
- Deletes associated files from disk

**Features:**
- Automatic expiration checking on access
- Download counter increment
- HTML file browser for shares
- Proper HTTP status codes (404, 410 for expired)

### 4. CLI Tool (`cli.py`)

**Technology:** Typer with Rich for formatting

**Commands:**

```bash
share create <files...> [OPTIONS]
  -d, --days N          Expire after N days
  -n, --downloads N     Max number of downloads
  -p, --password PASS   Password protect

share list              List all active shares
share remove <id>       Remove a specific share
share info <id>         Show detailed share information
share cleanup           Remove all expired shares
share status            Check service and Tailscale status
```

**Safety Checks:**
- Verifies Tailscale installation and connection
- Checks if service is running before creating shares
- Validates file paths before sharing

### 5. Utilities (`utils.py`)

**Tailscale Integration:**
- `check_tailscale_installed()`: Verify installation
- `check_tailscale_connected()`: Connection status
- `get_tailscale_hostname()`: Get DNS name
- `configure_tailscale_funnel()`: Setup HTTPS tunneling
- `disable_tailscale_funnel()`: Teardown tunnel

**Helpers:**
- `check_service_running()`: HTTP health check
- `format_file_size()`: Human-readable sizes
- `get_funnel_url()`: Generate full share URL

## Data Flow

### Creating a Share

```
1. User runs: share create file.txt -d 7 -n 10

2. CLI validates:
   • Tailscale installed and connected
   • Service running on localhost:8443
   • Files exist

3. CLI creates Share object:
   • Generates random ID (e.g., "a1b2c3d4e5f6g7h8")
   • Sets expiration (7 days from now)
   • Sets max downloads (10)

4. Storage copies files:
   • Creates ~/.wetransfer-clone/shares/a1b2c3d4e5f6g7h8/
   • Copies file.txt into directory

5. CLI saves to database:
   • Adds share to SharesDatabase
   • Writes shares.json to disk

6. CLI configures Tailscale:
   • Runs: tailscale funnel --https 8443 --bg http://127.0.0.1:8443

7. CLI displays URL:
   • https://hostname.tailnet-name.ts.net/s/a1b2c3d4e5f6g7h8
```

### Accessing a Share

```
1. External user visits: https://hostname.ts.net/s/<share-id>

2. Tailscale Funnel routes to: http://127.0.0.1:8443/s/<share-id>

3. FastAPI service:
   • Loads database from shares.json
   • Looks up share by ID
   • Checks if expired (date or download limit)

4. If expired:
   • Returns 410 Gone
   • Deletes share and files
   • Updates database

5. If valid:
   • Returns HTML page with file list
   • User clicks file link

6. File download:
   • GET /s/<share-id>/<filename>
   • Validates file exists and path is safe
   • Increments download counter
   • Saves database
   • Returns file with proper headers
```

### Automatic Cleanup

```
1. APScheduler triggers every hour

2. cleanup_expired_shares() runs:
   • Loads shares.json
   • Calls db.cleanup_expired()
   • Identifies shares where:
     - expires < now
     - current_downloads >= max_downloads

3. For each expired share:
   • Remove from database
   • Delete share directory and files
   • Save updated shares.json

4. Log results
```

## Security Features

### Share ID Generation
- Uses `secrets.token_urlsafe(16)` for cryptographic randomness
- 16 bytes = 128 bits of entropy (virtually unguessable)
- URL-safe encoding (no special characters)

### Path Traversal Prevention
- `get_share_file()` validates paths with `is_relative_to()`
- Ensures files are only served from share directory
- No symlink following outside share directory

### Access Control
- Optional password protection (SHA-256 hash stored)
- Download limits enforced before serving
- Expiration checked on every access
- Automatic cleanup of expired shares

### Network Security
- Service binds to localhost only (127.0.0.1)
- Public access only through Tailscale Funnel
- Tailscale provides end-to-end encryption
- Funnel requires Tailscale authentication to configure

## Configuration

### Default Configuration

```json
{
  "host": "127.0.0.1",
  "port": 8443
}
```

Stored in: `~/.wetransfer-clone/config.json`

### Environment Considerations

- **Service startup**: Manually or via systemd
- **Port**: Default 8443 (must be 443, 8443, or 10000 for Tailscale Funnel)
- **Storage location**: `~/.wetransfer-clone/` (home directory)
- **Cleanup interval**: Every hour (hardcoded in service.py)

## Running as a Service

### Systemd Service (Linux/Raspberry Pi)

The project includes a `wetransfer.service.template` file that gets automatically customized during setup. The template uses placeholders like `{{USER}}`, `{{HOME}}`, and `{{PROJECT_DIR}}` that are replaced with actual values.

The `setup.sh` script automatically:
1. Detects your username and home directory
2. Replaces template placeholders with actual values
3. Installs the customized service file
4. Enables and starts the service

For manual installation, copy the template and edit the placeholders manually.

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable wetransfer
sudo systemctl start wetransfer
sudo systemctl status wetransfer
```

### Manual Background Run

```bash
nohup wetransfer-service > ~/.wetransfer-clone/service.log 2>&1 &
```

## Extension Points

### Adding Features

**Password Protection (prepared but not enforced):**
- Add password parameter to CLI
- Store hash in Share.password_hash
- Add middleware to FastAPI to check password before serving

**Web UI:**
- Add static file serving to FastAPI
- Create HTML/JS frontend
- Use existing `/api/shares` endpoint

**Upload Endpoint:**
- Add POST `/api/shares` to create shares via API
- Accept multipart form data
- Return share URL in response

**Analytics:**
- Add access logging to Share model
- Track IP addresses, user agents, timestamps
- Display in `share info` command

**Notifications:**
- Email/webhook when share is accessed
- Notify when share expires
- Alert on suspicious activity

## Performance Considerations

### Resource Usage
- **Memory**: Minimal - only active share metadata in memory
- **Disk**: Proportional to shared files (copies made)
- **CPU**: Very low - simple file serving
- **Network**: Limited by Tailscale Funnel (typically < 100 Mbps)

### Scalability
- Suitable for personal use (< 100 active shares)
- JSON database simple but not optimized for thousands of shares
- Consider SQLite for > 1000 shares

### Raspberry Pi Optimization
- Cleanup interval can be reduced to save CPU
- Consider using hard links instead of copies (same filesystem)
- Monitor disk space on SD cards

## Troubleshooting

### Common Issues

**Service won't start:**
- Check port 8443 not in use: `sudo lsof -i :8443`
- Check logs: `~/.wetransfer-clone/service.log`
- Verify Python version >= 3.11

**Tailscale funnel not working:**
- Check connection: `tailscale status`
- Verify funnel enabled: `tailscale funnel status`
- Check account has funnel enabled (not available on all plans)

**Share not accessible:**
- Check share not expired: `share info <id>`
- Verify service running: `share status`
- Check Tailscale hostname: `tailscale status --json`

**Files not uploading:**
- Check disk space: `df -h ~/.wetransfer-clone/`
- Verify file permissions
- Check file size limits (none currently enforced)

## Testing

### Manual Testing

```bash
# 1. Start service
wetransfer-service &

# 2. Create test share
echo "Hello World" > test.txt
share create test.txt -d 1 -n 5

# 3. Check status
share list
share status

# 4. Access via browser
# Visit the URL shown

# 5. Cleanup
share cleanup
```

### Integration Testing

- Test expired shares are deleted
- Verify download counter increments
- Check file serving correctness
- Validate path traversal prevention

## Future Improvements

1. **Database Migration**: Move to SQLite for better performance
2. **Compression**: Auto-compress large files/folders
3. **Preview**: Generate thumbnails for images/PDFs
4. **QR Codes**: Generate QR code for easy mobile sharing
5. **Statistics**: Track bandwidth usage, popular files
6. **Multi-user**: Support multiple users with authentication
7. **API Keys**: Programmatic access to create shares
8. **Docker**: Containerized deployment option

## License

This project is intended for personal use on Raspberry Pi and Linux systems.
