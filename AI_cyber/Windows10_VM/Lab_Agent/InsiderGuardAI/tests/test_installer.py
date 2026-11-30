import plistlib, importlib.util, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("installer", ROOT / "install.py"); inst = importlib.util.module_from_spec(spec); spec.loader.exec_module(inst)

def test_windows_launcher_has_real_line_breaks_and_correct_command():
    s = inst.windows_launcher(r"C:\Program Files\InsiderGuard\LabAgent", r"C:\Program Files\InsiderGuard\LabAgent\.venv\Scripts\python.exe")
    lines = s.split("\r\n")
    assert lines[0] == "@echo off" and lines[1].startswith('cd /d "') and "main.py" in lines[2]
    assert "\\r\\n" not in s    # the original wrote the literal characters \r\n

def test_linux_unit_is_hardened_and_uses_unprivileged_user():
    u = inst.linux_unit("/opt/x", "/opt/x/.env", "/opt/x/.venv/bin/python")
    for needle in ("User=insiderguard", "NoNewPrivileges=true", "ProtectSystem=full", "ReadWritePaths=/opt/x/data /opt/x/logs", "ExecStart=/opt/x/.venv/bin/python /opt/x/main.py"):
        assert needle in u
    assert "User=root" not in u

def test_macos_plist_is_valid_and_label_matches_uninstaller():
    d = plistlib.loads(inst.macos_plist("/opt/x", "/opt/x/.venv/bin/python").encode())
    assert d["Label"] == "com.insiderguard.labagent" and d["ProgramArguments"][-1] == "/opt/x/main.py"
    assert "com.insiderguard.labagent" in (ROOT / "uninstall.py").read_text() and "com.insiderguard.labagent" in (ROOT / "scripts/uninstall_macos.sh").read_text()
    shipped = plistlib.loads((ROOT / "service/com.insiderguard.labagent.plist").read_bytes()); assert shipped["Label"] == "com.insiderguard.labagent"

def test_write_env_keeps_secrets_private_and_skips_none(tmp_path):
    p = tmp_path / ".env"; inst.write_env(p, {"AGENT_TOKEN": "tok", "ENROLLMENT_CODE": None, "A": 1})
    assert "ENROLLMENT_CODE" not in p.read_text() and "AGENT_TOKEN=tok" in p.read_text()
    import os, stat
    if os.name == "posix": assert stat.S_IMODE(p.stat().st_mode) == 0o600
