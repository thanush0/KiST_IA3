"""Runs the REAL lab Agent class to deliver clearly-synthetic test events. Usage: agent_synthetic.py <lab_dir>"""
import sys; sys.path.insert(0, sys.argv[1])
from agent import Agent
from collectors.common import make_event
a = Agent()
assert a.enroll(), "enrollment failed"
ev = make_event(a.agent_id, "1.0.0", "LOGIN_ACTIVITY",
                {"interval_counts": {"login_success": 0, "login_failure": 6}, "source_status": "synthetic_test_data", "supported_source_count": 1})
ev.user_id = "usr_synthetic01"
a._enqueue(ev); a.collect_once()
print("pending_after_delivery=%d rejected=%d agent_id=%s" % (a.queue.pending_count(), a.queue.rejected_count(), a.agent_id))
