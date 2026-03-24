# WeTransfer Clone for Raspberry Pi

Simple, secure file sharing via Tailscale Funnel with expiration and download limits. Perfect for Raspberry Pi and Linux systems.

## TL;DR - Quick Start

```bash
# 1. Install dependencies
uv sync

# 2. Run automated setup (installs service)
chmod +x setup.sh
./setup.sh

# 3. Share a file (live reference by default)
uv run share create myfile.txt -d 7 -n 10

# 4. Get your public URL
# https://your-hostname.tailnet.ts.net/s/abc123...

# 5. List active shares
uv run share list

# 6. Remove a share
uv run share remove abc123...
```

### Lancer le serveur MCP (stdio)
uv run wetransfer-mcp

Intégrer avec Claude Desktop (ajouter dans claude_desktop_config.json)

```json
{
  "mcpServers": {
    "wetransfer-clone": {
      "command": "uv",
      "args": ["run", "--directory", "/chemin/vers/projet", "wetransfer-mcp"]
    }
  }
}
```

## Features

✨ **Simple**: One command to share files  
🔒 **Secure**: Tailscale Funnel encryption + optional passwords  
🪶 **Space-efficient by default**: Shares point to the original files unless you opt into snapshots  
⏰ **Expiration**: Time-based (days) or download-based limits  
🚀 **Lightweight**: Runs on Raspberry Pi with minimal resources  
📊 **Tracking**: Monitor downloads and expiration status  
🧹 **Auto-cleanup**: Expired shares removed automatically  

## Prerequisites

- **Python**: 3.11 or higher
- **Tailscale**: Installed and connected
  ```bash
  # Install Tailscale
  curl -fsSL https://tailscale.com/install.sh | sh
  
  # Connect to your tailnet
  sudo tailscale up
  
  # IMPORTANT: Enable HTTPS and MagicDNS in Tailscale admin console
  # https://login.tailscale.com/admin/dns
  # - Enable MagicDNS
  # - Enable HTTPS certificates
  ```
- **uv**: Python package manager
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

**⚠️ Important Note**: Tailscale Funnel **only supports ports 443, 8443, or 10000**. This project uses port **8443** by default.

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd 2601-wetransfer-clone-for-rpi

# Install dependencies
uv sync

# Run automated setup (installs service)
chmod +x setup.sh
./setup.sh

# Service is now installed and running!
# Note: Existing data directory files are preserved by default
```

## Uninstallation

To completely remove WeTransfer Clone:

```bash
# Run the uninstall script
chmod +x uninstall.sh
./uninstall.sh

# This will ask for confirmation to:
# - Stop and disable the systemd service
# - Remove service files
# - Optionally remove the data directory (~/.wetransfer-clone)
# - Clean up shell aliases
# - Optionally remove the project directory
```

**Note**: The data directory cleanup is optional and disabled by default to preserve your shared files.

### Sharing Files

**Basic Share**
```bash
uv run share create file.txt
```

By default, this creates a live reference to the original file or directory. Share removal only deletes the share metadata, never the original source files.

**With Expiration (7 days)**
```bash
uv run share create file.txt -d 7
```

**With Download Limit (10 downloads)**
```bash
uv run share create file.txt -n 10
```

**Combined Options**
```bash
uv run share create document.pdf image.jpg -d 3 -n 5
```

**Share a Directory**
```bash
uv run share create my-folder/ -d 7
```

**Create a Snapshot Copy Instead**
```bash
uv run share create my-folder/ --snapshot
```

Use snapshot mode only when you explicitly want an isolated copy under `~/.wetransfer-clone/shares/`.

### Managing Shares

**List All Shares**
```bash
uv run share list
```

**View Share Details**
```bash
uv run share info abc123def456
```

**Remove a Share**
```bash
uv run share remove abc123def456
```

**Clean Up Expired Shares**
```bash
uv run share cleanup
```

**Check System Status**
```bash
uv run share status
```

## CLI Commands

| Command | Description | Options |
|---------|-------------|---------|
| `share create <files...>` | Create a new share | `-d, --days N` - Expire after N days<br>`-n, --downloads N` - Max downloads<br>`-p, --password PASS` - Password protect<br>`--snapshot` - Copy files into managed storage |
| `share list` | List active shares | - |
| `share info <id>` | Show share details | - |
| `share remove <id>` | Delete a share | - |
| `share cleanup` | Remove expired shares | - |
| `share status` | Check service status | - |
| `./diagnose.sh` | Run system diagnostic | - |

## How It Works

1. **Service**: FastAPI HTTP server runs on `localhost:8443` (Tailscale Funnel-compatible port)
2. **Storage**: By default, shares reference the original source paths directly; snapshot mode copies files to `~/.wetransfer-clone/shares/<share-id>/`
3. **State**: Share metadata and source paths stored in `~/.wetransfer-clone/shares.json`
4. **Exposure**: Tailscale Funnel creates public HTTPS URL
5. **Access**: Anyone with URL can browse the share and download individual files (until expired)
6. **Cleanup**: Hourly background task removes expired shares

## Architecture

```
User (CLI) → FastAPI Service → Tailscale Funnel → Public HTTPS URL
                ↓
         File Storage (~/.wetransfer-clone/shares/)
                ↓
         State Database (shares.json)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed design documentation.

