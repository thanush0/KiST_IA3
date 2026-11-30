import json, os, re, platform
from types import SimpleNamespace as NS
import pytest
from collectors import usb_monitor as um, common
from collectors.login_monitor import LoginMonitor
from collectors.file_monitor import FileMonitor
from collectors.system_monitor import SystemMonitor
from collectors.network_monitor import NetworkMonitor
from collectors.system_activity_monitor import SystemActivityMonitor
from config import Settings

# ---------- USB
def fake_sysfs(tmp, name, usb=False, removable=False):
    base = tmp / "devices" / ("usb1/1-1/host0/target0/block" if usb else "pci0000:00/ata1/block") / "sdb"
    (base / "sdb1").mkdir(parents=True); (base / "removable").write_text("1" if removable else "0")
    cls = tmp / "class_block"; cls.mkdir(exist_ok=True); (cls / "sdb1").symlink_to(base / "sdb1"); return str(cls)

def test_linux_usb_detection_uses_sysfs(tmp_path):
    usb = fake_sysfs(tmp_path / "a", "sdb1", usb=True); (tmp_path / "a").mkdir(exist_ok=True)
    assert um.linux_is_usb_or_removable("/dev/sdb1", usb)
    rem = fake_sysfs(tmp_path / "b", "sdb1", removable=True); assert um.linux_is_usb_or_removable("/dev/sdb1", rem)
    internal = fake_sysfs(tmp_path / "c", "sdb1"); assert not um.linux_is_usb_or_removable("/dev/sdb1", internal)
    assert not um.linux_is_usb_or_removable("/dev/nvme0n1p2", internal)      # unknown device -> not removable

def test_original_name_heuristic_missed_real_usb_drives():
    # the baseline test used "usb"/"removable" in device+opts; a real Linux USB stick looks like this and was never detected
    p = NS(device="/dev/sdb1", opts="rw,nosuid,nodev,relatime,uhelper=udisks2", mountpoint="/media/lab/STICK")
    assert not any(x in (p.device + " " + p.opts).lower() for x in ("usb", "removable"))

def test_windows_and_macos_rules():
    assert um.is_removable_volume(NS(device="E:\\", opts="rw,removable", mountpoint="E:\\"), "Windows")
    assert not um.is_removable_volume(NS(device="C:\\", opts="rw,fixed", mountpoint="C:\\"), "Windows")
    assert um.is_removable_volume(NS(device="/dev/disk4s1", opts="rw", mountpoint="/Volumes/STICK"), "Darwin")
    assert not um.is_removable_volume(NS(device="/dev/disk3s1s1", opts="ro", mountpoint="/"), "Darwin")
    assert not um.is_removable_volume(NS(device="/dev/disk3s5", opts="rw", mountpoint="/System/Volumes/Data"), "Darwin")

def test_usb_monitor_reports_add_and_remove_without_paths(monkeypatch):
    state = {"parts": []}
    monkeypatch.setattr(um.psutil, "disk_partitions", lambda all=False: state["parts"])
    monkeypatch.setattr(um, "is_removable_volume", lambda p, *a, **k: True)
    m = um.USBMonitor("AG_1", "1.0.0")
    state["parts"] = [NS(device="/dev/sdb1", opts="", mountpoint="/home/alice/secret-project-usb")]
    e = m.collect().json_dict(); assert e["metadata"]["connected_count"] == 1 and "alice" not in json.dumps(e)
    state["parts"] = []; assert m.collect().metadata["disconnected_count"] == 1

# ---------- login
def test_login_monitor_counts_without_copying_log_lines(tmp_path):
    log = tmp_path / "auth.log"
    log.write_text("Nov 16 sshd[1]: Failed password for alice from 10.0.0.5\nNov 16 sshd[1]: Failed password for bob from 10.0.0.6\nNov 16 sshd[1]: Accepted password for carol\n")
    m = LoginMonitor("AG_1", "1.0.0"); m.sources = [log]; e = m.collect()
    assert e.metadata["interval_counts"] == {"login_success": 1, "login_failure": 2}
    blob = json.dumps(e.json_dict()); assert "alice" not in blob and "10.0.0" not in blob
    assert m.collect().metadata["interval_counts"] == {"login_success": 0, "login_failure": 0}   # offset advanced: no double counting

