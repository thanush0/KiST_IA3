import re
ID = re.compile(r"^[A-Za-z0-9_.\-]{2,60}$")
def valid_id(v: str) -> bool: return bool(ID.match(v or ""))
