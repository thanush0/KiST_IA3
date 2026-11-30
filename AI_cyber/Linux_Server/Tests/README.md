# Cross-component integration tests

The end-to-end harness uses the real Central Server, Lab Agent, and Streamlit dashboard pages with synthetic data and a temporary database.

From the release root, activate an environment containing all three components' development dependencies, then run:

```bash
python -m pip install -r requirements-dev.txt
python Tests/e2e_full.py
```

The harness uses the active Python interpreter (`sys.executable`), so it does not depend on hard-coded sibling virtualenv paths. It binds only to localhost and uses a temporary test database. The dashboard is exercised through Streamlit's AppTest harness, not a real browser. Windows/macOS service installation and real hardware are outside this automated test.