## Configuration

Configuration is managed via environment variables loaded from `~/.wetransfer-clone/.env`. 

**Setup:** Copy the template during installation (or manually):
```bash
cp .env.example ~/.wetransfer-clone/.env
```

**Available options:**

```bash
# Server configuration
WETRANSFER_HOST=127.0.0.1          # Bind address (change only if needed)
# IMPORTANT: Tailscale Funnel only supports ports 443, 8443, or 10000
WETRANSFER_PORT=8443               # HTTP service port (must be 443, 8443, or 10000)

# Tailscale integration
TAILSCALE_ENABLED=true             # Enable Tailscale Funnel integration

# Data directory
WETRANSFER_DATA_DIR=~/.wetransfer-clone   # Where shares are stored
```

**Example custom configuration:**

```bash
# ~/.wetransfer-clone/.env
WETRANSFER_PORT=9000
WETRANSFER_DATA_DIR=/srv/wetransfer-data
```

The service automatically loads settings from `~/.wetransfer-clone/.env` or the project root `.env` file on startup.

## Security

- **Random IDs**: 128-bit cryptographically secure share IDs
- **Local-only service**: Only accessible via Tailscale Funnel
- **Path validation**: Prevents directory traversal attacks
- **Automatic expiration**: Shares auto-delete when expired
- **Tailscale encryption**: End-to-end encrypted tunnel
- **Reference mode note**: Default shares are live views of the original files, so source changes are reflected immediately

## Storage Location

All data stored in `~/.wetransfer-clone/`:
```
~/.wetransfer-clone/
├── .env             # Configuration (environment variables)
├── shares.json      # Share metadata database
├── service.log      # Service logs (if run as daemon)
└── shares/          # Shared files
    ├── abc123/
    └── def456/
```

## Troubleshooting

**Quick Diagnostic**

Run the automated diagnostic script to check all components:
```bash
./diagnose.sh
```

This will check:
- Python and system requirements
- Tailscale installation and configuration
- Funnel status and port configuration
- Service status and health
- Configuration files
- Disk space and logs

**Service not starting**
```bash
# Run diagnostic first
./diagnose.sh

# Check if port is in use
sudo lsof -i :8443

# View service logs
tail -f ~/.wetransfer-clone/service.log

# Check systemd status
systemctl status wetransfer.service
```

**Tailscale funnel issues**
```bash
# Run diagnostic first
./diagnose.sh
# Check Tailscale status
tailscale status

# Verify funnel is enabled
tailscale funnel status

# Check if your account supports funnel
# (Not all Tailscale plans include Funnel)
```

**Share not accessible**
```bash
# Check share status
uv run share info <share-id>

# Verify service is running
uv run share status

# Check Tailscale connection
tailscale status
```

**Directory share returns missing files**
```bash
# Reference mode serves the current source files directly.
# If the source path changed or a mounted disk is unavailable,
# the share will show fewer files or return 404 for missing ones.
```

## Examples

**Share vacation photos for 3 days**
```bash
uv run share create vacation-photos/ -d 3
```

**Share a document, max 5 downloads**
```bash
uv run share create report.pdf -n 5
```

**Share multiple files for 24 hours**
```bash
uv run share create file1.txt file2.pdf photo.jpg -d 1
```

## Development

```bash
# Install in development mode
uv sync --dev

# Run tests (when available)
uv run pytest

# Format code
uv run black src/

# Type checking
uv run mypy src/
```

## Contributing

This is a personal project for Raspberry Pi use. Feel free to fork and modify for your needs.

## License

Personal use project. See LICENSE file for details.

## Credits

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- CLI powered by [Typer](https://typer.tiangolo.com/)
- Secure tunneling via [Tailscale Funnel](https://tailscale.com/kb/1223/funnel/)
