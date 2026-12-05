"""Resources ``/mscons-messages`` and ``/validation-reports``."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import container, edifact_body
from app.api.problems import ProblemError
from app.container import Container
from app.mscons.model import ApiModel
from app.services.message_service import Accepted, Duplicate, Rejected
from app.services.report import ProcessingReport
from app.storage import StoredDocument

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


class MessageResource(ProcessingReport):
    id: str
    received_at: str


class MessageSummary(ApiModel):
    id: str
    received_at: str
    sender: str | None
    control_reference: str | None
    pruefidentifikators: list[str]
    message_count: int


class ValidationReportResource(ProcessingReport):
    id: str
    created_at: str


messages = APIRouter(prefix="/mscons-messages", tags=["MSCONS messages"])
reports = APIRouter(prefix="/validation-reports", tags=["Validation reports"])


@messages.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=MessageResource,
    openapi_extra=EDIFACT_REQUEST_BODY,
    responses={400: PROBLEM, 409: PROBLEM, 415: PROBLEM, 422: PROBLEM},
    summary="Receive an MSCONS interchange; stored only if it is valid",
)
def create_message(
    response: Response,
    text: str = Depends(edifact_body),
    app: Container = Depends(container),
) -> MessageResource:
    match app.messages.ingest(text):
        case Accepted(stored):
            response.headers["Location"] = f"{messages.prefix}/{stored.id}"
            return _message_resource(stored)
        case Duplicate(existing_id):
            raise ProblemError(
                409,
                "Interchange already received",
                "An interchange with the same sender and UNB control reference exists",
                kind="duplicate-interchange",
                existing=f"{messages.prefix}/{existing_id}",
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


@messages.get("", response_model=list[MessageSummary], summary="List received interchanges")
def list_messages(app: Container = Depends(container)) -> list[MessageSummary]:
    return [_summary(stored) for stored in app.messages.list()]


@messages.get(
    "/{message_id}",
    response_model=MessageResource,
    responses={404: PROBLEM},
    summary="One received interchange as JSON",
)
def get_message(message_id: str, app: Container = Depends(container)) -> MessageResource:
    stored = app.messages.get(message_id)
    if stored is None:
        raise ProblemError(404, "Message not found", kind="not-found")
    return _message_resource(stored)


@messages.delete("/{message_id}", status_code=status.HTTP_204_NO_CONTENT, responses={404: PROBLEM})
def delete_message(message_id: str, app: Container = Depends(container)) -> Response:
    if not app.messages.delete(message_id):
        raise ProblemError(404, "Message not found", kind="not-found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@reports.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ValidationReportResource,
    openapi_extra=EDIFACT_REQUEST_BODY,
    responses={400: PROBLEM, 415: PROBLEM},
    summary="Validate an interchange without storing it (dry run)",
)
def create_report(
    response: Response,
    text: str = Depends(edifact_body),
    app: Container = Depends(container),
) -> ValidationReportResource:
    stored = app.messages.validate(text)
    response.headers["Location"] = f"{reports.prefix}/{stored.id}"
    return ValidationReportResource(id=stored.id, created_at=stored.created_at, **stored.document)


@reports.get("/{report_id}", response_model=ValidationReportResource, responses={404: PROBLEM})
def get_report(report_id: str, app: Container = Depends(container)) -> ValidationReportResource:
    stored = app.messages.get_report(report_id)
    if stored is None:
        raise ProblemError(404, "Validation report not found", kind="not-found")
    return ValidationReportResource(id=stored.id, created_at=stored.created_at, **stored.document)


_LEVEL_MEANING = {
    "CONTRL": "syntax, envelope or MIG structure is broken",
    "APERAK": "business content breaks the AHB rules",
}


def _message_resource(stored: StoredDocument) -> MessageResource:
    return MessageResource(id=stored.id, received_at=stored.created_at, **stored.document)


def _summary(stored: StoredDocument) -> MessageSummary:
    document = stored.document
    interchange = document.get("interchange") or {}
    business = [m.get("business") or {} for m in document.get("messages", [])]
    return MessageSummary(
        id=stored.id,
        received_at=stored.created_at,
        sender=(interchange.get("sender") or {}).get("id"),
        control_reference=interchange.get("controlReference"),
        pruefidentifikators=sorted(
            {b["pruefidentifikator"] for b in business if b.get("pruefidentifikator")}
        ),
        message_count=len(business),
    )
