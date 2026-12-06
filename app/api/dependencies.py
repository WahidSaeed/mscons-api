"""FastAPI dependencies: access to the container and request-body helpers."""

from __future__ import annotations

from fastapi import Request

from app.api.problems import ProblemError
from app.container import Container

EDIFACT_MEDIA_TYPES = frozenset({"text/plain", "application/edifact"})


def container(request: Request) -> Container:
    """The app's ``Container`` (for ``Depends``), created once in ``create_app``."""
    result: Container = request.app.state.container
    return result


async def edifact_body(request: Request) -> str:
    """Raw EDIFACT text from the body. UNOC is ISO 8859-1, UTF-8 is accepted too."""
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in EDIFACT_MEDIA_TYPES:
        raise ProblemError(
            415,
            "Unsupported media type",
            f"Send the EDIFACT interchange as one of: {', '.join(sorted(EDIFACT_MEDIA_TYPES))}",
            kind="unsupported-media-type",
        )
    body = await request.body()
    if not body.strip():
        raise ProblemError(400, "Request body is empty", kind="empty-body")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("latin-1")
