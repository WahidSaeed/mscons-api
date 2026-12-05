"""Settings from environment variables (12-factor style)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database_path: Path
    rules_directory: Path
    master_data_seed: Path
    seed_on_startup: bool = True

    @classmethod
    def from_environment(cls) -> Settings:
        env = os.environ.get
        return cls(
            database_path=Path(env("MSCONS_DB_PATH", str(PROJECT_ROOT / "data" / "mscons.db"))),
            rules_directory=Path(env("MSCONS_RULES_DIR", str(PROJECT_ROOT / "rules"))),
            master_data_seed=Path(
                env("MSCONS_MASTERDATA_SEED", str(PROJECT_ROOT / "seed" / "masterdata.yaml"))
            ),
            seed_on_startup=env("MSCONS_SEED_ON_STARTUP", "true").lower() == "true",
        )
