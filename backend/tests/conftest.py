"""Each test module gets its own seeded SQLite file and a TestClient.

Demo users (fixed ids from the seed): 1 admin, 2 manager TECH, 3 supervisor CUST,
4 agent TECH, 5 agent IT. Department ids: 1 TECH, 2 CUST, 3 IT, 4 SALES, 5 BILL, 6 LOG.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm.app import create_app
from crm.db import Database


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    path: Path = tmp_path_factory.mktemp("db") / "crm.sqlite"
    app = create_app(Database(f"sqlite:///{path}"), background=False)
    with TestClient(app) as c:
        yield c


def as_user(agent_id: int) -> dict[str, str]:
    return {"X-Agent-Id": str(agent_id)}
