"""Configuration management for WeTransfer Clone."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
ENV_FILE = Path.home() / ".wetransfer-clone" / ".env"
if ENV_FILE.exists():
    load_dotenv(ENV_FILE)

# Also check for .env in the project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
PROJECT_ENV_FILE = PROJECT_ROOT / ".env"
if PROJECT_ENV_FILE.exists():
    load_dotenv(PROJECT_ENV_FILE)


class Config:
    """Application configuration from environment variables."""
    
    # Server configuration
    HOST: str = os.getenv("WETRANSFER_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("WETRANSFER_PORT", "8443"))
    
    # Tailscale configuration
    TAILSCALE_ENABLED: bool = os.getenv("TAILSCALE_ENABLED", "true").lower() == "true"
    
    # Data directory
    DATA_DIR: Path = Path(os.getenv("WETRANSFER_DATA_DIR", "~/.wetransfer-clone")).expanduser()
    
    @classmethod
    def to_dict(cls) -> dict:
        """Return configuration as dictionary."""
        return {
            "host": cls.HOST,
            "port": cls.PORT,
            "tailscale_enabled": cls.TAILSCALE_ENABLED,
            "data_dir": str(cls.DATA_DIR),
        }
    
    @classmethod
    def print_config(cls) -> None:
        """Print configuration for debugging."""
        print("\n=== WeTransfer Clone Configuration ===")
        for key, value in cls.to_dict().items():
            print(f"  {key}: {value}")
        print("=====================================\n")


# Export config instance
config = Config()
