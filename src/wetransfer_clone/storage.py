"""Storage layer for persisting share data."""

import json
import shutil
from pathlib import Path, PurePosixPath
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

    def get_share(self, share_id: str) -> Optional[Share]:
        """Load a share from persistent storage."""
        db = self.load_database()
        return db.get_share(share_id)
    
    def create_share_storage(self, share: Share, source_files: list[Path]) -> None:
        """Copy files to share storage directory."""
        if share.mode != "snapshot":
            return

        share_dir = self.get_share_dir(share.id)
        share_dir.mkdir(exist_ok=True)
        
        for source in source_files:
            dest = share_dir / source.name
            if source.is_dir():
                shutil.copytree(source, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(source, dest)
    
    def remove_share_storage(self, share_id: str) -> None:
        """Remove managed snapshot files for a share."""
        share_dir = self.get_share_dir(share_id)
        if share_dir.exists():
            shutil.rmtree(share_dir)

    def _get_share_roots(self, share: Share) -> list[tuple[str, Path]]:
        """Resolve the top-level roots for a share."""
        if share.mode == "snapshot":
            share_dir = self.get_share_dir(share.id)
            return [(name, share_dir / name) for name in share.files]

        if len(share.files) == len(share.source_paths):
            return list(zip(share.files, [Path(source_path) for source_path in share.source_paths]))

        return [(Path(source_path).name, Path(source_path)) for source_path in share.source_paths]

    def _normalize_share_path(self, filename: str) -> Optional[PurePosixPath]:
        """Normalize a share-relative path and reject traversal attempts."""
        normalized = PurePosixPath(filename)
        if not normalized.parts or normalized.is_absolute() or ".." in normalized.parts:
            return None
        return normalized
    
    def get_share_file(self, share_id: str, filename: str) -> Optional[Path]:
        """Get path to a specific file in a share."""
        share = self.get_share(share_id)
        normalized = self._normalize_share_path(filename)

        if not share or normalized is None:
            return None

        normalized_parts = normalized.as_posix().split("/")

        for top_level_name, root_path in self._get_share_roots(share):
            if not root_path.exists() or normalized_parts[0] != top_level_name:
                continue

            if root_path.is_file() and len(normalized_parts) == 1:
                return root_path

            if root_path.is_dir() and len(normalized_parts) > 1:
                try:
                    candidate = root_path.joinpath(*normalized_parts[1:]).resolve()
                    resolved_root = root_path.resolve()
                except OSError:
                    return None

                if candidate.exists() and candidate.is_file() and candidate.is_relative_to(resolved_root):
                    return candidate

        return None
    
    def list_share_files(self, share_id: str) -> list[tuple[str, Path]]:
        """List all downloadable files for a share as relative path -> real path pairs."""
        share = self.get_share(share_id)
        if not share:
            return []

        share_files: list[tuple[str, Path]] = []

        for top_level_name, root_path in self._get_share_roots(share):
            if not root_path.exists():
                continue

            if root_path.is_file():
                share_files.append((top_level_name, root_path))
                continue

            if root_path.is_dir():
                for file_path in sorted(path for path in root_path.rglob("*") if path.is_file()):
                    relative_path = file_path.relative_to(root_path).as_posix()
                    share_files.append((PurePosixPath(top_level_name, relative_path).as_posix(), file_path))

        return share_files
    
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
