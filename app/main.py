"""Application factory. Run with: ``uv run uvicorn app.main:create_app --factory --reload``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import FastAPI

from app.api.master_data import master_data
from app.api.messages import messages, reports
from app.api.problems import install_problem_handlers
from app.api.rule_sets import rule_sets
from app.config import Settings
from app.container import Container

DESCRIPTION = """
Parses and validates **BDEW MSCONS** interchanges (MIG 2.5, AHB 3.2) and returns them as JSON.

Validation stages: EDIFACT syntax → envelope (UNB/UNZ, UNH/UNT) → MIG structure and
formats → AHB use-case rules (Prüfidentifikator, e.g. 13017) → business view.

Rules are data: they live as YAML files under `rules/` (one folder per BDEW release), are chosen
by validity date, apply without a restart when edited, and can be imported via `POST /rule-sets`.
"""


def create_app(
    settings: Settings | None = None, clock: Callable[[], datetime] | None = None
) -> FastAPI:
    app_container = (
        Container(settings or Settings.from_environment(), clock)
        if clock
        else Container(settings or Settings.from_environment())
    )
    app_container.start()

    app = FastAPI(title="MSCONS API", version="1.0.0", description=DESCRIPTION)
    app.state.container = app_container
    install_problem_handlers(app)
    for router in (messages, reports, rule_sets, master_data):
        app.include_router(router)

    @app.get("/health", tags=["Operations"])
    def health() -> dict[str, str]:
        rules_error = app_container.rule_sets.last_error
        return {"status": "ok"} if rules_error is None else {"status": "ok", "rules": rules_error}

    return app
