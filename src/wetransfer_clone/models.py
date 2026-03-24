"""Data models for the WeTransfer Clone."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field
import secrets


class ShareMetadata(BaseModel):
    """Metadata for an individual file in a share."""
    original_path: str
    size_bytes: int
    created: datetime = Field(default_factory=datetime.utcnow)


class Share(BaseModel):
    """Model representing a file share."""
    
    id: str = Field(default_factory=lambda: secrets.token_urlsafe(16))
    created: datetime = Field(default_factory=datetime.utcnow)
    mode: Literal["snapshot", "reference"] = "snapshot"
    expires: Optional[datetime] = None
    max_downloads: Optional[int] = None
    current_downloads: int = 0
    files: list[str] = Field(default_factory=list)
    source_paths: list[str] = Field(default_factory=list)
    password_hash: Optional[str] = None
    metadata: ShareMetadata
    
    def is_expired(self) -> bool:
        """Check if share has expired."""
        if self.expires and datetime.utcnow() > self.expires:
            return True
        if self.max_downloads and self.current_downloads >= self.max_downloads:
            return True
        return False
    
    def increment_downloads(self) -> None:
        """Increment the download counter."""
        self.current_downloads += 1
    
    @staticmethod
    def create(
        files: list[Path],
        days: Optional[int] = None,
        max_downloads: Optional[int] = None,
        password: Optional[str] = None,
        mode: Literal["snapshot", "reference"] = "reference",
    ) -> "Share":
        """Create a new share from files."""
        import hashlib

        resolved_files = [path.resolve() for path in files]
        
        total_size = sum(path.stat().st_size for path in resolved_files if path.is_file())
        
        expires = None
        if days:
            expires = datetime.utcnow() + timedelta(days=days)
        
        password_hash = None
        if password:
            password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        return Share(
            mode=mode,
            expires=expires,
            max_downloads=max_downloads,
            files=[path.name for path in resolved_files],
            source_paths=[str(path) for path in resolved_files],
            password_hash=password_hash,
            metadata=ShareMetadata(
                original_path=str(resolved_files[0].parent if resolved_files else ""),
                size_bytes=total_size
            )
        )


class SharesDatabase(BaseModel):
    """Database model containing all shares."""
    
    shares: dict[str, Share] = Field(default_factory=dict)
    
    def add_share(self, share: Share) -> None:
        """Add a share to the database."""
        self.shares[share.id] = share
    
    def get_share(self, share_id: str) -> Optional[Share]:
        """Get a share by ID."""
        return self.shares.get(share_id)
    
    def remove_share(self, share_id: str) -> bool:
        """Remove a share from the database."""
        if share_id in self.shares:
            del self.shares[share_id]
            return True
        return False
    
    def get_expired_shares(self) -> list[str]:
        """Get list of expired share IDs."""
        return [
            share_id
            for share_id, share in self.shares.items()
            if share.is_expired()
        ]
    
    def cleanup_expired(self) -> list[str]:
        """Remove expired shares and return their IDs."""
        expired_ids = self.get_expired_shares()
        for share_id in expired_ids:
            self.remove_share(share_id)
        return expired_ids
