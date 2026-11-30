import platform, socket, psutil, time
def heartbeat_payload(agent_id, version, last_success=None):
    return {"agent_id":agent_id,"computer_id":socket.gethostname(),"agent_version":version,
            "operating_system":platform.platform(),"agent_status":"running",
            "last_successful_transmission":last_success,"cpu_percent":psutil.cpu_percent(),
            "memory_percent":psutil.virtual_memory().percent,"timestamp":time.time()}