def test_login_monitor_reports_unsupported_sources_honestly(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Windows")
    e = LoginMonitor("AG_1", "1.0.0").collect()
    assert e.metadata["supported_source_count"] == 0   # Windows/macOS login auditing is NOT implemented; counts are meaningless zeros

# ---------- user attribution
def test_service_accounts_do_not_masquerade_as_the_user(monkeypatch):
    monkeypatch.setattr(common.getpass, "getuser", lambda: "root")
    import psutil
    monkeypatch.setattr(psutil, "users", lambda: [NS(name="alice")]); assert common.resolve_user() == "alice"
    monkeypatch.setattr(psutil, "users", lambda: [NS(name="alice"), NS(name="bob")]); assert common.resolve_user() is None
    monkeypatch.setattr(psutil, "users", lambda: []); assert common.resolve_user() is None
    monkeypatch.setattr(common.getpass, "getuser", lambda: "SYSTEM"); assert common.resolve_user() is None
    monkeypatch.setattr(common.getpass, "getuser", lambda: "dana"); assert common.resolve_user() == "dana"

def test_user_id_salt_is_configurable_and_changes_pseudonym(monkeypatch):
    monkeypatch.delenv("USER_ID_SALT", raising=False); a = common.pseudonymous_user(name="eve")
    monkeypatch.setenv("USER_ID_SALT", "s3cret"); b = common.pseudonymous_user(name="eve")
    assert a != b and a.startswith("usr_") and "eve" not in b and common.pseudonymous_user(name=None) is None

# ---------- privacy
def test_file_monitoring_disabled_by_default_and_needs_allowlist():
    assert Settings().file_monitor_enabled is False and Settings().file_monitor_paths == ()
    with pytest.raises(ValueError): FileMonitor("a", "1", ()).start()

def test_file_monitor_emits_counts_only_no_names_or_content(tmp_path):
    import time
    fm = FileMonitor("AG_1", "1.0.0", [str(tmp_path)]); fm.start()
    try:
        (tmp_path / "TOP_SECRET_grant_proposal.docx").write_text("confidential body text"); time.sleep(1.5)
        e = fm.collect().json_dict()
    finally: fm.stop()
    blob = json.dumps(e); assert "TOP_SECRET" not in blob and "confidential" not in blob
    assert e["metadata"]["interval_counts"].get("created", 0) >= 1

FORBIDDEN = re.compile(r"password|passwd|keystroke|keylog|screenshot|clipboard|cookie|webcam|microphone|payload|command_line|cmdline|username", re.I)
def test_no_collector_emits_prohibited_data_classes():
    for c in (SystemMonitor("a", "1"), NetworkMonitor("a", "1"), SystemActivityMonitor("a", "1")):
        blob = json.dumps(c.collect().json_dict()["metadata"])
        assert not FORBIDDEN.search(blob), (type(c).__name__, FORBIDDEN.search(blob))

def test_network_stats_are_labelled_host_wide():
    assert NetworkMonitor("a", "1").collect().metadata["attribution"] == "host-wide; not per-user"


def test_pseudonymous_user_none_means_no_attribution(monkeypatch):
    monkeypatch.setattr(common, "resolve_user", lambda: "eve")
    assert common.pseudonymous_user(name=None) is None
    assert common.make_event("AG_1", "1.0.0", "SYSTEM_ACTIVITY", {}).user_id.startswith("usr_")


# ---------- Windows login event monitoring
def _fake_windows_event_api(monkeypatch, query_batches):
    import sys
    from types import ModuleType

    api = ModuleType("win32evtlog")
    api.EvtQueryChannelPath = 1
    api.EvtQueryReverseDirection = 2
    api.EvtRenderEventXml = 1
    api.EvtQuery = lambda channel, flags, query: {
        "batches": query_batches.pop(0),
        "query": query,
    }

    def evt_next(handle, size, timeout, flags):
        batches = handle["batches"]
        if batches:
            return batches.pop(0)
        error = Exception("No more events")
        error.winerror = 259
        raise error

    api.EvtNext = evt_next
    api.EvtRender = lambda event, flags: event
    api.EvtClose = lambda handle: None
    monkeypatch.setitem(sys.modules, "win32evtlog", api)
    monkeypatch.setattr("collectors.login_monitor.platform.system", lambda: "Windows")
    return api


def _windows_xml(record_id, event_id, logon_type, username):
    return f"""<Event><System><EventID>{event_id}</EventID>
    <EventRecordID>{record_id}</EventRecordID></System>
    <EventData><Data Name="LogonType">{logon_type}</Data>
    <Data Name="TargetUserName">{username}</Data></EventData></Event>"""


def test_windows_login_monitor_initializes_cursor_without_old_events(monkeypatch, tmp_path):
    _fake_windows_event_api(monkeypatch, [[[
        _windows_xml(100, 4624, 2, "vboxuser"),
        _windows_xml(101, 4625, 8, "NOUSER"),
    ]]])

    monitor = LoginMonitor("AG_1", "1.0.0", tmp_path / "checkpoint.json")
    event = monitor.collect()

    assert event.metadata["interval_counts"] == {
        "login_success": 0, "login_failure": 0
    }
    assert event.metadata["source_status"] == "windows_security_eventlog_initialized"
    assert event.metadata["attribution"] == "host-wide; not per-user"
    assert monitor._load_checkpoint() == 101


def test_windows_login_monitor_counts_new_events_once_and_excludes_services(monkeypatch, tmp_path):
    _fake_windows_event_api(monkeypatch, [
        # First query establishes the baseline; these old events are not counted.
        [[_windows_xml(100, 4624, 2, "vboxuser")]],
        # Second query contains only events newer than the saved checkpoint.
        [[
            _windows_xml(101, 4624, 2, "vboxuser"),
            _windows_xml(102, 4624, 5, "SYSTEM"),
            _windows_xml(103, 4624, 2, "DWM-1"),
            _windows_xml(104, 4625, 8, "NOUSER"),
        ]],
        # Third query is quiet.
        [[]],
    ])

    monitor = LoginMonitor("AG_1", "1.0.0", tmp_path / "checkpoint.json")
    monitor.collect()

    event = monitor.collect()
    assert event.metadata["interval_counts"] == {
        "login_success": 1, "login_failure": 1
    }
    assert event.metadata["source_status"] == "windows_security_eventlog"

    repeated = monitor.collect()
    assert repeated.metadata["interval_counts"] == {
        "login_success": 0, "login_failure": 0
    }
    assert repeated.metadata["source_status"] == "windows_security_eventlog"


def test_windows_login_monitor_does_not_emit_user_details(monkeypatch, tmp_path):
    _fake_windows_event_api(monkeypatch, [
        [[_windows_xml(10, 4624, 2, "vboxuser")]],
        [[_windows_xml(11, 4624, 2, "vboxuser")]],
    ])

    monitor = LoginMonitor("AG_1", "1.0.0", tmp_path / "checkpoint.json")
    monitor.collect()
    event = monitor.collect()
    blob = json.dumps(event.json_dict()).lower()

    assert "vboxuser" not in blob
    assert "targetusername" not in blob
    assert "logontype" not in blob
