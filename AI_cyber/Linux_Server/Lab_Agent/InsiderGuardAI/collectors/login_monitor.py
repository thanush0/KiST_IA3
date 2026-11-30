import json
import platform
import xml.etree.ElementTree as ET
from pathlib import Path

from collectors.common import make_event


class LoginMonitor:
    """Collect privacy-preserving login counts without retaining user details."""

    WINDOWS_LOGON_TYPES = {2, 7, 10, 11}
    SERVICE_NAMES = {
        "", "SYSTEM", "LOCAL SERVICE", "NETWORK SERVICE",
        "ANONYMOUS LOGON",
    }

    def __init__(self, agent_id, version, checkpoint_path=None):
        self.agent_id = agent_id
        self.version = version
        self.offsets = {}
        self.sources = self._sources()
        self.checkpoint_file = Path(
            checkpoint_path or "data/login_monitor_checkpoint.json"
        )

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
            data = json.loads(self.checkpoint_file.read_text())
            return int(data.get("record_id", 0))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return 0

    def _save_checkpoint(self, record_id):
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        temp = self.checkpoint_file.with_suffix(".tmp")
        temp.write_text(json.dumps({"record_id": int(record_id)}))
        temp.replace(self.checkpoint_file)

    @classmethod
    def _is_service_account(cls, username):
        user = (username or "").strip().upper()
        return (
            user in cls.SERVICE_NAMES
            or user.startswith("DWM-")
            or user.startswith("UMFD-")
            or user.endswith("$")
        )

    @staticmethod
    def _event_fields(xml_text):
        root = ET.fromstring(xml_text)
        fields = {}
        for element in root.iter():
            tag = element.tag.split("}")[-1]
            if tag == "EventID" and element.text:
                fields["event_id"] = int(element.text)
            elif tag == "EventRecordID" and element.text:
                fields["record_id"] = int(element.text)
            elif tag == "Data":
                name = element.attrib.get("Name")
                if name and element.text is not None:
                    fields[name] = element.text
        return fields

    def _windows_collect(self):
        import win32evtlog

        counts = {"login_success": 0, "login_failure": 0}
        checkpoint = self._load_checkpoint()
        first_run = checkpoint == 0
        latest_record_id = checkpoint

        query = "*[System[(EventID=4624 or EventID=4625)]]"
        flags = win32evtlog.EvtQueryChannelPath

        if first_run:
            # The newest matching event establishes the initial baseline.
            flags |= win32evtlog.EvtQueryReverseDirection
        else:
            query = (
                "*[System[(EventID=4624 or EventID=4625) "
                f"and (EventRecordID > {checkpoint})]]"
            )

        query_handle = win32evtlog.EvtQuery("Security", flags, query)
        try:
            while True:
                try:
                    events = win32evtlog.EvtNext(query_handle, 32, 1000, 0)
                except Exception as exc:
                    error_code = getattr(exc, "winerror", None)
                    if error_code is None and exc.args:
                        error_code = exc.args[0]
                    if error_code == 259:
                        break
                    raise

                if not events:
                    break

                for event_handle in events:
                    try:
                        xml_text = win32evtlog.EvtRender(
                            event_handle, win32evtlog.EvtRenderEventXml
                        )
                        fields = self._event_fields(xml_text)
                        record_id = fields.get("record_id")
                        event_id = fields.get("event_id")

                        if record_id is None:
                            continue

                        latest_record_id = max(
                            latest_record_id, int(record_id)
                        )

                        if first_run:
                            continue

                        username = fields.get("TargetUserName", "")
                        if self._is_service_account(username):
                            continue

                        if event_id == 4624:
                            try:
                                logon_type = int(fields.get("LogonType", ""))
                            except (ValueError, TypeError):
                                continue
                            if logon_type in self.WINDOWS_LOGON_TYPES:
                                counts["login_success"] += 1
                        elif event_id == 4625:
                            counts["login_failure"] += 1
                    finally:
                        win32evtlog.EvtClose(event_handle)

        finally:
            win32evtlog.EvtClose(query_handle)

        if latest_record_id > checkpoint:
            self._save_checkpoint(latest_record_id)

        self._windows_first_run = first_run
        return counts

    def _windows_event(self):
        try:
            counts = self._windows_collect()
            status = (
                "windows_security_eventlog_initialized"
                if self._windows_first_run
                else "windows_security_eventlog"
            )
            return make_event(
                self.agent_id, self.version, "LOGIN_ACTIVITY",
                {
                    "interval_counts": counts,
                    "source_status": status,
                    "supported_source_count": 1,
                    "attribution": "host-wide; not per-user",
                },
            )
        except Exception:
            return make_event(
                self.agent_id, self.version, "LOGIN_ACTIVITY",
                {
                    "interval_counts": {
                        "login_success": 0, "login_failure": 0
                    },
                    "source_status": "windows_security_eventlog_unavailable",
                    "supported_source_count": 0,
                    "attribution": "host-wide; not per-user",
                },
            )

    def collect(self):
        if platform.system() == "Windows":
            if not self.sources:
                return make_event(
                    self.agent_id, self.version, "LOGIN_ACTIVITY",
                    {
                        "interval_counts": {
                            "login_success": 0, "login_failure": 0
                        },
                        "source_status": "windows_security_eventlog_unavailable",
                        "supported_source_count": 0,
                        "attribution": "host-wide; not per-user",
                    },
                )
            return self._windows_event()

        counts = {"login_success": 0, "login_failure": 0}
        for path in self.sources:
            try:
                size = path.stat().st_size
                offset = min(
                    self.offsets.get(str(path), max(0, size - 65536)), size
                )
                with path.open("r", errors="ignore") as file:
                    file.seek(offset)
                    lines = file.readlines()
                    self.offsets[str(path)] = file.tell()

                for line in lines:
                    low = line.lower()
                    if "accepted password" in low or "session opened" in low:
                        counts["login_success"] += 1
                    elif "failed password" in low or "authentication failure" in low:
                        counts["login_failure"] += 1
            except (OSError, PermissionError):
                continue

        return make_event(
            self.agent_id, self.version, "LOGIN_ACTIVITY",
            {
                "interval_counts": counts,
                "source_status": "best_effort_os_logs",
                "supported_source_count": len(self.sources),
            },
        )
