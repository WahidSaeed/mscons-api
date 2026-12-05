"""Resources ``/market-partners`` and ``/metering-locations`` (stand-in for UTILMD)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import container
from app.api.problems import ProblemError
from app.container import Container
from app.masterdata.model import MarketPartner, MarketRole, MeteringLocation
from app.mscons.model import ApiModel

PROBLEM: dict[str, Any] = {"content": {"application/problem+json": {}}}


class MarketPartnerBody(ApiModel):
    role: MarketRole
    name: str = ""


class MarketPartnerResource(MarketPartnerBody):
    mp_id: str


class MeteringLocationBody(ApiModel):
    meter_number: str | None = None
    configuration_id: str | None = None
    obis_codes: list[str] = []


class MeteringLocationResource(MeteringLocationBody):
    melo_id: str


master_data = APIRouter(tags=["Master data"])


@master_data.put(
    "/market-partners/{mp_id}",
    response_model=MarketPartnerResource,
    responses={201: {"model": MarketPartnerResource}},
    summary="Create (201) or replace (200) a market partner",
)
def put_partner(
    mp_id: str, body: MarketPartnerBody, response: Response, app: Container = Depends(container)
) -> MarketPartnerResource:
    created = app.master_data.save_partner(MarketPartner(mp_id, body.role, body.name))
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return MarketPartnerResource(mp_id=mp_id, role=body.role, name=body.name)


@master_data.get(
    "/market-partners/{mp_id}", response_model=MarketPartnerResource, responses={404: PROBLEM}
)
def get_partner(mp_id: str, app: Container = Depends(container)) -> MarketPartnerResource:
    partner = app.master_data.partner(mp_id)
    if partner is None:
        raise ProblemError(404, "Market partner not found", kind="not-found")
    return MarketPartnerResource(mp_id=partner.mp_id, role=partner.role, name=partner.name)


@master_data.put(
    "/metering-locations/{melo_id}",
    response_model=MeteringLocationResource,
    responses={201: {"model": MeteringLocationResource}},
    summary="Create (201) or replace (200) a metering location with its OBIS codes",
)
def put_location(
    melo_id: str,
    body: MeteringLocationBody,
    response: Response,
    app: Container = Depends(container),
) -> MeteringLocationResource:
    created = app.master_data.save_location(
        MeteringLocation(
            melo_id, body.meter_number, body.configuration_id, frozenset(body.obis_codes)
        )
    )
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return MeteringLocationResource(melo_id=melo_id, **body.model_dump())


@master_data.get(
    "/metering-locations/{melo_id}",
    response_model=MeteringLocationResource,
    responses={404: PROBLEM},
)
def get_location(melo_id: str, app: Container = Depends(container)) -> MeteringLocationResource:
    location = app.master_data.metering_location(melo_id)
    if location is None:
        raise ProblemError(404, "Metering location not found", kind="not-found")
    return MeteringLocationResource(
        melo_id=location.melo_id,
        meter_number=location.meter_number,
        configuration_id=location.configuration_id,
        obis_codes=sorted(location.obis_codes),
    )
