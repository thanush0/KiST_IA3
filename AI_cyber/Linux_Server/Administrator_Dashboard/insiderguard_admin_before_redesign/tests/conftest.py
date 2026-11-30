import os, sys, tempfile
_tmp = tempfile.mkdtemp()
os.environ.update(IG_DATABASE_URL=f"sqlite:///{_tmp}/test.db", IG_SECRET_KEY="t" * 48, IG_MODEL_PATH=f"{_tmp}/model.joblib",
                  IG_LOGIN_MAX_ATTEMPTS="5")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from fastapi.testclient import TestClient
from database.connection import init_db, SessionLocal
from database.models import Administrator, Role
from backend.security import hash_password
from backend.main import app

PW = "Str0ng-Test-Passw0rd"


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        with SessionLocal() as db:
            for email, role in [("super@lab.org", "Super Administrator"), ("analyst@lab.org", "Security Analyst"),
                                ("auditor@lab.org", "Read-only Auditor"), ("secadmin@lab.org", "Security Administrator")]:
                if not db.query(Administrator).filter_by(email=email).first():
                    db.add(Administrator(email=email, full_name=email.split("@")[0], password_hash=hash_password(PW),
                                         role_id=db.query(Role).filter_by(name=role).one().id))
            db.commit()
        yield c


def _login(client, email):
    r = client.post("/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def H(client):
    return {k: _login(client, f"{k}@lab.org") for k in ("super", "analyst", "auditor", "secadmin")}


@pytest.fixture(scope="session")
def trained_model():
    """Synthetic data used ONLY to exercise the pipeline in tests; never shipped as app data."""
    import numpy as np, pandas as pd, joblib
    from sklearn.ensemble import RandomForestClassifier
    from backend.detection import FEATURES
    rng = np.random.default_rng(0)
    n = rng.poisson(3, (200, 8)).astype(float); a = rng.poisson(12, (200, 8)).astype(float)
    X = pd.DataFrame(np.vstack([n, a]), columns=FEATURES); y = [0] * 200 + [1] * 200
    joblib.dump(RandomForestClassifier(50, random_state=0).fit(X, y), os.environ["IG_MODEL_PATH"])
