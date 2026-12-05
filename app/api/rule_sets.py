"""Resource ``/rule-sets``: inspect, import and remove MIG/AHB releases without a deployment.

Rule sets are folders of YAML files under ``rules/``; importing one writes such a folder."""

from __future__ import annotations

import json
from typing import Any

import yaml
from fastapi import APIRouter, Depends, Request, Response, status

from app.ahb.rules import UseCase
from app.api.dependencies import container
from app.api.problems import ProblemError
from app.container import Container
from app.mscons.model import ApiModel
from app.rules.loader import RuleSetFormatError
from app.rules.model import RuleSet
from app.rules.store import RuleSetAlreadyExistsError

PROBLEM: dict[str, Any] = {"content": {"application/problem+json": {}}}
RULE_SET_MEDIA_TYPES = ("application/json", "application/yaml", "application/x-yaml")


class RuleSetSummary(ApiModel):
    id: str
    message_type: str
    mig_version: str
    ahb_version: str
    valid_from: str
    valid_to: str | None
    source: str
    use_cases: dict[str, str]


class RuleSetDetail(RuleSetSummary):
    packages: dict[int, str]
    conditions: dict[str, str]
    segment_formats: int


rule_sets = APIRouter(prefix="/rule-sets", tags=["Rule sets (MIG/AHB)"])


@rule_sets.get("", response_model=list[RuleSetSummary])
def list_rule_sets(app: Container = Depends(container)) -> list[RuleSetSummary]:
    return [_summary(rule_set) for rule_set in app.rule_sets.list()]


@rule_sets.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=RuleSetSummary,
    responses={409: PROBLEM, 415: PROBLEM, 422: PROBLEM},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {t: {"schema": {"type": "object"}} for t in RULE_SET_MEDIA_TYPES},
        }
    },
    summary="Import a new MIG/AHB release (same format as the files in rules/)",
)
async def import_rule_set(
    request: Request, response: Response, app: Container = Depends(container)
) -> RuleSetSummary:
    document = _read_document(request.headers.get("content-type", ""), await request.body())
    try:
        rule_set = app.rule_sets.add(document)
    except RuleSetFormatError as error:
        raise ProblemError(
            422, "Rule set is invalid", str(error), kind="invalid-rule-set"
        ) from error
    except RuleSetAlreadyExistsError as error:
        raise ProblemError(
            409,
            "Rule set already exists",
            kind="duplicate-rule-set",
            existing=f"{rule_sets.prefix}/{error.existing_id}",
        ) from error
    response.headers["Location"] = f"{rule_sets.prefix}/{rule_set.id}"
    return _summary(rule_set)


@rule_sets.get("/{rule_set_id}", response_model=RuleSetDetail, responses={404: PROBLEM})
def get_rule_set(rule_set_id: str, app: Container = Depends(container)) -> RuleSetDetail:
    rule_set = _require(app, rule_set_id)
    return RuleSetDetail(
        **_summary(rule_set).model_dump(),
        packages=dict(rule_set.packages),
        conditions=dict(rule_set.conditions),
        segment_formats=sum(len(f) for f in rule_set.mig.formats.values()),
    )


@rule_sets.delete(
    "/{rule_set_id}", status_code=status.HTTP_204_NO_CONTENT, responses={404: PROBLEM}
)
def delete_rule_set(rule_set_id: str, app: Container = Depends(container)) -> Response:
    if not app.rule_sets.delete(rule_set_id):
        raise ProblemError(404, "Rule set not found", kind="not-found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@rule_sets.get("/{rule_set_id}/use-cases/{pruefidentifikator}", responses={404: PROBLEM})
def get_use_case(
    rule_set_id: str, pruefidentifikator: str, app: Container = Depends(container)
) -> dict[str, Any]:
    use_case = _require(app, rule_set_id).use_cases.get(pruefidentifikator)
    if use_case is None:
        raise ProblemError(404, "Use case not found", kind="not-found")
    return _use_case_document(use_case)


def _require(app: Container, rule_set_id: str) -> RuleSet:
    rule_set = app.rule_sets.get(rule_set_id)
    if rule_set is None:
        raise ProblemError(404, "Rule set not found", kind="not-found")
    return rule_set


def _read_document(content_type: str, body: bytes) -> dict[str, Any]:
    media_type = content_type.split(";")[0].strip().lower()
    if media_type not in RULE_SET_MEDIA_TYPES:
        raise ProblemError(415, "Unsupported media type", kind="unsupported-media-type")
    try:
        document = json.loads(body) if media_type == "application/json" else yaml.safe_load(body)
    except (json.JSONDecodeError, yaml.YAMLError) as error:
        raise ProblemError(
            400, "Body cannot be parsed", str(error), kind="malformed-body"
        ) from error
    if not isinstance(document, dict):
        raise ProblemError(422, "Rule set must be an object", kind="invalid-rule-set")
    return document


def _summary(rule_set: RuleSet) -> RuleSetSummary:
    return RuleSetSummary(
        id=rule_set.id or "",
        message_type=rule_set.message_type,
        mig_version=rule_set.mig_version,
        ahb_version=rule_set.ahb_version,
        valid_from=rule_set.valid_from.isoformat(),
        valid_to=rule_set.valid_to.isoformat() if rule_set.valid_to else None,
        source=rule_set.source,
        use_cases={pid: uc.name for pid, uc in rule_set.use_cases.items()},
    )


def _use_case_document(use_case: UseCase) -> dict[str, Any]:
    return {
        "pruefidentifikator": use_case.pruefidentifikator,
        "name": use_case.name,
        "obisCodes": sorted(use_case.obis_codes),
        "rules": [
            {
                "scope": rule.scope,
                "segment": rule.path,
                "qualifier": rule.qualifier,
                "name": rule.name,
                "status": rule.status.value,
                "condition": rule.condition,
                "max": rule.max_repeat,
                "elements": [
                    {
                        "at": element.address,
                        "name": element.name,
                        "status": element.status.value if element.status else None,
                        "condition": element.condition,
                        "check": element.check,
                        "forbidden": element.forbidden,
                        "codes": [
                            {"code": c.code, "condition": c.condition, "meaning": c.meaning}
                            for c in element.codes
                        ],
                    }
                    for element in rule.elements
                ],
            }
            for rule in use_case.rules
        ],
    }
