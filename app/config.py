"""Settings from environment variables (12-factor style)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Where the API finds its files. Read once at startup from environment variables."""

    database_path: Path
    """SQLite file for accepted messages (``MSCONS_DB_PATH``)."""
    rules_directory: Path
    """Folder with one sub-folder per rule set (``MSCONS_RULES_DIR``)."""
    master_data_file: Path
    """YAML with market partners and metering locations (``MSCONS_MASTERDATA_FILE``)."""

    @classmethod
    def from_environment(cls) -> Settings:
        """Read the paths from environment variables, defaulting to the folders in the project."""
        env = os.environ.get
        return cls(
            database_path=Path(env("MSCONS_DB_PATH", str(PROJECT_ROOT / "data" / "mscons.db"))),
            rules_directory=Path(env("MSCONS_RULES_DIR", str(PROJECT_ROOT / "rules"))),
            master_data_file=Path(
                env("MSCONS_MASTERDATA_FILE", str(PROJECT_ROOT / "masterdata" / "masterdata.yaml"))
            ),
        )
