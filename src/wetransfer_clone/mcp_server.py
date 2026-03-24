"""MCP Server for WeTransfer Clone - Exposes file sharing functionality via MCP tools.

This server allows LLMs to create, list, and manage file shares through the
Model Context Protocol. It provides both tools (for actions) and resources
(for querying data).

Run with:
    uv run wetransfer-mcp
    
Or for development with MCP Inspector:
    cd src && uv run mcp dev wetransfer_clone/mcp_server.py

To add to Claude Desktop, edit claude_desktop_config.json:
    {
      "mcpServers": {
        "wetransfer-clone": {
          "command": "uv",
          "args": ["run", "--directory", "/path/to/wetransfer-clone", "wetransfer-mcp"]
        }
      }
    }
"""

from datetime import datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from mcp.server.fastmcp import FastMCP

# Handle both relative and absolute imports for flexibility
try:
    from .storage import Storage
    from .models import Share
    from .config import config
    from .utils import check_service_running, get_tailscale_hostname
except ImportError:
    from wetransfer_clone.storage import Storage
    from wetransfer_clone.models import Share
    from wetransfer_clone.config import config
    from wetransfer_clone.utils import check_service_running, get_tailscale_hostname


# Initialize MCP Server
mcp = FastMCP(
    name="WeTransfer Clone",
    instructions="""
    This MCP server provides file sharing capabilities through Tailscale Funnel.
    You can:
    - Create new file shares with optional expiration and download limits
    - List all active shares
    - Remove existing shares
    - Query share details
    
    Note: The file sharing service must be running for shares to be accessible.
    """
)

# Global storage instance
storage = Storage()


# ============================================================================
# Pydantic Models for Structured Output
# ============================================================================

class ShareInfo(BaseModel):
    """Information about a single share."""
    id: str
    url: str
    mode: str
    files: list[str]
    created: str
    expires: Optional[str] = None
    max_downloads: Optional[int] = None
    current_downloads: int
    is_expired: bool
    is_password_protected: bool
    total_size_bytes: int


class SharesList(BaseModel):
    """List of all shares with summary."""
    shares: list[ShareInfo]
    total_count: int
    active_count: int
    expired_count: int
    service_running: bool


class CreateShareResult(BaseModel):
    """Result of creating a new share."""
    success: bool
    share_id: Optional[str] = None
    url: Optional[str] = None
    mode: Optional[str] = None
    files: list[str] = []
    expires: Optional[str] = None
    max_downloads: Optional[int] = None
    error: Optional[str] = None


class RemoveShareResult(BaseModel):
    """Result of removing a share."""
    success: bool
    share_id: str
    message: str


# ============================================================================
# Helper Functions
# ============================================================================

def _get_base_url() -> str:
    """Get the base URL for shares (Tailscale Funnel or local)."""
    hostname = get_tailscale_hostname()
    if hostname:
        return f"https://{hostname}"
    return f"http://{config.HOST}:{config.PORT}"


def _share_to_info(share: Share) -> ShareInfo:
    """Convert a Share model to ShareInfo for output."""
    base_url = _get_base_url()
    return ShareInfo(
        id=share.id,
        url=f"{base_url}/s/{share.id}",
        mode=share.mode,
        files=share.files,
        created=share.created.isoformat(),
        expires=share.expires.isoformat() if share.expires else None,
        max_downloads=share.max_downloads,
        current_downloads=share.current_downloads,
        is_expired=share.is_expired(),
        is_password_protected=share.password_hash is not None,
        total_size_bytes=share.metadata.size_bytes
    )


def _format_size(size_bytes: int) -> str:
    """Format bytes to human-readable string."""
    size = float(size_bytes)
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


# ============================================================================
# MCP Tools
# ============================================================================

@mcp.tool()
def list_shares() -> SharesList:
    """List all file shares in the system.
    
    Returns a structured list of all shares with their current status,
    including whether they are expired, download counts, and URLs.
    """
    db = storage.load_database()
    
    shares_info = []
    active_count = 0
    expired_count = 0
    
    for share_id, share in db.shares.items():
        info = _share_to_info(share)
        shares_info.append(info)
        
        if share.is_expired():
            expired_count += 1
        else:
            active_count += 1
    
    return SharesList(
        shares=shares_info,
        total_count=len(shares_info),
        active_count=active_count,
        expired_count=expired_count,
        service_running=check_service_running(config.HOST, config.PORT)
    )


@mcp.tool()
def create_share(
    file_paths: list[str] = Field(description="List of file or directory paths to share"),
    days: Optional[int] = Field(default=None, description="Number of days until the share expires"),
    max_downloads: Optional[int] = Field(default=None, description="Maximum number of downloads allowed"),
    password: Optional[str] = Field(default=None, description="Optional password to protect the share"),
    snapshot: bool = Field(default=False, description="Copy files into managed storage instead of using live references")
) -> CreateShareResult:
    """Create a new file share.
    
    Creates a share for the specified files/directories and returns a URL
    that can be used to access them. The share can optionally be configured
    with an expiration date, download limit, or password protection.
    
    Args:
        file_paths: List of absolute paths to files or directories to share
        days: Optional number of days until expiration
        max_downloads: Optional maximum number of downloads
        password: Optional password for protection
    
    Returns:
        CreateShareResult with the share URL and details, or an error message
    """
    # Validate and resolve paths
    resolved_paths = []
    for path_str in file_paths:
        path = Path(path_str).resolve()
        if not path.exists():
            return CreateShareResult(
                success=False,
                error=f"File not found: {path_str}"
            )
        resolved_paths.append(path)
    
    if not resolved_paths:
        return CreateShareResult(
            success=False,
            error="No files specified"
        )
    
    # Create the share
    try:
        share = Share.create(
            resolved_paths,
            days=days,
            max_downloads=max_downloads,
            password=password,
            mode="snapshot" if snapshot else "reference",
        )
        
        # Copy files to share storage
        storage.create_share_storage(share, resolved_paths)
        
        # Save to database
        db = storage.load_database()
        db.add_share(share)
        storage.save_database(db)
        
        # Generate URL
        base_url = _get_base_url()
        share_url = f"{base_url}/s/{share.id}"
        
        return CreateShareResult(
            success=True,
            share_id=share.id,
            url=share_url,
            mode=share.mode,
            files=share.files,
            expires=share.expires.isoformat() if share.expires else None,
            max_downloads=share.max_downloads
        )
        
    except Exception as e:
        return CreateShareResult(
            success=False,
            error=str(e)
        )


