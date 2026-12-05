"""Master data from ``masterdata/masterdata.yaml``, held in memory and reloaded on change.

In production this would come from the UTILMD master data exchange. Here it is one YAML file
that can be edited while the API runs, exactly like the rules (see ``app/hot_reload.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.hot_reload import HotReloaded
from app.masterdata.model import MarketPartner, MarketRole, MeteringLocation


class MasterDataFormatError(ValueError):
    pass


@dataclass(frozen=True)
class _Snapshot:
    partners: dict[str, MarketPartner] = field(default_factory=dict)
    locations: dict[str, MeteringLocation] = field(default_factory=dict)

    def by_configuration(self, configuration_id: str) -> MeteringLocation | None:
        return next(
            (m for m in self.locations.values() if m.configuration_id == configuration_id), None
        )


class YamlMasterData:
    def __init__(self, path: Path) -> None:
        self._data = HotReloaded(
            "Master data",
            files=lambda: [path] if path.exists() else [],
            load=lambda: _load(path),
            errors=(MasterDataFormatError, yaml.YAMLError, OSError),
        )

    def load(self) -> None:
        """Read the file now, so an invalid file fails at startup."""
        self._data.current()

    @property
    def last_error(self) -> str | None:
        return self._data.last_error

    def partner(self, mp_id: str) -> MarketPartner | None:
        return self._data.current().partners.get(mp_id)

    def metering_location(self, melo_id: str) -> MeteringLocation | None:
        return self._data.current().locations.get(melo_id)

    def metering_location_by_configuration(self, configuration_id: str) -> MeteringLocation | None:
        return self._data.current().by_configuration(configuration_id)


def _load(path: Path) -> _Snapshot:
    if not path.exists():
        return _Snapshot()
    with path.open(encoding="utf-8") as file:
        content: Any = yaml.safe_load(file) or {}
    try:
        partners = [_partner(entry) for entry in content.get("market_partners", [])]
        locations = [_location(entry) for entry in content.get("metering_locations", [])]
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise MasterDataFormatError(f"{path.name} is invalid: {error!r}") from error
    return _Snapshot(
        partners={p.mp_id: p for p in partners}, locations={m.melo_id: m for m in locations}
    )


def _partner(entry: dict[str, Any]) -> MarketPartner:
    return MarketPartner(str(entry["mp_id"]), MarketRole(entry["role"]), entry.get("name", ""))


def _location(entry: dict[str, Any]) -> MeteringLocation:
    return MeteringLocation(
        str(entry["melo_id"]),
        entry.get("meter_number"),
        entry.get("configuration_id"),
        frozenset(str(code) for code in entry.get("obis_codes", [])),
    )
