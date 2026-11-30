import json
from datetime import datetime, timezone

import streamlit as st
import extra_streamlit_components as stx

from services import api_client as api


_COOKIE_NAME = "insiderguard_session"
_COOKIE_MANAGER = None


def _cookies():
    """Reuse one cookie manager during this Streamlit server process."""
    global _COOKIE_MANAGER
    if _COOKIE_MANAGER is None:
        _COOKIE_MANAGER = stx.CookieManager(key="insiderguard_cookie_manager")
    return _COOKIE_MANAGER


def _parse_expiry(value):
    if not value:
        raise ValueError("Session expiry is missing.")
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clear_session(delete_cookie=True):
    for key in ("token", "user", "permissions", "expires_at"):
        st.session_state.pop(key, None)

    if delete_cookie:
        try:
            _cookies().delete(_COOKIE_NAME)
        except Exception:
            pass


def _save_cookie():
    expiry = _parse_expiry(st.session_state["expires_at"])
    payload = {
        "token": st.session_state["token"],
        "user": st.session_state["user"],
        "permissions": st.session_state["permissions"],
        "expires_at": st.session_state["expires_at"],
    }
    _cookies().set(
        cookie=_COOKIE_NAME,
        val=json.dumps(payload, separators=(",", ":")),
        path="/",
        expires_at=expiry,
        same_site="strict",
    )


def login(email: str, password: str):
    data = api.post("/auth/login", {"email": email, "password": password})

    st.session_state.update(
        token=data["access_token"],
        user=data["user"],
        permissions=data["permissions"],
        expires_at=data["expires_at"],
    )
    st.session_state.pop("session_expired", None)

    try:
        _save_cookie()
    except Exception:
        _clear_session(delete_cookie=True)
        raise


def logout():
    try:
        api.post("/auth/logout")
    except api.APIError:
        pass
    finally:
        _clear_session(delete_cookie=True)


def is_logged_in() -> bool:
    # First use the current Streamlit session.
    if st.session_state.get("token"):
        try:
            expiry = _parse_expiry(st.session_state.get("expires_at"))
        except (ValueError, TypeError):
            _clear_session()
            st.session_state["session_expired"] = True
            return False

        if datetime.now(timezone.utc) >= expiry:
            _clear_session()
            st.session_state["session_expired"] = True
            return False

        return True

    # Restore the session from the browser cookie after a page refresh.
    try:
        raw_cookie = _cookies().get(cookie=_COOKIE_NAME)
    except Exception:
        return False

    if not raw_cookie:
        return False

    try:
        saved = json.loads(raw_cookie)
        token = saved["token"]
        user = saved["user"]
        permissions = saved["permissions"]
        expires_at = saved["expires_at"]

        if not isinstance(token, str) or not token:
            raise ValueError("Invalid session token.")
        if not isinstance(user, dict) or not isinstance(permissions, list):
            raise ValueError("Invalid session data.")

        expiry = _parse_expiry(expires_at)
        if datetime.now(timezone.utc) >= expiry:
            _clear_session()
            st.session_state["session_expired"] = True
            return False

        st.session_state.update(
            token=token,
            user=user,
            permissions=permissions,
            expires_at=expires_at,
        )

        # Confirm that the saved token is still accepted by the backend.
        api.get("/system/status")
        st.session_state.pop("session_expired", None)
        return True

    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        _clear_session()
        st.session_state["session_expired"] = True
        return False
    except api.APIError as error:
        _clear_session(delete_cookie=(error.status == 401))
        if error.status == 401:
            st.session_state["session_expired"] = True
        return False


def can(perm: str) -> bool:
    return perm in st.session_state.get("permissions", [])
