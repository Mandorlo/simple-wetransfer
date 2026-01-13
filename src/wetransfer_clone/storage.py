"""Storage layer for persisting share data."""

import json
import shutil
from pathlib import Path
from typing import Optional
from .models import SharesDatabase, Share


class Storage:
    """Handles file system operations and JSON persistence."""
    
    def __init__(self, base_dir: Optional[Path] = None):
        """Initialize storage with base directory."""
        if base_dir is None:
            base_dir = Path.home() / ".wetransfer-clone"
        
        self.base_dir = Path(base_dir)
        self.shares_dir = self.base_dir / "shares"
        self.state_file = self.base_dir / "shares.json"
        self.config_file = self.base_dir / "config.json"
        
        # Create directories
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.shares_dir.mkdir(exist_ok=True)
        
        # Initialize state file if it doesn't exist
        if not self.state_file.exists():
            self.save_database(SharesDatabase())
    
    def load_database(self) -> SharesDatabase:
        """Load shares database from JSON file."""
        try:
            with open(self.state_file, "r") as f:
                data = json.load(f)
                return SharesDatabase(**data)
        except (FileNotFoundError, json.JSONDecodeError):
            return SharesDatabase()
    
    def save_database(self, db: SharesDatabase) -> None:
        """Save shares database to JSON file."""
        with open(self.state_file, "w") as f:
            json.dump(db.model_dump(mode="json"), f, indent=2, default=str)
    
    def get_share_dir(self, share_id: str) -> Path:
        """Get the directory path for a share."""
        return self.shares_dir / share_id
    
    def create_share_storage(self, share: Share, source_files: list[Path]) -> None:
        """Copy files to share storage directory."""
        share_dir = self.get_share_dir(share.id)
        share_dir.mkdir(exist_ok=True)
        
        for source in source_files:
            dest = share_dir / source.name
            if source.is_dir():
                shutil.copytree(source, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(source, dest)
    
    def remove_share_storage(self, share_id: str) -> None:
        """Remove all files for a share."""
        share_dir = self.get_share_dir(share_id)
        if share_dir.exists():
            shutil.rmtree(share_dir)
    
    def get_share_file(self, share_id: str, filename: str) -> Optional[Path]:
        """Get path to a specific file in a share."""
        file_path = self.get_share_dir(share_id) / filename
        if file_path.exists() and file_path.is_relative_to(self.get_share_dir(share_id)):
            return file_path
        return None
    
    def list_share_files(self, share_id: str) -> list[Path]:
        """List all files in a share directory."""
        share_dir = self.get_share_dir(share_id)
        if not share_dir.exists():
            return []
        return list(share_dir.iterdir())
    
    def get_config(self) -> dict:
        """Load configuration from config file."""
        if self.config_file.exists():
            try:
                with open(self.config_file, "r") as f:
                    config = json.load(f)
                    # Validate basic structure
                    if not isinstance(config, dict):
                        raise ValueError("Config must be a JSON object")
                    return config
            except (json.JSONDecodeError, ValueError) as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Invalid config file {self.config_file}: {e}. Using defaults.")
        return {"port": 8443, "host": "127.0.0.1"}
    
    def save_config(self, config: dict) -> None:
        """Save configuration to config file."""
        with open(self.config_file, "w") as f:
            json.dump(config, f, indent=2)
