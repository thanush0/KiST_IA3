from datetime import datetime, timezone
import streamlit as st
from services import api_client as api


def login(email: str, password: str):
    d = api.post("/auth/login", {"email": email, "password": password})
    st.session_state.update(token=d["access_token"], user=d["user"], permissions=d["permissions"], expires_at=d["expires_at"])
    st.session_state.pop("session_expired", None)


def logout():
    try: api.post("/auth/logout")
    except api.APIError: pass
    for k in ("token", "user", "permissions", "expires_at"): st.session_state.pop(k, None)


def is_logged_in() -> bool:
    if not st.session_state.get("token"): return False
    exp = datetime.fromisoformat(st.session_state["expires_at"].rstrip("Z")).replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) >= exp:  # automatic logout on token expiry
        for k in ("token", "user", "permissions", "expires_at"): st.session_state.pop(k, None)
        st.session_state["session_expired"] = True
        return False
    return True


def can(perm: str) -> bool:
    return perm in st.session_state.get("permissions", [])
