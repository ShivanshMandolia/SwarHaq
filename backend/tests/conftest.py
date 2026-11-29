import os
import sys
from pathlib import Path
os.environ.setdefault('DATABASE_URL', 'sqlite://')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'db'))
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database import Base, get_db
from app.main import app
from seed import seed

@pytest.fixture
def clients(tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}', connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        seed(db)
    def override():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = override
    worker, contractor, guest = (TestClient(app) for _ in range(3))
    for client, role, password in [(worker, 'worker', 'WorkerDemo123!'), (contractor, 'contractor', 'ContractorDemo123!')]:
        result = client.post('/auth/login', json={'email': f'{role}@swarhaq.demo', 'password': password})
        assert result.status_code == 200
    yield worker, contractor, guest, factory
    for client in [worker, contractor, guest]:
        client.close()
    app.dependency_overrides.clear()
    engine.dispose()
