"""FastAPI service for serving shared files."""

import logging
from contextlib import asynccontextmanager
from html import escape
from typing import Optional
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from apscheduler.schedulers.background import BackgroundScheduler

from .storage import Storage
from .models import Share
from .config import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Global storage instance
storage = Storage()


def cleanup_expired_shares():
    """Background task to clean up expired shares."""
    db = storage.load_database()
    expired_ids = db.cleanup_expired()
    
    if expired_ids:
        logger.info(f"Cleaning up {len(expired_ids)} expired shares")
        for share_id in expired_ids:
            storage.remove_share_storage(share_id)
        storage.save_database(db)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown."""
    # Startup
    scheduler = BackgroundScheduler()
    scheduler.add_job(cleanup_expired_shares, 'interval', hours=1)
    scheduler.start()
    logger.info("Started cleanup scheduler")
    
    yield
    
    # Shutdown
    scheduler.shutdown()
    logger.info("Stopped cleanup scheduler")


app = FastAPI(
    title="WeTransfer Clone",
    description="Simple file sharing with Tailscale Funnel",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Root endpoint with basic info."""
    return {
        "service": "WeTransfer Clone",
        "status": "running",
        "version": "0.1.0"
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/s/{share_id}")
async def get_share_index(share_id: str):
    """Get list of files in a share (HTML)."""
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        raise HTTPException(status_code=404, detail="Share not found")
    
    if share.is_expired():
        storage.remove_share_storage(share_id)
        db.remove_share(share_id)
        storage.save_database(db)
        raise HTTPException(status_code=410, detail="Share has expired")
    
    files = storage.list_share_files(share_id)
    
    # Generate simple HTML file listing
    file_list = "\n".join([
        (
            f'<li><a href="/s/{share_id}/{quote(relative_path, safe="/")}">{escape(relative_path)}</a> '
            f'({file_path.stat().st_size} bytes)</li>'
        )
        for relative_path, file_path in files
    ])

    if not file_list:
        file_list = "<li>No files are currently available for this share.</li>"
    
    downloads_info = ""
    if share.max_downloads:
        downloads_info = f"<p>Downloads: {share.current_downloads}/{share.max_downloads}</p>"
    
    expires_info = ""
    if share.expires:
        expires_info = f"<p>Expires: {share.expires.strftime('%Y-%m-%d %H:%M:%S UTC')}</p>"
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Shared Files</title>
        <style>
            body {{ font-family: Arial, sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; }}
            h1 {{ color: #333; }}
            ul {{ list-style: none; padding: 0; }}
            li {{ padding: 10px; border-bottom: 1px solid #eee; }}
            a {{ text-decoration: none; color: #0066cc; }}
            a:hover {{ text-decoration: underline; }}
            .info {{ color: #666; font-size: 0.9em; }}
        </style>
    </head>
    <body>
        <h1>Shared Files</h1>
        <p>Mode: {escape(share.mode)}</p>
        {downloads_info}
        {expires_info}
        <ul>
            {file_list}
        </ul>
        <div class="info">
            <p>Created: {share.created.strftime('%Y-%m-%d %H:%M:%S UTC')}</p>
        </div>
    </body>
    </html>
    """
    
    return HTMLResponse(content=html)


@app.get("/s/{share_id}/{filename:path}")
async def download_file(share_id: str, filename: str):
    """Download a specific file from a share."""
    db = storage.load_database()
    share = db.get_share(share_id)
    
    if not share:
        raise HTTPException(status_code=404, detail="Share not found")
    
    if share.is_expired():
        storage.remove_share_storage(share_id)
        db.remove_share(share_id)
        storage.save_database(db)
        raise HTTPException(status_code=410, detail="Share has expired")
    
    file_path = storage.get_share_file(share_id, filename)
    
    if not file_path or not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    response = FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream"
    )

    share.increment_downloads()
    storage.save_database(db)
    logger.info(f"File downloaded: {share_id}/{filename} (download #{share.current_downloads})")

    return response


@app.get("/api/shares")
async def list_shares():
    """List all active shares (API endpoint)."""
    db = storage.load_database()
    return {
        "shares": [
            {
                "id": share.id,
                "mode": share.mode,
                "created": share.created,
                "expires": share.expires,
                "files": share.files,
                "downloads": f"{share.current_downloads}/{share.max_downloads}" if share.max_downloads else str(share.current_downloads),
                "expired": share.is_expired()
            }
            for share in db.shares.values()
        ]
    }


@app.delete("/api/shares/{share_id}")
async def delete_share(share_id: str):
    """Delete a share (API endpoint)."""
    db = storage.load_database()
    
    if not db.remove_share(share_id):
        raise HTTPException(status_code=404, detail="Share not found")
    
    storage.remove_share_storage(share_id)
    storage.save_database(db)
    
    logger.info(f"Share deleted: {share_id}")
    
    return {"message": "Share deleted successfully"}


def run_service():
    """Entry point for running the service."""
    import uvicorn
    import sys
    import os
    import logging as _logging

    # Ensure base dir exists and set up a file logger so logs are discoverable even if systemd
    # redirects stdout/stderr elsewhere.
    base_dir = storage.base_dir
    try:
        base_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        # If we cannot create the base dir, still continue; we'll log to stderr as fallback
        pass

    log_file = base_dir / "service.log"

    # Add a file handler to the module logger (idempotent)
    try:
        if not any(isinstance(h, _logging.FileHandler) and getattr(h, 'baseFilename', None) == str(log_file) for h in logger.handlers):
            fh = _logging.FileHandler(log_file, mode='a', encoding='utf-8')
            fh.setLevel(_logging.INFO)
            fh.setFormatter(_logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
            logger.addHandler(fh)
    except Exception:
        # If file handler cannot be added, continue; we'll still log to stderr
        pass

    # Ensure a stream handler exists for journal/stderr
    if not any(isinstance(h, _logging.StreamHandler) for h in logger.handlers):
        sh = _logging.StreamHandler()
        sh.setLevel(_logging.INFO)
        sh.setFormatter(_logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
        logger.addHandler(sh)

    try:
        # Use config from environment variables
        host = config.HOST
        port = config.PORT

        logger.info(f"Starting WeTransfer Clone service")
        logger.info(f"Configuration: host={host}, port={port}")

        # Coerce numeric port strings to ints when possible
        if isinstance(port, str):
            if port.isdigit():
                port = int(port)
                logger.info(f"Coerced port from string to int: {port}")
            else:
                logger.error(f"Invalid port value in config (not an integer): {port}")
                print(f"ERROR: Invalid port in {storage.config_file}: {port}", file=sys.stderr)
                sys.exit(2)

        # Validate config
        if not isinstance(port, int) or port < 1 or port > 65535:
            logger.error(f"Invalid port: {port}. Must be integer between 1-65535")
            print(f"ERROR: Invalid port: {port}", file=sys.stderr)
            sys.exit(2)

        if not isinstance(host, str):
            logger.error(f"Invalid host: {host}. Must be string")
            print(f"ERROR: Invalid host: {host}", file=sys.stderr)
            sys.exit(2)

        logger.info(f"Starting WeTransfer Clone service on {host}:{port}")

        uvicorn.run(
            "wetransfer_clone.service:app",
            host=host,
            port=port,
            reload=False,
            log_level="info"
        )
    except Exception as e:
        logger.error("Failed to start service", exc_info=True)
        print(f"Exception starting service: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    run_service()
