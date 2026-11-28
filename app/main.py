"""FastAPI application exposing the tool endpoint.

Two surfaces:

* POST /api/v1/tools/lead_lookup  - what the assistant runtime calls
* GET  /api/v1/tools              - the registered tool schemas (contract check)

Errors leave as a stable JSON envelope so the runtime can react to
permission_denied / invalid_argument without parsing prose.
"""

from __future__ import annotations

import datetime as dt
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from . import __version__, stages
from .clients.crm import CrmClient
from .clients.sai import SaiClient
from .config import Settings
from .db import create_all, get_session
from .errors import AppError, InvalidArgument
from .iam import identity_from_headers
from .tools.lead_lookup import LeadLookupService, register_lead_lookup
from .tools.registry import tool_schemas
from .tools.schema_lead_lookup import LeadLookupParams, parameters_schema

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="Membership-space lead lookup tool",
        version=__version__,
        description="Read-only assistant tool: my leads, follow-ups and confirmed minutes.",
    )
    app.state.settings = settings

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.http_status, content=exc.to_payload())

    @app.exception_handler(ValidationError)
    async def _validation_error(request: Request, exc: ValidationError):
        errors = []
        for item in exc.errors():
            loc = ".".join(str(part) for part in item.get("loc", ()))
            errors.append({"field": loc, "message": item.get("msg", ""), "type": item.get("type", "")})
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_argument",
                    "message": "参数校验失败：" + "; ".join(
                        (e["field"] or "参数") + " " + e["message"] for e in errors
                    ),
                    "details": errors,
                }
            },
        )

    @app.get("/healthz")
    def healthz():
        return {
            "status": "ok",
            "version": __version__,
            "env": settings.app_env,
            "stubs": settings.use_stubs,
            "missing_upstream_settings": settings.missing_upstream_settings(),
        }

    @app.get(API_PREFIX + "/tools")
    def list_tools():
        register_lead_lookup(settings.result_char_budget)
        return {"tools": tool_schemas(), "count": len(tool_schemas())}

    @app.get(API_PREFIX + "/crm/stages")
    def list_stages():
        return {"stages": [{"code": c, "label": l} for c, l in stages.STAGES.items()]}

    @app.post(API_PREFIX + "/tools/lead_lookup")
    def lead_lookup(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        try:
            params = LeadLookupParams.model_validate(body)
        except ValidationError as exc:
            raise InvalidArgument(
                "参数校验失败：" + _first_error(exc),
                details={"errors": _error_items(exc)},
            ) from exc
        service = LeadLookupService(
            session,
            settings,
            identity,
            crm=CrmClient(session, settings),
            sai=SaiClient(session, settings),
        )
        result = service.run(params)
        return {
            "tool": "lead_lookup",
            "status": "ok",
            "generated_at": dt.datetime.now(tz=dt.timezone.utc).replace(microsecond=0).isoformat(),
            "result": result,
        }

    @app.get(API_PREFIX + "/leads")
    def leads(session: Session = Depends(get_session)):
        """Dev-only listing used by the smoke script; scoped to nothing sensitive."""
        from sqlalchemy import select

        from .models import Lead

        rows = session.scalars(
            select(Lead).where(Lead.deleted_at.is_(None)).order_by(Lead.company_name)
        ).all()
        return {
            "count": len(rows),
            "items": [
                {
                    "lead_id": str(row.id),
                    "company": row.company_name,
                    "grade": row.grade,
                    "stage": row.stage,
                    "owner_user_id": str(row.owner_user_id),
                    "last_contact_at": row.last_contact_at.isoformat() if row.last_contact_at else None,
                }
                for row in rows
            ],
        }

    @app.on_event("startup")
    def _startup() -> None:
        create_all()

    return app


def _error_items(exc: ValidationError) -> list[dict]:
    return [
        {
            "field": ".".join(str(part) for part in item.get("loc", ())),
            "message": item.get("msg", ""),
            "type": item.get("type", ""),
        }
        for item in exc.errors()
    ]


def _first_error(exc: ValidationError) -> str:
    item = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in item.get("loc", ()))
    return (loc or "参数") + " " + item.get("msg", "")


app = create_app()


def serve() -> None:  # pragma: no cover - entry point
    import os

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        reload=False,
    )
