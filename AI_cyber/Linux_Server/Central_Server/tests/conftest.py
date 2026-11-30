"""Test isolation. Settings are read at import time, so the environment MUST be configured before `app` is imported.
The original suite ran drop_all() against the default ./data/insiderguard.db, wiping a real database when pytest
was run from a deployment directory. Every test run now uses a throw-away database and refuses to run otherwise."""
import os, tempfile
_TMP = tempfile.mkdtemp(prefix="ig_server_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789-0123456789-abcdef"
os.environ["AGENT_ENROLLMENT_SECRET"] = ""
os.environ["MODEL_PATH"] = ""
import pytest

@pytest.fixture(autouse=True, scope="session")
def _guard_database():
    from app.config import settings
    assert "ig_server_tests_" in settings.database_url, "refusing to run destructive tests against a non-test database"