@mcp.tool()
def remove_share(
    share_id: str = Field(description="The ID of the share to remove")
) -> RemoveShareResult:
    """Remove an existing file share.
    
    Deletes the share metadata and any managed snapshot copy.
    This action cannot be undone.
    
    Args:
        share_id: The unique identifier of the share to remove
    
    Returns:
        RemoveShareResult indicating success or failure
    """
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        return RemoveShareResult(
            success=False,
            share_id=share_id,
            message=f"Share not found: {share_id}"
        )
    
    # Remove storage
    storage.remove_share_storage(share_id)
    
    # Remove from database
    db.remove_share(share_id)
    storage.save_database(db)
    
    return RemoveShareResult(
        success=True,
        share_id=share_id,
        message=f"Share {share_id} removed successfully"
    )


@mcp.tool()
def get_share_info(
    share_id: str = Field(description="The ID of the share to get information about")
) -> ShareInfo | dict:
    """Get detailed information about a specific share.
    
    Args:
        share_id: The unique identifier of the share
    
    Returns:
        ShareInfo with all details about the share
    """
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        return {"error": f"Share not found: {share_id}"}
    
    return _share_to_info(share)


# ============================================================================
# MCP Resources
# ============================================================================

@mcp.resource("shares://list")
def get_shares_resource() -> str:
    """Get a summary of all shares as a formatted text resource.
    
    This resource provides a human-readable overview of all shares
    in the system, suitable for display to users.
    """
    db = storage.load_database()
    service_running = check_service_running(config.HOST, config.PORT)
    
    lines = [
        "# WeTransfer Clone - Shares Overview",
        "",
        f"Service Status: {'🟢 Running' if service_running else '🔴 Stopped'}",
        f"Total Shares: {len(db.shares)}",
        "",
    ]
    
    if not db.shares:
        lines.append("No shares found.")
    else:
        lines.append("## Active Shares")
        lines.append("")
        
        base_url = _get_base_url()
        
        for share_id, share in db.shares.items():
            status = "⚠️ Expired" if share.is_expired() else "✅ Active"
            protected = "🔒" if share.password_hash else ""
            
            lines.append(f"### {share.id} {status} {protected}")
            lines.append(f"- URL: {base_url}/s/{share.id}")
            lines.append(f"- Mode: {share.mode}")
            lines.append(f"- Files: {', '.join(share.files)}")
            lines.append(f"- Size: {_format_size(share.metadata.size_bytes)}")
            lines.append(f"- Created: {share.created.strftime('%Y-%m-%d %H:%M')}")
            
            if share.expires:
                lines.append(f"- Expires: {share.expires.strftime('%Y-%m-%d %H:%M')}")
            
            if share.max_downloads:
                lines.append(f"- Downloads: {share.current_downloads}/{share.max_downloads}")
            
            lines.append("")
    
    return "\n".join(lines)


@mcp.resource("shares://{share_id}")
def get_share_resource(share_id: str) -> str:
    """Get detailed information about a specific share.
    
    This resource provides a human-readable view of a single share,
    including all its metadata and current status.
    """
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        return f"Share not found: {share_id}"
    
    base_url = _get_base_url()
    status = "⚠️ Expired" if share.is_expired() else "✅ Active"
    
    lines = [
        f"# Share: {share.id}",
        "",
        f"**Status:** {status}",
        f"**URL:** {base_url}/s/{share.id}",
        f"**Mode:** {share.mode}",
        "",
        "## Files",
    ]
    
    # List files with sizes
    for relative_path, file_path in storage.list_share_files(share.id):
        size = _format_size(file_path.stat().st_size)
        lines.append(f"- {relative_path} ({size})")
    
    lines.extend([
        "",
        "## Metadata",
        f"- **Created:** {share.created.strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Total Size:** {_format_size(share.metadata.size_bytes)}",
    ])
    
    if share.expires:
        lines.append(f"- **Expires:** {share.expires.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    else:
        lines.append("- **Expires:** Never")
    
    if share.max_downloads:
        remaining = share.max_downloads - share.current_downloads
        lines.append(f"- **Downloads:** {share.current_downloads}/{share.max_downloads} ({remaining} remaining)")
    else:
        lines.append(f"- **Downloads:** {share.current_downloads} (unlimited)")
    
    if share.password_hash:
        lines.append("- **Password Protected:** Yes 🔒")
    else:
        lines.append("- **Password Protected:** No")
    
    return "\n".join(lines)


# ============================================================================
# Entry Point
# ============================================================================

def main():
    """Run the MCP server."""
    # Default to stdio transport for CLI usage
    mcp.run()


if __name__ == "__main__":
    main()
