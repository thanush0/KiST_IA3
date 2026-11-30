from services import api_client as api
def generate(body): return api.download("/reports/generate", json=body)
def types(): return api.try_get("/reports")
