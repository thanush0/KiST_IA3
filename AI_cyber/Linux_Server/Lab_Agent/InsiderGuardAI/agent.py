import logging, platform, socket, time, threading, json, os
import httpx
from config import settings
from collectors.system_monitor import SystemMonitor
from collectors.network_monitor import NetworkMonitor
from collectors.system_activity_monitor import SystemActivityMonitor
from collectors.login_monitor import LoginMonitor
from collectors.usb_monitor import USBMonitor
from collectors.file_monitor import FileMonitor
from collectors.common import using_default_salt
from events.event_validator import validate_event
from storage.local_queue import LocalQueue
from communication.server_client import ServerClient
from communication.heartbeat import heartbeat_payload

PERMANENT_REJECTION = {400, 403, 413, 422}   # the server will never accept this payload as sent

class Agent:
    def __init__(self):
        settings.log_path.parent.mkdir(parents=True,exist_ok=True)
        logging.basicConfig(filename=settings.log_path,level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s")
        self.queue=LocalQueue(settings.queue_path,settings.max_queue_events)
        self.client=ServerClient(settings.server_url,settings.agent_token,settings.tls_verify,settings.request_timeout,settings.enrollment_code)
        self.agent_id=settings.agent_id
        self.credentials_path=settings.queue_path.parent/"agent_credentials.json"
        self._load_credentials()
        self.collectors=[SystemMonitor(self.agent_id,settings.agent_version),
            NetworkMonitor(self.agent_id,settings.agent_version),
            SystemActivityMonitor(self.agent_id,settings.agent_version),
            LoginMonitor(self.agent_id,settings.agent_version),USBMonitor(self.agent_id,settings.agent_version)]
        self.file_monitor=None; self.stop_event=threading.Event(); self.last_success=None
        if using_default_salt():
            logging.warning("USER_ID_SALT is not set: user pseudonyms use a public default salt and can be reversed by dictionary attack. Set a secret, installation-wide USER_ID_SALT.")
    def _load_credentials(self):
        try:
            saved=json.loads(self.credentials_path.read_text())
            self.agent_id=saved.get("agent_id") or self.agent_id
            if saved.get("token"): self.client.token=saved["token"]
        except (OSError, ValueError):
            pass
    def _save_credentials(self):
        # created 0600 atomically: no window in which the token is readable by other local users
        self.credentials_path.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(self.credentials_path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,"w") as f: json.dump({"agent_id":self.agent_id,"token":self.client.token},f)
    @property
    def enrolled(self): return bool(self.agent_id and self.client.token)
    def enroll(self):
        """Returns True when credentials are available. Raises on network/server errors (caller retries)."""
        if not self.enrolled and not self.agent_id:
            data=self.client.register(socket.gethostname(),platform.platform(),settings.agent_version)
            self.agent_id=data.get("agent_id","")
            if not self.agent_id: raise RuntimeError("registration response did not include agent_id")
            logging.info("Agent enrolled as %s",self.agent_id)
            self.client.token=data.get("token",self.client.token)
            try: self._save_credentials()
            except Exception:
                logging.exception("Could not persist enrollment credentials; provision them securely before restart")
        for c in self.collectors: c.agent_id=self.agent_id
        if self.agent_id and not self.client.token: logging.error("AGENT_ID is set but no AGENT_TOKEN is available; provision the token or clear AGENT_ID to enroll")
        return self.enrolled
    def _enroll_with_retry(self):
        """A temporary outage at first start must not kill the agent: retry with capped exponential backoff."""
        delay=5
        while not self.stop_event.is_set():
            try:
                if self.enroll(): return True
            except Exception as e:
                logging.warning("Enrollment failed (%s); retrying in %ss",type(e).__name__,delay)
            self.stop_event.wait(delay); delay=min(delay*2,settings.enroll_retry_max_seconds)
        return False
    def start(self):
        if not self._enroll_with_retry(): return
        if settings.file_monitor_enabled:
            self.file_monitor=FileMonitor(self.agent_id,settings.agent_version,settings.file_monitor_paths,settings.file_monitor_exclude)
            self.file_monitor.start()
        logging.info("InsiderGuard agent started on %s",platform.platform())
        try:
            while not self.stop_event.is_set():
                self.collect_once()
                self.stop_event.wait(settings.monitor_interval)
        finally:
            if self.file_monitor: self.file_monitor.stop()
            self.client.close()
    def _enqueue(self,event):
        payload=event.json_dict(); validate_event(payload)   # schema gate before anything is persisted
        self.queue.enqueue(payload)
    def collect_once(self):
        if not self.enrolled:   # events carry agent_id; collecting before enrollment would create events the server must refuse
            logging.warning("Not enrolled; skipping collection")
            return
        for collector in self.collectors:
            try: self._enqueue(collector.collect())
            except Exception: logging.exception("Collector failed: %s",type(collector).__name__)
        if self.file_monitor:
            try: self._enqueue(self.file_monitor.collect())
            except Exception: logging.exception("File collector failed")
        try:
            self.client.heartbeat(heartbeat_payload(self.agent_id,settings.agent_version,self.last_success))
        except httpx.HTTPStatusError as e:
            if e.response.status_code==401: self._load_credentials()   # token rotated by an administrator?
            logging.warning("Heartbeat failed: HTTP %s",e.response.status_code)
        except Exception as e: logging.warning("Heartbeat failed: %s",type(e).__name__)
        self.deliver()
        self.queue.prune_sent()
    def deliver(self):
        batch=self.queue.pending(settings.batch_size)
        if not batch: return
        ids=[eid for eid,_ in batch]
        try:
            self.queue.acknowledge(self.client.send_batch([p for _,p in batch])); self.last_success=time.time()
        except httpx.HTTPStatusError as e:
            code=e.response.status_code
            if code in PERMANENT_REJECTION and len(batch)>=1:
                self._isolate(batch,code)
            else:
                if code==401: self._load_credentials()
                self.queue.fail(ids,f"HTTP {code}"); logging.warning("Batch delivery failed (HTTP %s); pending events retained",code)
        except Exception as e:
            self.queue.fail(ids,type(e).__name__); logging.warning("Batch delivery failed; pending events retained: %s",type(e).__name__)
    def _isolate(self,batch,code):
        """One bad event makes the server reject the whole batch. Re-send individually so good events are delivered and
        only the permanently refused ones are quarantined (otherwise one poison event blocks the queue forever)."""
        for eid,payload in batch:
            try:
                self.queue.acknowledge(self.client.send_batch([payload])); self.last_success=time.time()
            except httpx.HTTPStatusError as e:
                if e.response.status_code in PERMANENT_REJECTION:
                    self.queue.reject(eid,f"HTTP {e.response.status_code}: {e.response.text[:200]}")
                    logging.error("Event %s permanently rejected by server (HTTP %s); quarantined",eid,e.response.status_code)
                else: self.queue.fail([eid],f"HTTP {e.response.status_code}")
            except Exception as e: self.queue.fail([eid],type(e).__name__)
    def stop(self): self.stop_event.set()
