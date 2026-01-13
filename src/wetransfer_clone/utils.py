"""Utility functions for Tailscale and general helpers."""

import subprocess
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def check_tailscale_installed() -> bool:
    """Check if Tailscale is installed."""
    try:
        subprocess.run(
            ["tailscale", "version"],
            capture_output=True,
            check=True
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def check_tailscale_connected() -> bool:
    """Check if Tailscale is connected."""
    try:
        result = subprocess.run(
            ["tailscale", "status"],
            capture_output=True,
            check=True
        )
        return result.returncode == 0
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def get_tailscale_hostname() -> Optional[str]:
    """Get the Tailscale hostname."""
    try:
        result = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            check=True,
            text=True
        )
        data = json.loads(result.stdout)
        if "Self" in data and "DNSName" in data["Self"]:
            hostname = data["Self"]["DNSName"].rstrip(".")
            return hostname
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError, KeyError):
        logger.error("Failed to get Tailscale hostname")
    return None


def configure_tailscale_funnel(port: int = 8443) -> bool:
    """Configure Tailscale funnel to expose the service.
    
    Per Tailscale documentation:
    - Funnel ONLY supports ports: 443, 8443, or 10000
    - Syntax: tailscale funnel <port> (simplest form for HTTP reverse proxy)
    - Background mode: use --bg flag
    
    Important: The last command used determines the mode:
    - 'serve' = private (tailnet only)
    - 'funnel' = public (internet accessible)
    
    Using both on the same port causes conflicts. We use funnel for public sharing.
    """
    # Validate port is allowed by Tailscale Funnel
    if port not in [443, 8443, 10000]:
        logger.error(f"Port {port} is not allowed by Tailscale Funnel. Use 443, 8443, or 10000.")
        return False
    
    try:
        # Simplest syntax: tailscale funnel --bg <port>
        # This automatically sets up a reverse proxy to http://127.0.0.1:<port>
        subprocess.run(
            ["sudo", "tailscale", "funnel", "--bg", str(port)],
            capture_output=True,
            check=True,
            text=True
        )
        
        logger.info(f"Tailscale funnel configured for port {port}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to configure Tailscale funnel: {e}")
        if e.stderr:
            logger.error(f"Error output: {e.stderr}")
        return False
    except FileNotFoundError:
        logger.error("Tailscale command not found. Is Tailscale installed?")
        return False


def disable_tailscale_funnel() -> bool:
    """Disable Tailscale funnel."""
    try:
        # Use the reset command to clear all funnel configuration
        subprocess.run(
            ["sudo", "tailscale", "funnel", "reset"],
            capture_output=True,
            check=True
        )
        
        logger.info("Tailscale funnel disabled")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.error(f"Failed to disable Tailscale funnel: {e}")
        return False


def check_service_running(host: str = "127.0.0.1", port: int = 8443) -> bool:
    """Check if the WeTransfer service is running."""
    try:
        import httpx
        response = httpx.get(f"http://{host}:{port}/health", timeout=2.0)
        return response.status_code == 200
    except Exception:
        return False


def format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable format."""
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PB"


def get_funnel_url(share_id: str) -> Optional[str]:
    """Get the full funnel URL for a share."""
    hostname = get_tailscale_hostname()
    if hostname:
        return f"https://{hostname}/s/{share_id}"
    return None
