import requests, streamlit as st
from config import get_settings


class APIError(Exception):
    def __init__(self, message, status=None): super().__init__(message); self.status = status


_TEST_SESSION = None  # tests inject a requests-compatible session


def is_central() -> bool:
    """True when the dashboard reads the Central Server (IG_BACKEND_MODE=central) instead of its bundled standalone backend."""
    return get_settings().backend_mode == "central"


def _base(): return st.session_state.get("api_url") or get_settings().api_url


def _headers():
    t = st.session_state.get("token")
    return {"Authorization": f"Bearer {t}"} if t else {}


def _request(method, path, **kw):
    try:
        if is_central():
            from services.central_adapter import Central
            c = Central(_base(), st.session_state.get("token"), session=_TEST_SESSION)
            c.me = (st.session_state.get("user") or {}).get("email")
            r = c.handle(method, path, kw.get("params"), kw.get("json"))
        else:
            r = requests.request(method, _base() + path, headers=_headers(), timeout=20, **kw)
    except requests.RequestException:
        st.session_state["server_ok"] = False
        raise APIError("Cannot reach the InsiderGuard API server. Check that the backend is running.", None)
    st.session_state["server_ok"] = True
    if r.status_code == 401 and st.session_state.get("token"):
        for k in ("token", "user", "permissions", "expires_at"): st.session_state.pop(k, None)
        st.session_state["session_expired"] = True
    if r.status_code >= 400:
        try: msg = r.json().get("error", r.text); det = r.json().get("details")
        except Exception: msg, det = r.text, None
        raise APIError(msg + (" - " + "; ".join(det) if det else ""), r.status_code)
    return r


def get(path, **params): return _request("GET", path, params={k: v for k, v in params.items() if v not in (None, "")}).json()
def post(path, json=None): return _request("POST", path, json=json).json()
def patch(path, json=None): return _request("PATCH", path, json=json).json()
def download(path, json=None, method="POST", **params):
    r = _request(method, path, json=json, params=params or None)
    return r.content, r.headers.get("content-type", "application/octet-stream")


def try_get(path, **params):
    """GET that renders a friendly error instead of raising; returns None on failure."""
    try: return get(path, **params)
    except APIError as e:
        st.error(str(e)); return None
