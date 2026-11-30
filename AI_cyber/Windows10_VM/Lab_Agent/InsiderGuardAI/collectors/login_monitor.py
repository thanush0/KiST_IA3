import json
import platform
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from collectors.common import make_event


import ctypes
from ctypes import wintypes


def close_event_log(handle):
    """Close a Windows Event Log handle using the native Windows API."""
    wevtapi = ctypes.WinDLL("wevtapi.dll")
    close = wevtapi.EvtClose
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    native_handle = int(handle)
    if not close(native_handle):
        raise ctypes.WinError()

class LoginMonitor:
    """Collect privacy-preserving login counts from supported OS event sources."""

    def __init__(self, agent_id, version):
        self.agent_id = agent_id
        self.version = version
        self.offsets = {}
        self.sources = self._sources()
        self.checkpoint_file = Path("data/login_monitor_checkpoint.json")

    def _sources(self):
        if platform.system() == "Linux":
            return [Path("/var/log/auth.log"), Path("/var/log/secure")]
        if platform.system() == "Windows":
            try:
                import win32evtlog
                return ["windows_security_event_log"]
            except ImportError:
                return []
        return []

    def _load_checkpoint(self):
        try:
            return int(json.loads(self.checkpoint_file.read_text()).get("record_id", 0))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return 0

    def _save_checkpoint(self, record_id):
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        temp = self.checkpoint_file.with_suffix(".tmp")
        temp.write_text(json.dumps({"record_id": int(record_id)}))
        temp.replace(self.checkpoint_file)

    def _windows_collect(self):
        import win32evtlog

        counts = {"login_success": 0, "login_failure": 0}
        checkpoint = self._load_checkpoint()
        first_run = checkpoint == 0
        latest_record_id = checkpoint

        # On first run, establish a baseline without counting old events.
        query = "*[System[(EventID=4624 or EventID=4625)]]"
        flags = win32evtlog.EvtQueryChannelPath
        if first_run:
            flags |= win32evtlog.EvtQueryReverseDirection
        else:
            query = (
                "*[System[(EventID=4624 or EventID=4625) "
                f"and (EventRecordID > {checkpoint})]]"
            )

        handle = win32evtlog.EvtQuery("Security", flags, query)

        try:
            while True:
                try:
                    events = win32evtlog.EvtNext(handle, 32, 1000, 0)
                except Exception as exc:
                    # ERROR_NO_MORE_ITEMS means the query has been exhausted.
                    error_code = getattr(exc, "winerror", None)
                    if error_code is None and exc.args:
                        error_code = exc.args[0]
                    if error_code == 259:
                        break
                    raise

                if not events:
                    break

                for event in events:
                    xml_text = win32evtlog.EvtRender(
                        event, win32evtlog.EvtRenderEventXml
                    )
                    root = ET.fromstring(xml_text)

                    event_id = None
                    record_id = None
                    logon_type = None

                    for element in root.iter():
                        tag = element.tag.split("}")[-1]
                        if tag == "EventID" and element.text:
                            event_id = int(element.text)
                        elif tag == "EventRecordID" and element.text:
                            record_id = int(element.text)
                        elif tag == "Data" and element.attrib.get("Name") == "LogonType":
                            if element.text:
                                logon_type = int(element.text)

                    if record_id is not None:
                        latest_record_id = max(latest_record_id, record_id)

                    if logon_type not in (2, 10):
                        continue

                    if first_run:
                        continue

                    if event_id == 4624:
                        counts["login_success"] += 1
                    elif event_id == 4625:
                        counts["login_failure"] += 1

        finally:
            close_event_log(handle)

        if latest_record_id > checkpoint:
            self._save_checkpoint(latest_record_id)

        return counts

    def collect(self):
        counts = {"login_success": 0, "login_failure": 0}
        status = "unsupported"
        supported_count = 0

        if platform.system() == "Windows":
            if self.sources:
                try:
                    counts = self._windows_collect()
                    status = "windows_security_event_log"
                    supported_count = 1
                except Exception:
                    status = "windows_security_event_log_error"

        elif platform.system() == "Linux":
            supported_count = len(self.sources)
            status = "best_effort_os_logs"

            for path in self.sources:
                try:
                    size = path.stat().st_size
                    key = str(path)
                    offset = min(
                        self.offsets.get(key, max(0, size - 65536)), size
                    )
                    with path.open("r", errors="ignore") as file:
                        file.seek(offset)
                        lines = file.readlines()
                        self.offsets[key] = file.tell()

                    for line in lines:
                        low = line.lower()
                        if "accepted password" in low or "session opened" in low:
                            counts["login_success"] += 1
                        elif "failed password" in low or "authentication failure" in low:
                            counts["login_failure"] += 1
                except (OSError, PermissionError):
                    continue

        return make_event(
            self.agent_id,
            self.version,
            "LOGIN_ACTIVITY",
            {
                "interval_counts": counts,
                "source_status": status,
                "supported_source_count": supported_count,
            },
        )





