import psutil
from collectors.common import make_event

class NetworkMonitor:
    def __init__(self, agent_id, version):
        self.agent_id, self.version = agent_id, version
        self.previous = psutil.net_io_counters()
    def collect(self):
        current = psutil.net_io_counters()
        sent = max(0, current.bytes_sent-self.previous.bytes_sent)
        recv = max(0, current.bytes_recv-self.previous.bytes_recv)
        self.previous = current
        interfaces = {k: {"is_up": v.isup, "speed_mbps": v.speed} for k,v in psutil.net_if_stats().items()}
        return make_event(self.agent_id, self.version, "NETWORK_ACTIVITY", {
            "interval_upload_bytes": sent, "interval_download_bytes": recv,
            "interfaces": interfaces, "attribution": "host-wide; not per-user"
        })
