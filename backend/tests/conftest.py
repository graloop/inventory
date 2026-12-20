import os
import shutil
import tempfile

# Configure the app before it's imported: settings and the engine are read at
# module import time.
_TMP_DIR = tempfile.mkdtemp(prefix="inventory-tests-")
os.environ["DATA_DIR"] = _TMP_DIR

import pytest
from fastapi.testclient import TestClient

from app import models, storage  # noqa: F401  (models: so create_all() knows the tables)
from app.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def fresh_data():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree(storage.PHOTOS_DIR, ignore_errors=True)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
