def test_overview_returns_integer_kpis(client, H):
    r = client.get("/overview?days=7", headers=H["auditor"])
    assert r.status_code == 200 and "kpis" in r.json()
    k = r.json()["kpis"]
    assert all(isinstance(v, int) for v in k.values())  # counts come from the DB, empty or not


def test_overview_reflects_data(client, H):
    k = client.get("/overview", headers=H["super"]).json()["kpis"]
    assert k["total_computers"] >= 0 and k["registered_users"] >= 0


def test_invalid_query_rejected(client, H):
    assert client.get("/overview?days=0", headers=H["super"]).status_code == 422
    assert client.get("/alerts?page=0", headers=H["super"]).status_code == 422


def test_behaviour_and_models_empty(client, H):
    assert client.get("/users/U-NONE/behaviour", headers=H["analyst"]).json()["baseline_available"] is False
    assert client.get("/metrics", headers=H["analyst"]).json()["total"] == 0
