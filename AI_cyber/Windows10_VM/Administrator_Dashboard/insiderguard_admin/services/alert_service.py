from services import api_client as api
def list_alerts(**f): return api.try_get("/alerts", **f)
def detail(alert_id): return api.try_get(f"/alerts/{alert_id}")
def update(alert_id, **body): return api.patch(f"/alerts/{alert_id}", body)
def add_note(alert_id, note): return api.post(f"/alerts/{alert_id}/notes", {"note": note})
