import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(prefix="netsentinel-tests-", suffix=".db")
os.environ["API_KEY"] = "test-only-operator-key"
os.environ["DEMO_MODE"] = "true"
import pytest
from fastapi.testclient import TestClient
from netsentinel.api import app
from netsentinel.db import Base, engine


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token():
    return {"Authorization": "Bearer test-only-operator-key"}
