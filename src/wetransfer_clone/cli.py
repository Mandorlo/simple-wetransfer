"""CLI for managing file shares via Tailscale Funnel."""

import sys
from pathlib import Path
from typing import Optional
from datetime import datetime

import typer
from rich.console import Console
from rich.table import Table
from rich import print as rprint

from .storage import Storage
from .models import Share
from .config import config
from .utils import (
    check_tailscale_installed,
    check_tailscale_connected,
    get_funnel_url,
    format_file_size,
    check_service_running,
    configure_tailscale_funnel,
)

app = typer.Typer(
    name="share",
    help="Simple file sharing via Tailscale Funnel",
    add_completion=False
)
console = Console()

storage = Storage()


def ensure_prerequisites() -> bool:
    """Check that all prerequisites are met."""
    if not check_tailscale_installed():
        console.print("[red]Error:[/red] Tailscale is not installed")
        console.print("Install it from: https://tailscale.com/download")
        return False
    
    if not check_tailscale_connected():
        console.print("[red]Error:[/red] Tailscale is not connected")
        console.print("Run: [cyan]tailscale up[/cyan]")
        return False
    
    return True


def ensure_service_running() -> bool:
    """Check that the service is running."""
    host = config.HOST
    port = config.PORT
    
    if not check_service_running(host, port):
        console.print(f"[yellow]Warning:[/yellow] Service is not running on {host}:{port}")
        console.print(f"Start it with: [cyan]wetransfer-service[/cyan]")
        console.print(f"Or run in background: [cyan]nohup wetransfer-service > ~/.wetransfer-clone/service.log 2>&1 &[/cyan]")
        return False
    
    return True


