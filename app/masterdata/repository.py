"""SQLite implementation of the ``MasterData`` port."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import yaml

from app.db import Database
from app.masterdata.model import MarketPartner, MarketRole, MeteringLocation


class SqliteMasterData:
    def __init__(self, database: Database) -> None:
        self._db = database

    # -- market partners -----------------------------------------------------------------
    def partner(self, mp_id: str) -> MarketPartner | None:
        with self._db.connect() as connection:
            row = connection.execute(
                "SELECT * FROM market_partner WHERE mp_id = ?", (mp_id,)
            ).fetchone()
        return MarketPartner(row["mp_id"], MarketRole(row["role"]), row["name"]) if row else None

    def save_partner(self, partner: MarketPartner) -> bool:
        """Create or replace. Returns ``True`` if it was created."""
        created = self.partner(partner.mp_id) is None
        with self._db.connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO market_partner (mp_id, role, name) VALUES (?, ?, ?)",
                (partner.mp_id, partner.role.value, partner.name),
            )
        return created

    # -- metering locations --------------------------------------------------------------
    def metering_location(self, melo_id: str) -> MeteringLocation | None:
        return self._location_where("melo_id = ?", melo_id)

    def metering_location_by_configuration(self, configuration_id: str) -> MeteringLocation | None:
        return self._location_where("configuration_id = ?", configuration_id)

    def save_location(self, location: MeteringLocation) -> bool:
        created = self.metering_location(location.melo_id) is None
        with self._db.connect() as connection:
            connection.execute(
                """INSERT OR REPLACE INTO metering_location
                   (melo_id, meter_number, configuration_id) VALUES (?, ?, ?)""",
                (location.melo_id, location.meter_number, location.configuration_id),
            )
            connection.execute(
                "DELETE FROM metering_location_obis WHERE melo_id = ?", (location.melo_id,)
            )
            connection.executemany(
                "INSERT INTO metering_location_obis (melo_id, obis_code) VALUES (?, ?)",
                [(location.melo_id, code) for code in sorted(location.obis_codes)],
            )
        return created

    def is_empty(self) -> bool:
        with self._db.connect() as connection:
            count: int = connection.execute("SELECT COUNT(*) FROM market_partner").fetchone()[0]
        return count == 0

    def load_seed(self, path: Path) -> None:
        with path.open(encoding="utf-8") as file:
            seed = yaml.safe_load(file) or {}
        for partner in seed.get("market_partners", []):
            self.save_partner(
                MarketPartner(
                    str(partner["mp_id"]), MarketRole(partner["role"]), partner.get("name", "")
                )
            )
        for location in seed.get("metering_locations", []):
            self.save_location(
                MeteringLocation(
                    str(location["melo_id"]),
                    location.get("meter_number"),
                    location.get("configuration_id"),
                    frozenset(location.get("obis_codes", [])),
                )
            )

    def _location_where(self, where: str, value: str) -> MeteringLocation | None:
        with self._db.connect() as connection:
            row = connection.execute(
                f"SELECT * FROM metering_location WHERE {where}",
                (value,),
            ).fetchone()
            if row is None:
                return None
            return _location(connection, row)


def _location(connection: sqlite3.Connection, row: sqlite3.Row) -> MeteringLocation:
    codes = frozenset(
        r["obis_code"]
        for r in connection.execute(
            "SELECT obis_code FROM metering_location_obis WHERE melo_id = ?", (row["melo_id"],)
        )
    )
    return MeteringLocation(row["melo_id"], row["meter_number"], row["configuration_id"], codes)
