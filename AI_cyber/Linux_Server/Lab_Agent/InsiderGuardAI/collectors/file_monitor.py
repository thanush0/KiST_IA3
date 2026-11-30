from pathlib import Path
from collections import Counter
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError:  # standard-library fallback for restricted/offline installations
    import threading
    import time

    class FileSystemEventHandler:
        pass

    class _Event:
        def __init__(self, path, is_directory=False):
            self.src_path, self.is_directory = str(path), is_directory

    class Observer:
        """Small polling observer fallback; emits metadata-only events to the same handler API."""
        def __init__(self):
            self._watches = []
            self._stop = threading.Event()
            self._thread = None

        def schedule(self, handler, path, recursive=True):
            self._watches.append((handler, Path(path), recursive))

        @staticmethod
        def _snapshot(root, recursive):
            result = {}
            paths = root.rglob("*") if recursive else root.glob("*")
            for item in paths:
                try:
                    if item.is_file():
                        st = item.stat()
                        result[str(item)] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    continue
            return result

        def _run(self, previous):
            while not self._stop.wait(0.25):
                for index, (handler, root, recursive, old) in enumerate(previous):
                    new = self._snapshot(root, recursive)
                    for path in new.keys() - old.keys(): handler.on_created(_Event(path))
                    for path in old.keys() - new.keys(): handler.on_deleted(_Event(path))
                    for path in new.keys() & old.keys():
                        if new[path] != old[path]: handler.on_modified(_Event(path))
                    previous[index] = (handler, root, recursive, new)

        def start(self):
            # Take the baseline synchronously so a file created immediately after start() is detected.
            previous = [(h, root, recursive, self._snapshot(root, recursive)) for h, root, recursive in self._watches]
            self._thread = threading.Thread(target=self._run, args=(previous,), name="ig-file-monitor", daemon=True)
            self._thread.start()

        def stop(self):
            self._stop.set()

        def join(self, timeout=None):
            if self._thread: self._thread.join(timeout)
from collectors.common import make_event
import logging

class _Handler(FileSystemEventHandler):
    def __init__(self, counts, excluded):
        self.counts, self.excluded = counts, [str(Path(x).resolve()) for x in excluded]
    def _allowed(self, path):
        try: p = str(Path(path).resolve())
        except Exception: return False
        return not any(p == x or p.startswith(x + str(Path("/"))) for x in self.excluded)
    def on_created(self,e):
        if not e.is_directory and self._allowed(e.src_path): self.counts["created"] += 1
    def on_modified(self,e):
        if not e.is_directory and self._allowed(e.src_path): self.counts["modified"] += 1
    def on_deleted(self,e):
        if not e.is_directory and self._allowed(e.src_path): self.counts["deleted"] += 1

class FileMonitor:
    def __init__(self, agent_id, version, paths, excluded=()):
        self.agent_id,self.version,self.paths,self.excluded=agent_id,version,paths,excluded
        self.counts=Counter(); self.observer=None
    def start(self):
        if not self.paths: raise ValueError("file monitoring enabled but no approved paths configured")
        self.observer=Observer(); handler=_Handler(self.counts,self.excluded)
        for path in self.paths:
            p=Path(path).expanduser().resolve()
            if not p.is_dir(): logging.warning("Skipping unavailable approved directory: %s", p); continue
            self.observer.schedule(handler,str(p),recursive=True)
        self.observer.start()
    def collect(self):
        snapshot=dict(self.counts); self.counts.clear()
        return make_event(self.agent_id,self.version,"FILE_ACTIVITY",{
            "interval_counts":snapshot,"scope":"configured allowlisted directories; filenames and contents excluded"})
    def stop(self):
        if self.observer: self.observer.stop(); self.observer.join(timeout=5)
