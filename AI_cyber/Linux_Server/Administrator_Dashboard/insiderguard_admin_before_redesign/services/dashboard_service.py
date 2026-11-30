from services import api_client as api
def overview(days): return api.try_get("/overview", days=days)
def system_status(): return api.try_get("/system/status")
