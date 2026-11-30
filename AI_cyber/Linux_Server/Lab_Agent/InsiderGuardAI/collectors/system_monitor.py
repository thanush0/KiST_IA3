import platform, socket, time, psutil
from collectors.common import make_event

class SystemMonitor:
    def __init__(self, agent_id, version): self.agent_id, self.version = agent_id, version
    def collect(self):
        vm = psutil.virtual_memory(); du = psutil.disk_usage("/")
        boot = psutil.boot_time()
        return make_event(self.agent_id, self.version, "SYSTEM_HEALTH", {
            "hostname": socket.gethostname(), "os": platform.system(), "os_release": platform.release(),
            "os_version": platform.version(), "architecture": platform.machine(),
            "cpu_percent": psutil.cpu_percent(interval=0.2), "memory_percent": vm.percent,
            "disk_root_percent": du.percent, "process_count": len(psutil.pids()),
            "system_uptime_seconds": max(0, int(time.time()-boot)),
            "network_bytes_sent_total": psutil.net_io_counters().bytes_sent,
            "network_bytes_recv_total": psutil.net_io_counters().bytes_recv
        })
