import json, sqlite3, threading
from pathlib import Path
from datetime import datetime, timezone

class LocalQueue:
    def __init__(self, path: Path, max_events: int = 50000):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_events = max_events; self.lock = threading.Lock()
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS events(
                event_id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, last_error TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_events_status_created ON events(status, created_at)")
        try: self.path.chmod(0o600)   # event metadata is not for other local users (no-op on Windows)
        except OSError: pass
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA synchronous=FULL")
        return db
    def enqueue(self, event):
        payload = event.json_dict() if hasattr(event, "json_dict") else event
        with self.lock, self._connect() as db:
            count = db.execute("SELECT COUNT(*) FROM events WHERE status='pending'").fetchone()[0]
            if count >= self.max_events: raise RuntimeError("event queue limit reached; pending data retained")
            db.execute("INSERT OR IGNORE INTO events(event_id,payload,status,created_at) VALUES(?,?,?,?)",
                       (payload["event_id"], json.dumps(payload), "pending", datetime.now(timezone.utc).isoformat()))
    def pending(self, limit=100):
        with self._connect() as db:
            rows = db.execute("SELECT event_id,payload FROM events WHERE status='pending' ORDER BY created_at LIMIT ?", (limit,)).fetchall()
        return [(eid, json.loads(payload)) for eid,payload in rows]
    def acknowledge(self, event_ids):
        if not event_ids: return
        with self.lock, self._connect() as db:
            db.executemany("UPDATE events SET status='sent' WHERE event_id=?", [(x,) for x in event_ids])
    def reject(self, event_id, error):
        """Quarantine an event the server permanently refused (4xx): it stops blocking the queue but is kept for review."""
        with self.lock, self._connect() as db:
            db.execute("UPDATE events SET status='rejected',attempts=attempts+1,last_error=? WHERE event_id=?", (str(error)[:300], event_id))
    def rejected_count(self):
        with self._connect() as db: return db.execute("SELECT COUNT(*) FROM events WHERE status='rejected'").fetchone()[0]
    def fail(self, event_ids, error):
        with self.lock, self._connect() as db:
            db.executemany("UPDATE events SET attempts=attempts+1,last_error=? WHERE event_id=?", [(str(error)[:300], x) for x in event_ids])
    def pending_count(self):
        with self._connect() as db: return db.execute("SELECT COUNT(*) FROM events WHERE status='pending'").fetchone()[0]
    def prune_sent(self, keep_days=14):
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM events WHERE status IN ('sent','rejected') AND created_at < datetime('now', ?)", (f"-{keep_days} days",))
