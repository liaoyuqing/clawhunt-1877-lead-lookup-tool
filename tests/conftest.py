"""Test fixtures: a throwaway SQLite database seeded with fictional data."""

from __future__ import annotations

import datetime as dt
import os
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("LEAD_LOOKUP_USE_STUBS", "true")

from app import db as db_module  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import create_all  # noqa: E402
from app.seed import (  # noqa: E402
    LEAD_HARBOR,
    LEAD_LANTERN,
    LEAD_NOVA,
    LEAD_ORBIT,
    LEAD_PINE,
    MANAGER,
    ORG_ID,
    SALES_1,
    SALES_2,
    SITE_A,
    SITE_B,
    seed,
)

SALES_HEADERS = {
    "x-iam-user-id": str(SALES_1),
    "x-iam-role": "sales",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": str(SITE_A),
    "x-iam-display-name": "sales-a",
}

SALES2_HEADERS = {
    "x-iam-user-id": str(SALES_2),
    "x-iam-role": "sales",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": str(SITE_A),
    "x-iam-display-name": "sales-b",
}

MANAGER_HEADERS = {
    "x-iam-user-id": str(MANAGER),
    "x-iam-role": "manager",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": f"{SITE_A},{SITE_B}",
    "x-iam-display-name": "manager-c",
}


@pytest.fixture(scope="session")
def database_url(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("db") / "test.db"
    return "sqlite:///" + str(path)


@pytest.fixture(scope="session")
def settings(database_url) -> Settings:
    return Settings(database_url=database_url, use_stubs=True, result_char_budget=3000)


@pytest.fixture(scope="session", autouse=True)
def _prepare_database(settings):
    db_module._engine = None
    db_module._factory = None
    db_module.configure(settings)
    create_all()
    with db_module.session_scope() as session:
        seed(session)
    yield
    db_module._engine = None
    db_module._factory = None


@pytest.fixture()
def session(settings):
    factory = db_module.get_factory()
    s = factory()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture()
def client(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def ids():
    return {
        "org_id": ORG_ID,
        "site_a": SITE_A,
        "site_b": SITE_B,
        "sales1": SALES_1,
        "sales2": SALES_2,
        "manager": MANAGER,
        "nova": LEAD_NOVA,
        "orbit": LEAD_ORBIT,
        "pine": LEAD_PINE,
        "lantern": LEAD_LANTERN,
        "harbor": LEAD_HARBOR,
    }
