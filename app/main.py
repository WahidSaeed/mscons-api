"""Application factory. Run with: ``uv run uvicorn app.main:create_app --factory --reload``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from app.api.messages import messages, reports
from app.api.problems import install_problem_handlers
from app.config import Settings
from app.container import Container

DESCRIPTION = """
Parses and validates **BDEW MSCONS** interchanges (MIG 2.5, AHB 3.2) and returns them as JSON.

Validation stages: EDIFACT syntax → envelope (UNB/UNZ, UNH/UNT) → MIG structure and
formats → AHB use-case rules (Prüfidentifikator, e.g. 13017) → business view.

Rules and master data are YAML files (`rules/`, one folder per BDEW release, and
`masterdata/masterdata.yaml`). Edits apply to the next request without a restart.
"""


def create_app(
    settings: Settings | None = None, clock: Callable[[], datetime] | None = None
) -> FastAPI:
    """Build the FastAPI app: container, routes, problem handlers and ``/health``.

    An app factory, so tests can pass their own ``settings`` and ``clock``.
    """
    app_container = Container(settings or Settings.from_environment(), clock)
    app_container.start()

    app = FastAPI(title="MSCONS API", version="1.0.0", description=DESCRIPTION)
    app.state.container = app_container
    install_problem_handlers(app)
    for router in (messages, reports):
        app.include_router(router)

    @app.get("/health", tags=["Operations"])
    def health() -> dict[str, str]:
        """Also reports YAML edits that could not be loaded (the previous version stays active)."""
        return {"status": "ok", **app_container.configuration_errors()}

    return app
