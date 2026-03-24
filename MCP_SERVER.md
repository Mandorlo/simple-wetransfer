# MCP Server for WeTransfer Clone

This project includes an MCP (Model Context Protocol) server that exposes the file sharing functionality to LLM applications like Claude Desktop, Claude Code, or any MCP-compatible client.

## Quick Start

### Running the MCP Server

```bash
# Run directly via the entry point
uv run wetransfer-mcp

# Or run the module
uv run python -m wetransfer_clone.mcp_server
```

### Development Mode with MCP Inspector

```bash
# From the project root, launch with MCP Inspector
cd src && uv run mcp dev wetransfer_clone/mcp_server.py
```

Then open the MCP Inspector UI at `http://localhost:5173` to interact with the server.

## Integration with Claude Desktop

Add this to your `claude_desktop_config.json`:

**Windows**: `%APPDATA%\Claude\claude_desktop_config.json`  
**macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`  
**Linux**: `~/.config/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "wetransfer-clone": {
      "command": "uv",
      "args": ["run", "--directory", "D:\\path\\to\\wetransfer-clone", "wetransfer-mcp"]
    }
  }
}
```

## Integration with Claude Code

```bash
# Add the server to Claude Code
claude mcp add wetransfer-clone uv run --directory /path/to/wetransfer-clone wetransfer-mcp
```

## Available Tools

The MCP server exposes the following tools:

### `list_shares`
Lists all file shares in the system with their status, URLs, and metadata.

**Returns**: List of shares with status, URLs, download counts, etc.

### `create_share`
Creates a new file share from specified files or directories.

**Parameters**:
- `file_paths` (required): List of absolute paths to files/directories to share
- `days` (optional): Number of days until the share expires
- `max_downloads` (optional): Maximum number of downloads allowed
- `password` (optional): Password to protect the share

**Returns**: Share URL and details

**Example**:
```
Create a share for /home/user/documents/report.pdf that expires in 7 days with max 5 downloads
```

### `remove_share`
Removes an existing share and all its files.

**Parameters**:
- `share_id` (required): The unique identifier of the share

### `get_share_info`
Gets detailed information about a specific share.

**Parameters**:
- `share_id` (required): The unique identifier of the share

## Available Resources

### `shares://list`
Returns a formatted overview of all shares in Markdown format.

### `shares://{share_id}`
Returns detailed information about a specific share in Markdown format.

## Architecture

```
┌─────────────────────┐     ┌──────────────────┐
│  MCP Client         │     │  WeTransfer      │
│  (Claude, etc.)     │────▶│  MCP Server      │
└─────────────────────┘     └────────┬─────────┘
                                     │
                                     ▼
                            ┌──────────────────┐
                            │  Storage Layer   │
                            │  (shares.json)   │
                            └────────┬─────────┘
                                     │
                                     ▼
                            ┌──────────────────┐
                            │  File System     │
                            │  (~/.wetransfer) │
                            └──────────────────┘
```

## Notes

- The MCP server uses stdio transport by default (standard for CLI integration)
- Shares are stored in `~/.wetransfer-clone/shares.json`
- Files are copied to `~/.wetransfer-clone/shares/{share_id}/`
- The file sharing HTTP service must be running separately for URLs to be accessible
- Tailscale Funnel provides the public URL when configured
