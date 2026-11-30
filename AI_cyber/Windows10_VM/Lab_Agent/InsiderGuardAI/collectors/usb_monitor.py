import os, platform
import psutil
from collectors.common import make_event

SYSFS_BLOCK = "/sys/class/block"

def _read(path):
    try:
        with open(path) as f: return f.read().strip()
    except OSError: return None

def linux_is_usb_or_removable(device: str, sysfs: str = SYSFS_BLOCK) -> bool:
    """Linux exposes removability via sysfs; mount options and device names (/dev/sdb1) never contain "usb"."""
    name = os.path.basename(device or "")
    node = os.path.join(sysfs, name)
    if not name or not os.path.exists(node): return False
    real = os.path.realpath(node)
    if "/usb" in real: return True                                   # sits on a USB bus (e.g. USB flash drive / disk)
    for d in (real, os.path.dirname(real)):                          # partition -> parent disk
        if _read(os.path.join(d, "removable")) == "1": return True
    return False

def is_removable_volume(p, system: str | None = None, sysfs: str = SYSFS_BLOCK) -> bool:
    system = system or platform.system()
    device, opts, mount = (p.device or ""), (p.opts or "").lower(), (p.mountpoint or "")
    if system == "Windows": return "removable" in opts or "cdrom" in opts   # psutil marks removable drives in opts
    if system == "Linux": return linux_is_usb_or_removable(device, sysfs)
    if system == "Darwin": return device.startswith("/dev/disk") and mount.startswith("/Volumes/")  # internal volumes mount elsewhere
    return False

class USBMonitor:
    """Detects mounted removable-volume additions/removals only; never inspects drive contents.
    This is mount polling, not USB device enumeration: devices that are plugged in but not mounted are not seen."""
    def __init__(self, agent_id, version):
        self.agent_id,self.version=agent_id,version
        self.previous=self._mounts()
    def _mounts(self):
        result={}
        for p in psutil.disk_partitions(all=False):
            if is_removable_volume(p): result[p.mountpoint]={"device_category":"mounted_removable_volume"}
        return result
    def collect(self):
        current=self._mounts()
        added=sorted(set(current)-set(self.previous)); removed=sorted(set(self.previous)-set(current))
        self.previous=current
        # Mount paths are omitted to avoid disclosing user directory names.
        return make_event(self.agent_id,self.version,"USB_ACTIVITY",{
            "connected_count":len(added),"disconnected_count":len(removed),
            "events":[{"event_type":"USB_CONNECTED"} for _ in added]+[{"event_type":"USB_DISCONNECTED"} for _ in removed]})
