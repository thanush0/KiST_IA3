#!/usr/bin/env python3
import argparse, platform, subprocess, shutil
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument("--target"); p.add_argument("--delete-local-data",action="store_true"); a=p.parse_args()
osn=platform.system()
if osn=="Linux":
    subprocess.run(["systemctl","disable","--now","insiderguard"],check=False)
    Path("/etc/systemd/system/insiderguard.service").unlink(missing_ok=True); subprocess.run(["systemctl","daemon-reload"],check=False)
elif osn=="Darwin":
    subprocess.run(["launchctl","bootout","system","/Library/LaunchDaemons/com.insiderguard.labagent.plist"],check=False)
    Path("/Library/LaunchDaemons/com.insiderguard.labagent.plist").unlink(missing_ok=True)
elif osn=="Windows":
    subprocess.run(["schtasks","/End","/TN","InsiderGuardLabAgent"],check=False)
    subprocess.run(["schtasks","/Delete","/TN","InsiderGuardLabAgent","/F"],check=False)
defaults={"Windows":Path(__import__("os").environ.get("ProgramFiles",r"C:\Program Files"))/"InsiderGuard"/"LabAgent","Linux":Path("/opt/insiderguard_lab_agent"),"Darwin":Path("/opt/insiderguard_lab_agent")}
target=Path(a.target) if a.target else defaults.get(osn)
if target and target.exists() and (a.delete_local_data or input(f"Remove {target}? [y/N]: ").lower()=="y"): shutil.rmtree(target)
print("Auto-start removed. Retained logs/data should be handled under your retention policy.")
