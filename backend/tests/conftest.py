import os
import sys
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["AI_MODE"] = "disabled"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "db"))
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.database import Base, get_db
from app.main import app
from seed import seed


@pytest.fixture
def clients(tmp_path):
    postgres = os.getenv("TEST_DATABASE_URL")
    raw_engine = create_engine(
        postgres or f'sqlite:///{tmp_path / "test.db"}',
        **({} if postgres else {"connect_args": {"check_same_thread": False}}),
    )
    schema = "test_" + uuid4().hex
    if postgres:
        with raw_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = raw_engine.execution_options(schema_translate_map={None: schema})
    else:
        engine = raw_engine
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        seed(db)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    worker, contractor, guest = (TestClient(app) for _ in range(3))
    for client, role, password in [
        (worker, "worker", "WorkerDemo123!"),
        (contractor, "contractor", "ContractorDemo123!"),
    ]:
        result = client.post(
            "/auth/login", json={"email": f"{role}@swarhaq.demo", "password": password}
        )
        assert result.status_code == 200
    yield worker, contractor, guest, factory
    for client in [worker, contractor, guest]:
        client.close()
    app.dependency_overrides.clear()
    if postgres:
        with raw_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    engine.dispose()
