import getpass, hashlib, os, platform, socket
from datetime import datetime, timezone
from events.event_schema import ActivityEvent

DEFAULT_SALT = "local-installation"
# Accounts a service normally runs as. Their name says nothing about who is sitting at the computer.
_SERVICE_ACCOUNTS = {"root", "system", "insiderguard", "daemon", "nobody", "_insiderguard"}

def _salt() -> str:
    return os.getenv("USER_ID_SALT", "") or DEFAULT_SALT

def using_default_salt() -> bool:
    return _salt() == DEFAULT_SALT

def resolve_user() -> str | None:
    """OS account to attribute activity to.
    The process account is used when the agent runs interactively. When it runs as a service account (root, SYSTEM,
    a dedicated service user) that name is meaningless, so the interactively logged-in user is used only if exactly one
    distinct user is logged in; otherwise None is returned and the event is NOT attributed to any user."""
    name = getpass.getuser()
    low = name.lower().split("\\")[-1]
    if low not in _SERVICE_ACCOUNTS and not low.endswith("$"):
        return name
    try:
        import psutil
        users = {u.name for u in psutil.users() if u.name and u.name.lower().split("\\")[-1] not in _SERVICE_ACCOUNTS}
    except Exception:
        users = set()
    return next(iter(users)) if len(users) == 1 else None

def pseudonymous_user(salt: str | None = None, name: str | None = None) -> str | None:
    # None means "no user attribution". Callers that want the current OS user
    # must resolve it explicitly; this avoids turning an unavailable identity
    # into the account running the test/service.
    if name is None: return None
    raw = f"{salt or _salt()}:{name}".encode()
    return "usr_" + hashlib.sha256(raw).hexdigest()[:16]

def make_event(agent_id, version, event_type, metadata, salt=None):
    return ActivityEvent(agent_id=agent_id or "UNENROLLED", computer_id=socket.gethostname(),
        user_id=pseudonymous_user(salt, resolve_user()), event_type=event_type, metadata=metadata, agent_version=version)

def utc_now():
    return datetime.now(timezone.utc).isoformat()
