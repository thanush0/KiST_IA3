from services import api_client as api
def list_computers(**f): return api.try_get("/computers", **f)
def register(body): return api.post("/computers", body)
def update(cid, **body): return api.patch(f"/computers/{cid}", body)
