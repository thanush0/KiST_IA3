import psutil
from collectors.common import make_event

class SystemActivityMonitor:
    def __init__(self, agent_id, version): self.agent_id, self.version = agent_id, version
    def collect(self):
        # Deliberately exclude command lines, environment variables, and process owners.
        categories = {}
        for p in psutil.process_iter(["name", "status"]):
            try:
                name = (p.info.get("name") or "").lower()
                category = "browser" if any(x in name for x in ("chrome","firefox","safari","edge")) else "other"
                categories[category] = categories.get(category, 0) + 1
            except (psutil.NoSuchProcess, psutil.AccessDenied): pass
        return make_event(self.agent_id, self.version, "SYSTEM_ACTIVITY", {
            "process_count": sum(categories.values()), "application_category_counts": categories
        })
