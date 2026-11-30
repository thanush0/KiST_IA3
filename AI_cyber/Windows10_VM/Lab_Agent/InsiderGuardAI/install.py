#!/usr/bin/env python3
import argparse, getpass, os, platform, shutil, subprocess, sys, venv
from pathlib import Path
from urllib.parse import urlparse

SRC=Path(__file__).resolve().parent
def run(cmd, check=True):
    print("+", " ".join(map(str,cmd)))
    return subprocess.run(cmd,check=check)
def ask(label, default=""):
    v=input(f"{label} [{default}]: ").strip()
    return v or default
def write_env(path, values):
    path.parent.mkdir(parents=True,exist_ok=True)
    old={}
    if path.exists():
        for line in path.read_text(errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k,v=line.split("=",1); old[k]=v
    old.update({k:str(v) for k,v in values.items() if v is not None})
    path.write_text("# InsiderGuard AI protected configuration\n"+"".join(f"{k}={v}\n" for k,v in old.items()))
    try: path.chmod(0o600)
    except OSError: pass
def windows_launcher(target, py):
    """Content of run_agent.cmd. (The original wrote the two characters backslash+r+backslash+n instead of line breaks,
    producing a one-line, non-functional batch file.)"""
    return "\r\n".join(["@echo off", f'cd /d "{target}"', f'"{py}" "{Path(target) / "main.py"}"', ""])
def linux_unit(target, env_path, py):
    return ("[Unit]\nDescription=InsiderGuard AI Lab Agent\nAfter=network-online.target\nWants=network-online.target\n"
            "[Service]\nType=simple\nUser=insiderguard\nGroup=insiderguard\nWorkingDirectory="+str(target)+"\nEnvironmentFile="+str(env_path)+
            "\nExecStart="+str(py)+" "+str(Path(target)/"main.py")+"\nRestart=on-failure\nRestartSec=10\nNoNewPrivileges=true\nPrivateTmp=true\n"
            "ProtectSystem=full\nProtectHome=true\nReadWritePaths="+str(Path(target)/"data")+" "+str(Path(target)/"logs")+"\n[Install]\nWantedBy=multi-user.target\n")
def macos_plist(target, py):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>com.insiderguard.labagent</string>'
            '<key>ProgramArguments</key><array><string>'+str(py)+'</string><string>'+str(Path(target)/"main.py")+'</string></array>'
            '<key>WorkingDirectory</key><string>'+str(target)+'</string><key>RunAtLoad</key><true/><key>KeepAlive</key><true/>'
            '<key>StandardOutPath</key><string>'+str(Path(target)/"logs"/"agent.out.log")+'</string>'
            '<key>StandardErrorPath</key><string>'+str(Path(target)/"logs"/"agent.err.log")+'</string></dict></plist>')
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--target")
    ap.add_argument("--no-service",action="store_true")
    args=ap.parse_args()
    osn=platform.system()
    if osn not in ("Windows","Linux","Darwin"): raise SystemExit("Unsupported OS")
    defaults={"Windows":Path(os.environ.get("ProgramFiles",r"C:\\Program Files"))/"InsiderGuard"/"LabAgent",
              "Linux":Path("/opt/insiderguard_lab_agent"),"Darwin":Path("/opt/insiderguard_lab_agent")}
    target=Path(args.target).expanduser().resolve() if args.target else defaults[osn]
    if osn in ("Linux","Darwin") and os.geteuid()!=0 and not args.target:
        raise SystemExit("Run with sudo for system-wide install, or use --target in a writable directory.")
    print(f"InsiderGuard AI Universal Installer â€” {osn} {platform.release()}")
    server=ask("Central Server HTTPS URL",os.getenv("CENTRAL_SERVER_URL","https://central.example.edu"))
    if urlparse(server).scheme not in ('http', 'https') or not urlparse(server).netloc: raise SystemExit('A valid HTTP or HTTPS URL is required.')
    agent_id=ask("Pre-enrolled Agent ID (blank for server enrollment)",os.getenv("AGENT_ID",""))
    token=getpass.getpass("Agent token (blank if enrollment provides one): ")
    enroll_code="" if agent_id else getpass.getpass("Enrollment code issued by your administrator (blank if the server does not require one): ")
    salt=os.getenv("USER_ID_SALT","") or ask("USER_ID_SALT shared by all lab computers (blank = generate a random one for this computer)","")
    if not salt:
        import secrets; salt=secrets.token_hex(16)
        print("Generated a random USER_ID_SALT for this computer. Use the same value on every lab computer if user pseudonyms must match across computers.")
    file_enabled="false"; paths=""
    if input("Enable file metadata monitoring for approved directories? [y/N]: ").strip().lower()=="y":
        file_enabled="true"; paths=ask("Comma-separated approved lab directories (avoid personal folders)")
    target.mkdir(parents=True,exist_ok=True)
    ignored={".venv","__pycache__",".pytest_cache",".git","data","logs",".env"}
    for item in SRC.iterdir():
        if item.name in ignored or item.name in {"install.py","uninstall.py"}: continue
        dest=target/item.name
        if item.is_dir(): shutil.copytree(item,dest,dirs_exist_ok=True,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        elif item.is_file(): shutil.copy2(item,dest)
    (target/"data").mkdir(exist_ok=True); (target/"logs").mkdir(exist_ok=True)
    venv_dir=target/".venv"; venv.EnvBuilder(with_pip=True).create(venv_dir)
    py=venv_dir/("Scripts/python.exe" if osn=="Windows" else "bin/python")
    run([str(py),"-m","pip","install","--upgrade","pip"])
    run([str(py),"-m","pip","install","-r",str(target/"requirements.txt")])
    values={"CENTRAL_SERVER_URL":server,"AGENT_ID":agent_id,"AGENT_TOKEN":token,
        "FILE_MONITOR_ENABLED":file_enabled,"FILE_MONITOR_PATHS":paths,
        "QUEUE_DB_PATH":str(target/"data"/"events.sqlite3"),"LOG_PATH":str(target/"logs"/"agent.log"),
        "ENROLLMENT_CODE":enroll_code or None,"USER_ID_SALT":salt,"TLS_VERIFY":"true"}
    write_env(target/".env",values)
    env_path=target/".env"
    if osn=="Linux":
        if args.no_service:
            print("--no-service: no system user, systemd unit or other system file was created or modified.")
        else:
            subprocess.run(["useradd","--system","--home",str(target/"data"),"--shell","/usr/sbin/nologin","insiderguard"],check=False)
            Path("/etc/systemd/system/insiderguard.service").write_text(linux_unit(target,env_path,py))
            subprocess.run(["chown","-R","insiderguard:insiderguard",str(target/"data"),str(target/"logs")],check=False)
            subprocess.run(["chgrp","insiderguard",str(env_path)],check=False)
            env_path.chmod(0o640)
            run(["systemctl","daemon-reload"]); run(["systemctl","enable","--now","insiderguard"])
    elif osn=="Darwin":
        if not args.no_service:
            plist=Path("/Library/LaunchDaemons/com.insiderguard.labagent.plist")
            plist.write_text(macos_plist(target,py)); plist.chmod(0o644)
            run(["launchctl","bootstrap","system",str(plist)])
    elif osn=="Windows":
        launcher=target/"run_agent.cmd"
        launcher.write_bytes(windows_launcher(target,py).encode("utf-8"))
        action=f'"{launcher}"'
        if not args.no_service:
            run(["schtasks","/Create","/TN","InsiderGuardLabAgent","/SC","ONSTART","/RU","SYSTEM","/TR",action,"/F"])
            run(["schtasks","/Run","/TN","InsiderGuardLabAgent"])
    print("Install completed. Directory:",target)
    print("First launch attempts server enrollment if Agent ID is blank. Server API must support /api/v1/agents/register.")
    print("File monitoring is off unless explicitly enabled. OS audit policies are not changed.")
if __name__=="__main__": main()