@app.command()
def create(
    files: list[Path] = typer.Argument(..., help="Files or directories to share", exists=True),
    days: Optional[int] = typer.Option(None, "-d", "--days", help="Expire after N days"),
    downloads: Optional[int] = typer.Option(None, "-n", "--downloads", help="Max number of downloads"),
    password: Optional[str] = typer.Option(None, "-p", "--password", help="Password protect the share"),
    snapshot: bool = typer.Option(False, "--snapshot", help="Copy files into managed storage instead of using live references"),
):
    """Create a new file share."""
    if not ensure_prerequisites():
        raise typer.Exit(1)
    
    if not ensure_service_running():
        raise typer.Exit(1)
    
    # Validate files
    file_paths = [Path(f).resolve() for f in files]
    if not file_paths:
        console.print("[red]Error:[/red] No files specified")
        raise typer.Exit(1)

    mode = "snapshot" if snapshot else "reference"
    
    # Create share
    share = Share.create(file_paths, days=days, max_downloads=downloads, password=password, mode=mode)
    
    # Store files
    try:
        storage.create_share_storage(share, file_paths)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to copy files: {e}")
        raise typer.Exit(1)
    
    # Save to database
    db = storage.load_database()
    db.add_share(share)
    storage.save_database(db)
    
    # Ensure funnel is configured using port from config
    configure_tailscale_funnel(config.PORT)
    
    # Get the URL
    url = get_funnel_url(share.id)
    
    console.print("\n[green]✓[/green] Share created successfully!")
    console.print(f"\n[bold]Share URL:[/bold] {url}")
    console.print(f"[bold]Share ID:[/bold] {share.id}")
    console.print(f"[bold]Mode:[/bold] {share.mode}")
    
    if share.expires:
        console.print(f"[bold]Expires:[/bold] {share.expires.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    if share.max_downloads:
        console.print(f"[bold]Max downloads:[/bold] {share.max_downloads}")
    if share.password_hash:
        console.print("[bold]Password:[/bold] Protected")
    
    console.print(f"\n[dim]Files:[/dim]")
    for f in file_paths:
        size = format_file_size(f.stat().st_size) if f.is_file() else "DIR"
        console.print(f"  • {f.name} ({size})")


@app.command()
def list():
    """List all active shares."""
    db = storage.load_database()
    
    if not db.shares:
        console.print("[yellow]No active shares[/yellow]")
        return
    
    table = Table(title="Active Shares")
    table.add_column("ID", style="cyan")
    table.add_column("Files", style="white")
    table.add_column("Mode", style="magenta")
    table.add_column("Downloads", justify="right")
    table.add_column("Created", style="dim")
    table.add_column("Expires", style="yellow")
    table.add_column("Status", justify="center")
    
    for share_id, share in db.shares.items():
        files_str = ", ".join(share.files[:2])
        if len(share.files) > 2:
            files_str += f" +{len(share.files) - 2} more"
        
        downloads_str = f"{share.current_downloads}"
        if share.max_downloads:
            downloads_str += f"/{share.max_downloads}"
        
        created_str = share.created.strftime("%Y-%m-%d %H:%M")
        
        expires_str = "Never"
        if share.expires:
            expires_str = share.expires.strftime("%Y-%m-%d %H:%M")
        
        status = "[red]Expired[/red]" if share.is_expired() else "[green]Active[/green]"
        
        table.add_row(
            share_id[:12] + "...",
            files_str,
            share.mode,
            downloads_str,
            created_str,
            expires_str,
            status
        )
    
    console.print(table)


@app.command()
def remove(
    identifier: str = typer.Argument(..., help="Share ID (full or partial) or filename to remove"),
    yes: bool = typer.Option(False, "-y", "--yes", help="Skip confirmation prompt"),
):
    """Remove a share by ID (full or partial) or filename."""
    db = storage.load_database()
    
    # Try to find matching share(s)
    matches = []
    
    # 1. Try exact ID match
    if db.get_share(identifier):
        matches.append((identifier, db.get_share(identifier)))
    
    # 2. Try partial ID match
    if not matches:
        for share_id, share in db.shares.items():
            if share_id.startswith(identifier):
                matches.append((share_id, share))
    
    # 3. Try filename match
    if not matches:
        for share_id, share in db.shares.items():
            if any(identifier.lower() in file.lower() for file in share.files):
                matches.append((share_id, share))
    
    # Handle results
    if not matches:
        console.print(f"[red]Error:[/red] No share found matching '{identifier}'")
        raise typer.Exit(1)
    
    if len(matches) > 1:
        console.print(f"[red]Error:[/red] Ambiguous identifier '{identifier}' matches multiple shares:")
        for share_id, share in matches:
            console.print(f"  • {share_id[:12]}... - {', '.join(share.files[:2])}")
        console.print("\n[yellow]Tip:[/yellow] Use a more specific identifier")
        raise typer.Exit(1)
    
    # Single match found
    share_id, share = matches[0]
    
    # Display share info
    console.print(f"\n[bold]Share to remove:[/bold]")
    console.print(f"  [bold]ID:[/bold] {share_id}")
    console.print(f"  [bold]Files:[/bold] {', '.join(share.files)}")
    console.print(f"  [bold]Mode:[/bold] {share.mode}")
    console.print(f"  [bold]Created:[/bold] {share.created.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    if share.expires:
        console.print(f"  [bold]Expires:[/bold] {share.expires.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    console.print(f"  [bold]Downloads:[/bold] {share.current_downloads}" + 
                  (f"/{share.max_downloads}" if share.max_downloads else ""))
    
    # Confirmation
    if not yes:
        confirm = typer.confirm("\nAre you sure you want to remove this share?", default=False)
        if not confirm:
            console.print("[yellow]Cancelled[/yellow]")
            raise typer.Exit(0)
    
    # Remove the share
    db.remove_share(share_id)
    storage.remove_share_storage(share_id)
    storage.save_database(db)
    
    console.print(f"\n[green]✓[/green] Share {share_id[:12]}... removed successfully")


@app.command()
def info(
    share_id: str = typer.Argument(..., help="Share ID to inspect")
):
    """Show detailed information about a share."""
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        console.print(f"[red]Error:[/red] Share '{share_id}' not found")
        raise typer.Exit(1)
    
    url = get_funnel_url(share.id)
    
    console.print(f"\n[bold]Share ID:[/bold] {share.id}")
    console.print(f"[bold]URL:[/bold] {url}")
    console.print(f"[bold]Mode:[/bold] {share.mode}")
    console.print(f"[bold]Created:[/bold] {share.created.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    
    if share.expires:
        console.print(f"[bold]Expires:[/bold] {share.expires.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    else:
        console.print("[bold]Expires:[/bold] Never")
    
    if share.max_downloads:
        console.print(f"[bold]Downloads:[/bold] {share.current_downloads}/{share.max_downloads}")
    else:
        console.print(f"[bold]Downloads:[/bold] {share.current_downloads}")
    
    if share.password_hash:
        console.print("[bold]Password:[/bold] Protected")
    
    status = "[red]Expired[/red]" if share.is_expired() else "[green]Active[/green]"
    console.print(f"[bold]Status:[/bold] {status}")
    
    console.print(f"\n[bold]Files:[/bold]")
    files = storage.list_share_files(share.id)
    for relative_path, file_path in files:
        size = format_file_size(file_path.stat().st_size)
        console.print(f"  • {relative_path} ({size})")


@app.command()
def cleanup():
    """Remove all expired shares."""
    db = storage.load_database()
    expired_ids = db.cleanup_expired()
    
    if not expired_ids:
        console.print("[green]No expired shares to clean up[/green]")
        return
    
    for share_id in expired_ids:
        storage.remove_share_storage(share_id)
    
    storage.save_database(db)
    
    console.print(f"[green]✓[/green] Removed {len(expired_ids)} expired share(s)")


@app.command()
def status():
    """Check service status."""
    config = storage.get_config()
    host = config.get("host", "127.0.0.1")
    port = config.get("port", 8443)
    
    console.print("[bold]Service Status[/bold]\n")
    
    # Check service
    if check_service_running(host, port):
        console.print(f"[green]✓[/green] Service running on {host}:{port}")
    else:
        console.print(f"[red]✗[/red] Service not running on {host}:{port}")
    
    # Check Tailscale
    if check_tailscale_installed():
        console.print("[green]✓[/green] Tailscale installed")
        if check_tailscale_connected():
            console.print("[green]✓[/green] Tailscale connected")
            hostname = get_funnel_url("test")
            if hostname:
                console.print(f"[green]✓[/green] Funnel URL: {hostname.replace('/s/test', '')}")
        else:
            console.print("[red]✗[/red] Tailscale not connected")
    else:
        console.print("[red]✗[/red] Tailscale not installed")
    
    # Show database stats
    db = storage.load_database()
    active_shares = sum(1 for s in db.shares.values() if not s.is_expired())
    expired_shares = sum(1 for s in db.shares.values() if s.is_expired())
    
    console.print(f"\n[bold]Shares:[/bold] {active_shares} active, {expired_shares} expired")
    console.print(f"[bold]Storage:[/bold] {storage.base_dir}")


if __name__ == "__main__":
    app()
