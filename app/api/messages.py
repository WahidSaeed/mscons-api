"""The two resources of the API: ``/mscons-messages`` and ``/validation-reports``."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.dependencies import container, edifact_body
from app.api.problems import ProblemError
from app.container import Container
from app.services.message_service import Accepted, Duplicate, Rejected
from app.services.report import ProcessingReport

_EXAMPLE = (
    "UNA:+.? 'UNB+UNOC:3+9900000000001:500+9900000000002:500+261101:0600+IC20261101001++VL'"
    "UNH+MSG01+MSCONS:D:04B:UN:2.5'..."
)
EDIFACT_REQUEST_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            media_type: {"schema": {"type": "string"}, "example": _EXAMPLE}
            for media_type in ("text/plain", "application/edifact")
        },
    }
}
PROBLEM: dict[str, Any] = {"content": {"application/problem+json": {}}}

_LEVEL_MEANING = {
    "CONTRL": "syntax, envelope or MIG structure is broken",
    "APERAK": "business content breaks the AHB rules",
}


class MessageResource(ProcessingReport):
    """A stored interchange as returned by ``POST /mscons-messages`` (201): report plus ID."""

    id: str
    """ID assigned when it was stored."""
    received_at: str
    """When it was accepted, ISO 8601 in UTC."""


messages = APIRouter(prefix="/mscons-messages", tags=["MSCONS messages"])
reports = APIRouter(prefix="/validation-reports", tags=["Validation reports"])


@messages.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=MessageResource,
    openapi_extra=EDIFACT_REQUEST_BODY,
    responses={400: PROBLEM, 409: PROBLEM, 415: PROBLEM, 422: PROBLEM},
    summary="Receive an MSCONS interchange: accepted and stored only if it is valid",
)
def create_message(
    text: str = Depends(edifact_body), app: Container = Depends(container)
) -> MessageResource:
    """Receive an interchange: 201 and the stored report if valid, 409 if a duplicate, 422 if
    invalid.
    """
    match app.messages.ingest(text):
        case Accepted(stored):
            return MessageResource(id=stored.id, received_at=stored.created_at, **stored.document)
        case Duplicate(existing_id):
            raise ProblemError(
                409,
                "Interchange already received",
                "An interchange with the same sender and UNB control reference was accepted",
                kind="duplicate-interchange",
                existingId=existing_id,
            )
        case Rejected(report):
            errors = [issue for issue in report.issues if issue.severity == "error"]
            raise ProblemError(
                422,
                "MSCONS interchange is invalid",
                f"{len(errors)} error(s) found; rejected at {report.rejection_level} level "
                f"({_LEVEL_MEANING.get(report.rejection_level or '', 'unknown')})",
                kind="invalid-mscons",
                rejectionLevel=report.rejection_level,
                issues=[i.model_dump(mode="json", by_alias=True) for i in report.issues],
            )


@reports.post(
    "",
    response_model=ProcessingReport,
    openapi_extra=EDIFACT_REQUEST_BODY,
    responses={400: PROBLEM, 415: PROBLEM},
    summary="Validate an interchange without storing it (dry run): always returns the report",
)
def create_report(
    text: str = Depends(edifact_body), app: Container = Depends(container)
) -> ProcessingReport:
    """Dry run: validate without storing and always return the full report (200)."""
    return app.messages.validate(text)
